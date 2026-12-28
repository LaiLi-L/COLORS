"""Named-colour cubes. One fixed order per palette, one pick per episode."""

from dataclasses import dataclass, replace, asdict
from functools import cached_property
from math import dist, isfinite
from random import Random
from typing import ClassVar

from .protocol import require
from .station import Item, PALETTE, VERSION, digest, seed_for

SUITE = "CUBES-COLORS"
# Embedded in 0.1 task hashes and the already collected HDF5 receipts.
STORAGE_ID = "colors-cubes_colors"
REVISION = "cubes-colors-0.1"
DIFFICULTIES = ("easy", "moderate", "hard", "extra")
HUES = ("red", "green", "blue", "orange", "yellow", "purple")
CHINESE = dict(zip(HUES, "红绿蓝橙黄紫"))
BOX = (-0.155, -0.105)
PLATFORM = (0.155, -0.105)
# A row fixes the left-to-right order and the default query slot. Each unordered
# triple occurs once. Each colour appears 3/3/4 times across the three slots.
ROWS = (
    ("rgb", 0),
    ("rog", 2),
    ("ygr", 0),
    ("prg", 0),
    ("bor", 0),
    ("bry", 1),
    ("rbp", 1),
    ("roy", 2),
    ("orp", 0),
    ("ypr", 2),
    ("ogb", 1),
    ("gyb", 2),
    ("bpg", 1),
    ("oyg", 2),
    ("gpo", 1),
    ("gyp", 0),
    ("boy", 1),
    ("pbo", 2),
    ("ybp", 2),
    ("pyo", 1),
)
DEFAULT_SEED = 43
JITTER = 0.010


@dataclass(frozen=True)
class Cube(Item):
    size: float


def _number(v):
    return type(v) in (int, float) and isfinite(v)


