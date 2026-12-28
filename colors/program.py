"""A typed, initial-state-bound language for physically executable task programs.

The older frozen packs keep their byte-for-byte manifests. New programs derive
object bindings, instructions, execution order and goals from the same steps.
This module deliberately depends only on the standard library and pure specs.
"""

from dataclasses import asdict, dataclass
from math import atan2, cos, sin, hypot, pi, isfinite, dist
from itertools import combinations
from .protocol import require
from .station import (
    AXES,
    ANGLE,
    HALF,
    PAD,
    PAD_HALF,
    BIN,
    INNER,
    WALL,
    MARKER,
    NOUN,
    VERSION,
    Item,
    phrase,
    destination,
    canonical,
)
from .sequence import PADS, ORDINAL, check_graph, PAD_HALF as SMALL_PAD_HALF

ObjectSpec = Item


@dataclass(frozen=True)
class BoxFoil(Item):
    """Inactive rectangular distractor, with fixed width and height in the station."""

    aspect: float

    def __post_init__(self):
        require(
            self.shape == "cuboid"
            and type(self.aspect) in (int, float)
            and 1.20 <= self.aspect <= 1.60,
            "Box foil aspect must be between 1.20 and 1.60",
        )


DROP_XY = (0.0, 0.095)
DROP_HALF = 0.066
NEUTRAL = (0.38, 0.39, 0.40)
FIXTURES = {
    "station": ("marker", "platform", "tray"),
    "collector": ("collection",),
    "pads": tuple("pad" + k for k in PADS),
}
PUBLIC_NAME = {"neutral": "grey"}


def local_sector(point, reference, margin=0.025):
    dx, dy = point[0] - reference[0], point[1] - reference[1]
    if hypot(dx, dy) < 0.05:
        return None
    theta = atan2(dy, dx)
    for label, azimuth in ANGLE.items():
        if abs(atan2(sin(theta - azimuth), cos(theta - azimuth))) < pi / 8 - margin:
            return label
    return None


@dataclass(frozen=True)
class Relation:
    kind: str
    anchor: str

    def describe(self):
        if self.kind == "collect":
            return "in the marked collection area"
        if self.kind == "hold":
            return "above the table"
        if self.kind == "on" and self.anchor in FIXTURES["pads"]:
            role = self.anchor[-1]
            loc = ORDINAL[role]
            return f"on the {loc} pad" if role in "AD" else f"on the pad {loc}"
        return phrase(self.kind)


@dataclass(frozen=True)
class Selector:
    color: str | None = None
    shape: str | None = None
    shade: str | None = None
    source_relation: Relation | None = None

    def describe(self):
        color = PUBLIC_NAME.get(self.color, self.color)
        parts = [self.shade, color, NOUN[self.shape] if self.shape else "object"]
        desc = "the " + " ".join(p for p in parts if p)
        if self.source_relation:
            desc += " (initially " + self.source_relation.describe() + ")"
        return desc

    def resolve(self, objects):
        matches = [
            o
            for o in objects
            if (not self.color or o.color == self.color)
            and (not self.shape or o.shape == self.shape)
        ]
        if self.source_relation:
            r = self.source_relation
            require(
                r.anchor == "marker" and r.kind in ANGLE,
                "Only planar marker source relations are supported",
            )
            matches = [o for o in matches if local_sector(o.xy, MARKER) == r.kind]
        if self.shade:
            require(
                self.shade in ("darker", "lighter") and len(matches) == 2,
                "Comparative requires exactly two candidates",
            )
            dark, light = sorted(matches, key=lambda o: sum(o.rgb))
            require(
                dark.color == light.color
                and all(a < b for a, b in zip(dark.rgb, light.rgb)),
                "No unambiguous within-hue ordering",
            )
            matches = [dark if self.shade == "darker" else light]
        require(len(matches) == 1, "Selector must identify one initial object")
        return matches[0].name


@dataclass(frozen=True)
class Step:
    id: str
    op: str
    selector: Selector
    goal: Relation


def place(identifier, selector, rel):
    anchor = {
        "on": "platform",
        "inside": "tray",
        "collect": "collection",
        "hold": "hand",
    }.get(rel, "marker")
    op = {"on": "STACK", "inside": "INSERT_IN", "hold": "PICK"}.get(rel, "PLACE_REL")
    return Step(identifier, op, selector, Relation(rel, anchor))


def order_edges(steps):
    return tuple((a.id, b.id) for a, b in zip(steps, steps[1:]))


def stable_order(ids, before):
    """Lexical order is irrelevant. Break topological ties by declaration order."""
    check_graph(ids, before)
    result = []
    while len(result) < len(ids):
        ready = [
            k
            for k in ids
            if k not in result and all(a in result for a, b in before if b == k)
        ]
        require(ready, "Dependency cycle")
        result.append(ready[0])
    return tuple(result)


