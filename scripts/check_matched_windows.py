"""Check all 1.1 Contrasts training windows and the shared resets across files."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep

import numpy as np

from colors import load_training
from colors.archive import file_hash
from colors.demo_reader import VIEWS
from colors.matched import NAME, REPEATS, train_groups
from colors.matched_data import STRIDE, MatchedReader
from colors.matched_tray import INDEX, TASKS, VERSION
from colors.protocol import require
from colors.station import HORIZON, HZ, canonical, digest
from scripts.check_classic_windows import check_batch
from scripts.scene_workers import wait_for_memory


def inspect_file(train, tid, control):
    path, _ = train.location(tid)
    counts = Counter()
    motion = []
    resets = []
    with train.open_demo(tid, 0, verify=True) as first:
        data = first._group.parent
        for did, task in enumerate(train_groups()[tid]):
            if (control / "pause").exists():
                return None
            g = data[f"demo_{did}"]
            reader = MatchedReader(g, task)
            batch = reader.chunks(HZ, stride=STRIDE, wrist=True)
            values = check_batch(
                batch, reader.trajectory(), HORIZON, hold=False, stride=STRIDE
            )
            motion.append(values.pop("min_gripper_motion_mm"))
            counts.update(values)
            obs = batch["obs"]
            signature = hashlib.sha256()
            for field in ("proprio", "ee_states"):
                signature.update(np.ascontiguousarray(obs[field][0]))
            signature.update(np.ascontiguousarray(g["states"][0]))
            require(
                np.array_equal(g["cameras/step"][:], np.arange(0, HORIZON + 1, STRIDE)),
                f"Camera timestamps at {tid}/{did}",
            )
            for field, view in zip(("rgb", "wrist_rgb"), VIEWS, strict=True):
                saved = g["cameras"][view][:]
                require(
                    np.array_equal(obs[field], saved[:-1])
                    and np.all(saved.max(axis=(1, 2, 3)) > saved.min(axis=(1, 2, 3))),
                    f"Shifted or blank {view} at {tid}/{did}",
                )
                signature.update(np.ascontiguousarray(obs[field][0]))
            resets.append(signature.hexdigest())
    return dict(
        task=tid,
        file=path.name,
        sha256=file_hash(path),
        counts=dict(counts),
        min_gripper_motion_mm=min(motion),
        reset_hashes=resets,
    )


def validate(train, tid, row):
    path, _ = train.location(tid)
    c = row["counts"]
    require(
        row["task"] == tid
        and row["file"] == path.name
        and row["sha256"] == file_hash(path)
        and len(row["reset_hashes"]) == c["episodes"] == REPEATS
        and c["controls"] == c["active"] == c["valid_labels"] == REPEATS * HORIZON
        and c["windows"] * STRIDE == c["controls"]
        and c["closes"] == c["releases"] == REPEATS
        and c["masked_labels"] == 0
        and row["min_gripper_motion_mm"] > 0,
        f"Incomplete or stale verification for {path.name}",
    )


def summarize(train, rows):
    groups = Counter()
    counts = Counter()
    signatures = set()
    seen = set()
    for refs in train.scene_refs():
        signatures_here = {rows[t]["reset_hashes"][d] for t, d in refs}
        languages = {train.get_demo_task(t, d).language for t, d in refs}
        require(
            len(signatures_here) == 1
            and len(languages) == len(refs)
            and not seen.intersection(refs),
            f"Inconsistent Contrasts scene {refs[0]}",
        )
        signatures.update(signatures_here)
        seen.update(refs)
        groups[len(refs)] += 1
    for r in rows:
        counts.update(r["counts"])
    require(
        len(rows) == len(train) == 120
        and seen == set(train.refs())
        and len(seen) == counts["episodes"] == 6000
        and sum(groups.values()) == len(signatures) == 1140
        and counts["controls"] == 1200000
        and counts["windows"] == 60000,
        "Incomplete Contrasts training split",
    )
    return dict(
        registry=train.version,
        revision=VERSION,
        updated=len(TASKS),
        reused=len(rows) - len(TASKS),
        groups=dict(groups),
        resets=len(signatures),
        counts=dict(counts),
        min_gripper_motion_mm=min(r["min_gripper_motion_mm"] for r in rows),
        files_digest=digest([r["sha256"] for r in rows]),
        windows_digest=digest(rows),
    )


def save(path, row):
    text = canonical(row) + "\n"
    if path.is_file():
        require(path.read_text("utf8") == text, "Existing evidence differs")
        return
    with TemporaryDirectory(dir=path.parent) as tmp:
        src = Path(tmp) / path.name
        src.write_text(text, "utf8", newline="\n")
        src.rename(path)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--original-root", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--follow", action="store_true")
    args = p.parse_args()
    train = load_training(NAME, root=args.root, original_root=args.original_root)
    require(train.revised_tray, "Missing the Contrasts tray update")
    args.out.mkdir(parents=True, exist_ok=True)
    rows = [None] * len(train)
    pending = list(range(len(train)))
    while pending:
        for tid in pending.copy():
            if not wait_for_memory(args.out):
                return
            try:
                path, _ = train.location(tid)
            except FileNotFoundError:
                if args.follow and tid in TASKS:
                    continue
                raise
            if (
                args.follow
                and tid in TASKS
                and not path.with_suffix(".json").exists()
                and not (path.parent / INDEX).exists()
                and not (Path(__file__).resolve().parents[1] / "colors/resources" / INDEX).exists()
            ):
                continue
            dest = args.out / f"{tid:03d}.json"
            if dest.exists():
                row = json.loads(dest.read_bytes())
            else:
                row = inspect_file(train, tid, args.out)
                if row is None:
                    return
            validate(train, tid, row)
            save(dest, row)
            rows[tid] = row
            pending.remove(tid)
            print(f"{len(train)-len(pending)}/{len(train)} {path.name}", flush=True)
        if pending:
            sleep(15)
    summary = summarize(train, rows)
    save(args.out / "summary.json", summary)
    print(canonical(summary), flush=True)


if __name__ == "__main__":
    main()
