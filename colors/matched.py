"""Matched tabletop experiments. Each scene has two hues, two shapes and two goals.

The three bits in a query select a hue, a shape and a goal respectively.
Every lower-order pair occurs on both sides of the semantic split. The
crossed and control rosters deliberately use different pairings of the
vocabulary. Neither is allowed to signal the answer by the object ID.
"""

from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import json
from pathlib import Path
from random import Random

from .contrast import Contrast, check_query
from .protocol import require
from .station import Item, PALETTE, seed_for

NAME = "colors_matched"
TITLE = "Primitives-Contrasts"
VERSION = "matched-1.0"
LOCK = Path(__file__).parent / "resources" / "matched.json"
# The side of a pair is an experimental code, not the physical table slot.
PAIRS = (
    (("red", "green"), ("blue", "yellow"), ("purple", "orange")),
    (("cube", "cylinder"), ("cuboid", "triangular_prism")),
    (
        ("left", "right"),
        ("front", "behind"),
        ("front_left", "back_right"),
        ("front_right", "back_left"),
        ("on", "inside"),
    ),
)
SIDES = tuple({s: i for pair in axis for i, s in enumerate(pair)} for axis in PAIRS)
BITS = {"color": 4, "shape": 2, "space": 1}
REPEATS = 50


class MatchedTask(Contrast):
    """Same station, observed cameras and grading as other placement suites."""

    def make_env(self):
        from .matched_camera import MatchedWorld

        return MatchedWorld(self)


def status(cell):
    """Even parity is available to train. Odd parity is evaluation only."""
    return ("id", "test")[sum(d[x] for d, x in zip(SIDES, cell, strict=True)) % 2]


@lru_cache(maxsize=1)
def settled_scenes():
    """Training layouts collected with the slower, shared approach schedule."""
    values = json.loads(LOCK.read_text(encoding="utf8")).get("settled_scenes", [])
    require(
        isinstance(values, list)
        and all(isinstance(v, str) for v in values)
        and values == sorted(set(values)),
        "Invalid approach schedule registry",
    )
    return frozenset(values)


def motion_profile(task, *, settled=None):
    """Select a controller schedule for an entire physical reset.

    Collection may request an explicit schedule before freezing the roster.
    Ordinary replay and Studio use the accepted schedule for this family.
    """
    if task.scope != "train":
        require(not settled, "An evaluation scene cannot change its approach")
        return {}
    if settled is None:
        settled = task.family in settled_scenes()
    if settled:
        return dict(timing=(32, 30, 13, 26, 36, 28, 14, 21), clearance=0.150)
    if task.family.split("-")[4] == "00":
        return {}
    rng = Random(seed_for(VERSION, "motion", task.family))
    a, b = rng.randint(-3, 4), rng.randint(-3, 3)
    c, d = rng.randint(-2, 3), rng.randint(-3, 3)
    # Allocate the approach, lift and carry jointly. Leave time for contact,
    # release and settling while keeping the controller horizon fixed.
    e = max(-5, min(6, a + b + c + d))
    timing = (27 + a, 28 + b, 13, 26 + c, 36 + e - a - b - c, 28 + d, 14, 28 - e - d)
    return dict(timing=timing, clearance=rng.randint(132, 152) / 1000)


CELLS = tuple(c for c in product(*SIDES) if status(c) == "id")
TASK_IDS = {c: i for i, c in enumerate(CELLS)}


def _controls(axis):
    # Odd-sized sides use a cycle, so each word occurs in two distinct pairs.
    for side in (0, 1):
        words = [p[side] for p in axis]
        if len(words) == 2:
            yield tuple(words)
        else:
            yield from zip(words, words[1:] + words[:1])


CROSSED = tuple(product(*PAIRS))
CONTROL = tuple(product(*map(_controls, PAIRS)))


