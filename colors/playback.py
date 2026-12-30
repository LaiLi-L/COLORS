"""Replay recorded controls from the actual training start in a fresh world."""

from contextlib import nullcontext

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
    suite = load(name, split="train")
    task = suite.get_demo_task(task_id, demo_id)
    handle = suite.open_demo(task_id, demo_id, root=root, verify=verify)
    return _replay(suite.name, task_id, demo_id, task, handle, pixels)


def _replay(
    name, task_id, demo_id, task, handle, pixels, *, repeat_differences=0, monitor=None
):
    """Recreate a world from task metadata and apply only the recorded actions."""
    import numpy as np

    require(pixels in ("none", "checkpoints", "all"), "Unknown camera comparison mode")
    require(
        type(repeat_differences) is int and 0 <= repeat_differences <= 64,
        "Invalid render repeat count",
    )
    n = horizon(task)
    checks = (
        set()
        if pixels == "none"
        else ({0, n // 2, n} if pixels == "checkpoints" else set(range(n + 1)))
    )
    frame_match = 0
    frame_errors = []
    differences = []
    states = []
    peak = np.zeros(18)
    sim_error = None
    with handle as episode:
        require(
            episode.language == task.language and len(episode) == n,
            "Different replay prompt or duration",
        )
        sparse = not episode.dense
        if "states" in episode._group and "terminal/states" in episode._group:
            trace = episode._group
            truth = np.vstack([trace["states"][:], trace["terminal/states"][:]])
            require(
                truth.shape == (n + 1, 19 + 13 * len(task.objects))
                and np.isfinite(truth).all(),
                "Invalid recorded state",
            )
            sim_error = 0.0
        recorded = None
        if sparse and checks:
            checks.intersection_update(episode.camera_steps)
            from .demo_reader import VIEWS

            recorded = episode._group["cameras"]
            require(
                all(len(recorded[k]) == len(episode.camera_steps) for k in VIEWS),
                "Incorrect sparse camera count",
            )
        with task.make_env() as w:

            def compare(i, obs, offset):
                nonlocal frame_match, sim_error
                states.append(w.state())
                if sim_error is not None:
                    current = np.r_[w.d.time, w.d.qpos, w.d.qvel]
                    require(np.isfinite(current).all(), "Non-finite simulator state")
                    sim_error = max(
                        sim_error, float(np.max(np.abs(current - truth[i])))
                    )
                actual = w.proprio()
                require(np.isfinite(actual).all(), "Non-finite robot state")
                np.maximum(peak, np.abs(actual - obs["proprio"][offset]), out=peak)
                if i not in checks:
                    return
                from .openpi import payload

                views = payload(w)
                for col, (key, view) in enumerate(
                    (
                        ("rgb", "observation/image"),
                        ("wrist_rgb", "observation/wrist_image"),
                    )
                ):
                    saved = (
                        obs[key][offset]
                        if recorded is None
                        else recorded[VIEWS[col]][episode.camera_steps.index(i)]
                    )
                    error = np.abs(views[view].astype(np.int16) - saved)
                    frame_errors.append(float(error.mean()))
                    exact = not error.any()
                    frame_match += int(exact)
                    if not exact:
                        detail = dict(
                            step=i,
                            view=key,
                            channels=int(np.count_nonzero(error)),
                            maximum=int(error.max()),
                            total=int(error.sum()),
                        )
                        if repeat_differences:
                            from .openpi import WRIST
                            from .vision import resize
                            from hashlib import sha256

                            before = np.r_[w.d.time, w.d.qpos, w.d.qvel]
                            original = views[view]
                            same = variable = repeat_peak = 0
                            variants = {sha256(original).hexdigest()}
                            for _ in range(repeat_differences):
                                again = resize(w.render(("desk", WRIST)[col]))
                                variants.add(sha256(again).hexdigest())
                                same += int(np.array_equal(again, saved))
                                delta = np.abs(original.astype(np.int16) - again)
                                variable += int(delta.any())
                                repeat_peak = max(repeat_peak, int(delta.max()))
                            require(
                                np.array_equal(
                                    before, np.r_[w.d.time, w.d.qpos, w.d.qvel]
                                ),
                                "Renderer changed physics",
                            )
                            detail.update(
                                repeats=repeat_differences,
                                reproduced=same,
                                changed=variable,
                                variants=len(variants),
                                spread=repeat_peak,
                            )
                        differences.append(detail)

            chunks = (
                (episode.trajectory(),)
                if sparse or not checks
                else episode.windows(50, wrist=True)
            )
            guard = monitor(w, n) if monitor is not None else nullcontext()
            with guard as contacts:
                for chunk in chunks:
                    for offset, action in enumerate(chunk["actions"]):
                        compare(len(states), chunk["obs"], offset)
                        w.step(action)
                    if "terminal" in chunk:
                        compare(n, chunk["terminal"], Ellipsis)
            peak_arena = int(w.d.maxuse_arena)
            warnings = int(sum(w.d.warning.number))
    result = score(task, states)
    drift = float(peak.max())
    result_row = dict(
        suite=name,
        peak_arena=peak_arena,
        simulator_warnings=warnings,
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
    if contacts is not None:
        result_row["contacts"] = contacts
    if differences:
        result_row["cameras"]["differences"] = differences
    if sim_error is not None:
        result_row.update(
            max_simulator_error=sim_error, simulator_match=sim_error <= 1e-9
        )
    return result_row
