"""Deterministic training resets for the five classic suites.

A group owns its coordinates and all prompts for that reset. Candidate retries
affect only training coordinates. Task IDs refer to the original training split.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import combinations, permutations
from random import Random

from .binary import partners
from .contrast import check_query, quartet, tint
from .cubes import SUITE as CUBES
from .demonstrations import registered
from .protocol import require
from .station import seed_for

VERSION = "classic-1.1"
PAIRS = "colors_pairs"
CORE = "colors_core"
ORDER = "colors_order_language"
LENGTH = "colors_length"
COPIES = {CUBES: 150, PAIRS: 16, CORE: 16, ORDER: 240, LENGTH: 180}
SINGLE_TARGET = (CUBES, PAIRS, CORE)


@dataclass(frozen=True)
class Scene:
    suite: str
    index: int
    axis: str
    task_ids: tuple[int, ...]
    demo_ids: tuple[int, ...]

    @property
    def key(self):
        return f"{self.suite}-{self.index:04d}"

    @property
    def refs(self):
        return tuple(zip(self.task_ids, self.demo_ids, strict=True))

    def prompts(self, attempt=0):
        require(type(attempt) is int and 0 <= attempt < 64, "Bad layout attempt")
        seed = seed_for(VERSION, self.key, attempt)
        if self.suite == CUBES:
            base = registered(CUBES)[self.task_ids[0]].with_seed(seed)
            return tuple(base.for_color(c) for c in base.colors)
        if self.suite in (PAIRS, CORE):
            return _contrast(self, seed)
        return _sequence(self, attempt)


def _neighbors(cells):
    """A one-word substitution must fit a complete legal four-object scene."""
    result = defaultdict(list)
    for x in cells:
        options = tuple(partners(x, "train", 0, "visual-strict"))
        for y in cells:
            if x == y or (x[0] != y[0] and x[1] != y[1]):
                continue
            if any(y in ((x[0], s), (c, x[1])) for c, s in options):
                result[x].append(y)
    return result


@lru_cache(maxsize=1)
def _pairings():
    """Match 16 of the 18 training pairs and cover the others in a second round."""
    cells = tuple(sorted({t.cell[:2] for t in registered(PAIRS)}))
    adj = _neighbors(cells)

    def solve(remaining, skips):
        if not remaining:
            yield ()
            return
        x = remaining[0]
        for y in adj[x]:
            if y in remaining:
                for tail in solve(tuple(a for a in remaining[1:] if a != y), skips):
                    yield ((x, y), *tail)

        if skips:
            yield from solve(remaining[1:], skips - 1)

    options = tuple(solve(cells, 2))
    counts = {m: sum(x[0] == y[0] for x, y in m) for m in options}
    missing = {
        m: tuple(k for k in cells if all(k not in p for p in m)) for m in options
    }
    rounds = tuple(
        ((m, missing[m]), (n, missing[n]))
        for m, n in combinations(options, 2)
        if counts[m] + counts[n] == 8
        and set(m).isdisjoint(n)
        and set(missing[m]).isdisjoint(missing[n])
    )
    require(rounds, "Missing color/shape comparisons")
    return rounds


def _blocks(suite):
    tasks = registered(suite)
    by_cell = {t.cell: i for i, t in enumerate(tasks)}
    by_goal, by_target, by_color_goal = (defaultdict(list) for _ in range(3))
    for i, t in enumerate(tasks):
        c, s, g = t.cell
        by_goal[g].append(i)
        by_target[c, s].append(i)
        by_color_goal[c, g].append(i)
    # Two rounds of destination changes for each target. Pair adjacent
    # destinations in a shuffled ring and shift by one on the second round.
    for key, group in sorted(by_target.items()):
        group.sort(key=lambda i: tasks[i].cell[2])
        Random(seed_for(VERSION, suite, "ring")).shuffle(group)
        for offset in range(2):
            for start in range(offset, len(group), 2):
                yield "destination", (group[start], group[(start + 1) % len(group)])
    if suite == CORE:
        for _, group in sorted(by_color_goal.items()):
            require(len(group) == 3, "Expected three eligible training shapes")
            for pair in combinations(group, 2):
                yield "shape", pair
    else:
        goals = sorted(by_goal)
        Random(seed_for(VERSION, suite, "ring")).shuffle(goals)
        # Opposite goals on the ring never repeat one of the adjacent pairs.
        for left, right in zip(goals[:5], goals[5:], strict=True):
            rng = Random(seed_for(VERSION, "selection", left, right))
            for matching, missing in rng.choice(_pairings()):
                for goal in (left, right):
                    for x, y in matching:
                        yield (
                            ("color" if x[0] != y[0] else "shape"),
                            (by_cell[(*x, goal)], by_cell[(*y, goal)]),
                        )
                for key in missing:
                    yield "destination", (by_cell[(*key, left)], by_cell[(*key, right)])


def _groups(suite):
    if suite == CUBES:
        for tid in range(len(registered(suite))):
            for _ in range(50):
                yield "color", (tid,) * 3
    elif suite in (PAIRS, CORE):
        for axis, ids in _blocks(suite):
            for _ in range(4):
                yield axis, ids
    else:
        ids = tuple(range(len(registered(suite))))
        for _ in range(COPIES[suite]):
            yield ("order" if suite == ORDER else "length"), ids


@lru_cache(maxsize=5)
def scenes(suite):
    require(suite in COPIES, "Unknown classic training suite")
    result = []
    next_id = Counter()
    for i, (axis, ids) in enumerate(_groups(suite)):
        copies = []
        for tid in ids:
            copies.append(next_id[tid])
            next_id[tid] += 1
        result.append(Scene(suite, i, axis, ids, tuple(copies)))
    require(
        next_id == Counter({i: COPIES[suite] for i in range(len(registered(suite)))}),
        "Incomplete training design",
    )
    return tuple(result)


def _contrast(scene, seed):
    name = scene.suite
    a, b = (registered(name)[i] for i in scene.task_ids)
    hue = name == PAIRS
    c, s, _ = a.cell
    base_id, rotation = divmod(scene.index, 4)
    rng = Random(seed_for(VERSION, name, base_id))
    if hue:
        options = [
            (color, shape)
            for color, shape in partners((c, s), "train", 0, "visual-strict")
            if b.cell[0] in (c, color) and b.cell[1] in (s, shape)
        ]
        foil, other = rng.choice(options)
    else:
        from .station import SHAPES

        other = (
            b.cell[1]
            if scene.axis == "shape"
            else rng.choice([k for k in SHAPES if k != s])
        )
        foil = c
    q = quartet(
        a.cell,
        scope=a.scope,
        seed=seed,
        group="train",
        cue=a.cue,
        other=other,
        foil=foil,
    )
    items = sorted(q.objects, key=lambda o: (o.color, o.shape, o.rgb))
    slots, ids = list(range(4)), list(range(4))
    rng.shuffle(slots)
    rng.shuffle(ids)
    coords = sorted(o.xy for o in items)
    # Keep the two shapes equally informative about the target in the darker task.
    objects = []
    for i, o in enumerate(items):
        rgb = tint(c, "mid") if not hue and i % 2 else o.rgb
        objects.append(
            replace(
                o,
                name="obj" + str((ids[i] - rotation) % 4),
                xy=coords[(slots[i] + rotation) % 4],
                rgb=rgb,
            )
        )
    objects = tuple(sorted(objects, key=lambda o: o.name))
    result = []
    for ref in (a, b):
        color, shape, _ = ref.cell
        choices = [o for o in objects if o.shape == shape]
        target = (
            next(o for o in choices if o.color == color)
            if hue
            else min(choices, key=lambda o: sum(o.rgb))
        )
        peer = next(o for o in choices if o != target)
        task = replace(
            q,
            objects=objects,
            cell=ref.cell,
            target=target.name,
            distractor=peer.name,
            episode_id=q.family + "-" + str(scene.task_ids[len(result)]),
        )
        require(
            check_query(task) == target.name and task.language == ref.language,
            "Prompt or target changed",
        )
        result.append(task)
    return tuple(result)


@lru_cache(maxsize=2)
def _slot_orders(name):
    from .sequence import ROLES, parity

    perms = ["".join(p) for p in permutations(ROLES)]
    values = perms * (COPIES[name] // 24)
    if name == LENGTH:
        values.extend(p for p in perms if parity(p) == 0)
    Random(seed_for(VERSION, name, "slots")).shuffle(values)
    return tuple(values)


def _sequence(scene, attempt):
    from .length import length_tasks
    from .sequence import ROLES, four, orders

    name = scene.suite
    desired = _slot_orders(name)[scene.index]
    seed = 43 if name == ORDER else 2909
    prefix = "p3-language-f0" if name == ORDER else "length"
    by_role = {v: k for k, v in ROLES.items()}
    for j in range(1024):
        layout = seed_for(VERSION, scene.key, attempt, j)
        start = four("ABCD", seed=seed, scope=prefix + "-train", layout=layout)
        actual = "".join(
            by_role[o.color, o.shape] for o in sorted(start.objects, key=lambda x: x.xy)
        )
        if actual == desired:
            break
    else:
        raise ValueError("No balanced layout")
    rows = (
        orders(scope=prefix, partition="train", layout=layout)
        if name == ORDER
        else length_tasks("train", layout=layout)
    )
    indexed = {tuple(t.order): t for t in rows}
    return tuple(indexed[tuple(t.order)] for t in registered(name))


def read_plan(path):
    """Read the small catalog of accepted layout attempts without opening an HDF5 file."""
    import json
    from pathlib import Path
    from .station import digest

    plan = json.loads(Path(path).read_bytes())
    require(
        isinstance(plan, dict)
        and set(plan) == {"version", "suites", "checksum"}
        and plan["version"] == VERSION
        and isinstance(plan["suites"], dict)
        and set(plan["suites"]) == set(COPIES),
        "Expected a complete classic training plan",
    )
    require(
        plan["checksum"] == digest((VERSION, plan["suites"])),
        "Training plan checksum mismatch",
    )
    for name, row in plan["suites"].items():
        require(
            isinstance(row, dict)
            and set(row) == {"attempts", "bindings"}
            and isinstance(row["attempts"], list)
            and len(row["attempts"]) == len(scenes(name))
            and all(type(v) is int and 0 <= v < 64 for v in row["attempts"])
            and isinstance(row["bindings"], str)
            and len(row["bindings"]) == 64,
            "Incomplete training plan",
        )
    return plan


def planned_tasks(plan, name):
    """Check each task, demo index and recorded task digest against collection."""
    from .station import digest

    row = plan["suites"][name]
    hashes = []
    for scene, attempt in zip(scenes(name), row["attempts"], strict=True):
        for (tid, did), task in zip(scene.refs, scene.prompts(attempt), strict=True):
            hashes.append((tid, did, digest(task.record())))
            yield tid, did, task
    require(row["bindings"] == digest(hashes), "Training task definitions changed")
