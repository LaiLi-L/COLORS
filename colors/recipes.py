"""Compile fixed benchmark recipes without importing simulation, imaging or model code."""

from collections import Counter
from fractions import Fraction
from pathlib import Path
from random import Random
import json
import re
from .protocol import AXES, require, split, audit
from .station import canonical, seed_for, HORIZON, digest

POOLS = (
    "color_only",
    "shape_only",
    "relation_only",
    "operation_only",
    "order_only",
    "mixed_train_cells",
    "near_neighbors",
)
COST = {p: HORIZON for p in POOLS}
COST["order_only"] = 4 * HORIZON


def read_yaml(path):
    import yaml

    class ConfigLoader(yaml.SafeLoader):
        pass

    # YAML 1.1 normally interprets the spatial predicate 'on' as True.
    ConfigLoader.yaml_implicit_resolvers = {
        k: [v for v in vals if v[0] != "tag:yaml.org,2002:bool"]
        for k, vals in yaml.SafeLoader.yaml_implicit_resolvers.items()
    }
    ConfigLoader.add_implicit_resolver(
        "tag:yaml.org,2002:bool", re.compile("^(?:true|false)$", re.I), list("tTfF")
    )

    def mapping(loader, node, deep=False):
        result = {}
        for key, value in node.value:
            key = loader.construct_object(key, deep=True)
            require(
                isinstance(key, str) and key not in result,
                "Invalid or repeated YAML key",
            )
            result[key] = loader.construct_object(value, deep=True)
        return result

    ConfigLoader.add_constructor("tag:yaml.org,2002:map", mapping)
    try:
        cfg = yaml.load(Path(path).read_text(encoding="utf8"), Loader=ConfigLoader)
    except yaml.YAMLError as e:
        raise ValueError(f"Invalid YAML: {e}") from e
    require(isinstance(cfg, dict), "Recipe must be a mapping")
    return cfg


def keys(obj, expected, label):
    require(
        isinstance(obj, dict) and set(obj) == set(expected.split()),
        f"Expected {label} keys: {expected}",
    )


def positive(n, label):
    require(type(n) is int and n > 0, f"{label} must be a positive integer")


def legacy_suite(path):
    cfg = read_yaml(path)
    keys(cfg, "name suite seed", "frozen")
    require(
        cfg["suite"] in ("colors_tiny", "colors_towers") and cfg["seed"] == 43,
        "Wrong fixed suite or seed",
    )
    return cfg["suite"]


def validate_recipe(cfg):
    keys(cfg, "name seed catalog split train eval", "recipe")
    require(isinstance(cfg["name"], str) and cfg["name"].strip(), "Missing recipe name")
    require(type(cfg["seed"]) is int, "Invalid seed")
    cat = cfg["catalog"]
    keys(cat, "colors shapes relations", "catalog")
    for name, axis in zip(("colors", "shapes", "relations"), AXES):
        require(cat[name] == list(axis), f"Frozen {name} order changed")
    s = cfg["split"]
    keys(s, "kind fold holdout_scope group_by exclusions_apply_to", "split")
    require(
        s["kind"] == "triple_pair_covered"
        and s["group_by"] == "scene_family_id"
        and s["holdout_scope"] == "instructed_goal"
        and s["exclusions_apply_to"] == "all_training_stages",
        "Unsupported partition semantics",
    )
    require(type(s["fold"]) is int and 0 <= s["fold"] < 5, "Fold must be in 0..4")
    t = cfg["train"]
    require(isinstance(t, dict), "Invalid training section")
    t.setdefault("layouts_per_cell", 12)
    t.setdefault("schedule", "mixed")
    keys(t, "budget sampler sources expert layouts_per_cell schedule", "train")
    require(t["schedule"] in ("mixed", "atomic_first"), "Unknown sample order")
    keys(t["budget"], "unit total", "budget")
    positive(t["budget"]["total"], "Budget")
    positive(t["layouts_per_cell"], "Layout count")
    require(
        t["budget"]["unit"] in ("accepted_episodes", "action_steps"),
        "Unknown budget unit",
    )
    require(
        t["sampler"] in ("balanced_without_replacement", "random_without_replacement"),
        "Unsupported sampler",
    )
    require(t["expert"] == "scripted", "Unknown expert")
    require(isinstance(t["sources"], list) and t["sources"], "Empty training sources")
    seen = set()
    for item in t["sources"]:
        keys(
            item,
            "pool weight select"
            if isinstance(item, dict) and "select" in item
            else "pool weight",
            "source",
        )
        pool = item["pool"]
        require(pool in POOLS and pool not in seen, "Unknown or repeated pool")
        seen.add(pool)
        require(
            type(item["weight"]) in (float, int) and 0 < item["weight"] < float("inf"),
            "Invalid weight",
        )
    e = cfg["eval"]
    keys(
        e,
        "probes difficulty_axis levels layouts_per_cell policy_seeds freeze_manifest",
        "eval",
    )
    require(
        e["probes"] == ["matched_id", "heldout_test"]
        and e["difficulty_axis"] == "color"
        and e["levels"] == ["far", "mid", "near"]
        and e["freeze_manifest"] is True,
        "Wrong challenge protocol",
    )
    positive(e["layouts_per_cell"], "Evaluation layouts")
    require(
        isinstance(e["policy_seeds"], list)
        and e["policy_seeds"]
        and all(type(v) is int for v in e["policy_seeds"])
        and len(set(e["policy_seeds"])) == len(e["policy_seeds"]),
        "Invalid policy seeds",
    )


