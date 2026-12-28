"""Run the Easy pick task using the existing recorder and independent trace checks."""

import json
from collections import defaultdict
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from .cubes import SUITE, STORAGE_ID, REVISION, HUES
from .benchmark import load
from .protocol import require
from .station import canonical, digest, seed_for


def cases(split="test", seed=None):
    """The three prompts share a single camera frame. Swaps are diagnostics only."""
    for i, task in enumerate(load(SUITE, split=split, seed=seed)):
        for color in task.colors:
            yield i, "main", task.for_color(color)
        if split == "test":
            slot = task.colors.index(task.target_color)
            yield i, "swap", task.swap_target(task.colors[(slot + 1) % 3])


def configuration(split, seed):
    return dict(suite=STORAGE_ID, revision=REVISION, split=split, seed=seed)


def frozen(root):
    from .validation import read_manifest

    header, rows = read_manifest(root)
    cfg = header["config"]
    require(
        header["policy"] == "scripted"
        and cfg.get("split") in ("train", "test")
        and type(cfg.get("seed")) is int
        and cfg == configuration(cfg.get("split"), cfg.get("seed")),
        "Unexpected cube protocol or policy",
    )
    entries = list(cases(cfg["split"], cfg["seed"]))
    require(
        canonical([t.record() for _, _, t in entries]) == canonical(rows),
        "Colour order, layout, or instruction changed",
    )
    return header, entries


def run(root, *, split="test", seed=None, limit=None, stop_file=None):
    from .production import record
    from .trials import freeze

    plan = list(cases(split, seed))
    root = freeze(
        root, [t for _, _, t in plan], "scripted", configuration(split, plan[0][2].seed)
    )
    count = 0
    for k, (_, _, task) in enumerate(plan, 1):
        if stop_file and Path(stop_file).exists():
            return
        path = root / task.episode_id
        if path.exists():
            continue
        if limit is not None and count >= limit:
            break
        with TemporaryDirectory(dir=root, prefix=".pending-") as tmp:
            stage = Path(tmp) / "episode"
            stage.mkdir()
            record(task, stage)
            stage.rename(path)
        count += 1
        if k % 10 == 0 or k == len(plan):
            print(k, "/", len(plan), flush=True)
    return audit(root, partial=limit is not None)


def summarize(rows):
    main = [r for r in rows if r["kind"] == "main"]
    swaps = [r for r in rows if r["kind"] == "swap"]

    def counts(items):
        return dict(
            n=len(items),
            first_correct=sum(r["first_correct"] for r in items),
            strict=sum(r["strict"] for r in items),
        )

    groups = defaultdict(list)
    for row in main:
        groups[row["task_id"]].append(row)
    same = [g for g in groups.values() if len(g) == 3]
    lookup = {(r["task_id"], r["color"]): r for r in main}
    pairs = [
        (lookup[k], r) for r in swaps if (k := (r["task_id"], r["color"])) in lookup
    ]
    return dict(
        main=counts(main),
        by_color={c: counts([r for r in main if r["color"] == c]) for c in HUES},
        by_slot={
            s: counts([r for r in main if r["slot"] == i])
            for i, s in enumerate(("left", "middle", "right"))
        },
        same_image=dict(
            n=len(same), all_three_strict=sum(all(r["strict"] for r in g) for g in same)
        ),
        swap_check=dict(
            n=len(pairs),
            both_first_correct=sum(
                a["first_correct"] and b["first_correct"] for a, b in pairs
            ),
            both_strict=sum(a["strict"] and b["strict"] for a, b in pairs),
        ),
    )


def evaluate_cubes(policy, *, seed=None):
    """Play the 60 test prompts and 20 separate swaps through the public interface.

    Only the evaluator sees task IDs and answers. Shuffle presentation so a policy
    cannot infer left/middle/right by counting successive calls to reset().
    """
    from .evaluate import evaluate

    entries = list(cases("test", seed))
    layout = entries[0][2].seed
    order = list(range(len(entries)))
    Random(seed_for(REVISION, "presentation", layout)).shuffle(order)
    rows = [None] * len(entries)
    for k in order:
        i, kind, task = entries[k]
        result = evaluate(task, policy)
        rows[k] = dict(
            task_id=i,
            kind=kind,
            color=task.target_color,
            slot=task.colors.index(task.target_color),
            **result,
        )
    return dict(**configuration("test", layout), **summarize(rows), rows=rows)


def audit(root, partial=False):
    from .production import read_attempt
    from .coding import lock

    root = Path(root)
    header, plan = frozen(root)
    seen, rows = {}, []
    for i, kind, t in plan:
        path = root / t.episode_id
        if partial and not path.exists():
            continue
        check = read_attempt(t, path, deep=True)
        meta = json.loads((path / "result.json").read_text())
        initial = (meta["initial_physics"], check["source_files"]["initial.png"])
        if kind == "main":
            require(
                seen.setdefault(i, initial) == initial,
                "Matched prompts must have identical inputs",
            )
        elif i in seen:
            require(
                initial[0] == seen[i][0] and initial[1] != seen[i][1],
                "Swap moved a cube or did not change colour",
            )
        rows.append(
            dict(
                task_id=i,
                kind=kind,
                episode_id=t.episode_id,
                color=t.target_color,
                slot=t.colors.index(t.target_color),
                input_image=initial[1],
                accepted=check["accepted"],
                reasons=check["reasons"],
                physics=check["physics"],
                **{
                    k: meta["score"][k]
                    for k in ("first", "first_correct", "strict", "failure")
                },
            )
        )
    raw = "".join(canonical(r) + "\n" for r in rows)
    report = dict(
        **header["config"],
        difficulty="easy",
        policy="scripted",
        manifest_digest=header["manifest_digest"],
        results_digest=digest(raw),
        complete=len(rows) == len(plan),
        missing=len(plan) - len(rows),
        accepted=sum(r["accepted"] for r in rows if r["kind"] == "main"),
        **summarize(rows),
    )
    if report["complete"]:
        lock(root / "results.jsonl", raw)
        lock(root / "summary.json", json.dumps(report, indent=2) + "\n")
    print(
        report["main"],
        report["same_image"],
        report["swap_check"],
        "missing",
        report["missing"],
    )
    return report
