"""P2 reference demonstration sets and independent audits of consumed rows."""

import json
from collections import Counter, defaultdict
from itertools import product, combinations
from pathlib import Path
from random import Random
from .protocol import AXES, label, require
from .contrast import quartet, balance_role, check_query
from .station import seed_for, digest, canonical
from .validation import read_manifest


def reference_tasks(partition, fold=0, seed=91021):
    require(
        partition in ("train", "val") and fold in range(5), "Unknown source or fold"
    )
    offsets = (2, 3, 4) if partition == "train" else (1,)
    cells = [c for c in product(*AXES) if (label(c) - fold) % 5 in offsets]
    scope = f"reference-{partition}-{fold}"
    rng = Random(seed_for(scope, seed))
    rng.shuffle(cells)
    slots = [i % 4 for i in range(len(cells))]
    ids = slots.copy()
    rng.shuffle(slots)
    rng.shuffle(ids)
    for cell, slot, idx in zip(cells, slots, ids):
        yield balance_role(
            quartet(cell, scope=scope, seed=seed, group=partition), slot, idx
        )


def layout_key(record):
    """Millimetre bins independent of object IDs, colour, spawn order and x reflection.

    This is an extra check alongside source and seed. Quantization is not a
    bound on geometric distance, e.g. two nearby points can straddle a bin.
    """
    points = [
        (round(x * 1000), round(y * 1000))
        for x, y in (o["xy"] for o in record["objects"])
    ]
    require(bool(points), "Empty scene")
    return digest(min(sorted(points), sorted((-x, y) for x, y in points)))


def goal_keys(record):
    """Recompute directed, object-role-aware semantic keys, including all subgoals."""
    objs = {o["name"]: o for o in record["objects"]}
    require(len(objs) == len(record["objects"]), "Aliased names")
    require(record["steps"], "No goals")
    for name, relation, anchor in record["steps"]:
        require(name in objs and relation in AXES[2], "Unrecognised goal")
        require(
            anchor == {"on": "platform", "inside": "tray"}.get(relation, "marker"),
            "Incorrect station anchor",
        )
        obj = objs[name]
        cell = (obj["color"], obj["shape"], relation)
        require(
            all(x in axis for x, axis in zip(cell, AXES)), "Unknown target attributes"
        )
        yield cell


def distribution(partitions, fold=0, full=True):
    """Inputs are untrusted rows, not calculated catalogue counts."""
    require(fold in range(5), "Unknown fold")
    owners = defaultdict(dict)
    seen_ids = set()
    groups = defaultdict(Counter)
    books = {k: Counter() for k in ("visible", "instructed", "anchors", "executed")}
    for partition, rows in partitions.items():
        allowed = {"train": (2, 3, 4), "val": (1,), "test": (0,), "id": (2,)}[partition]
        region = "external" if partition in ("test", "id") else partition
        for r in rows:
            require(r["episode_id"] not in seen_ids, "Duplicate example")
            seen_ids.add(r["episode_id"])
            require(r["group"] == partition, "Incorrect group")
            for kind, key in (
                ("family", r["family"]),
                ("layout", layout_key(r)),
                ("seed", r["layout_seed"]),
            ):
                require(
                    owners[kind].setdefault(key, region) == region,
                    "Shared " + kind + " across partitions",
                )
            keys = list(goal_keys(r))
            require(
                all((label(k) - fold) % 5 in allowed for k in keys), "Forbidden subgoal"
            )
            require(
                tuple(r["cell"]) == keys[0] and r["steps"][0][0] == r["target"],
                "Bad task binding",
            )
            groups[partition].update(keys)
            if partition == "train":
                books["visible"].update(
                    o["color"] + "/" + o["shape"] for o in r["objects"]
                )
                books["instructed"].update("/".join(k) for k in keys)
                books["anchors"].update(s[2] for s in r["steps"])
                books["executed"].update("/".join(k) for k in r.get("executed", ()))
                require(
                    all(tuple(k) in keys for k in r.get("executed", ())),
                    "Unexpected executed subtask",
                )
    witnesses = {}
    for i, j in combinations(range(3), 2):
        examples = defaultdict(set)
        for cell in groups["train"]:
            examples[cell[i], cell[j]].add("/".join(cell))
        if full:
            require(
                set(examples) == set(product(AXES[i], AXES[j])),
                "Missing binary training witness",
            )
        witnesses[f"{i}{j}"] = {
            "/".join(k): sorted(v) for k, v in sorted(examples.items())
        }
    if full:
        require(set(groups["id"]) <= set(groups["train"]), "ID not actually trained")
    return dict(
        fold=fold,
        unique_cells={g: len(v) for g, v in groups.items()},
        subgoals={g: sum(v.values()) for g, v in groups.items()},
        families=len(owners["family"]),
        witnesses=witnesses,
        exposure=books,
    )


