"""Validate the matched collection and lock deterministic training retries.

The semantic roster is defined in the package. Only whole-scene training
retries can enter the portable lock. Evaluation results stay outside it.
"""

from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import os

from colors.matched import (
    LOCK,
    VERSION,
    NAME,
    blocks,
    layout_attempts,
    _attempts,
    partition,
    train_groups,
    training_roster,
    settled_scenes,
)
from colors.matched_checks import audit_matched
from colors.protocol import require
from colors.station import canonical, digest


def inspect_block(root, block):
    directory = root / block.key
    record = json.loads((directory / "result.json").read_text(encoding="utf8"))
    attempt = record["attempt"]
    train = block.phase == "train"
    require(
        record["version"] == VERSION
        and record["key"] == block.key
        and type(attempt) is int
        and len(record["rejected"]) == attempt
        and (train or attempt == 0),
        "Unexpected collection attempt",
    )
    require(
        (directory / "trace.npz").is_file() == train and ("file" in record) == train,
        "Only training trajectories may be recorded",
    )
    if train:
        require(
            sha256((directory / "trace.npz").read_bytes()).hexdigest()
            == record["file"],
            "Damaged training array",
        )
    for j, bad in enumerate(record["rejected"]):
        expected = {t.episode_id: digest(t.record()) for t in next(block.scenes(j))}
        require(
            bad
            and all(not r["ok"] and expected.get(r["id"]) == r["task"] for r in bad),
            "A retry requires a failed training prompt",
        )
    start = {}
    tasks = [t for scene in block.scenes(attempt) for t in scene]
    require(
        "approach" not in record or (train and record["approach"] == "settled"),
        "Only training scenes can change their approach",
    )
    if train:
        import numpy as np
        from scripts.collect_matched import _array_id, approach_ok

        with np.load(directory / "trace.npz", allow_pickle=False) as npz:
            fields = ("states", "pose", "actions")
            arrays = tuple(npz[key] for key in fields)
        for t, row, *data in zip(tasks, record["rows"], *arrays, strict=True):
            require(
                all(_array_id(a) == row[k] for k, a in zip(fields, data, strict=True))
                and _array_id(data[0][0]) == row["initial"]
                and approach_ok(t, *data, settled="approach" in record),
                f"Unverified approach or changed trajectory for {t.episode_id}",
            )
    for t, r in zip(tasks, record["rows"], strict=True):
        require(
            t.episode_id == r["id"]
            and digest(t.record()) == r["task"]
            and start.setdefault(t.family, r["initial"]) == r["initial"],
            "Broken instruction or initial-state match",
        )
        require(
            type(r["ok"]) is bool
            and r["ok"] == (r["first"] == t.target and r["error"] is None)
            and (r["ok"] or not train),
            "Unaccepted training demonstration or inconsistent result",
        )
        for key in ("initial", "verdict", "states", "pose", "actions"):
            require(
                len(r[key]) == 64 and len(bytes.fromhex(r[key])) == 32,
                "Invalid trajectory digest",
            )
    return record, tasks


def inspect_collection(root, phases, *, partial=False):
    counts = Counter()
    successes = Counter()
    attempts = {}
    failures = []
    manifest = []
    replayed = 0
    settled = set()
    for phase in phases:
        for b in blocks(phase):
            if partial and not (root / b.key / "result.json").is_file():
                continue
            r, tasks = inspect_block(root, b)
            if "approach" in r:
                settled.add(tasks[0].family)
            manifest.append((b.key, digest(r)))
            if r["attempt"]:
                attempts[b.key] = r["attempt"]
            if r["replayed"]:
                replayed += len(tasks)
            for task, row in zip(tasks, r["rows"], strict=True):
                counts[task.group] += 1
                successes[task.group] += int(row["ok"])
                if not row["ok"]:
                    failures.append(
                        dict(split=task.group, id=task.episode_id, reason=row["error"])
                    )
    if not partial:
        spec = {
            "train": {"train": 6000},
            "val": {"val": 120},
            "eval": {"id": 1440, "test": 1440},
        }
        require(
            dict(counts) == {s: k for p in phases for s, k in spec[p].items()},
            "Incomplete roster",
        )
    report = dict(
        protocol=VERSION,
        blocks=len(manifest),
        episodes=dict(counts),
        scripted_success=dict(successes),
        independent_replay=replayed,
        failures=failures,
        training_retries=sum(attempts.values()),
        settled_scenes=len(settled),
        records_digest=digest(manifest),
    )
    return layout_attempts(attempts), settled, report


def lock_layouts(attempts, settled):
    """Compute the lock using the new attempts before its atomic installation."""
    catalog = audit_matched(groups=training_roster(attempts), settled=settled)
    payload = dict(attempts=attempts, settled_scenes=sorted(settled), catalog=catalog)
    with TemporaryDirectory(dir=LOCK.parent) as folder:
        path = Path(folder) / LOCK.name
        path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf8",
            newline="\n",
        )
        os.replace(path, LOCK)
    _attempts.cache_clear()
    settled_scenes.cache_clear()
    train_groups.cache_clear()
    partition.cache_clear()


def main(args):
    phases = ("train",) if args.training_only else ("train", "val", "eval")
    attempts, settled, report = inspect_collection(
        args.physics, phases, partial=args.partial
    )
    if args.freeze:
        require(not args.partial, "Only a complete training roster may be frozen")
        lock_layouts(attempts, settled)
    if not args.partial:
        from colors.registry_checks import verify_catalog

        require(
            attempts == _attempts(), "Training attempts differ from the frozen catalog"
        )
        require(settled == settled_scenes(), "Training approach schedule mismatch")
        report["catalog_digest"] = digest(verify_catalog(NAME)[NAME])
    text = canonical(report)
    if args.report:
        args.report.parent.mkdir(exist_ok=True, parents=True)
        args.report.write_text(text + "\n", encoding="utf8")
    print(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--physics", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--partial", action="store_true")
    group.add_argument("--freeze", action="store_true")
    parser.add_argument("--training-only", action="store_true")
    main(parser.parse_args())
