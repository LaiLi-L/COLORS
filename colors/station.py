"""Core station specification. The public observation never exposes this module's answers."""

from dataclasses import asdict, dataclass
from math import pi, cos, sin
from itertools import product
from hashlib import sha256
from random import Random
import json

from .protocol import AXES, label

VERSION = "station-0.2"
COLORS, SHAPES, RELATIONS = AXES
# Observer right / away from observer / up. All dimensions in metres.
MARKER = (0.0, 0.065)
PAD = (-0.214, 0.077)
BIN = (0.218, 0.077)
RADIUS = 0.089
PAD_HALF = 0.045
PAD_TOP = 0.027
FLOOR = 0.006
RIM = 0.061
INNER = (0.064, 0.055)
WALL = 0.006
ANGLE = dict(
    right=0,
    back_right=pi / 4,
    behind=pi * 0.5,
    back_left=pi * 0.75,
    left=pi,
    front_left=-pi * 0.75,
    front=-pi * 0.5,
    front_right=-pi / 4,
)
# Half extents in observer coordinates; triangular prism's origin is its bounding box center.
HALF = dict(
    cube=(0.020, 0.020, 0.020),
    cuboid=(0.020, 0.032, 0.020),
    cylinder=(0.020, 0.020, 0.020),
    sphere=(0.021, 0.021, 0.021),
    triangular_prism=(0.020, 0.028, 0.022),
)
PALETTE = dict(
    red=(0.62, 0.052, 0.064),
    orange=(0.78, 0.31, 0.038),
    yellow=(0.78, 0.65, 0.045),
    green=(0.058, 0.49, 0.206),
    blue=(0.055, 0.252, 0.68),
    purple=(0.424, 0.104, 0.602),
)
NOUN = dict(
    cube="cube",
    cuboid="rectangular block",
    cylinder="cylinder",
    sphere="sphere",
    triangular_prism="triangular prism",
)
PHRASE = dict(
    left="to the left of",
    right="to the right of",
    front="in front of",
    behind="behind",
    front_left="in front and to the left of",
    front_right="in front and to the right of",
    back_left="behind and to the left of",
    back_right="behind and to the right of",
)
LEVELS = ("far", "mid", "near")
BLENDS = {
    "red": [0.24, 0.14, 0.07],
    "orange": [0.28, 0.14, 0.09],
    "yellow": [0.37, 0.24, 0.14],
    "green": [0.32, 0.2, 0.09],
    "blue": [0.2, 0.11, 0.05],
    "purple": [0.28, 0.14, 0.09],
}
HZ = 20
HORIZON = 200


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(x):
    return sha256(canonical(x).encode()).hexdigest()


def seed_for(*parts):
    return int(digest(parts)[:12], 16)


def destination(relation):
    if relation == "on":
        return (*PAD, PAD_TOP)
    if relation == "inside":
        return (*BIN, FLOOR)
    a = ANGLE[relation]
    return (MARKER[0] + RADIUS * cos(a), MARKER[1] + RADIUS * sin(a), 0.0)


def phrase(relation):
    if relation == "on":
        return "on the raised platform"
    if relation == "inside":
        return "inside the open tray"
    return PHRASE[relation] + " the center marker"


@dataclass(frozen=True)
class Item:
    name: str
    color: str
    shape: str
    rgb: tuple
    xy: tuple


@dataclass(frozen=True)
class Episode:
    episode_id: str
    family: str
    cell: tuple
    level: str
    objects: tuple
    target: str
    distractor: str
    layout_seed: int
    appearance_seed: int
    scope: str
    protocol: str = VERSION

    def item(self, name):
        return next(x for x in self.objects if x.name == name)

    @property
    def steps(self):
        r = self.cell[2]
        return (
            (self.target, r, {"on": "platform", "inside": "tray"}.get(r, "marker")),
        )

    @property
    def language(self):
        color, shape, rel = self.cell
        return f"Place the darker {color} {NOUN[shape]} {phrase(rel)}."

    def record(self):
        return {**asdict(self), "language": self.language, "steps": self.steps}

    def make_env(self):
        from .physics import StationWorld

        return StationWorld(self)


def episode(cell, level="mid", *, layout=0, scope="pilot", seed=43, blend=None):
    color, shape, relation = cell
    if color not in COLORS or shape not in SHAPES or relation not in RELATIONS:
        raise ValueError("Invalid task key")
    if level not in LEVELS:
        raise ValueError("Unknown level")
    if blend is None:
        blend = BLENDS[color][LEVELS.index(level)]
    if not 0 < blend < 1:
        raise ValueError("Invalid appearance")
    key = seed_for(VERSION, scope, seed, cell, layout)
    family = f"{scope}-{key:012x}"
    app = seed_for("appearance", key)
    rng = Random(key)
    slots = [
        (
            round(x + rng.uniform(-0.008, 0.008), 6),
            round(-0.120 + rng.uniform(-0.009, 0.009), 6),
        )
        for x in (-0.147, 0.0, 0.147)
    ]
    rng.shuffle(slots)
    names = ["obj0", "obj1", "obj2"]
    rng.shuffle(names)
    base = PALETTE[color]
    lighter = tuple(round(c + (1 - c) * blend, 7) for c in base)
    other = Random(app).choice([s for s in SHAPES if s != shape])
    objs = tuple(
        sorted(
            (
                Item(n, color, s, rgb, xy)
                for n, xy, (s, rgb) in zip(
                    names, slots, ((shape, base), (shape, lighter), (other, base))
                )
            ),
            key=lambda x: x.name,
        )
    )
    return Episode(
        f"{family}-{level}",
        family,
        tuple(cell),
        level,
        objs,
        *names[:2],
        key,
        app,
        scope,
    )


def suite_tasks(scope="pilot", fold=0, layouts=1, levels=("mid",), seed=43):
    for cell in product(*AXES):
        if scope == "eval" and (label(cell) - fold) % 5 not in (0, 2):
            continue
        for layout in range(layouts):
            for level in levels:
                yield episode(cell, level, scope=scope, layout=layout, seed=seed)