def allocate(total, sources):
    """Hamilton apportionment with recipe order as a stable tie break."""
    positive(total, "Budget")
    weights = [Fraction(str(s["weight"])) for s in sources]
    exact = [w * total / sum(weights) for w in weights]
    quotas = [int(x) for x in exact]
    for i in sorted(range(len(sources)), key=lambda j: quotas[j] - exact[j])[
        : total - sum(quotas)
    ]:
        quotas[i] += 1
    return {s["pool"]: n for s, n in zip(sources, quotas)}


def catalog(pool, train):
    if pool in ("mixed_train_cells", "near_neighbors"):
        return list(train)
    if pool == "order_only":
        from .protocol import order_split

        return [(p,) for p in order_split()[0]]
    if pool == "operation_only":
        return [(k,) for k in ("pick", "place", "stack", "insert")]
    i = ("color_only", "shape_only", "relation_only").index(pool)
    return [(value,) for value in AXES[i]]


def chosen(test, domain):
    """Set expressions operate inside the allowed catalog. No positive filter can add a held-out cell."""
    require(isinstance(test, dict) and len(test) == 1, "Expected a single set operator")
    name, values = next(iter(test.items()))
    require(isinstance(values, list) and values, "Expected a nonempty operand list")
    if name in ("union", "intersection", "difference"):
        require(
            len(values) >= 2 and (name != "difference" or len(values) == 2),
            "Wrong set arity",
        )
        return getattr(set, name)(*(chosen(child, domain) for child in values))
    if name == "cells":
        require(
            all(
                isinstance(row, list)
                and len(row) == 3
                and all(s in a for s, a in zip(row, AXES))
                for row in values
            ),
            "Invalid explicit cell",
        )
        return domain & set(map(tuple, values))
    axes = ("color", "shape", "relation")
    require(name in axes, "Unknown set operator")
    i = axes.index(name)
    require(all(x in AXES[i] for x in values), "Unknown set member")
    return {row for row in domain if row[i] in values}


def phase(row):
    return (
        "mixed" if row["pool"] in ("mixed_train_cells", "near_neighbors") else "atomic"
    )


def schedule(rows, mode):
    require(mode in ("mixed", "atomic_first"), "Unknown schedule")
    return (
        list(rows)
        if mode == "mixed"
        else sorted(rows, key=lambda row: phase(row) == "mixed")
    )