def closure(before):
    reach = set(before)
    while True:
        expanded = reach | {(a, d) for a, b in reach for c, d in reach if b == c}
        if expanded == reach:
            return reach
        reach = expanded


@dataclass(frozen=True)
class TaskProgram:
    episode_id: str
    family: str
    objects: tuple[ObjectSpec, ...]
    nodes: tuple[Step, ...]
    before: tuple[tuple[str, str], ...] = ()
    arena: str = "station"
    scope: str = "custom"
    group: str = "diagnostic"
    layout_seed: int = 43
    appearance_seed: int = 43
    protocol: str = VERSION

    def __post_init__(self):
        require(
            self.arena in FIXTURES and self.protocol == VERSION,
            "Unknown arena or protocol",
        )
        limit = 5 if self.scope == "studio" else 4
        require(
            0 < len(self.nodes) <= len(self.objects) <= limit,
            f"Use 1 to {limit} distinct movable objects",
        )
        ids = [s.id for s in self.nodes]
        require(
            len(set(ids)) == len(ids)
            and all(isinstance(k, str) and k.isidentifier() for k in ids),
            "Bad or duplicate step ID",
        )
        require(
            not set(ids).intersection(
                ["hand", *(k for v in FIXTURES.values() for k in v)]
            ),
            "Reserved fixture ID",
        )
        require(len(set(self.before)) == len(self.before), "Duplicate dependency")
        require(
            all(
                isinstance(k, str)
                and k
                and k.isascii()
                and all(c.isalnum() or c in "-_" for c in k)
                for k in (self.episode_id, self.family)
            ),
            "Invalid program identifier",
        )
        for o in self.objects:
            require(
                o.shape in HALF
                and o.color in (*AXES[0], "neutral")
                and len(o.rgb) == 3
                and all(isfinite(v) and 0 <= v <= 1 for v in o.rgb),
                "Invalid appearance",
            )
            require(
                len(o.xy) == 2 and abs(o.xy[0]) <= 0.25 and -0.17 <= o.xy[1] <= 0.2,
                "Outside the station workspace",
            )
            fixtures = {
                "station": (
                    (MARKER, 0.023, 0.023),
                    (PAD, PAD_HALF, PAD_HALF),
                    (BIN, INNER[0] + WALL, INNER[1] + WALL),
                ),
                "pads": tuple(
                    (xy[:2], SMALL_PAD_HALF, SMALL_PAD_HALF) for xy in PADS.values()
                ),
                "collector": (),
            }[self.arena]
            hx, hy, _ = HALF[o.shape]
            for (x, y), rx, ry in fixtures:
                require(
                    abs(o.xy[0] - x) >= hx + rx + 0.001
                    or abs(o.xy[1] - y) >= hy + ry + 0.001,
                    "Initial object intersects a station fixture",
                )
        require(
            {o.name for o in self.objects}
            == {f"obj{i}" for i in range(len(self.objects))},
            "Bad object identity",
        )
        for a, b in combinations(self.objects, 2):
            require(dist(a.xy, b.xy) >= 0.089, "Insufficient initial gripper clearance")
        check_graph(ids, self.before)
        binding = self.bindings
        require(
            all(
                o.name not in binding.values()
                for o in self.objects
                if isinstance(o, BoxFoil)
            ),
            "A variable-size foil cannot be moved",
        )
        require(
            len(set(binding.values())) == len(binding),
            "Two final goals move the same object",
        )
        reach = closure(self.before)
        coords = []
        for step in self.nodes:
            r = step.goal
            n = binding[step.id]
            shape = self.item(n).shape
            if step.selector.source_relation:
                require(self.arena == "station", "Source marker is absent")
            if r.kind == "hold":
                require(
                    r.anchor == "hand" and step.op == "PICK", "Invalid pick predicate"
                )
                require(
                    all(k == step.id or (k, step.id) in reach for k in ids),
                    "A terminal pick must be last",
                )
                continue
            if r.anchor in ids:
                require(
                    r.kind == "on"
                    and step.op == "STACK"
                    and (r.anchor, step.id) in reach,
                    "Stack requires completed support",
                )
                anchor = self.item(binding[r.anchor])
                require(anchor.shape in ("cube", "cuboid"), "Unstable stack base")
                require(
                    self.node(r.anchor).goal.kind != "hold",
                    "Cannot stack on a held object",
                )
                require(
                    self.node(r.anchor).goal.kind != "inside",
                    "Cannot build above a tray insert",
                )
                require(
                    sum(s.goal.anchor == r.anchor for s in self.nodes) == 1,
                    "Conflicting stack goals",
                )
                require(
                    shape not in ("sphere", "triangular_prism")
                    and HALF[shape][1] <= HALF[anchor.shape][1],
                    "Unsupported overhang or nonplanar stack",
                )
                continue
            require(r.anchor in FIXTURES[self.arena], "Missing goal anchor")
            if r.anchor == "marker":
                require(
                    r.kind in ANGLE and step.op in ("PLACE_REL", "ALIGN"),
                    "Invalid planar goal",
                )
                if step.op == "ALIGN":
                    require(shape == "cuboid", "Alignment requires an elongated block")
                xyz = destination(r.kind)
            elif r.anchor in FIXTURES["pads"]:
                require(r.kind == "on" and step.op == "STACK", "Invalid pad goal")
                xyz = PADS[r.anchor[-1]]
            elif r.anchor == "collection":
                require(
                    r.kind == "collect" and step.op == "PLACE_REL", "Invalid collection"
                )
                xyz = (*DROP_XY, 0.0)
            else:
                require(
                    (r.kind, r.anchor, step.op)
                    in (("on", "platform", "STACK"), ("inside", "tray", "INSERT_IN")),
                    "Inconsistent relation or operation",
                )
                xyz = destination(r.kind)
            for xy in coords:
                require(dist(xy, xyz[:2]) >= 0.09, "Conflicting goal regions")
            coords.append(xyz[:2])
            require(
                all(dist(o.xy, xyz[:2]) >= 0.075 for o in self.objects),
                "Blocked or pre-satisfied goal",
            )

    @property
    def bindings(self):
        return {s.id: s.selector.resolve(self.objects) for s in self.nodes}

    def item(self, name):
        return next(o for o in self.objects if o.name == name)

    def node(self, key):
        return next(s for s in self.nodes if s.id == key)

    @property
    def order(self):
        return stable_order([s.id for s in self.nodes], self.before)

    @property
    def steps(self):
        bindings = self.bindings
        return tuple(
            (
                bindings[key],
                self.node(key).goal.kind,
                bindings.get(self.node(key).goal.anchor, self.node(key).goal.anchor),
            )
            for key in self.order
        )

    @property
    def target(self):
        return self.steps[0][0]

    def clause(self, key):
        s = self.node(key)
        verb = {
            "PICK": "lift and hold",
            "STACK": "stack",
            "INSERT_IN": "place",
            "ALIGN": "place",
            "PLACE_REL": "place",
        }[s.op]
        if s.goal.anchor in self.bindings:
            obj = self.node(s.goal.anchor).selector.describe()
            dest = f"on {obj}"
        else:
            dest = s.goal.describe()
        extra = ", with the long side pointing away from you" if s.op == "ALIGN" else ""
        return f"{verb} {s.selector.describe()} {dest}{extra}"

    @property
    def language(self):
        order = self.order
        clauses = [self.clause(k) for k in order]
        if len(clauses) == 1:
            return clauses[0].capitalize() + "."
        if not self.before:
            return "In any order, " + " and ".join(clauses) + "."
        if len(closure(self.before)) == len(order) * (len(order) - 1) // 2:
            return "First " + ", then ".join(clauses) + "."
        return (
            "Complete these actions in any order subject to the constraints. "
            + ". ".join(c.capitalize() for c in clauses)
            + ". "
            + " ".join(
                f"Before you {self.clause(b)}, {self.clause(a)}."
                for a, b in self.before
            )
        )

    def record(self):
        return {
            **asdict(self),
            "suite": "program-0.1",
            "steps": self.steps,
            "target": self.target,
            "language": self.language,
            "bindings": self.bindings,
        }

    def make_env(self):
        from .physics import ProgramWorld

        return ProgramWorld(self)


def restore_program(row):
    data = dict(row)
    for k in ("suite", "target", "language", "steps", "bindings"):
        data.pop(k)

    def item(o):
        args = o["name"], o["color"], o["shape"], tuple(o["rgb"]), tuple(o["xy"])
        return BoxFoil(*args, o["aspect"]) if "aspect" in o else Item(*args)

    data["objects"] = tuple(item(o) for o in data["objects"])
    steps = []
    for s in data["nodes"]:
        sel = dict(s["selector"])
        if sel["source_relation"]:
            sel["source_relation"] = Relation(**sel["source_relation"])
        steps.append(Step(s["id"], s["op"], Selector(**sel), Relation(**s["goal"])))
    data["nodes"] = tuple(steps)
    data["before"] = tuple(map(tuple, data["before"]))
    if data.get("scope") == "studio":
        from .scene_editor import SceneTask

        task = SceneTask(**data)
    else:
        task = TaskProgram(**data)
    require(
        canonical(row) == canonical(task.record()),
        "Altered program, derived language or steps",
    )
    return task
