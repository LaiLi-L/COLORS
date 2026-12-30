"""Re-execute all revised tray episodes and bind the verified reader index."""

import argparse
from contextlib import nullcontext
import gc
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from colors.cube_contacts import watch, clean
from colors.matched import NAME, REPEATS, train_groups
from colors.matched_data import STRIDE
from colors.matched_tray import (
    INDEX,
    TASKS,
    VERSION,
    filename,
    open_revised,
    verify_file,
)
from colors.playback import _replay
from colors.protocol import require
from colors.station import HORIZON, digest, canonical
from scripts.check_classic_windows import check_batch
from scripts.collect_matched import _init
from scripts.scene_workers import wait_for_memory


def validate(row, source, tid, did):
    rec = row["replay"]
    task = train_groups()[tid][did]
    cams = rec["cameras"]
    labels = row["windows"]
    require(
        row["input"] == digest(source)
        and rec["suite"] == NAME
        and rec["task_id"] == tid
        and rec["demo_id"] == did
        and rec["episode_id"] == task.episode_id
        and rec["language"] == task.language
        and rec["strict"] is True
        and rec["first_correct"] is True
        and rec["steps"] == HORIZON
        and 0 < rec["peak_arena"] < 16 * 1024**2
        and rec["max_simulator_error"]
        == rec["max_proprio_error"]
        == rec["simulator_warnings"]
        == 0
        and clean(rec["contacts"], HORIZON)
        and labels["controls"] == labels["valid_labels"] == HORIZON
        and labels["closes"] == labels["releases"] == 1
        and labels["min_gripper_motion_mm"] > 0
        and labels["masked_labels"] == 0
        and labels["windows"] == HORIZON // STRIDE
        and cams["mode"] == "all"
        and cams["frames"] == 2 * (1 + HORIZON // (1 if did == 0 else STRIDE))
        and len(cams.get("differences", [])) == cams["frames"] - cams["identical"]
        and all(
            d["maximum"] == 1 and d["channels"] > 0 and d["repeats"] == 32
            for d in cams.get("differences", [])
        ),
        f"Invalid tray check at {tid}/{did}",
    )


def verify(path, out, tid, did, source):
    dest = out / f"{tid:03d}-{did:03d}.json"
    if dest.exists():
        row = json.loads(dest.read_bytes())
        validate(row, source, tid, did)
        return row
    with open_revised(path, tid, did, verify=False) as ep:
        batch = ep.chunks(STRIDE, stride=STRIDE, wrist=True)
        metrics = check_batch(
            batch, ep.trajectory(), HORIZON, hold=False, stride=STRIDE
        )
        task = train_groups()[tid][did]
        result = _replay(
            NAME,
            tid,
            did,
            task,
            nullcontext(ep),
            "all",
            monitor=watch,
            repeat_differences=32,
        )
    row = dict(input=digest(source), windows=metrics, replay=result)
    try:
        validate(row, source, tid, did)
    except ValueError:
        print("Failed tray verification", canonical(row)[:3200], flush=True)
        diag = out / "diagnostics"
        diag.mkdir(exist_ok=True)
        (diag / dest.name).write_text(canonical(row) + "\n", "utf8")
        raise
    with TemporaryDirectory(dir=out) as tmp:
        p = Path(tmp) / dest.name
        p.write_text(canonical(row) + "\n", "utf8")
        p.replace(dest)
    return row


def publish_file(dest, data):
    dest.parent.mkdir(parents=True, exist_ok=True)
    text = canonical(data) + "\n"
    if dest.is_file():
        require(dest.read_text("utf8") == text, "Different evidence already exists")
        return
    with TemporaryDirectory(dir=dest.parent) as tmp:
        p = Path(tmp) / dest.name
        p.write_text(text, "utf8")
        p.rename(dest)


def main():
    _init()
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "out"):
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--task", type=int, choices=TASKS)
    p.add_argument("--index", type=Path, help="Directory for the offline reader index")
    args = p.parse_args()
    require(
        args.task is None or args.index is None,
        "Need all twelve files to issue the index",
    )
    args.out.mkdir(parents=True, exist_ok=True)
    t0 = perf_counter()
    files = []
    checks = []
    for tid in TASKS if args.task is None else (args.task,):
        path = args.root / filename(tid)
        source = verify_file(path, tid)
        for did in range(REPEATS):
            if not wait_for_memory(args.out, margin=1.7):
                return
            row = verify(path, args.out, tid, did, source)
            checks.append(row)
            if len(checks) % 10 == 0:
                print(
                    f"{perf_counter() - t0:.1f}s verified {len(checks)} through {tid}/{did}",
                    flush=True,
                )
            gc.collect()
        files.append(source)
    if args.index is None:
        return
    cameras = [r["replay"]["cameras"] for r in checks]
    report = dict(
        dataset=VERSION,
        episodes=len(checks),
        steps=len(checks) * HORIZON,
        substeps=sum(r["replay"]["contacts"]["steps"] for r in checks),
        frames=sum(c["frames"] for c in cameras),
        identical=sum(c["identical"] for c in cameras),
        peak_rgb_delta=max(
            (x["maximum"] for c in cameras for x in c.get("differences", [])), default=0
        ),
        min_gripper_motion_mm=min(
            r["windows"]["min_gripper_motion_mm"] for r in checks
        ),
        replay_digest=digest(checks),
        files_digest=digest(files),
    )
    require(
        len(checks) == 600
        and report["substeps"] == 3000000
        and report["frames"] == 17760,
        "Incomplete tray checks",
    )
    publish_file(args.out / "summary.json", report)
    publish_file(
        args.index / INDEX, dict(dataset=VERSION, files=files, digest=digest(files))
    )
    print(canonical(report))


if __name__ == "__main__":
    main()
