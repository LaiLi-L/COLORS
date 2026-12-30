"""Collect the classic suites with whole-scene acceptance and lossless action replay."""

from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from time import perf_counter
import argparse
import gc
import json

import numpy as np

from colors.cube_contacts import clean, watch
from colors.evaluate import horizon, score
from colors.openpi import axis_angle, validate_world
from colors.protocol import require
from colors.station import HZ, HORIZON, canonical, destination, digest, seed_for
from colors.training_design import (
    VERSION,
    CUBES,
    ORDER,
    LENGTH,
    COPIES,
    SINGLE_TARGET,
    scenes,
)
from scripts.collect_matched import _init
from scripts.check_storage import check
from scripts.scene_workers import (
    YieldScene,
    available_memory,
    memory_reserve,
    scheduled,
)


# Maintain clearance between the Panda palm and the rear lip of the open tray.
CUBE_GRASP_OFFSET_M = 0.014
TRAY_RELEASE_OFFSET_M = 0.028
TRAY_OPEN_TICKS = 3


def schedule(scene, stage, slow):
    """Use one draw per reset and stage, independent of the requested object."""
    if slow:
        return (32, 30, 13, 26, 36, 28, 14, 21), 0.150
    rng = Random(seed_for(VERSION, "motion", scene.key, stage))
    approach = rng.randint(25, 31)
    descend = rng.randint(26, 30)
    lift = rng.randint(25, 29)
    drop = rng.randint(27, 30)
    carry = max(33, min(40, 146 - approach - descend - lift - drop))
    last = HORIZON - (approach + descend + 13 + lift + carry + drop + 14)
    return (approach, descend, 13, lift, carry, drop, 14, last), rng.randint(
        138, 150
    ) / 1000


def controls(w, scene, slow):
    from colors.expert import move
    from colors.sequence import PADS

    for stage, (name, rel, anchor) in enumerate(w.task.steps):
        timing, clearance = schedule(scene, stage, slow)
        if scene.suite == CUBES:
            start = w.d.body(name).xpos.copy()
            high = start + [0, 0, clearance]
            grasp = start + [0, 0, CUBE_GRASP_OFFSET_M]
            for pos, grip, ticks in (
                (high, -1, timing[0]),
                (grasp, -1, timing[1]),
                (grasp, 1, timing[2]),
                (high, 1, HORIZON - sum(timing[:3])),
            ):
                yield from move(w.env, pos, grip, ticks)
        else:
            end = (
                PADS[anchor[-1]] if scene.suite in (ORDER, LENGTH) else destination(rel)
            )
            if rel == "inside" and scene.suite in SINGLE_TARGET:
                # Open within the tray, then lift before the fingers reach the rim.
                end = (*end[:2], end[2] + TRAY_RELEASE_OFFSET_M)
                retreat = sum(timing[6:]) - TRAY_OPEN_TICKS
                timing = (*timing[:6], TRAY_OPEN_TICKS, retreat)
            yield from w.transfer(name, end, timing=timing, clearance=clearance)


def audit_steps(scene, task, frames, actions, slow):
    """Check the approach to every object, including later transfers in a sequence."""
    from colors.program_score import held_above

    active = len(actions)
    metrics = []
    for i, (name, relation, _) in enumerate(task.steps):
        timing, _ = schedule(scene, i, slow)
        offset = i * HORIZON
        close = offset + sum(timing[:2])
        release = offset + (HORIZON if relation == "hold" else sum(timing[:6]))
        ticks = np.arange(offset, offset + HORIZON)
        grip = actions[offset : offset + HORIZON, -1]
        require(
            np.array_equal(
                grip, np.where((ticks >= close) & (ticks < release), 1.0, -1.0)
            ),
            "Invalid closing or opening command",
        )
        center = np.asarray([f["objects"][name][:2] for f in frames[: close + 1]])
        delta = np.linalg.norm(center - center[0], axis=1)
        error = np.linalg.norm(center[0] - frames[close]["ee"][:2])
        q = np.asarray([f["quat"][name] for f in frames[: close + 1]])
        cosine = np.clip(1 - 2 * (q[:, 1] ** 2 + q[:, 2] ** 2), -1.0, 1.0)
        tilt = np.degrees(np.arccos(cosine.min()))
        good = bool(
            delta.max() <= 0.002
            and error <= 0.005
            and (task.item(name).shape == "sphere" or tilt <= 10)
        )
        metrics.append(
            dict(
                close=close,
                open=None if relation == "hold" else release,
                drift_mm=float(1000 * delta.max()),
                xy_mm=float(1000 * error),
                tilt_deg=float(tilt),
                passed=good,
            )
        )
        if relation == "hold":
            # Keep all controls in the file. A short training view ends after one
            # second at the stable lift height, including the complete approach.
            goal = frames[-1]["objects"][name][2]
            last_low = max(
                (
                    j
                    for j, f in enumerate(frames)
                    if f["objects"][name][2] < goal - 0.003
                ),
                default=0,
            )
            active = last_low + 1 + HZ
            if active > HORIZON or not held_above(frames, active, name, ticks=HZ + 1):
                metrics[-1]["passed"] = False
    return active, metrics


