"""Rebuild and audit each partition without importing the simulator or training code."""

from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path

from .benchmark import load
from .catalog import describe, list_suites
from .corpus import distribution, layout_key
from .cube_data import TRAIN_SEEDS, plan, training_tasks
from .cube_trials import cases
from .cubes import SUITE as CUBES, DEFAULT_SEED, HUES
from .protocol import order_split, require
from .station import digest

LOCKFILE = Path(__file__).parent / "resources" / "protocols.json"


def audit_cubes(parts):
    train = parts["train"]
    test = parts["test"]
    require(
        len({frozenset(t.colors) for t in test})
        == len(list(combinations(HUES, 3)))
        == 20,
        "Missing colour set",
    )
    require(DEFAULT_SEED not in TRAIN_SEEDS, "Evaluation layout used for training")
    for i, t in enumerate(test):
        demos = training_tasks(i)
        require(
            train[i].colors == t.colors
            and len(demos) == 50
            and tuple(x.seed for x in demos) == TRAIN_SEEDS
            and all(x.group == "train" and x.colors == t.colors for x in demos)
            and sorted(Counter(x.target_color for x in demos).values()) == [16, 17, 17],
            "Cube demonstration plan changed",
        )
        require(
            len({layout_key(x.record()) for x in (*demos, t)}) == len(demos) + 1,
            "Repeated layout within one palette",
        )
    trials = list(cases())
    require(
        Counter(kind for _, kind, _ in trials) == {"main": 60, "swap": 20},
        "Cube evaluation order changed",
    )
    for i, task in enumerate(test):
        a, b, c, swapped = [t for j, _, t in trials if j == i]
        require(
            a.objects == b.objects == c.objects == task.objects
            and (a.target_color, b.target_color, c.target_color) == task.colors
            and task.language == swapped.language
            and task.target != swapped.target
            and [(o.name, o.xy, o.size) for o in task.objects]
            == [(o.name, o.xy, o.size) for o in swapped.objects],
            "Invalid cube intervention",
        )
    return dict(
        palettes=20,
        train_seeds=[min(TRAIN_SEEDS), max(TRAIN_SEEDS)],
        test_seed=DEFAULT_SEED,
        main=60,
        swaps=20,
        demo_digest=digest(plan()),
        evaluation_digest=digest([t.record() for _, _, t in trials]),
    )


def audit_orders(parts):
    even, odd = order_split()
    regions = {}
    for split, tasks in parts.items():
        expected = odd if split == "test" else even
        layouts = 3 if split in ("id", "test") else 1
        region = "eval" if layouts == 3 else split
        cells = defaultdict(set)
        for t in tasks:
            layout = layout_key(t.record())
            require(
                regions.setdefault(layout, region) == region, "Order layout leakage"
            )
            cells[layout].add(t.order)
        require(
            len(cells) == layouts
            and all(group == set(expected) for group in cells.values()),
            "Incomplete order partition",
        )
    base = load("colors_order_language", split="eval")
    reversed_words = load(
        "colors_order_language", split="eval", template="reversed-mention"
    )
    alternate = {(t.family, t.order): t for t in reversed_words}
    require(
        len(base) == len(reversed_words) == len(alternate)
        and set(alternate) == {(t.family, t.order) for t in base}
        and all(
            a.objects == b.objects and a.steps == b.steps and a.language != b.language
            for a in base
            for b in (alternate[a.family, a.order],)
        ),
        "Paraphrase changed the task",
    )
    return dict(
        train_orders=len(even),
        unseen_orders=len(odd),
        evaluation_layouts=3,
        paraphrase_digest=digest([t.record() for t in reversed_words]),
    )


def audit_diagnostic(name, tasks):
    blocks = defaultdict(list)
    for t in tasks:
        blocks[t.family].append(t)
    if name == "colors_questions":
        require(
            len(blocks) == 10
            and all(
                len(block)
                == len({t.target for t in block})
                == len({t.language for t in block})
                == 4
                and all(t.objects == block[0].objects for t in block)
                for block in blocks.values()
            ),
            "Unmatched four-way instructions",
        )
    elif name == "colors_compass":
        require(
            len({t.cell[2] for t in tasks}) == 10
            and all(
                t.objects == tasks[0].objects and t.target == tasks[0].target
                for t in tasks
            ),
            "Unmatched destination control",
        )
    elif name == "colors_twins":
        a, b, c = tasks
        require(
            a.target != b.target
            and a.language == b.language
            and b.objects == c.objects
            and b.target == c.target
            and b.language != c.language,
            "Unmatched stacking control",
        )
    return dict(scene_families=len(blocks))


