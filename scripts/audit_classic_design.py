"""Verify full training schedules against frozen validation and evaluation sets."""

import argparse
from collections import Counter
from itertools import chain
from pathlib import Path
import json

from colors.benchmark import load
from colors.corpus import layout_key
from colors.binary import pair_group
from colors.contrast import check_query
from colors.demonstrations import registered, demonstration_tasks
from colors.evaluate import horizon
from colors.protocol import require
from colors.station import digest
from colors.training_design import (
    COPIES,
    PAIRS,
    CORE,
    ORDER,
    LENGTH,
    CUBES,
    scenes,
    VERSION,
)


def physical_key(task):
    return digest(
        sorted((o.xy, o.rgb, o.shape, getattr(o, "size", 0.04)) for o in task.objects)
    )


def slot(task, target):
    return sorted(o.xy for o in task.objects).index(task.item(target).xy)


def check_pair(scene, tasks):
    a, b = tasks
    require(a.cell != b.cell and a.cue == b.cue, "Invalid comparison")
    for t in tasks:
        require(t.target == check_query(t), "Selection is ambiguous")
        if scene.suite == PAIRS:
            require(
                all(pair_group((o.color, o.shape), 0) in (2, 3, 4) for o in t.objects),
                "Held-out or validation object in training",
            )
    changed = [
        axis
        for axis, x, y in zip(
            ("color", "shape", "destination"), a.cell, b.cell, strict=True
        )
        if x != y
    ]
    require(
        changed == [scene.axis]
        and (a.target == b.target) == (scene.axis == "destination"),
        "One-factor condition failed",
    )


def audit(name, source=None, reserved=None):
    require(name in COPIES, "Unknown training suite")
    tasks = registered(name)
    excluded = set() if reserved is None else reserved
    splits = ("test",) if name == CUBES else ("val", "id", "test")
    for split in splits:
        for t in load(name, split=split):
            excluded.add(layout_key(t.record()))
    for tid in range(len(tasks)):
        excluded.update(layout_key(t.record()) for t in demonstration_tasks(name, tid))
    seen, refs, starts = set(), set(), set()
    positions = Counter()
    names = Counter()
    sizes = Counter()
    conditions = Counter()
    colors = Counter()
    ids = set()
    layout_ids = []
    steps = 0
    for scene in scenes(name):
        attempt = 0
        if source:
            report = json.loads((source / name / (scene.key + ".json")).read_bytes())
            require(
                report["scene"] == scene.key and report["version"] == VERSION,
                "Bad receipt",
            )
            attempt = report["attempt"]
            if name == CUBES:
                require(attempt == 0, "Cube poses must use the original training draw")
        rows = scene.prompts(attempt)
        require(
            all(t.objects == rows[0].objects for t in rows), "Group coordinates changed"
        )
        require(len(set(t.language for t in rows)) == len(rows), "Repeated instruction")
        key, visible = layout_key(rows[0].record()), physical_key(rows[0])
        require(
            key not in excluded and key not in seen and visible not in starts,
            f"Repeated layout {scene.key}",
        )
        seen.add(key)
        starts.add(visible)
        layout_ids.append(key)
        conditions[scene.axis] += 1
        sizes[len(rows)] += 1
        if name in (CORE, PAIRS):
            check_pair(scene, rows)
        for j, (t, ref) in enumerate(zip(rows, scene.refs, strict=True)):
            require(ref not in refs and t.episode_id not in ids, "Repeated trajectory")
            refs.add(ref)
            ids.add(t.episode_id)
            base = tasks[ref[0]]
            if name == CUBES:
                require(
                    t.colors == base.colors
                    and t.group == "train"
                    and t.operation == "hold",
                    "Unexpected cube",
                )
                colors[ref[0], t.target_color] += 1
            else:
                require(
                    t.language == base.language, "Unregistered training instruction"
                )
            if name in (ORDER, LENGTH):
                require(t.order == base.order, "Training order changed")
            if source:
                rec = report["rows"][j]
                require(
                    (rec["task_id"], rec["demo_id"]) == ref
                    and rec["task"] == digest(t.record())
                    and rec["episode"] == t.episode_id
                    and rec["strict"]
                    and rec["first"]
                    and all(s["passed"] for s in rec["stages"]),
                    "Invalid collected episode",
                )
            first = t.steps[0][0]
            positions[ref[0], slot(t, first)] += 1
            names[ref[0], first] += 1
            steps += horizon(t)
    copies = COPIES[name]
    require(
        refs == {(tid, d) for tid in range(len(tasks)) for d in range(copies)},
        "Missing demonstration",
    )
    slots = 3 if name == CUBES else 4
    require(
        set(positions.values()) == {copies // slots}
        and len(positions) == slots * len(tasks),
        "Unbalanced targets",
    )
    if name in (CORE, PAIRS):
        require(
            len(names) == 4 * len(tasks) and set(names.values()) == {4},
            "Object index imbalance",
        )
    if name == CUBES:
        require(
            len(colors) == 60 and set(colors.values()) == {50}, "Cube target imbalance"
        )
    excluded.update(seen)
    return dict(
        suite=name,
        tasks=len(tasks),
        per_task=copies,
        resets=len(seen),
        prompts_per_reset=dict(sizes),
        conditions=dict(conditions),
        per_task_per_slot=copies // slots,
        episodes=len(refs),
        steps=steps,
        layouts=digest(layout_ids),
    )


def write_plan(source, out):
    """Export just the accepted coordinates and task bindings after the design audit."""
    from colors.station import canonical
    from colors.training_design import planned_tasks

    suites = {}
    for name in COPIES:
        attempts = []
        bindings = []
        for scene in scenes(name):
            receipt = json.loads((source / name / (scene.key + ".json")).read_bytes())
            attempts.append(receipt["attempt"])
            bindings.extend(
                (row["task_id"], row["demo_id"], row["task"]) for row in receipt["rows"]
            )
        suites[name] = dict(attempts=attempts, bindings=digest(bindings))
    plan = dict(version=VERSION, suites=suites, checksum=digest((VERSION, suites)))
    for name in COPIES:
        require(
            sum(1 for _ in planned_tasks(plan, name))
            == len(registered(name)) * COPIES[name],
            "Mixed training identities",
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(canonical(plan) + "\n", "utf8")
    return plan["checksum"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument(
        "--plan", type=Path, help="Output file for an accepted collection"
    )
    args = parser.parse_args()
    require(
        not args.plan or args.source, "An accepted collection is needed to write a plan"
    )
    reserved = set()
    for split in ("train", "val", "id", "test"):
        if split == "train":
            from colors.matched import train_groups

            tasks = chain.from_iterable(train_groups())
        else:
            tasks = load("colors_matched", split=split)
        reserved.update(layout_key(t.record()) for t in tasks)
    for name in COPIES:
        for tid in range(len(registered(name))):
            reserved.update(
                layout_key(t.record()) for t in demonstration_tasks(name, tid)
            )
        for split in ("test",) if name == CUBES else ("val", "id", "test"):
            reserved.update(layout_key(t.record()) for t in load(name, split=split))
    results = [audit(name, args.source, reserved) for name in COPIES]
    if args.plan:
        write_plan(args.source, args.plan)
    print(
        json.dumps(
            dict(
                version=VERSION,
                suites=results,
                steps=sum(s["steps"] for s in results),
                episodes=sum(s["episodes"] for s in results),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
