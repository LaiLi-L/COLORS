"""Build the local matched release with resumable, whole-scene acceptance.

Only training runs persist trajectories. Val/test keep feasibility counts
and reproducibility digests, and are never resampled after an expert miss.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from colors.evaluate import score
from colors.matched import VERSION, blocks
from colors.openpi import axis_angle, validate_world
from colors.protocol import require
from colors.station import HORIZON, HZ, canonical, digest
from scripts.check_storage import check


def _array_id(a):
    return sha256(np.ascontiguousarray(a)).hexdigest()


def _trace(w, task, actions=None, *, settled=None):
    w.task = w.env.task_spec = task
    arm = w.env.robots[0]
    site = arm.eef_site_id["right"]
    body = w.d.body(arm.robot_model.eef_name["right"])
    pose = np.empty((HORIZON + 1, 8), np.float32)
    states = np.empty((HORIZON + 1, 1 + w.m.nq + w.m.nv))
    controls = np.empty((HORIZON, 7))
    frames = []

    def capture(i):
        frames.append(w.state())
        states[i, 0] = w.d.time
        states[i, 1 : 1 + w.m.nq] = w.d.qpos
        states[i, 1 + w.m.nq :] = w.d.qvel
        pose[i, :3] = w.d.site(site).xpos
        pose[i, 3:6] = axis_angle(body.xquat)
        pose[i, 6:] = w.d.qpos[7:9]

    capture(0)
    controls_in = w.actions(settled=settled) if actions is None else actions
    for i, a in enumerate(controls_in):
        controls[i] = a
        w.step(a)
        capture(i + 1)
    require(len(frames) == HORIZON + 1, "Unexpected expert duration")
    require(np.isfinite(states).all() and np.isfinite(pose).all(), "Invalid state")
    require(
        np.allclose(np.diff(states[:, 0]), 1 / HZ, rtol=0, atol=1e-9), "Clock drift"
    )
    verdict = score(task, frames)
    return verdict, states, pose, controls


def _rollout(tasks, *, replay=None, settled=None):
    from colors.matched_camera import MatchedWorld

    rows = []
    data = []
    initial = None
    with MatchedWorld(tasks[0]) as w:
        validate_world(w)
        for i, task in enumerate(tasks):
            require(
                task.objects == tasks[0].objects, "Objects changed in a prompt block"
            )
            if i:
                w.reset()
            verdict, states, pose, controls = _trace(
                w, task, None if replay is None else replay[i], settled=settled
            )
            require(
                w.d.maxuse_arena < w.m.narena // 2 and not any(w.d.warning.number),
                "Insufficient simulation memory or MuJoCo warning",
            )
            start = _array_id(states[0])
            if initial is None:
                initial = start
            require(initial == start, "Unmatched physical reset")
            rows.append(
                dict(
                    id=task.episode_id,
                    task=digest(task.record()),
                    initial=start,
                    ok=bool(verdict["first_correct"] and verdict["strict"]),
                    first=verdict["first"],
                    error=verdict["failure"],
                    verdict=digest(verdict),
                    states=_array_id(states),
                    pose=_array_id(pose),
                    actions=_array_id(controls),
                )
            )
            data.append((states, pose, controls))
    return rows, data


def approach_ok(task, states, pose, actions, *, settled):
    """Validate the pre-action boundary, including all motion before closing."""
    from colors.matched import motion_profile

    require(task.scope == "train", "Approach checks apply only to demonstrations")
    require(
        states.shape == (201, 71)
        and pose.shape == (201, 8)
        and actions.shape == (200, 7),
        "Unexpected matched trajectory dimensions",
    )
    profile = motion_profile(task, settled=settled)
    timing = profile.get("timing", (27, 28, 13, 26, 36, 28, 14, 28))
    close, release = sum(timing[:2]), sum(timing[:6])
    require(
        np.array_equal(
            actions[:, 6] > 0,
            (np.arange(HORIZON) >= close) & (np.arange(HORIZON) < release),
        ),
        "Recorded gripper timing does not match the scene schedule",
    )
    # Four free joints follow the arm and fingers. The observer's axes are
    # world +Y and -X. Check the mapping at reset before using a body index.
    objects = states[:, 10:38].reshape(HORIZON + 1, 4, 7)
    xy = np.stack((objects[:, :, 1], -objects[:, :, 0]), axis=-1)
    anchors = np.array([o.xy for o in task.objects])
    require(
        np.allclose(xy[0], anchors, atol=0.001, rtol=0),
        "Object order differs from the registered reset",
    )
    index = next(i for i, o in enumerate(task.objects) if o.name == task.target)
    center = xy[: close + 1, index]
    shift = np.linalg.norm(center - center[0], axis=1)
    tcp = np.array([pose[close, 1], -pose[close, 0]])
    tilt = 1 - 2 * np.sum(objects[: close + 1, index, 4:6] ** 2, axis=1)
    return bool(
        shift.max() <= 0.002
        and np.linalg.norm(tcp - anchors[index]) <= 0.005
        and tilt.min() >= np.cos(np.deg2rad(10))
    )


def job(block, out, verify):
    folder = out / block.key
    phase = block.phase
    record = folder / "result.json"
    if record.exists():
        result = json.loads(record.read_text(encoding="utf8"))
        require(
            result["key"] == block.key and result["version"] == VERSION, "Job changed"
        )
        tasks = [t for g in block.scenes(result["attempt"]) for t in g]
        require(
            [r["task"] for r in result["rows"]] == [digest(t.record()) for t in tasks],
            "Layout changed",
        )
        if phase == "train":
            require(
                sha256((folder / "trace.npz").read_bytes()).hexdigest()
                == result["file"],
                "Damaged shard",
            )
        return result, True
    failures = []
    for attempt in range(64 if phase == "train" else 1):
        rows, data = [], []
        for tasks in block.scenes(attempt):
            measurements, trajectories = _rollout(tasks, settled=False)
            rows.extend(measurements)
            if phase == "train":
                data.extend(trajectories)
        bad = [r for r in rows if not r["ok"]]
        if bad and phase == "train":
            failures.append(bad)
            continue
        settled = False
        if phase == "train" and not all(
            approach_ok(t, *d, settled=False) for t, d in zip(tasks, data, strict=True)
        ):
            # Preserve every object and instruction. Replace the entire schedule
            # for this reset if any one approach disturbs a cube before grasping.
            settled = True
            original = rows
            rows, data = _rollout(tasks, settled=True)
            require(
                all(
                    r["ok"] and r["initial"] == old["initial"]
                    for r, old in zip(rows, original, strict=True)
                )
                and all(
                    approach_ok(t, *d, settled=True)
                    for t, d in zip(tasks, data, strict=True)
                ),
                f"Approach did not settle for {block.key}",
            )
        if verify and phase == "train":
            tasks = next(block.scenes(attempt))
            observed, _ = _rollout(tasks, replay=[r[2] for r in data])
            require(rows == observed, "Replay diverged")
        result = dict(
            version=VERSION,
            key=block.key,
            attempt=attempt,
            rejected=failures,
            rows=rows,
            replayed=bool(verify and phase == "train"),
        )
        if settled:
            result["approach"] = "settled"
        with TemporaryDirectory(prefix=".collect-", dir=out) as tmp:
            p = Path(tmp) / block.key
            p.mkdir()
            if data:
                states, pose, actions = map(np.stack, zip(*data, strict=True))
                np.savez(p / "trace.npz", states=states, pose=pose, actions=actions)
                result["file"] = sha256((p / "trace.npz").read_bytes()).hexdigest()
            (p / "result.json").write_text(canonical(result) + "\n", encoding="utf8")
            p.rename(folder)
        return result, False
    raise ValueError(f"No successful whole block for {block.key}")


def _init():
    import logging

    logging.disable(logging.INFO)
    if os.name == "nt":
        import ctypes

        lib = ctypes.windll.kernel32
        lib.GetCurrentProcess.restype = ctypes.c_void_p
        lib.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        lib.SetPriorityClass(lib.GetCurrentProcess(), 0x4000)
    else:
        os.nice(5)


def prioritize(roster, task_id):
    """Keep the full roster intact while making a useful shard available early."""
    if task_id is None:
        return roster
    from colors.matched import CELLS

    require(0 <= task_id < len(CELLS), "Unknown training cell")

    def matches(block):
        return block.phase == "train" and all(
            word in pair
            for word, pair in zip(CELLS[task_id], block.factors, strict=True)
        )

    return sorted(roster, key=lambda b: not matches(b))


def schedule():
    train, val, evaluation = (blocks(p) for p in ("train", "val", "eval"))
    # Cover every vocabulary cell before increasing replication depth.
    start = [b for b in train if b.repeat == 0]
    rest = sorted((b for b in train if b.repeat), key=lambda b: b.repeat)
    return [*start, *rest[:90], *val, *evaluation[:30], *rest[90:], *evaluation[30:]]


def collect(args):
    require(1 <= args.workers <= 10, "Use 1 to 10 CPU workers")
    queue = prioritize(schedule(), args.first_task)
    if args.phase:
        queue = [b for b in queue if b.phase == args.phase]
    if args.limit:
        queue = queue[: args.limit]
    out = args.out.resolve()
    out.mkdir(exist_ok=True, parents=True)
    check(
        sum(1200000 for b in queue if b.phase == "train" and not (out / b.key).exists())
        + 50_000_000,
        destination=out,
    )
    start = perf_counter()
    stats = dict(blocks=0, fresh=0, episodes=0, misses=0, retries=0, cached=0)
    queue.reverse()
    with ProcessPoolExecutor(args.workers, initializer=_init) as pool:
        running = set()
        while running or queue:
            if (out / "STOP").exists():
                queue.clear()
            while queue and len(running) < args.workers:
                running.add(pool.submit(job, queue.pop(), out, args.replay))
            if not running:
                break
            done, running = wait(running, return_when=FIRST_COMPLETED)
            for future in done:
                result, cached = future.result()
                rows = result["rows"]
                stats["blocks"] += 1
                stats["cached"] += int(cached)
                stats["fresh"] += 0 if cached else len(rows)
                stats["episodes"] += len(rows)
                stats["misses"] += sum(not r["ok"] for r in rows)
                stats["retries"] += result["attempt"]
                if not cached or stats["blocks"] % 100 == 0:
                    print(
                        f"{perf_counter() - start:.1f}s",
                        result["key"],
                        canonical(stats),
                        flush=True,
                    )
    print("Finished", canonical(stats), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--first-task", type=int)
    parser.add_argument("--phase", choices=["train", "val", "eval"])
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--replay", action="store_true")
    collect(parser.parse_args())