def audit_demo_layouts(name, parts):
    """Verify each new instruction-layout pairing before physical collection."""
    from .demonstrations import demonstration_tasks

    spec = describe(name)
    families = set()
    external = {
        layout_key(t.record())
        for split, group in parts.items()
        if split != "train"
        for t in group
    }
    external_ids = {
        t.episode_id
        for split, group in parts.items()
        if split != "train"
        for t in group
    }
    rows = []
    for i, reference in enumerate(parts["train"]):
        tasks = demonstration_tasks(name, i)
        layouts = {layout_key(t.record()) for t in tasks}
        require(
            tasks[0] == reference
            and len(tasks) == len(layouts) == spec.demos_per_task
            and not layouts.intersection(external),
            "Reused or altered train layout",
        )
        require(
            all(
                t.language == reference.language
                and t.order == reference.order
                and t.episode_id not in external_ids
                for t in tasks
            ),
            "Demonstration instruction drift",
        )
        families.update(layouts)
        rows.extend(t.record() for t in tasks)
    require(
        len(families) == spec.demos_per_task
        and len({r["episode_id"] for r in rows}) == len(rows) == spec.demonstrations,
        "Incomplete instruction coverage per training layout",
    )
    return dict(
        training_layouts=len(families), episodes=len(rows), demo_digest=digest(rows)
    )


def audit_suite(name):
    if name == "colors_matched":
        from .matched_checks import audit_matched

        return audit_matched()
    spec = describe(name)
    name = spec.name
    parts = {s: tuple(load(name, split=s)) for s in spec.splits}
    records = {s: [t.record() for t in tasks] for s, tasks in parts.items()}
    require(
        {s: len(tasks) for s, tasks in parts.items()} == spec.splits,
        "Wrong partition sizes",
    )
    ids = [t.episode_id for tasks in parts.values() for t in tasks]
    require(len(ids) == len(set(ids)), "Duplicate task IDs across partitions")
    if name == CUBES:
        checks = audit_cubes(parts)
    elif name == "colors_pairs":
        from .binary import audit_pairs

        result = audit_pairs(
            [r for rows in records.values() for r in rows], "visual-strict", 0
        )
        checks = {
            k: result[k]
            for k in (
                "target_pairs",
                "heldout_visible_as_training_distractors",
                "heldout_target_count",
            )
        }
    elif name == "colors_core":
        result = distribution(records)
        checks = dict(
            unique_cells=result["unique_cells"],
            pair_coverage={k: len(v) for k, v in result["witnesses"].items()},
        )
    elif name == "colors_order_language":
        checks = audit_orders(parts)
    elif name == "colors_length":
        from .length import audit_lengths

        audit_lengths([r for rows in records.values() for r in rows])
        checks = dict(train_lengths=[1, 2], test_lengths=[3, 4], evaluation_layouts=1)
    else:
        checks = audit_diagnostic(name, parts["diagnostic"])
    if name in ("colors_length", "colors_order_language"):
        checks.update(audit_demo_layouts(name, parts))
    return dict(
        protocol=spec.protocol,
        counts=spec.splits,
        manifests={s: digest(rows) for s, rows in records.items()},
        checks=checks,
    )


def verify_catalog(name=None, *, series=None):
    """Verify generated task manifests against the release's committed digests."""
    if series is not None:
        require(name is None, "Choose a suite or a series")
        require(series in ("all", "classic", "matched"), "Unknown series")
        result = {} if series == "matched" else verify_catalog()
        if series != "classic":
            result.update(verify_catalog("colors_matched"))
        return result
    if name == "colors_matched":
        from .matched import LOCK

        actual = audit_suite(name)
        expected = json.loads(LOCK.read_text(encoding="utf8"))["catalog"]
        require(actual == expected, "Frozen matched protocol changed")
        return {name: actual}
    expected = json.loads(LOCKFILE.read_text(encoding="utf8"))
    require(set(expected) == set(list_suites()), "Registered suites changed")
    names = (describe(name).name,) if name is not None else list_suites()
    result = {}
    for key in names:
        result[key] = audit_suite(key)
        require(result[key] == expected[key], f"Frozen protocol changed for {key}")
    return result
