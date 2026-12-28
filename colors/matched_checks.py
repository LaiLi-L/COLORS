"""Independent counts, crossover checks and reproducibility pins for Primitives-Contrasts."""

from collections import Counter, defaultdict
from itertools import combinations, product

from .catalog import describe
from .matched import (
    NAME,
    VERSION,
    BITS,
    SIDES,
    CELLS,
    REPEATS,
    compare,
    blocks,
    motion_profile,
    settled_scenes,
    partition,
    status,
    train_groups,
)
from .protocol import require
from .station import digest


def slot(task):
    return sorted(task.objects, key=lambda item: item.xy[0]).index(
        next(o for o in task.objects if o.name == task.target)
    )


def _pair_counts(cells):
    pairs = {}
    for i, j in combinations(range(3), 2):
        table = Counter((c[i], c[j]) for c in cells)
        require(
            set(table) == set(product(SIDES[i], SIDES[j]))
            and len(set(table.values())) == 1,
            "Unbalanced pair exposure",
        )
        pairs[f"{i}{j}"] = dict(distinct=len(table), count=next(iter(table.values())))
    return pairs


def _edge(t, axis):
    u = compare(t, axis)
    require(compare(u, axis) == t and t != u, "Invalid comparison partner")
    if axis == "position":
        require(
            t.language == u.language
            and t.steps == u.steps
            and slot(t) != slot(u)
            and sorted(o.xy for o in t.objects) == sorted(o.xy for o in u.objects)
            and [(o.name, o.shape, o.color) for o in t.objects]
            == [(o.name, o.shape, o.color) for o in u.objects],
            "Invalid position intervention",
        )
    else:
        changes = [
            i for i, (a, b) in enumerate(zip(t.cell, u.cell, strict=True)) if a != b
        ]
        require(
            t.objects == u.objects
            and t.family == u.family
            and t.language != u.language
            and changes == [tuple(BITS).index(axis)]
            and (t.target == u.target) == (axis == "space")
            and (t.group == u.group) == ("-control-" in t.family),
            "Invalid prompt intervention",
        )
    return u


def audit_matched(*, groups=None, settled=None):
    """Audit every training reset, all prompts and both directions of each edge."""
    spec = describe(NAME)
    parts = {s: partition(s) for s in spec.splits}
    if groups is None:
        groups = train_groups()
        require(
            tuple(g[0] for g in groups) == parts["train"],
            "Training registration changed",
        )
    else:
        require(
            tuple(g[0].cell for g in groups) == CELLS, "Training task order changed"
        )
        parts["train"] = tuple(g[0] for g in groups)
    require(
        {s: len(p) for s, p in parts.items()} == spec.splits, "Wrong partition sizes"
    )
    parts["train"] = tuple(t for group in groups for t in group)
    seen = set(CELLS)
    unseen = set(product(*SIDES)) - seen
    require(
        len(seen) == len(unseen) == 120 and _pair_counts(seen) == _pair_counts(unseen),
        "Expected a balanced three-factor holdout",
    )
    scenes = defaultdict(list)
    layouts, ids = {}, set()
    for split, rows in parts.items():
        cells = Counter(t.cell for t in rows)
        n = {"train": REPEATS, "val": 1, "id": 12, "test": 12}[split]
        expected = unseen if split == "test" else seen
        require(
            set(cells) == expected and set(cells.values()) == {n}, "Unbalanced prompts"
        )
        ranks = defaultdict(Counter)
        for t in rows:
            require(
                t.episode_id not in ids
                and t.group == split
                and status(t.cell) == ("test" if split == "test" else "id"),
                "Split leakage",
            )
            ids.add(t.episode_id)
            ranks[t.cell][slot(t)] += 1
            # Ignore the internal object names. ID and test intentionally share
            # a layout within a crossed eight-question family only.
            key = tuple(
                sorted(
                    (o.color, o.shape, *(round(x * 1000) for x in o.xy))
                    for o in t.objects
                )
            )
            require(
                layouts.setdefault(key, t.family) == t.family, "Reused physical scene"
            )
            scenes[t.family].append(t)
        if split != "val":
            expected_slots = [12, 12, 13, 13] if split == "train" else [3, 3, 3, 3]
            require(
                all(sorted(v.values()) == expected_slots for v in ranks.values()),
                "Target slot imbalance",
            )
    for group in groups:
        require(
            len({t.language for t in group}) == 1
            and len({t.objects for t in group}) == REPEATS,
            "Wrong demonstration binding",
        )
    if settled is None:
        settled = settled_scenes()
    require(
        set(settled) <= {t.family for t in parts["train"]},
        "Approach schedule must reference an accepted training scene",
    )

    def schedule(t):
        return motion_profile(t, settled=t.family in settled)

    counts = Counter()
    for family, rows in scenes.items():
        phase, regime = family.split("-")[1:3]
        counts[phase, regime] += 1
        n = 4 if phase != "eval" and regime == "crossed" else 8
        require(
            len(rows) == len({t.language for t in rows}) == n
            and len({t.objects for t in rows}) == 1
            and len({digest(schedule(t)) for t in rows}) == 1
            and sorted(Counter(t.target for t in rows).values()) == [n // 4] * 4,
            "Prompt block coverage changed",
        )
    require(
        counts
        == {
            ("train", "crossed"): 780,
            ("train", "control"): 360,
            ("val", "crossed"): 30,
            ("eval", "crossed"): 120,
            ("eval", "control"): 240,
        },
        "Scene strata changed",
    )
    edges = {}
    for axis in (*BITS, "position"):
        pairs = set()
        for t in (*parts["id"], *parts["test"]):
            other = _edge(t, axis)
            pairs.add(tuple(sorted((t.episode_id, other.episode_id))))
        require(
            len(pairs) == 1440 and sum("-crossed-" in p[0] for p in pairs) == 480,
            "Incomplete paired evaluation",
        )
        edges[axis] = digest(sorted(pairs))
    return dict(
        protocol=VERSION,
        counts=spec.splits,
        manifests={s: digest([t.record() for t in rows]) for s, rows in parts.items()},
        checks=dict(
            training_layouts=len(blocks("train")),
            episodes=len(parts["train"]),
            evaluation_layouts=360,
            pairs_per_axis=1440,
            pairs=edges,
            marginal_counts=_pair_counts(seen),
            motion_digest=digest([schedule(t) for t in parts["train"]]),
        ),
    )