def audit_sources(base, frozen, fold=0, accepted=False):
    base = Path(base)
    sources = {}
    for name in ("train", "val"):
        rows = []
        _, tasks = read_manifest(base / name)
        for t in tasks:
            if accepted:
                path = base / name / t["episode_id"]
                meta = json.loads((path / "result.json").read_text())
                require(meta["task_digest"] == digest(t), "Unbound trial")
                if meta["observed"]["issues"] or not meta["score"]["strict"]:
                    continue
                events = meta["score"]["events"]
                objs = {o["name"]: o for o in t["objects"]}
                t["executed"] = [
                    (
                        objs[e["object"]]["color"],
                        objs[e["object"]]["shape"],
                        e["relation"],
                    )
                    for e in events
                    if e["event"] == "stable_place"
                ]
                require(
                    t["executed"] == list(goal_keys(t)),
                    "Demonstration actions differ from labels",
                )
            rows.append(t)
        sources[name] = rows
    _, external = read_manifest(frozen)
    for name in ("id", "test"):
        sources[name] = [r for r in external if r["group"] == name]
    report = distribution(sources, fold)
    path = base / ("accepted" if accepted else "planned")
    path.mkdir(exist_ok=True)
    for name in ("train", "val"):
        (path / (name + ".jsonl")).write_text(
            "".join(canonical(r) + "\n" for r in sources[name])
        )
    (path / "audit.json").write_text(json.dumps(report, indent=2))
    print(
        "accepted" if accepted else "planned",
        report["unique_cells"],
        report["subgoals"],
        flush=True,
    )
    return report


def collect_reference(base, frozen, fold=0, seed=91021, *, stop_file=None):
    from .trials import freeze, run
    from .validation import audit_run

    base = Path(base)
    data = {p: tuple(reference_tasks(p, fold, seed)) for p in ("train", "val")}
    config = dict(fold=fold, seed=seed, level="mid", purpose="reference")
    for p, tasks in data.items():
        require(
            all(check_query(t) == t.target for t in tasks), "Invalid training selector"
        )
        freeze(base / p, tasks, "scripted", config)
    audit_sources(base, frozen, fold)
    for p, tasks in data.items():
        run(base / p, tasks, "scripted", config, stop_file=stop_file)
        if stop_file and Path(stop_file).is_file():
            return
        print(p, audit_run(base / p, deep=True)["totals"])
    return audit_sources(base, frozen, fold, True)


def approved_sources(base):
    """Reconcile the exact files used for fitting against the approved physical tasks."""
    from .eligibility import restore
    from .dataset import fingerprint
    from .validation import row_for

    base = Path(base)
    root = base / "accepted"
    receipt = json.loads((root / "audit.json").read_text())
    fold = receipt["fold"]
    sources, hashes = {}, {}
    for split in ("train", "val"):
        header, raw = read_manifest(base / split)
        require(
            header["config"]["fold"] == fold and header["policy"] == "scripted",
            "Wrong source run",
        )
        tasks = {r["episode_id"]: r for r in raw}
        sources[split] = rows = list(
            map(json.loads, (root / (split + ".jsonl")).read_text().splitlines())
        )
        require(len(rows) == receipt["subgoals"][split], "Accepted list truncated")
        for entry in rows:
            task = entry.copy()
            executed = task.pop("executed")
            key = task["episode_id"]
            require(tasks.pop(key, None) == task, "Unbound or repeated source")
            require(check_query(restore(task)) == task["target"], "Bad source selector")
            path = base / split / key
            r = row_for(task, path, "scripted", deep=True)
            require(
                r["strict"] and r["first_correct"] and not r["issues"],
                "Rejected source",
            )
            require(
                canonical(executed) == canonical(list(goal_keys(task))),
                "Execution receipt mismatch",
            )
            hashes[key] = {
                n: fingerprint(path / n) for n in ("initial.png", "trace.npz")
            }
    checked = distribution(sources, fold)
    for name in ("witnesses", "exposure"):
        require(
            canonical(checked[name]) == canonical(receipt[name]),
            "Accepted coverage changed",
        )
    return sources, hashes