@dataclass(frozen=True)
class CubeTask:
    """Immutable scene and prompt. Sizes, anchor positions and jitter use metres."""

    colors: tuple[str, ...]
    target_color: str
    seed: int = DEFAULT_SEED
    positions: tuple = ()
    sizes: tuple = ()
    jitter: float = JITTER
    group: str = "diagnostic"
    protocol: ClassVar[str] = VERSION
    scope: ClassVar[str] = STORAGE_ID
    difficulty: ClassVar[str] = "easy"
    arena: ClassVar[str] = "cubes"

    def __post_init__(self):
        require(self.group in ("diagnostic", "train", "test"), "Unknown cube partition")
        n = len(self.colors)
        require(
            1 <= n <= 5 and all(c in HUES for c in self.colors),
            "Use 1 to 5 named cubes",
        )
        require(
            self.colors.count(self.target_color) == 1,
            "Name one unambiguous target colour",
        )
        require(
            type(self.seed) is int and 0 <= self.seed < 2**63, "Invalid layout seed"
        )
        require(
            _number(self.jitter) and 0 <= self.jitter <= 0.03,
            "Invalid XY jitter in metres",
        )
        pitch = min(0.15, 0.456 / max(1, n - 1))
        centers = self.positions or tuple(
            (round((i - (n - 1) / 2) * pitch, 6), 0.06) for i in range(n)
        )
        sides = self.sizes or (0.04,) * n
        require(
            len(centers) == len(sides) == n, "Supply one position and size per cube"
        )
        for i, (xy, side) in enumerate(zip(centers, sides)):
            require(
                _number(side) and 0.032 <= side <= 0.048,
                "Cube side must be 32 to 48 mm",
            )
            require(
                isinstance(xy, (list, tuple))
                and len(xy) == 2
                and all(_number(x) for x in xy),
                "Expected finite (x,y) in metres",
            )
            x, y = xy
            require(
                abs(x) + self.jitter <= 0.25 and self.jitter <= y <= 0.16 - self.jitter,
                "Cube outside the clear work area",
            )
            require(
                all(
                    dist(xy, prev) >= 0.085 + 2**0.5 * 2 * self.jitter
                    for prev in centers[:i]
                ),
                "Not enough space for the gripper",
            )
        object.__setattr__(self, "colors", tuple(self.colors))
        object.__setattr__(self, "positions", tuple(tuple(p) for p in centers))
        object.__setattr__(self, "sizes", tuple(sides))

    @cached_property
    def objects(self):
        # Positions alone change on reset. The compiled meshes and materials
        # stay bound to their body IDs, including for unequal custom sizes.
        rng = Random(seed_for(REVISION, "xy", sorted(self.colors), self.seed))
        ids = list(range(len(self.colors)))
        Random(seed_for(REVISION, "identity", sorted(self.colors))).shuffle(ids)
        out = []
        for k, c, center, side in zip(ids, self.colors, self.positions, self.sizes):
            xy = tuple(
                round(a + rng.uniform(-self.jitter, self.jitter), 6) for a in center
            )
            out.append(Cube(f"obj{k}", c, "cube", PALETTE[c], xy, side))
        return tuple(sorted(out, key=lambda o: o.name))

    @property
    def target(self):
        from .program import Selector

        return Selector(color=self.target_color, shape="cube").resolve(self.objects)

    def item(self, name):
        return next(o for o in self.objects if o.name == name)

    @property
    def steps(self):
        return ((self.target, "hold", "hand"),)

    @property
    def language(self):
        return f"Pick up the {self.target_color} cube and hold it."

    @property
    def language_zh(self):
        return f"抓起{CHINESE[self.target_color]}色方块并保持。"

    @property
    def family(self):
        return "cubes-" + "-".join(self.colors)

    @property
    def episode_id(self):
        return "pick-" + digest((REVISION, asdict(self)))[:16]

    def record(self):
        return dict(
            **asdict(self),
            protocol=self.protocol,
            suite=STORAGE_ID,
            revision=REVISION,
            difficulty=self.difficulty,
            family=self.family,
            episode_id=self.episode_id,
            language=self.language,
            language_zh=self.language_zh,
            target=self.target,
            steps=self.steps,
            objects=[asdict(o) for o in self.objects],
        )

    def with_seed(self, seed):
        return replace(self, seed=seed)

    def for_color(self, color):
        return replace(self, target_color=color)

    def swap_target(self, other):
        """Diagnostic intervention only. Leave the instruction and all positions untouched."""
        require(
            other != self.target_color and self.colors.count(other) == 1,
            "Choose a different cube",
        )
        colors = list(self.colors)
        a, b = colors.index(other), colors.index(self.target_color)
        colors[a], colors[b] = colors[b], colors[a]
        return replace(self, colors=tuple(colors), group="diagnostic")

    def make_env(self):
        from .physics import ProgramWorld

        return ProgramWorld(self)


def tasks(seed=DEFAULT_SEED, split="test"):
    require(split in ("train", "test"), "Use train or test for named cubes")
    names = {c[0]: c for c in HUES}
    for code, slot in ROWS:
        colors = tuple(names[c] for c in code)
        yield CubeTask(colors, colors[slot], seed=seed, group=split)


def grade(task, frames):
    """One pick. Require the named cube between the fingers for the final second."""
    from .judge import extract, validate
    from .program_score import held_above
    from .station import HZ

    shapes = validate(task.record(), frames)
    events, first, _, _ = extract(frames, shapes, lambda *_: None)
    target = task.target
    first_correct = first == target
    process = first_correct and all(
        e["object"] == target for e in events if e["event"] == "lift"
    )
    final = held_above(frames, len(frames) - 1, target, ticks=HZ + 1)
    failure = None
    if first is None:
        failure = "no_selection"
    elif not process:
        failure = "wrong_object"
    elif not final:
        failure = "not_held"
    return dict(
        episode_id=task.episode_id,
        first=first,
        first_correct=first_correct,
        process=process,
        final=final,
        strict=process and final,
        masked=final and not process,
        recovered=False,
        failure=failure,
        events=events,
    )
