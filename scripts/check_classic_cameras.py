"""Compare both stored camera streams with live action replays on a fixed panel."""

import argparse
from collections import defaultdict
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
    camera_stride,
    locate,
    shard_name,
)
from colors.demonstrations import registered
from colors.evaluate import horizon
from colors.protocol import require
from colors.station import digest, canonical
from colors.training_design import CUBES, COPIES
from scripts.collect_matched import _init
from scripts.scene_workers import available_memory, memory_reserve
from scripts.classic_sampling import camera_tasks


def panel(name):
    """One dense and one sparse demo for each instruction, including all cube targets."""
    count = COPIES[name]
    step = 3 if name == CUBES else 1
    selected = []
    for tid in range(len(registered(name))):
        for i in range(step):
            offset = 1 + (17 * tid + 7 * i) % (count // step - 1)
            selected.extend(((tid, i), (tid, step * offset + i)))
    return tuple(selected)


def representative(name):
    tasks = set(camera_tasks(name))
    return tuple(ref for ref in panel(name) if ref[0] in tasks)


def selection(names, *, sampled=False):
    plan = defaultdict(list)
    for name in names:
        for tid, did in representative(name) if sampled else panel(name):
            k, *_ = locate(name, tid, did)
            plan[name, k].append((tid, did))
    return plan


def check_gaps(ds, tid, did):
    """Compare real intermediate views with an independently stepped world."""
    import numpy as np
    from colors.openpi import payload

    task = ds.get_demo_task(tid, did)
    checks = {}
    with ds.open_demo(tid, did, verify=False) as ep:
        n = len(ep)
        require(not ep.dense, "The regeneration check needs sparse data")
        actions = ep.trajectory()["actions"]
        close = int(np.flatnonzero(actions[:, -1] > 0)[0])
        for t in (1, close if close % 5 else close - 1, n - 1):
            result = ep.read(t, t + 1, wrist=True)
            require(
                t not in ep.camera_steps and t not in checks,
                "Need unrecorded camera ticks",
            )
            checks[t] = tuple(result["obs"][k][0].copy() for k in ("rgb", "wrist_rgb"))
    errors = []
    with task.make_env() as w:
        for t, action in enumerate(actions):
            if t in checks:
                actual = payload(w)
                for view, field in zip(
                    checks[t],
                    ("observation/image", "observation/wrist_image"),
                    strict=True,
                ):
                    errors.append(
                        float(np.abs(view.astype(np.int16) - actual[field]).mean())
                    )
            w.step(action)
    require(len(errors) == 6, "Incomplete gap checks")
    return dict(
        ticks=sorted(checks),
        frames=len(errors),
        identical=errors.count(0.0),
        max_mean_absolute_error=max(errors),
    )


def validate(row, ds, tid, did, manifest, exact):
    task = ds.get_demo_task(tid, did)
    n = horizon(task)
    rec = row["replay"]
    require(
        row["input"] == digest(manifest)
        and rec["suite"] == ds.name
        and (rec["task_id"], rec["demo_id"]) == (tid, did)
        and rec["episode_id"] == task.episode_id
        and rec["language"] == task.language
        and rec["steps"] == n
        and rec["strict"]
        and rec["first_correct"]
        and rec["max_proprio_error"]
        == rec["max_simulator_error"]
        == rec["simulator_warnings"]
        == 0,
        "Wrong physical replay",
    )
    cameras = rec["cameras"]
    require(
        cameras["mode"] == "all"
        and cameras["frames"] == 2 * (n // camera_stride(ds.name, did) + 1),
        "Incorrect recorded frame count",
    )
    gap = tid == 0 and did == panel(ds.name)[1][1]
    require(("gaps" in row) == gap, "Missing intermediate frame comparison")
    if gap:
        require(row["gaps"]["frames"] == 6, "Missed a camera")
    details = cameras.get("differences", [])
    require(
        len(details) == cameras["frames"] - cameras["identical"]
        and all(
            0 <= v["step"] <= n
            and v["view"] in ("rgb", "wrist_rgb")
            and v["step"] % camera_stride(ds.name, did) == 0
            and v["maximum"] > 0
            and v["channels"] > 0
            and v["repeats"] == 32
            and 0 <= v["reproduced"] <= v["changed"] <= 32
            for v in details
        ),
        "Missing first-pass difference details",
    )
    if exact:
        for r in [cameras] + ([row["gaps"]] if gap else []):
            require(
                r["identical"] == r["frames"] and r["max_mean_absolute_error"] == 0,
                f"Camera mismatch {ds.name} {tid}/{did}",
            )


@lru_cache(maxsize=5)
def dataset(name, root):
    return ClassicTraining(name, root)


def verify(ds, tid, did, manifest, args):
    target = args.out / ds.name / f"{tid:03d}-{did:03d}.json"
    if target.is_file():
        row = json.loads(target.read_bytes())
        validate(row, ds, tid, did, manifest, args.exact)
        return row
    while (
        available_memory() < 2.4 + memory_reserve()
        and not (args.out / "pause").exists()
    ):
        sleep(10)
    if (args.out / "pause").exists():
        return None
    try:
        from colors.playback import _replay

        row = dict(
            input=digest(manifest),
            replay=_replay(
                ds.name,
                tid,
                did,
                ds.get_demo_task(tid, did),
                ds.open_demo(tid, did, verify=False),
                "all",
                repeat_differences=32,
            ),
        )
        if tid == 0 and did == panel(ds.name)[1][1]:
            row["gaps"] = check_gaps(ds, tid, did)
        try:
            validate(row, ds, tid, did, manifest, args.exact)
        except ValueError:
            folder = args.out / "diagnostics" / ds.name
            folder.mkdir(exist_ok=True, parents=True)
            with TemporaryDirectory(dir=folder) as tmp:
                path = Path(tmp) / target.name
                path.write_text(canonical(row) + "\n", "utf8")
                path.replace(folder / (Path(tmp).name + "-" + target.name))
            print(
                "Mismatch",
                ds.name,
                tid,
                did,
                row["replay"]["cameras"],
                row.get("gaps"),
                flush=True,
            )
            raise
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=target.parent) as loc:
            path = Path(loc) / target.name
            path.write_text(canonical(row) + "\n", "utf8")
            path.replace(target)
        return row
    finally:
        gc.collect()


def main():
    _init()
    import cv2

    cv2.setNumThreads(1)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--suite", choices=tuple(COPIES))
    p.add_argument("--exact", action="store_true")
    p.add_argument(
        "--sampled",
        action="store_true",
        help="Cover every task factor with dense and sparse replays",
    )
    p.add_argument("--follow", action="store_true")
    args = p.parse_args()
    plan = selection((args.suite,) if args.suite else COPIES, sampled=args.sampled)
    start = perf_counter()
    count = frames = same = gaps = 0
    while plan:
        found = False
        for name, k in sorted(plan, key=lambda x: (x[1], x[0])):
            if (args.out / "pause").exists():
                return
            path = args.root / name / shard_name(name, k)
            if not path.with_suffix(".json").is_file():
                continue
            _, manifest = _receipt(args.root, name, k)
            require(file_hash(path) == manifest["sha256"], "Training checksum failed")
            found = True
            ds = dataset(name, args.root)
            for tid, did in plan.pop((name, k)):
                row = verify(ds, tid, did, manifest, args)
                if row is None:
                    return
                count += 1
                cameras = row["replay"]["cameras"]
                if cameras["identical"] != cameras["frames"]:
                    changed = cameras["differences"]
                    print(
                        f"{name} {tid}/{did} different={len(changed)} max={max(v['maximum'] for v in changed)} "
                        f"channels={sum(v['channels'] for v in changed)} repeated={sum(v['reproduced'] > 0 for v in changed)}",
                        flush=True,
                    )
                frames += cameras["frames"]
                same += cameras["identical"]
                gaps += row.get("gaps", {}).get("identical", 0)
            print(
                f"{perf_counter() - start:.1f}s {count} episodes | {name} #{k} stored={same}/{frames} regenerated={gaps}",
                flush=True,
            )
        if not found:
            if not args.follow:
                break
            sleep(20)
    print(
        f"Checked {count} episodes, recorded frames={frames}, remaining shards={len(plan)}",
        flush=True,
    )


if __name__ == "__main__":
    main()
