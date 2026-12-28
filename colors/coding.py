"""Audit two preregistered index orders with the same 300 named tasks."""

import json
from collections import Counter
from itertools import combinations, product
from pathlib import Path

from .protocol import AXES, CODINGS, DEFAULT, PERMUTED, audit, require, split
from .station import canonical, digest

ROLES = ("train", "val", "test", "id")
NAMES = ("color", "shape", "relation")
SUBSETS = {
    "+".join(NAMES[i] for i in axes): axes
    for n in (1, 2)
    for axes in combinations(range(3), n)
}


def project(cell, axes):
    return "/".join(cell[i] for i in axes)


def frequencies(parts):
    out = {}
    for name, axes in SUBSETS.items():
        counts = {
            role: Counter(project(cell, axes) for cell in group)
            for role, group in parts.items()
        }
        labels = sorted(set().union(*counts.values()))
        # TV distance between *observed* ID and test distributions, zero-count bins included.
        den = {role: sum(counts[role].values()) for role in ("id", "test")}
        require(all(den.values()), "Empty comparison stratum")
        tv = (
            sum(
                abs(counts["id"][key] / den["id"] - counts["test"][key] / den["test"])
                for key in labels
            )
            / 2
        )
        out[name] = dict(
            tv_id_test=round(tv, 12),
            distinct={r: len(v) for r, v in counts.items()},
            counts={role: {key: counts[role][key] for key in labels} for role in ROLES},
        )
    return out


def describe(rows):
    rows = list(rows)
    cert = audit(rows)
    parts = {
        r: sorted(tuple(row["cell"]) for row in rows if row["split"] == r)
        for r in ROLES
    }
    # For every actual held-out key, list the supporting *other* triples from this train manifest.
    support = {
        "/".join(cell): {
            name: [
                "/".join(t)
                for t in parts["train"]
                if project(t, axes) == project(cell, axes)
            ]
            for name, axes in SUBSETS.items()
            if len(axes) == 2
        }
        for cell in parts["test"]
    }
    require(
        all(values for item in support.values() for values in item.values()),
        "Missing witnesses",
    )
    strata = {}
    for category in ("all", "planar", "on", "inside"):
        selected = {
            role: [
                t
                for t in cells
                if category == "all"
                or ("planar" if t[2] not in ("on", "inside") else t[2]) == category
            ]
            for role, cells in parts.items()
        }
        strata[category] = dict(
            sizes={k: len(v) for k, v in selected.items()},
            frequencies=frequencies(selected),
        )
    return dict(
        fold=cert["fold"],
        coding=cert.get("coding", DEFAULT),
        manifest_digest=digest(rows),
        sizes=cert["sizes"],
        strata=strata,
        test_witnesses=support,
    )


def lock(path, text):
    if path.exists():
        require(
            path.read_text(encoding="utf8") == text, f"Frozen plan changed at {path}"
        )
    else:
        with path.open("x", encoding="utf8", newline="\n") as stream:
            stream.write(text)


def compile_codings(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    test_keys = {}
    report = dict(
        scope="P2 structural sensitivity only; no new model or physics runs",
        axes=CODINGS,
        folds=[],
    )
    for coding in (DEFAULT, PERMUTED):
        folder = root / coding
        folder.mkdir(exist_ok=True)
        seen = Counter()
        for k in range(5):
            path = folder / f"fold{k}.jsonl"
            lock(path, "".join(canonical(t) + "\n" for t in split(k, coding=coding)))
            rows = [json.loads(x) for x in path.read_text(encoding="utf8").splitlines()]
            info = describe(rows)
            lock(path.with_suffix(".audit.json"), json.dumps(info, indent=2) + "\n")
            seen.update(info["test_witnesses"].keys())
            test_keys[coding, k] = set(info["test_witnesses"])
            report["folds"].append(
                dict(
                    coding=coding,
                    fold=k,
                    manifest_digest=info["manifest_digest"],
                    tv_id_test={
                        s: {
                            name: stat["tv_id_test"]
                            for name, stat in data["frequencies"].items()
                        }
                        for s, data in info["strata"].items()
                    },
                )
            )
        require(
            seen == Counter("/".join(c) for c in product(*AXES)),
            "Repeated or missing held-out cell across folds",
        )
    report["test_overlap"] = [
        [len(test_keys[DEFAULT, i] & test_keys[PERMUTED, j]) for j in range(5)]
        for i in range(5)
    ]
    lock(root / "summary.json", json.dumps(report, indent=2) + "\n")
    return report
