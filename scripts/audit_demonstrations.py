"""Audit the five published training sets in place, without a renderer or a GPU.

Run with python -m scripts.audit_demonstrations --root DIR --out report.json.
Optional --records writes one JSON line per episode with its source and metrics.
"""

import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

import colors
from colors.corpus import layout_key
from colors.cube_data import open_task
from colors.cubes import SUITE as CUBES
from colors.demonstrations import _station_file
from colors.fetch import TAG
from colors.mixture import TARGETS
from colors.protocol import require
from colors.station import HORIZON, HZ, canonical, digest
from scripts.audit_training import WINDOW, inspect_episode, summarize

SUITES = (
    CUBES,
    "colors_pairs",
    "colors_core",
    "colors_order_language",
    "colors_length",
)


def _scene(task):
    """Attribute-aware, exact scene key independent of entity names and prompt."""
    objects = sorted(
        (o.xy, o.rgb, o.shape, getattr(o, "size", 0.04)) for o in task.objects
    )
    return digest(objects)


def _target(task):
    names = [o.name for o in sorted(task.objects, key=lambda o: o.xy)]
    first = task.steps[0][0]
    item = next(o for o in task.objects if o.name == first)
    return dict(
        slot=names.index(first),
        color=item.color,
        shape=item.shape,
        destination=task.steps[0][1:],
    )


def _terminal_tail(xyz, fingers, commands):
    """Count consecutive actions within 1 mm of the final pose and aperture.

    xyz and fingers include the state *after* the last command. Only position
    and aperture are considered. A required grasp hold can be stationary.
    """
    aperture = np.abs(fingers[:, 0] - fingers[:, 1])
    same = (
        (np.linalg.norm(xyz[:-1] - xyz[-1], axis=1) <= 0.001)
        & (np.abs(aperture[:-1] - aperture[-1]) <= 0.001)
        & (commands == commands[-1])
    )
    return int(len(same) if same.all() else np.argmin(same[::-1]))


def _signals(group, task):
    actions = group["actions"][:]
    xyz = np.vstack((group["obs/ee_pos"][:], group["terminal/ee_states"][:3]))
    fingers = np.vstack(
        (group["obs/gripper_states"][:], group["terminal/proprio"][7:9])
    )
    close = np.flatnonzero(np.diff(actions[:, 6]) > 0) + 1
    nominal = {o.name: o.xy for o in task.objects}
    targets = np.asarray([nominal[name] for name, _, _ in task.steps])
    # The world maps observer (x, y) to (-y, x). Use the actual pre-command pose.
    measured = np.c_[xyz[close, 1], -xyz[close, 0]]
    require(measured.shape == targets.shape, "Unmatched closure and action count")
    error = 1000 * np.linalg.norm(measured - targets, axis=1)
    return dict(
        initial_proprio=sha256(group["obs/proprio"][0]).hexdigest(),
        stationary_tail=_terminal_tail(xyz, fingers, actions[:, 6]),
        close_xy_error_mm=error.tolist(),
        saturation_by_axis=(np.abs(actions[:, :6]) >= 0.99999).sum(axis=0).tolist(),
        closed_steps=int((actions[:, 6] > 0).sum()),
    )


def _episodes(suite, root, start):
    name = suite.name
    source = (
        open_task(start, root, verify=False)
        if name == CUBES
        else _station_file(suite, start, root=root, verify=False)
    )
    with source as h:
        last = min(len(suite), start + colors.describe(name).shard_size)
        for tid in range(start, last):
            for di, key in enumerate(suite.demo_groups(tid)):
                task = suite.get_demo_task(tid, di)
                group = h[key]
                yield dict(
                    suite=name,
                    task_id=tid,
                    demo_id=di,
                    file=Path(h.filename).name,
                    group=key,
                    scene=_scene(task),
                    layout=layout_key(task.record()),
                    **_target(task),
                    **inspect_episode(group, task, name == CUBES),
                    **_signals(group, task),
                )


def _summary(values):
    values = np.asarray(values)
    return dict(
        n=int(values.size),
        mean=float(values.mean()),
        p50=float(np.median(values)),
        p95=float(np.percentile(values, 95)),
        maximum=float(values.max()),
    )


def _paired(rows):
    """Group repeats by both actual reset observations and registered layout."""
    groups = defaultdict(list)
    scenes = defaultdict(set)
    for row in rows:
        initial = (*row["rgb"], row["initial_proprio"])
        scenes[row["scene"]].add(initial)
        groups[(row["scene"], initial)].append(row)
    paired = [
        group for group in groups.values() if len({r["prompt"] for r in group}) > 1
    ]
    return dict(
        exact_scenes=len(scenes),
        inconsistent_reset_scenes=sum(len(v) > 1 for v in scenes.values()),
        duplicate_scene_prompt=len(rows)
        - len({(r["scene"], r["prompt"]) for r in rows}),
        shared_reset_groups=len(paired),
        shared_reset_episodes=sum(map(len, paired)),
        prompts_per_group=Counter(len({r["prompt"] for r in g}) for g in paired),
        distinct_first_slots_per_group=Counter(
            len({r["slot"] for r in g}) for g in paired
        ),
    )


