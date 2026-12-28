"""Resample complete Primitives-Contrasts blocks from one or two audited runs."""

from argparse import ArgumentParser
from collections import defaultdict
import json
from pathlib import Path

import numpy as np

import colors
from colors.matched_scores import _condition
from colors.station import digest


SUITE = "colors_matched"
BLOCKS = {"crossed": 30, "control_id": 60, "control_test": 60}


def _counts(table):
    """Return (success count, denominator) using the benchmark's scoring rules."""
    counts = {}
    for metric in ("strict", "first_correct"):
        for split, rows in sorted(table["by_split"].items()):
            counts[metric, split] = (rows[metric], rows["n"])
        family = table["all_eight"]
        counts[metric, "all_eight"] = (family["all_" + metric], family["n"])
        for axis, pairs in sorted(table["axes"].items()):
            for key in ("both", "discordant"):
                counts[metric, axis + "_" + key] = (pairs[metric][key], pairs["n"])
    return counts


def _read(folder, plan):
    report = colors.audit_evaluation(folder)
    config = report["run"]
    if (
        not report["complete"]
        or config["suite"] != SUITE
        or config["split"] is not None
        or config["roster"] != digest([case.record() for case in plan])
    ):
        raise ValueError("Use a complete Primitives-Contrasts run with both splits")
    rows = {r["episode_id"]: r for r in report["rows"]}
    starts = {}
    groups = defaultdict(lambda: defaultdict(dict))
    for case in plan:
        task, row = case.task, rows[case.key]
        starts[case.key] = (row["initial_physics"], row["image_digest"])
        crossed = colors.compare(task, "color").group != task.group
        name = "crossed" if crossed else "control_" + task.group
        groups[name][task.layout_seed][case.key] = (task, row)
    tables = {}
    for name, size in BLOCKS.items():
        blocks = groups[name]
        if len(blocks) != size:
            raise ValueError("Unexpected number of evaluation blocks")
        # Reuse the release scorer on each intact block, including position edges.
        per_block = [_counts(_condition(name, blocks[k])) for k in sorted(blocks)]
        reference = _counts(report["paired"]["conditions"][name])
        tables[name] = {}
        for key, (total, n) in reference.items():
            counts, denominators = zip(*(b[key] for b in per_block), strict=True)
            if sum(counts) != total or any(d * size != n for d in denominators):
                raise ValueError("Block totals disagree with the audited score")
            tables[name][key] = (counts, n)
    source = dict(run=digest(config), results=report["results_digest"])
    return tables, starts, source


def _interval(total, n, samples):
    bounds = np.quantile(samples, [0.025, 0.975], method="inverted_cdf")
    return {"estimate": total / n, "interval": (bounds / n).tolist()}


def analyze(run, *, compare=None, seed=1, draws=10000):
    """Regrade each directory, then estimate rates and paired changes (B minus A)."""
    if type(draws) is not int or draws < 1 or type(seed) is not int or seed < 0:
        raise ValueError("Use a positive number of draws and a nonnegative seed")
    plan = colors.evaluation_plan(SUITE)
    a, starts, source = _read(run, plan)
    sources = {"a": source}
    if compare is not None:
        b, second, sources["b"] = _read(compare, plan)
        if starts != second:
            raise ValueError("Paired runs need identical initial physics and images")
    rng = np.random.Generator(np.random.PCG64(seed))
    conditions = {}
    for name, size in BLOCKS.items():
        # One set of block draws per condition, shared by all metrics and both runs.
        weights = rng.multinomial(size, np.full(size, 1 / size), size=draws)
        panel = {"blocks": size, "strict": {}, "first_correct": {}}
        for key, (left, n) in a[name].items():
            metric, label = key
            x = weights @ left
            entry = {"n": n, "a": _interval(sum(left), n, x)}
            if compare is not None:
                right, m = b[name][key]
                if m != n:
                    raise ValueError("Paired runs need the same denominators")
                y = weights @ right
                entry["b"] = _interval(sum(right), n, y)
                entry["b_minus_a"] = _interval(sum(right) - sum(left), n, y - x)
            panel[metric][label] = entry
        conditions[name] = panel
    return {
        "suite": SUITE,
        "protocol": colors.describe(SUITE).protocol,
        "method": "within-condition block bootstrap",
        "quantiles": [0.025, 0.975],
        "quantile_method": "inverted_cdf",
        "generator": "PCG64",
        "numpy": np.__version__,
        "seed": seed,
        "draws": draws,
        "sources": sources,
        "conditions": conditions,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="Completed evaluation directory A")
    parser.add_argument("--compare", type=Path, help="Second run B on identical resets")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--draws", type=int, default=10000)
    parser.add_argument("--out", type=Path, help="Write a new JSON file")
    args = parser.parse_args()
    report = analyze(args.run, compare=args.compare, seed=args.seed, draws=args.draws)
    payload = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if args.out is None:
        print(payload, end="")
    else:
        with args.out.open("x", encoding="utf8", newline="\n") as file:
            file.write(payload)


if __name__ == "__main__":
    main()
