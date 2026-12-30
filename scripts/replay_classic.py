"""Replay packed controls in fresh environments. Each receipt binds one complete scene."""

import argparse
from functools import lru_cache
import gc
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep

from colors.archive import file_hash
from colors.classic_data import (
    ClassicTraining,
    _receipt,
    groups,
    shard_count,
    shard_name,
)
from colors.evaluate import horizon
from colors.protocol import require
from colors.station import canonical, digest
from colors.training_design import VERSION, COPIES, SINGLE_TARGET
from colors.cube_contacts import clean
from scripts.check_storage import check
from scripts.scene_workers import (
    YieldScene,
    available_memory,
    memory_reserve,
    scheduled,
)
from scripts.classic_sampling import required
from scripts.collect_matched import _init


def validate(report, scene, manifest):
    """Refuse partial, mislabelled, renumbered or stale replay results."""
    require(
        report["scene"] == scene.key
        and report["input"] == digest(manifest)
        and report["version"] == VERSION,
        "Unbound replay evidence",
    )
    number = manifest["number"]
    slot = groups(scene.suite, number).index(scene)
    tasks = scene.prompts(manifest["attempts"][slot])
    rows = report["rows"]
    require(len(rows) == len(scene.refs), "Partial replay")
    for task, (tid, did), row in zip(tasks, scene.refs, rows, strict=True):
        require(
            row["suite"] == scene.suite
            and row["task_id"] == tid
            and row["demo_id"] == did
            and row["episode_id"] == task.episode_id
            and row["language"] == task.language
            and row["steps"] == horizon(task),
            "Replay task mismatch",
        )
        require(
            row["strict"] is True
            and row["first_correct"] is True
            and row["simulator_match"] is True
            and row["proprio_match"] is True
            and row["max_simulator_error"] == row["max_proprio_error"] == 0
            and row["simulator_warnings"] == 0
            and 0 < row["peak_arena"] < 16 * 1024**2
            and row["cameras"]["frames"] == 0
            and row["cameras"]["mode"] == "none"
            and (
                scene.suite not in SINGLE_TARGET or clean(row["contacts"], row["steps"])
            ),
            f"Replay discrepancy {scene.key}, {tid}/{did}",
        )
    return len(rows), sum(r["steps"] for r in rows)


@lru_cache(maxsize=5)
def _dataset(name, root):
    return ClassicTraining(name, root)


def replay_one(root, out, scene, manifest):
    path = out / scene.suite / (scene.key + ".json")
    if path.exists():
        return (*validate(json.loads(path.read_bytes()), scene, manifest), True)
    ds = _dataset(scene.suite, root)
    rows = []
    for tid, did in scene.refs:
        if (out / "pause").exists():
            return None
        if memory_reserve() and available_memory() < memory_reserve():
            raise YieldScene
        # A new simulator is created for every instruction. No stored state is restored.
        try:
            rows.append(ds.replay(tid, did, pixels="none", verify=False))
        finally:
            gc.collect()
    result = dict(version=VERSION, scene=scene.key, input=digest(manifest), rows=rows)
    count, steps = validate(result, scene, manifest)
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        p = Path(tmp) / path.name
        p.write_text(canonical(result) + "\n", encoding="utf8")
        p.replace(path)
    return count, steps, False


def checked_job(root, out, scene, manifest):
    """An unsuccessful replay makes the entire shard mandatory on the next pass."""
    try:
        return replay_one(root, out, scene, manifest)
    except (ValueError, RuntimeError, KeyError, AssertionError):
        marker = out / "expanded" / scene.suite / f"{manifest['number']:03d}"
        marker.parent.mkdir(exist_ok=True, parents=True)
        marker.touch()
        raise


def validated_group(root, name, number):
    path, manifest = _receipt(root, name, number)
    require(manifest["sha256"] == file_hash(path), "Training shard checksum mismatch")
    return [(scene, manifest) for scene in groups(name, number)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--suite", choices=tuple(COPIES))
    p.add_argument("--number", type=int)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--follow", action="store_true")
    p.add_argument(
        "--sampled",
        action="store_true",
        help="Check a fixed tenth of each suite plus every retry and expanded shard",
    )
    args = p.parse_args()
    require(1 <= args.workers <= 32, "Invalid worker count")
    require(args.number is None or args.suite is not None, "Choose a suite first")
    args.out.mkdir(exist_ok=True, parents=True)
    check(50_000_000, destination=args.out)
    names = (args.suite,) if args.suite else tuple(COPIES)
    pending = {
        (name, k): (args.root / name / shard_name(name, k)).with_suffix(".json")
        for name in names
        for k in (
            [args.number] if args.number is not None else range(shard_count(name))
        )
    }
    count = steps = cached = total = 0
    start = last = perf_counter()
    stop = args.out / "pause"
    while pending and not stop.exists():
        ready = [k for k, f in pending.items() if f.is_file()]
        if not ready:
            if args.follow:
                sleep(15)
                continue
            break
        ready.sort(key=lambda k: k[1])

        def jobs():
            for key in ready:
                pending.pop(key)
                for scene, manifest in validated_group(args.root, *key):
                    if args.sampled and not (
                        required(scene, manifest)
                        or (
                            args.out
                            / "expanded"
                            / scene.suite
                            / f"{manifest['number']:03d}"
                        ).is_file()
                        or (args.out / scene.suite / (scene.key + ".json")).is_file()
                    ):
                        continue
                    yield args.root, args.out, scene, manifest

        for result in scheduled(
            jobs(),
            checked_job,
            workers=args.workers,
            control=args.out,
            initializer=_init,
        ):
            if result is None:
                continue
            n, t, old = result
            total += 1
            count += n
            steps += t
            cached += n * old
            now = perf_counter()
            if now - last >= 45:
                print(
                    f"{now - start:.1f}s {total} groups {count} demos {steps} steps"
                    f" cached={cached} free={available_memory():.1f} GB",
                    flush=True,
                )
                last = now
    if stop.exists():
        print("Paused at a scene boundary", flush=True)
        return
    if args.follow or args.number is not None:
        require(not pending, "Missing replay inputs")
    print(
        f"Verified {count} demos ({cached} cached), {steps} controls, missing={len(pending)}",
        flush=True,
    )


if __name__ == "__main__":
    main()
