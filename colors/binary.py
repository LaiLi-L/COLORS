"""P1 colour × shape recombination with two different definitions of exposure."""

from collections import Counter, defaultdict
from dataclasses import replace
from itertools import product
from random import Random
from pathlib import Path
import json
from .protocol import AXES, require
from .contrast import quartet, balance_role, check_query
from .corpus import layout_key, goal_keys
from .station import seed_for, canonical, digest

MODES = ("target-only", "visual-strict")
OFFSETS = {"train": (2, 3, 4), "val": (1,), "id": (2,), "test": (0,)}


def pair_group(pair, fold):
    c, s = pair
    return (AXES[0].index(c) + AXES[1].index(s) - fold) % 5


def partners(pair, split, fold, mode):
    """Every hue prompt is a two-colour, two-shape rectangle. Filter before sampling."""
    c, s = pair
    forbidden = set()
    if mode == "visual-strict":
        forbidden = {"train": {0, 1}, "val": {0}}.get(split, set())
    for color, shape in product(*AXES[:2]):
        if c == color or s == shape:
            continue
        rectangle = product((c, color), (s, shape))
        if not any(pair_group(p, fold) in forbidden for p in rectangle):
            yield color, shape


def pair_tasks(split="test", *, mode="visual-strict", fold=0, seed=1019):
    require(
        mode in MODES and split in OFFSETS and type(fold) is int and fold in range(5),
        "Invalid P1 split",
    )
    scope = "p1-" + split
    cells = [c for c in product(*AXES) if pair_group(c[:2], fold) in OFFSETS[split]]
    rng = Random(seed_for("p1-roles", seed, fold, split))
    rng.shuffle(cells)
    slots = [i % 4 for i in range(len(cells))]
    ids = slots[:]
    rng.shuffle(slots)
    rng.shuffle(ids)
    for cell, slot, idx in zip(cells, slots, ids):
        options = list(partners(cell[:2], split, fold, mode))
        require(options, "No admissible colour × shape foil")
        color, shape = Random(seed_for("p1-foil", seed, cell, split)).choice(options)
        t = quartet(
            cell,
            scope=scope,
            seed=seed,
            group=split,
            cue="hue",
            other=shape,
            foil=color,
        )
        t = balance_role(t, slot, idx)
        if split in ("train", "val"):
            t = replace(t, episode_id=t.episode_id + "-" + mode)
        require(check_query(t) == t.target, "Ambiguous binary example")
        yield t


def audit_pairs(rows, mode, fold, *, complete=True):
    """Inspect actual goals and every object in the static scene inventory.

    Every camera/time in our fixed simulation has a subset of the inventory.
    Additional views, synthetic backgrounds or augmented objects must also supply
    their post-transform inventories. Unknown or dynamic inventories fail closed.
    """
    from .eligibility import restore

    require(mode in MODES and fold in range(5), "Unknown binary protocol")
    exposed = defaultdict(Counter)
    instructed = defaultdict(Counter)
    seen = set()
    owners = {}
    cells = defaultdict(set)
    roles = defaultdict(Counter)
    for record in rows:
        g = record["group"]
        require(g in OFFSETS, "Invalid split")
        require(record["episode_id"] not in seen, "Repeated P1 example")
        seen.add(record["episode_id"])
        require(record["scope"] == "p1-" + g, "Mislabeled P1 partition")
        for kind, value in [
            ("family", record["family"]),
            ("seed", record["layout_seed"]),
            ("layout", layout_key(record)),
        ]:
            require(owners.setdefault((kind, value), g) == g, "Cross-split scene reuse")
        keys = list(goal_keys(record))
        for key in keys:
            require(pair_group(key[:2], fold) in OFFSETS[g], "Forbidden binary goal")
            instructed[g].update([key[:2]])
            cells[g].add(key)
        for obj in record["objects"]:
            pair = obj["color"], obj["shape"]
            require(pair in set(product(*AXES[:2])), "Unknown scene inventory")
            exposed[g].update([pair])
            if mode == "visual-strict" and g in ("train", "val"):
                forbidden = (0, 1) if g == "train" else (0,)
                require(
                    pair_group(pair, fold) not in forbidden, "Forbidden visual exposure"
                )
        task = restore(record)
        require(
            task.cue == "hue" and check_query(task) == task.target,
            "Mislabeled P1 selector",
        )
        require(
            {(o.color, o.shape) for o in task.objects}
            == set(
                product(
                    {o.color for o in task.objects}, {o.shape for o in task.objects}
                )
            )
            and len({o.color for o in task.objects})
            == len({o.shape for o in task.objects})
            == 2,
            "Bad binary rectangle",
        )
        roles[g].update(
            [sorted(o.xy for o in task.objects).index(task.item(task.target).xy)]
        )
    active = set(instructed["train"])
    if complete:
        for group, offsets in OFFSETS.items():
            expected = {c for c in product(*AXES) if pair_group(c[:2], fold) in offsets}
            require(
                cells[group] == expected
                and sum(instructed[group].values()) == len(expected),
                "Incomplete P1 catalogue",
            )
            require(
                len(roles[group]) == 4 and len(set(roles[group].values())) == 1,
                "P1 slot imbalance",
            )
        require(set(instructed["id"]) <= active, "ID missing from training")
        for i, axis in enumerate(AXES[:2]):
            for key in axis:
                require(
                    len({p[1 - i] for p in active if p[i] == key}) >= 2,
                    "New attribute instead of recombination",
                )
    train_forbidden = {p for p in product(*AXES[:2]) if pair_group(p, fold) in (0, 1)}
    aliases = {
        g: {"/".join(pair): n for pair, n in v.items()} for g, v in exposed.items()
    }
    return dict(
        mode=mode,
        fold=fold,
        rows=len(seen),
        cells={g: len(v) for g, v in cells.items()},
        target_pairs={g: len(v) for g, v in instructed.items()},
        visible=aliases,
        heldout_visible_as_training_distractors=sum(
            exposed["train"][p] for p in train_forbidden
        ),
        heldout_target_count=sum(instructed["train"][p] for p in train_forbidden),
        target_slots=roles,
    )


def compile_pairs(root, fold=0, seed=1019):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    external = []
    for mode in MODES:
        records = [
            t.record()
            for g in OFFSETS
            for t in pair_tasks(g, mode=mode, fold=fold, seed=seed)
        ]
        raw = "".join(canonical(t) + "\n" for t in records)
        p = root / (mode + ".jsonl")
        if p.exists():
            require(
                p.read_text() == raw, "Refusing to overwrite a different P1 manifest"
            )
        else:
            p.write_text(raw)
        data = list(map(json.loads, p.read_text().splitlines()))
        r = audit_pairs(data, mode, fold)
        external.append(digest([t for t in data if t["group"] in ("id", "test")]))
        r.update(manifest_digest=digest(raw), external_digest=external[-1], seed=seed)
        p.with_suffix(".audit.json").write_text(json.dumps(r, indent=2))
        print(
            mode,
            r["cells"],
            "training distractor exposures",
            r["heldout_visible_as_training_distractors"],
        )
    require(len(set(external)) == 1, "P1 modes do not share identical evaluation tasks")