def _exposure(name, train):
    """Compare actual recorded train tasks with all frozen evaluation cases."""
    ids = {r["id"] for r in train}
    layouts = {r["layout"] for r in train}
    scenes = {r["scene"] for r in train}
    prompts = {r["prompt"] for r in train}
    cases = list(colors.evaluation_plan(name))
    if "val" in colors.describe(name).splits:
        cases.extend(colors.evaluation_plan(name, split="val"))
    groups = defaultdict(list)
    for c in cases:
        groups[c.split if c.kind == "main" else c.kind].append(c.task)
    return {
        split: dict(
            cases=len(tasks),
            shared_episode_ids=len(ids.intersection(t.episode_id for t in tasks)),
            shared_mm_layouts=len(
                layouts.intersection(layout_key(t.record()) for t in tasks)
            ),
            shared_exact_scenes=len(scenes.intersection(_scene(t) for t in tasks)),
            shared_prompts=len(prompts.intersection(t.language for t in tasks)),
        )
        for split, tasks in groups.items()
    }


def _coverage(name, rows):
    report = summarize(rows)
    spec = colors.describe(name)
    counts = Counter(r["task_id"] for r in rows)
    require(
        counts == {i: spec.demos_per_task for i in range(spec.splits["train"])},
        "Incomplete demonstration coverage",
    )
    slots = defaultdict(Counter)
    for row in rows:
        slots[row["color"]][row["slot"]] += 1
    report.update(
        tasks=len(counts),
        demos_per_task=spec.demos_per_task,
        decoded_images=2 * (report["steps"] + len(rows)),
        initial_frame_fraction=len(rows) / report["steps"],
        unique_layouts=len({r["layout"] for r in rows}),
        stationary_tail=_summary([r["stationary_tail"] for r in rows]),
        stationary_tail_fraction=sum(r["stationary_tail"] for r in rows)
        / report["steps"],
        close_xy_error_mm=_summary([d for r in rows for d in r["close_xy_error_mm"]]),
        closed_steps=sum(r["closed_steps"] for r in rows),
        saturation_by_axis=np.sum(
            [r["saturation_by_axis"] for r in rows], axis=0
        ).tolist(),
        first_target=dict(
            slot=Counter(r["slot"] for r in rows),
            color_slot=slots,
            shape=Counter(r["shape"] for r in rows),
            destination=Counter("/".join(r["destination"]) for r in rows),
        ),
        pairing=_paired(rows),
        exposure=_exposure(name, rows),
    )
    return report


def audit(root, *, records=None):
    report = dict(
        schema="colors-demo-audit-1",
        release=TAG,
        hz=HZ,
        atom_steps=HORIZON,
        displacement_interval=WINDOW,
        definitions={
            "stationary_tail": "Consecutive pre-action states within 1 mm of final EE position and aperture with unchanged grip command.",
            "close_xy_error_mm": "Distance between gripper site at close command and nominal initial target XY, in observer coordinates.",
            "saturation_by_axis": "Counts at |command| >= 0.99999 for the six arm axes, excluding the binary gripper.",
            "shared_reset": "Identical initial object geometry, appearance, both RGB views and proprioception with distinct prompts.",
            "shared_mm_layouts": "Equal millimetre XY keys including mirror matches, ignoring entity attributes.",
        },
        suites={},
    )
    ids = set()
    for name in SUITES:
        suite = colors.load(name, split="train")
        require(suite.split == "train", "Unavailable training split")
        # Validate against the release digests shipped with the package before
        # reading any arrays. Local receipts alone cannot establish provenance.
        from colors.fetch import _fetch_registered

        plan = _fetch_registered(name, None, root=root, dry_run=True)
        require(
            all(f["status"] == "verified" for f in plan["files"]),
            "Incomplete local files",
        )
        size = colors.describe(name).shard_size
        rows = []
        for start, shard in zip(range(0, len(suite), size), plan["files"], strict=True):
            for row in _episodes(suite, root, start):
                require(row["file"] == shard["file"], "Unexpected HDF5 shard")
                require(row["id"] not in ids, "Duplicate training episode")
                ids.add(row["id"])
                rows.append(row)
                if records is not None:
                    records.write(canonical(row) + "\n")
            if records is not None:
                records.flush()
            print(shard["file"], len(rows), file=sys.stderr, flush=True)
        report["suites"][name] = dict(files=plan["files"], **_coverage(name, rows))
    report["mixtures"] = {
        name: {
            "own": colors.check_mixture(name, [name], edition="1.0"),
            "joint": colors.check_mixture(name, SUITES, edition="1.0"),
        }
        for name in TARGETS
        if name in SUITES
    }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--records", type=Path)
    args = parser.parse_args()
    require(not args.out.exists(), "Output already exists")
    if args.records is not None:
        require(
            args.out.resolve() != args.records.resolve(), "Choose distinct output paths"
        )
    output = (
        args.records.open("x", encoding="utf8", newline="\n")
        if args.records
        else nullcontext()
    )
    with output as records:
        report = audit(args.root, records=records)
    with args.out.open("x", encoding="utf8", newline="\n") as f:
        json.dump(report, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")
    print(
        f"Verified {sum(s['episodes'] for s in report['suites'].values())} training episodes."
    )


if __name__ == "__main__":
    main()