def plan(cfg):
    validate_recipe(cfg)
    seed = cfg["seed"]
    fold = cfg["split"]["fold"]
    semantic = list(split(fold))
    cert = audit(semantic)
    train = [s["cell"] for s in semantic if s["split"] == "train"]
    t = cfg["train"]
    e = cfg["eval"]
    budget = t["budget"]
    quotas = allocate(budget["total"], t["sources"])
    rows = []
    shortages = {}
    for pool, quota in quotas.items():
        keys_ = catalog(pool, train)
        source = next(s for s in t["sources"] if s["pool"] == pool)
        if "select" in source:
            require(
                pool in ("mixed_train_cells", "near_neighbors"),
                "Set selection requires a triple pool",
            )
            allowed = chosen(source["select"], set(keys_))
            keys_ = [k for k in keys_ if k in allowed]
            require(keys_, "Empty training selection after exclusions")
        rng = Random(seed_for("sample", pool, fold, seed))
        rng.shuffle(keys_)
        per = COST[pool] if budget["unit"] == "action_steps" else 1
        count, extra = divmod(quota, per)
        available = len(keys_) * t["layouts_per_cell"]
        if count > available or extra:
            shortages[pool] = {
                "missing_episodes": max(0, count - available),
                "unassigned_steps": extra,
            }
        n = min(available, count)
        idx = (
            range(n)
            if t["sampler"].startswith("balanced")
            else rng.sample(range(available), n)
        )
        for j in idx:
            key = keys_[j % len(keys_)]
            layout = j // len(keys_)
            sub = seed_for("slot", pool, key, fold, layout, seed)
            rows.append(
                dict(
                    pool=pool,
                    key=key,
                    layout=layout,
                    seed=sub,
                    fold=fold,
                    request_id=f"train-{sub:012x}",
                    action_steps=COST[pool],
                )
            )
    Random(seed_for("schedule", seed, fold)).shuffle(rows)
    rows = schedule(rows, t["schedule"])
    require(len({r["request_id"] for r in rows}) == len(rows), "Duplicate request key")
    mixed = {
        r["key"] for r in rows if r["pool"] in ("mixed_train_cells", "near_neighbors")
    }
    n_eval = (
        (cert["sizes"]["test"] + cert["sizes"]["id"])
        * len(e["levels"])
        * e["layouts_per_cell"]
    )
    stats = dict(
        name=cfg["name"],
        fold=fold,
        seed=seed,
        semantic_cells=cert["sizes"],
        budget=budget,
        quota=quotas,
        pool_counts=dict(Counter(r["pool"] for r in rows)),
        shortages=shortages,
        planned_episodes=len(rows),
        planned_action_steps=sum(r["action_steps"] for r in rows),
        distinct_train_triples=len(mixed),
        training_covers_all_cells=set(train) == mixed,
        evaluation_families=n_eval // len(e["levels"]),
        evaluation_episodes=n_eval,
        policy_runs=n_eval * len(e["policy_seeds"]),
        plan_digest=digest(rows),
        schedule=t["schedule"],
        multiset_digest=digest(sorted(rows, key=lambda r: r["request_id"])),
        phases=dict(Counter(phase(r) for r in rows)),
    )
    return rows, stats, semantic


def compile_recipe(path, out=None, *, fold=None, seed=None, budget=None):
    cfg = read_yaml(path)
    if "suite" in cfg:
        from .benchmark import load

        name = legacy_suite(path)
        require(
            all(x is None for x in (fold, seed, budget)),
            "Cannot override a fixed suite",
        )
        tasks = load(name).tasks
        stats = dict(
            suite=name, episodes=len(tasks), families=len({t.family for t in tasks})
        )
        rows = [t.record() for t in tasks]
        semantic = []
    else:
        if fold is not None:
            cfg["split"]["fold"] = fold
        if seed is not None:
            cfg["seed"] = seed
        if budget is not None:
            cfg["train"]["budget"]["total"] = budget
        rows, stats, semantic = plan(cfg)
    if out is not None:
        require(
            not stats.get("shortages"),
            f"Insufficient pool or incomplete step allotment: {stats.get('shortages')}",
        )
        root = Path(out)
        root.mkdir(parents=True)
        (root / "resolved.json").write_text(canonical(cfg))
        (root / "preview.json").write_text(json.dumps(stats, indent=2))
        (root / "requests.jsonl").write_text("".join(canonical(r) + "\n" for r in rows))
        if semantic:
            (root / "manifest.jsonl").write_text(
                "".join(canonical(r) + "\n" for r in semantic)
            )
    return stats