def rollout(w, task, scene, slow=False, *, replay=None):
    w.task = w.env.task_spec = task
    n = horizon(task)
    states = np.empty((n + 1, 1 + w.m.nq + w.m.nv))
    pose = np.empty((n + 1, 8), np.float32)
    actions = np.empty((n, 7))
    arm = w.env.robots[0]
    tcp = w.d.site(arm.eef_site_id["right"])
    body = w.d.body(arm.robot_model.eef_name["right"])
    frames = []

    def capture(i):
        frames.append(w.state())
        states[i, 0] = w.d.time
        states[i, 1 : 1 + w.m.nq] = w.d.qpos
        states[i, 1 + w.m.nq :] = w.d.qvel
        pose[i, :3] = tcp.xpos
        pose[i, 3:6] = axis_angle(body.xquat)
        pose[i, 6:] = w.d.qpos[7:9]

    capture(0)
    guard = watch(w, n) if scene.suite in SINGLE_TARGET else nullcontext()
    reserve = memory_reserve()
    with guard as contacts:
        for i, a in enumerate(controls(w, scene, slow) if replay is None else replay):
            if reserve and i % HZ == 0 and available_memory() < reserve:
                raise YieldScene
            actions[i] = a
            w.step(a)
            capture(i + 1)
    require(
        len(frames) == n + 1
        and not any(w.d.warning.number)
        and w.d.maxuse_arena < w.m.narena // 2,
        "Time or contact memory limit",
    )
    require(
        all(np.isfinite(x).all() for x in (pose, states, actions))
        and np.allclose(np.diff(states[:, 0]), 1 / HZ, atol=1e-9, rtol=0),
        "Invalid control trajectory",
    )
    result = score(task, frames)
    active, steps = audit_steps(scene, task, frames, actions, slow)
    row = dict(
        episode=task.episode_id,
        task=digest(task.record()),
        n=n,
        active=active,
        strict=bool(result["strict"]),
        first=bool(result["first_correct"]),
        verdict=digest(result),
        reason=result.get("failure", None if result["strict"] else "sequence"),
        stages=steps,
        trajectory=[sha256(x).hexdigest() for x in (states, pose, actions)],
    )
    if contacts is not None:
        row["contacts"] = contacts
        if not clean(contacts, n):
            row["reason"] = "robot_contact"
            steps[0]["passed"] = False
    return row, (states, pose, actions)


def run_group(scene, attempt, slow, *, replay=None, early_reject=False):
    tasks = scene.prompts(attempt)
    rows, arrays = [], {}
    with tasks[0].make_env() as w:
        validate_world(w)
        for i, task in enumerate(tasks):
            require(task.objects == tasks[0].objects, "Reset changed between prompts")
            if i:
                w.reset()
            row, data = rollout(
                w, task, scene, slow, replay=None if replay is None else replay[f"a{i}"]
            )
            states, pose, actions = data
            arrays.update({f"s{i}": states, f"p{i}": pose, f"a{i}": actions})
            row["task_id"], row["demo_id"] = scene.refs[i]
            if i:
                require(
                    np.array_equal(arrays["s0"][0], states[0]),
                    "Inconsistent starting state",
                )
            if i and scene.axis == "destination":
                end = row["stages"][0]["close"] + 1
                require(
                    np.array_equal(arrays["a0"][:end], actions[:end])
                    and not np.array_equal(arrays["a0"][end:], actions[end:]),
                    "Wrong destination comparison",
                )
            rows.append(row)
            if early_reject and failures([row]):
                break
    return rows, arrays


def failures(rows):
    return [
        r
        for r in rows
        if not r["strict"]
        or not r["first"]
        or not all(s["passed"] for s in r["stages"])
    ]