@dataclass(frozen=True)
class Block:
    phase: str
    regime: str
    index: int
    repeat: int

    @property
    def key(self):
        return f"{self.phase}-{self.regime}-{self.index:03d}-{self.repeat:02d}"

    @property
    def factors(self):
        return (CROSSED if self.regime == "crossed" else CONTROL)[self.index]

    @property
    def rotations(self):
        if self.phase != "eval":
            return 1
        return 4 if self.regime == "crossed" else 2

    def scenes(self, attempt=0):
        """Resample only the coordinates. Preserve every prompt and role."""
        require(type(attempt) is int and 0 <= attempt < 64, "Invalid layout attempt")
        hues, shapes, _ = self.factors
        role_key = seed_for(VERSION, self.phase, self.regime, self.index)
        key = seed_for(VERSION, self.key, attempt)
        rng = Random(key)
        xy = [
            (
                round(x + rng.uniform(-0.009, 0.009), 6),
                round(-0.116 + rng.uniform(-0.012, 0.012), 6),
            )
            for x in (-0.18, -0.06, 0.06, 0.18)
        ]
        names = ["obj0", "obj1", "obj2", "obj3"]
        rng.shuffle(names)
        order = [0, 1, 2, 3]
        # Full Latin cycles plus a two-rotation tail. Each control cell is
        # present in four contexts, twice as each hue in the hue pair. Opposite
        # offsets on that tail give exactly equal slot counts across contexts.
        if self.regime == "control" and (self.phase == "eval" or self.repeat >= 4):
            sides = tuple(
                axis[p[0]] for axis, p in zip(SIDES, self.factors, strict=True)
            )
            offset = seed_for(VERSION, self.phase, sides) % 4
            order = [(j + offset) % 4 for j in order]
        else:
            Random(seed_for(role_key, self.repeat // 4)).shuffle(order)
        for rotation in range(self.rotations):
            shift = (self.repeat + rotation) % 4
            objects = tuple(
                sorted(
                    (
                        Item(names[j], c, s, PALETTE[c], xy[(order[j] + shift) % 4])
                        for j, (c, s) in enumerate(product(hues, shapes))
                    ),
                    key=lambda o: o.name,
                )
            )
            family = f"grid-{self.key}-a{attempt:02d}-r{rotation}"
            rows = []
            for q, cell in enumerate(product(*self.factors)):
                if self.phase != "eval" and status(cell) != "id":
                    continue
                task = MatchedTask(
                    f"{family}-q{q}",
                    family,
                    cell,
                    "hue",
                    objects,
                    names[q // 2],
                    names[(q // 2) ^ 2],
                    key,
                    role_key,
                    self.phase,
                    cue="hue",
                    suite=VERSION,
                    variant=str(q),
                    group=status(cell) if self.phase == "eval" else self.phase,
                )
                require(check_query(task) == task.target, "Ambiguous target")
                rows.append(task)
            yield tuple(rows)


@lru_cache(maxsize=3)
def blocks(phase):
    require(phase in ("train", "val", "eval"), "Unknown matched phase")
    out = []
    for regime, table in (("crossed", CROSSED), ("control", CONTROL)):
        if phase == "val" and regime == "control":
            continue
        n = (26 if regime == "crossed" else 6) if phase == "train" else 1
        for repeat in range(n):
            for index, factors in enumerate(table):
                if (
                    phase != "eval"
                    and regime == "control"
                    and status(tuple(pair[0] for pair in factors)) == "test"
                ):
                    continue
                out.append(Block(phase, regime, index, repeat))
    return tuple(out)


@lru_cache(maxsize=1)
def _attempts():
    return layout_attempts(json.loads(LOCK.read_text(encoding="utf8"))["attempts"])


def layout_attempts(attempts):
    allowed = {b.key for b in blocks("train")}
    require(
        isinstance(attempts, dict)
        and set(attempts) <= allowed
        and all(type(i) is int and 0 < i < 64 for i in attempts.values()),
        "Only registered training scenes may use a deterministic retry",
    )
    return attempts


def scenes(block):
    return block.scenes(_attempts().get(block.key, 0))


@lru_cache(maxsize=1)
def train_groups():
    return training_roster(_attempts())


def training_roster(attempts):
    """Bind each training cell to the recorded resets in a stable order."""
    layout_attempts(attempts)
    groups = {cell: [] for cell in CELLS}
    for b in blocks("train"):
        for scene in b.scenes(attempts.get(b.key, 0)):
            for task in scene:
                groups[task.cell].append(task)
    require(
        all(len(g) == REPEATS for g in groups.values()), "Unbalanced training cells"
    )
    return tuple(tuple(g) for g in groups.values())


@lru_cache(maxsize=4)
def partition(split):
    if split == "train":
        return tuple(group[0] for group in train_groups())
    require(split in ("id", "test", "val"), "Use train, val, id or test")
    phase = "val" if split == "val" else "eval"
    return tuple(
        t
        for b in blocks(phase)
        for scene in scenes(b)
        for t in scene
        if t.group == split
    )


def compare(task, axis):
    """Return the registered counterpart, keeping all other factors fixed."""
    require(axis in (*BITS, "position"), "Use color, shape, space or position")
    require(
        isinstance(task, MatchedTask) and task.scope == "eval",
        "Select a matched evaluation task",
    )
    pair = _partners().get(task.episode_id)
    require(pair is not None and task == pair[0], "Unknown evaluation task")
    return pair[1][axis]


@lru_cache(maxsize=1)
def _partners():
    mapping = {}
    for row in studio_scenes():
        for src, dst in ((row["tasks"], row["swaps"]), (row["swaps"], row["tasks"])):
            for i, t in enumerate(src):
                alternatives = {a: src[i ^ bit] for a, bit in BITS.items()}
                mapping[t.episode_id] = (t, dict(alternatives, position=dst[i]))
    return mapping


def studio_scenes():
    """Pair successive spatial rotations, keeping all eight prompts available."""
    for block in blocks("eval"):
        rows = iter(scenes(block))
        for tasks in rows:
            swaps = next(rows)
            yield dict(
                name=f"{block.regime.title()} {block.index + 1:03d}",
                regime=block.regime,
                family=tasks[0].family,
                tasks=tasks,
                swaps=swaps,
            )


def task_reference(task):
    from .task_config import VERSION as CONFIG

    return dict(version=CONFIG, kind="matched", episode_id=task.episode_id)


@lru_cache(maxsize=1)
def _by_id():
    # Studio exposes the matched evaluation view. Demo IDs use the existing
    # training reference format and the train-only partition checks.
    return {t.episode_id: t for part in ("id", "test") for t in partition(part)}


def resolve(config):
    key = config.get("episode_id")
    require(type(key) is str and key in _by_id(), "Unknown matched task")
    task = _by_id()[key]
    require(config == task_reference(task), "Invalid matched task fields")
    return task
