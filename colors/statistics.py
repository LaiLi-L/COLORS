"""Paired, cell-stratified summaries for a certified three-level benchmark."""

from collections import defaultdict
from pathlib import Path
import json
from .protocol import require
from .station import LEVELS, digest
from .validation import read_manifest, counts, describe


def summarize_contrast(tasks, rows, repetitions=2000, seed=43):
    import numpy as np

    require(repetitions >= 100, "Too few bootstrap draws")
    require(len(tasks) == len(rows) > 0, "Incomplete run")
    index = {t["episode_id"]: t for t in tasks}
    require(len(index) == len(tasks), "Duplicate manifest key")
    families = {group: defaultdict(dict) for group in ("id", "test")}
    for row in rows:
        t = index.pop(row["episode_id"], None)
        require(
            t and all(t[k] == row[k] for k in ("level", "family", "cell")),
            "Result identity mismatch",
        )
        require(not row["issues"], "Unresolved visual diagnostics")
        group = families[t["group"]][tuple(t["cell"])]
        levels = group.setdefault(t["family"], {})
        require(t["level"] not in levels, "Duplicate level")
        levels[t["level"]] = row
    require(not index, "Missing outcomes")
    metrics = ("first_correct", "strict", "final", "process")
    rng = np.random.default_rng(seed)
    report = dict(
        seed=seed,
        repetitions=repetitions,
        levels=LEVELS,
        method="Resample layout families with replacement within fixed cells, jointly across the three levels. ID and test strata independent.",
        scope="Descriptive within one fold. No model-seed or training-fold uncertainty included.",
    )
    samples = {}
    observed = {}
    for group, by_cell in families.items():
        blocks = []
        whole = []
        for cell in sorted(by_cell):
            block = []
            for family, d in sorted(by_cell[cell].items()):
                require(set(d) == set(LEVELS), "Broken near-neighbour family")
                group_rows = [d[k] for k in LEVELS]
                require(
                    len({r["initial_physics"] for r in group_rows}) == 1,
                    "Different initial physics",
                )
                require(
                    d["far"]["delta_e76"]
                    > d["mid"]["delta_e76"]
                    > d["near"]["delta_e76"],
                    "Nonmonotone exposure",
                )
                block.append([[int(r[m]) for m in metrics] for r in group_rows])
                whole.extend(group_rows)
            blocks.append(block)
        require(blocks and len(set(map(len, blocks))) == 1, "Unbalanced layout counts")
        arr = np.asarray(blocks, dtype=np.float64)
        nc, nf = arr.shape[:2]
        observed[group] = arr.mean(axis=(0, 1))
        # Work in small batches so the bootstrap is usable on a CPU laptop.
        samples[group] = np.empty((repetitions, len(LEVELS), len(metrics)))
        for start in range(0, repetitions, 128):
            m = min(repetitions - start, 128)
            draws = rng.integers(nf, size=(m, nc, nf))
            samples[group][start : start + m] = arr[
                np.arange(nc)[None, :, None], draws
            ].mean(axis=(1, 2))
        report[group] = dict(cells=nc, families=nc * nf, all=counts(whole), levels={})
        for i, level in enumerate(LEVELS):
            sub = [r for r in whole if r["level"] == level]
            report[group]["levels"][level] = dict(
                **counts(sub),
                delta_e76=describe(r["delta_e76"] for r in sub),
                error_mm=describe(r["destination_error_mm"] for r in sub),
                policy_exceptions=sum(r.get("policy_error") is not None for r in sub),
                macro={
                    key: float(observed[group][i, j]) for j, key in enumerate(metrics)
                },
            )
        report[group]["families_passed_all_levels"] = int(
            arr[:, :, :, 1].all(axis=2).sum()
        )
    gap = observed["id"] - observed["test"]
    bootstrap = samples["id"] - samples["test"]

    def estimate(point, distribution):
        return dict(
            value=float(point),
            ci95=np.quantile(distribution, [0.025, 0.975]).tolist(),
            degenerate=bool(np.ptp(distribution) < 1e-12),
        )

    report["contrasts"] = {}
    for j, key in enumerate(metrics):
        report["contrasts"][key] = dict(
            gap={
                level: estimate(gap[i, j], bootstrap[:, i, j])
                for i, level in enumerate(LEVELS)
            },
            interaction=estimate(
                gap[2, j] - gap[0, j], bootstrap[:, 2, j] - bootstrap[:, 0, j]
            ),
            near_minus_far={
                g: estimate(
                    observed[g][2, j] - observed[g][0, j],
                    samples[g][:, 2, j] - samples[g][:, 0, j],
                )
                for g in observed
            },
        )
    return report


def analyze(root, repetitions=2000, seed=43):
    root = Path(root)
    header, tasks = read_manifest(root)
    summary = json.loads((root / "summary.json").read_text())
    require(
        summary["manifest_digest"]
        == header["manifest_digest"]
        == header["config"]["source"],
        "Wrong manifest",
    )
    require(
        summary["complete"] and summary["deep"], "First run a full numeric trace audit"
    )
    if "results_digest" not in summary:
        from .validation import audit_run

        summary = audit_run(root, deep=True)
    raw = (root / "results.jsonl").read_text()
    require(
        summary.get("results_digest") == digest(raw),
        "Results changed or not verified. Run report --deep.",
    )
    rows = list(map(json.loads, raw.splitlines()))
    require(
        counts(rows) == summary["totals"], "Result totals differ from numeric audit"
    )
    result = summarize_contrast(tasks, rows, repetitions, seed)
    result.update(
        policy=header["policy"],
        manifest_digest=header["manifest_digest"],
        fold=header["config"]["fold"],
        results_digest=summary["results_digest"],
    )
    (root / "contrast.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    return result
