"""Replay recorded controls from the actual training start in a fresh world."""

from .benchmark import load
from .evaluate import horizon, score
from .protocol import require


def _field_errors(peak):
    """Separate hinge and slide coordinates, then their corresponding velocities."""
    return dict(
        arm_position_rad=float(max(peak[:7])),
        finger_position_m=float(max(peak[7:9])),
        arm_velocity_rad_s=float(max(peak[9:16])),
        finger_velocity_m_s=float(max(peak[16:18])),
    )


def replay_demo(
    name, task_id=0, demo_id=0, *, root=None, pixels="checkpoints", verify=True
):
    """Report physical, state and camera agreement separately.

    Camera checks compare both upright frames at reset, mid-episode and the
    terminal state. GPU drivers can affect pixels independently of physics.
    """
    import numpy as np

    require(pixels in ("none", "checkpoints", "all"), "Unknown camera comparison mode")
    suite = load(name, split="train")
    task = suite.get_demo_task(task_id, demo_id)
    n = horizon(task)
    checks = (
        set()
        if pixels == "none"
        else ({0, n // 2, n} if pixels == "checkpoints" else set(range(n + 1)))
    )
    frame_match = 0
    frame_errors = []
    states = []
    peak = np.zeros(18)
    with suite.open_demo(task_id, demo_id, root=root, verify=verify) as episode:
        require(
            episode.language == task.language and len(episode) == n,
            "Different replay prompt or duration",
        )
        with task.make_env() as w:

            def compare(i, obs, offset):
                nonlocal frame_match
                states.append(w.state())
                actual = w.proprio()
                require(np.isfinite(actual).all(), "Non-finite robot state")
                np.maximum(peak, np.abs(actual - obs["proprio"][offset]), out=peak)
                if i not in checks:
                    return
                from .openpi import payload

                views = payload(w)
                for key, view in (
                    ("rgb", "observation/image"),
                    ("wrist_rgb", "observation/wrist_image"),
                ):
                    error = np.abs(views[view].astype(np.int16) - obs[key][offset])
                    frame_errors.append(float(error.mean()))
                    frame_match += int(not error.any())

            for chunk in episode.windows(50, wrist=bool(checks)):
                for offset, action in enumerate(chunk["actions"]):
                    compare(len(states), chunk["obs"], offset)
                    w.step(action)
                if "terminal" in chunk:
                    compare(n, chunk["terminal"], Ellipsis)
    result = score(task, states)
    drift = float(peak.max())
    return dict(
        suite=suite.name,
        task_id=task_id,
        demo_id=demo_id,
        episode_id=task.episode_id,
        language=task.language,
        steps=n,
        strict=result["strict"],
        first_correct=result["first_correct"],
        max_proprio_error=drift,
        max_error_by_field=_field_errors(peak),
        proprio_match=drift <= 1e-9,
        cameras=dict(
            mode=pixels,
            frames=len(frame_errors),
            identical=frame_match,
            max_mean_absolute_error=max(frame_errors, default=None),
        ),
    )