def collect(scene, root, verify=False):
    t0 = perf_counter()
    folder = root / scene.suite
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (scene.key + ".npz")
    receipt = path.with_suffix(".json")
    if receipt.is_file():
        result = json.loads(receipt.read_bytes())
        require(
            result["version"] == VERSION
            and result["scene"] == scene.key
            and result["digest"] == sha256(path.read_bytes()).hexdigest()
            and not failures(result["rows"])
            and (
                scene.suite not in SINGLE_TARGET
                or (
                    (scene.suite != CUBES or result["attempt"] == 0)
                    and all(
                        "contacts" in r and clean(r["contacts"], r["n"])
                        for r in result["rows"]
                    )
                )
            )
            and [r["task"] for r in result["rows"]]
            == [digest(t.record()) for t in scene.prompts(result["attempt"])],
            "Invalid existing scene",
        )
        if verify and not result["verified"]:
            with np.load(path, allow_pickle=False) as archive:
                rows, _ = run_group(
                    scene, result["attempt"], result["slow"], replay=archive
                )
            require(rows == result["rows"], "Control replay drift")
            result["verified"] = True
            with TemporaryDirectory(dir=folder) as temp:
                stage = Path(temp) / receipt.name
                stage.write_text(canonical(result), "utf8")
                stage.replace(receipt)
        return scene.key, len(result["rows"]), path.stat().st_size, "cached"
    rejected = []
    # Every cube position is fixed by its seed, including positions near the tray.
    for attempt in range(1 if scene.suite == CUBES else 64):
        for slow in (False, True):
            rows, arrays = run_group(scene, attempt, slow, early_reject=True)
            bad = failures(rows)
            if not bad:
                break
            rejected.append(
                dict(
                    attempt=attempt,
                    slow=slow,
                    evaluated=len(rows),
                    count=len(bad),
                    failed=[
                        dict(
                            episode=r["episode"],
                            reason=r["reason"],
                            stages=r["stages"],
                            contacts=r.get("contacts"),
                        )
                        for r in bad
                    ],
                )
            )
        if not bad:
            break
        if attempt == 1:
            print("Retry", scene.key, canonical(rejected[-1])[:640], flush=True)
    else:
        raise RuntimeError(f"No acceptable scene for {scene.key}: {rejected[-1]}")
    require(len(rows) == len(scene.refs), "Partial group")
    if verify:
        actual, _ = run_group(scene, attempt, slow, replay=arrays)
        require(actual == rows, f"Control replay mismatch at {scene.key}")
    with TemporaryDirectory(dir=folder) as temp:
        payload, meta = Path(temp) / path.name, Path(temp) / receipt.name
        np.savez_compressed(payload, **arrays)
        result = dict(
            version=VERSION,
            scene=scene.key,
            attempt=attempt,
            slow=slow,
            verified=verify,
            rows=rows,
            rejected=rejected,
            digest=sha256(payload.read_bytes()).hexdigest(),
        )
        meta.write_text(canonical(result), "utf8")
        payload.replace(path)
        meta.replace(receipt)
    elapsed = perf_counter() - t0
    return (
        scene.key,
        len(rows),
        path.stat().st_size,
        f"{elapsed:.2f}s attempt={attempt} slow={slow}",
    )


def worker(scene, out, verify):
    try:
        return collect(scene, out, verify)
    finally:
        gc.collect()


def pilot():
    for suite in COPIES:
        groups = scenes(suite)
        for axis in sorted({b.axis for b in groups}):
            choices = [b for b in groups if b.axis == axis]
            yield choices[0]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--suite", choices=tuple(COPIES), nargs="+")
    p.add_argument(
        "--control", type=Path, help="Directory with optional workers and pause files"
    )
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--pilot", action="store_true")
    p.add_argument(
        "--interleave",
        action="store_true",
        help="Share one worker cap across suites and keep progress proportional",
    )
    p.add_argument("--verify", action="store_true")
    p.add_argument("--limit", type=int)
    p.add_argument(
        "--shard", type=int, help="Collect one shared-reset shard per selected suite"
    )
    args = p.parse_args()
    require(1 <= args.workers <= 32, "Invalid worker count")
    groups = list(pilot()) if args.pilot else [s for n in COPIES for s in scenes(n)]
    if args.shard is not None:
        from colors.classic_data import groups as shard_groups

        require(
            args.suite and not args.pilot and args.limit is None,
            "Select suites and an entire shard",
        )
        groups = [g for name in args.suite for g in shard_groups(name, args.shard)]
    if args.suite:
        require(len(set(args.suite)) == len(args.suite), "Duplicate suite")
        groups = [s for s in groups if s.suite in args.suite]
        if len(args.suite) > 1:
            groups.sort(key=lambda s: s.index)
    if args.interleave:
        require(args.shard is None, "A shard is already a complete block")
        counts = {n: len(scenes(n)) for n in COPIES}
        groups.sort(key=lambda s: (s.index / counts[s.suite], s.suite))
    if args.limit is not None:
        require(args.limit > 0, "Expected a positive job limit")
        groups = groups[: args.limit]
    check(
        200_000_000
        + sum(
            len(s.refs)
            * (650000 if s.suite == ORDER else 330000 if s.suite == LENGTH else 160000)
            for s in groups
        )
    )
    args.out.mkdir(parents=True, exist_ok=True)
    control = args.control or args.out
    start = perf_counter()
    jobs = ((s, args.out, args.verify) for s in groups)
    count = episodes = size = 0
    for key, n, amount, status in scheduled(
        jobs, worker, workers=args.workers, control=control, initializer=_init
    ):
        count += 1
        episodes += n
        size += amount
        if args.pilot or n > 3 or count % 20 == 0 or count == len(groups):
            print(
                f"{count}/{len(groups)} groups, {episodes} demos, {size / 1e6:.2f} MB, "
                f"{perf_counter() - start:.1f}s | {key} {status}",
                flush=True,
            )
    if count != len(groups):
        print("Stopped at a scene boundary", flush=True)


if __name__ == "__main__":
    main()
