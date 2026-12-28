"""Local OpenPI LIBERO-style client boundary, separate two-camera evaluation profile.

Callers provide a ready client with infer(dict) and reset(). No model is downloaded
and no network session is created by COLORS. Do not compare this extra camera input
with the one-camera core profile as if their observation budgets were identical.
"""

from collections import deque
from dataclasses import dataclass, asdict
from time import perf_counter
from math import acos, sqrt
import numpy as np
from .station import VERSION, HZ
from .protocol import require
from .evaluate import score, horizon

WRIST = "robot0_eye_in_hand"


def training_episodes(task_id, *, root=None, verify=True):
    """Yield camera and robot sequences matching the live payload, plus actions.

    Each array is time-major. The prompt is a single string per episode. No
    terminal image is included because it has no corresponding control action.
    """
    from .cube_data import episodes

    for demo in episodes(task_id, root=root, wrist=True, verify=verify):
        obs = demo["obs"]
        state = np.concatenate((obs["ee_states"], obs["proprio"][:, 7:9]), axis=1)
        yield {
            "observation/image": obs["rgb"],
            "observation/wrist_image": obs["wrist_rgb"],
            "observation/state": state.astype(np.float32),
            "prompt": obs["language"],
            "actions": demo["actions"].astype(np.float32),
        }


@dataclass(frozen=True)
class Config:
    # Set predicted to the actual served checkpoint's horizon.
    predicted: int = 10
    executed: int = 5
    max_query_seconds: float = 5.0

    def __post_init__(self):
        require(
            type(self.executed) is int
            and type(self.predicted) is int
            and 1 <= self.executed <= self.predicted <= 1024,
            "Invalid chunk budget",
        )
        require(
            type(self.max_query_seconds) in (float, int)
            and np.isfinite(self.max_query_seconds)
            and self.max_query_seconds > 0,
            "Invalid time limit",
        )


def axis_angle(wxyz):
    q = np.asarray(wxyz, dtype=np.float64)
    require(
        q.shape == (4,) and np.isfinite(q).all() and abs(float(q @ q) - 1) < 1e-5,
        "Invalid rotation",
    )
    w = float(np.clip(q[0], -1.0, 1.0))
    denom = sqrt(1.0 - w * w)
    if denom < 1e-8:
        return np.zeros(3, dtype=np.float64)
    return q[1:] * (2 * acos(w) / denom)


def validate_world(w):
    require(
        w.task.protocol == VERSION and w.env.control_freq == HZ,
        "Expected 20 Hz station",
    )
    arm = w.env.robots[0]
    ctl = arm.part_controllers["right"]
    limits = np.array([0.05] * 3 + [0.5] * 3)
    require(
        w.m.camera(WRIST).id >= 0 and arm.robot_model.__class__.__name__ == "Panda",
        "Expected a Panda with an eye-in-hand camera",
    )
    for name, expected in (
        ("output_max", limits),
        ("output_min", -limits),
        ("input_max", np.ones(6)),
        ("input_min", -np.ones(6)),
    ):
        require(
            np.allclose(getattr(ctl, name), expected, rtol=0, atol=1e-8),
            "Unexpected position or rotation scale",
        )


def payload(w):
    """Read only camera RGB, end-effector pose, two finger positions and complete instruction."""
    from .vision import resize

    arm = w.env.robots[0]
    pos = w.d.site(arm.eef_site_id["right"]).xpos
    # This is the pose convention of the upstream LIBERO observation key robot0_eef_quat.
    orient = axis_angle(w.d.body(arm.robot_model.eef_name["right"]).xquat)
    state = np.r_[pos, orient, w.proprio()[7:9]].astype(np.float32)
    require(state.shape == (8,) and np.isfinite(state).all(), "Invalid robot state")
    # MuJoCo Renderer supplies upright arrays. There is no raw OpenGL flip here.
    return {
        "observation/image": resize(w.render()),
        "observation/wrist_image": resize(w.render(WRIST)),
        "observation/state": state,
        "prompt": w.task.language,
    }


def decode(response, config):
    require(isinstance(response, dict) and "actions" in response, "Missing actions")
    values = np.asarray(response["actions"])
    require(
        values.dtype.kind in "fiu"
        and values.shape == (config.predicted, 7)
        and np.isfinite(values).all()
        and np.max(np.abs(values.astype(float))) <= 1.0,
        "Expected a finite, normalized predicted by 7 action block",
    )
    # No implicit clipping, frame permutation, change of units or gripper sign inversion.
    return values[: config.executed].astype(np.float64, copy=True)


class Client:
    def __init__(self, policy, config=Config()):
        self.policy = policy
        self.config = config
        self.pending = deque()
        self.log = []
        self.active = False

    def reset(self):
        self.pending.clear()
        self.log.clear()
        self.active = False
        self.policy.reset()
        self.active = True

    @property
    def needs_observation(self):
        return not self.pending

    def step(self, observation=None):
        require(self.active, "Reset the policy before stepping")
        if not self.pending:
            require(observation is not None, "Missing input observation")
            start = perf_counter()
            response = self.policy.infer(observation)
            elapsed = perf_counter() - start
            self.log.append(float(elapsed))
            if elapsed > self.config.max_query_seconds:
                self.active = False
                raise TimeoutError("Response exceeded inference time budget")
            self.pending.extend(decode(response, self.config))
        else:
            require(observation is None, "Inference is not due yet")
        return self.pending.popleft()


def rollout(task, client, *, save_inputs=None, on_transition=None):
    """A diagnostic trial. All policy failures enter the denominator.

    A time overrun is detected upon return. Hosts running a service must set their
    own transport deadline. Simulation exceptions propagate to the caller.
    """
    states, actions = [], []
    failure = None
    with task.make_env() as w:
        validate_world(w)
        states.append(w.state())
        try:
            client.reset()
        except Exception as exc:
            failure = dict(kind="policy_error", step=0, error=type(exc).__name__)
        for i in range(horizon(task)):
            obs = None
            if not failure and client.needs_observation:
                obs = payload(w)
                if save_inputs is not None:
                    save_inputs(
                        i,
                        {
                            k: v.copy() if isinstance(v, np.ndarray) else v
                            for k, v in obs.items()
                        },
                    )
            if not failure:
                try:
                    action = client.step(obs)
                except Exception as exc:
                    failure = dict(
                        kind="timeout"
                        if isinstance(exc, TimeoutError)
                        else "policy_error",
                        step=i,
                        error=type(exc).__name__,
                    )
            if failure:
                action = np.r_[np.zeros(6), -1.0]
            actions.append(action.copy())
            w.step(action)
            states.append(w.state())
            if on_transition is not None:
                on_transition(i, action.copy(), w.d.qpos.copy())
    raw = score(task, states)
    return dict(
        profile="colors-openpi-two-view-v1",
        instruction="full",
        history="current frame pair per replan",
        controller="Panda OSC_POSE + gripper, 20 Hz",
        episode_id=task.episode_id,
        config=asdict(client.config),
        steps=len(actions),
        calls=len(client.log),
        latency_seconds=list(client.log),
        failure=failure,
        events_and_physics=raw,
        strict=raw["strict"] and failure is None,
        actions=np.asarray(actions),
    )
