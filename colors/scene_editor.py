"""Portable, editable tabletop scenes compiled to the existing program evaluator.

A draft names the suite that supplied its work surface. Its object table and
ordered steps are self-contained. Nothing here writes to a benchmark registry.
"""

from dataclasses import dataclass
from math import isfinite

from . import station
from .catalog import list_suites
from .contrast import tint
from .cubes import SUITE as CUBES
from .program import FIXTURES, Relation, Selector, Step, TaskProgram, order_edges, place
from .props import color8, fixture_layout, model_specs
from .protocol import require
from .sequence import PADS
from .task_config import VERSION

KEYS = {
    "version",
    "kind",
    "suite",
    "colors",
    "shapes",
    "tones",
    "positions_mm",
    "steps",
    "wording",
}
TONES = ("base", "near", "mid", "far")
LIMITS = ((-250, 250), (-160, 160))
SURFACES = {"station": "colors_pairs", "pads": "colors_length"}
MAX_ITEMS = 5


def _material(hue, tone):
    return station.PALETTE[hue] if tone == "base" else tint(hue, tone)


def _tone(o):
    for name in TONES:
        if color8(o.rgb) == color8(_material(o.color, name)):
            return name
    raise ValueError("Object finish is outside the Studio palette")


def _goal_name(rel, anchor):
    return anchor if anchor.startswith(("pad", "obj")) else rel


def draft(suite, task):
    """Return editable fields, ordered by object ID. Coordinates are in mm."""
    items = sorted(task.objects, key=lambda o: o.name)
    index = {o.name: i for i, o in enumerate(items)}
    require(
        list(index) == [f"obj{i}" for i in range(len(items))],
        "Invalid source object names",
    )
    return dict(
        version=VERSION,
        kind="scene",
        suite=suite,
        wording=getattr(task, "template", "direct")
        if suite == "colors_order_language"
        else "direct",
        colors=[o.color for o in items],
        shapes=[o.shape for o in items],
        tones=[_tone(o) for o in items],
        positions_mm=[[round(x * 1000, 3) for x in o.xy] for o in items],
        steps=[
            [index[obj], _goal_name(rel, anchor)] for obj, rel, anchor in task.steps
        ],
    )


def surface(suite):
    require(
        type(suite) is str and suite != CUBES and suite in list_suites(series="all"),
        "Choose a station or pad suite",
    )
    return "pads" if suite in ("colors_order_language", "colors_length") else "station"


def _object(i, color, shape, tone, point):
    require(
        type(color) is str
        and color in station.PALETTE
        and type(shape) is str
        and shape in station.HALF
        and type(tone) is str
        and tone in TONES,
        "Choose a listed color, shape and finish",
    )
    require(
        type(point) is list
        and len(point) == 2
        and all(
            type(x) in (float, int)
            and low <= x <= high
            and isfinite(x)
            and x == round(x, 3)
            for x, (low, high) in zip(point, LIMITS, strict=True)
        ),
        "Use tabletop coordinates in mm, with up to three decimal places",
    )
    return station.Item(
        f"obj{i}",
        color,
        shape,
        _material(color, tone),
        tuple(x / 1000 if x else 0.0 for x in point),
    )


def _selector(items, slot):
    obj = items[slot]
    matching = [o for o in items if (o.color, o.shape) == (obj.color, obj.shape)]
    if len(matching) == 1:
        return Selector(obj.color, obj.shape)
    require(
        len(matching) == 2 and matching[0].rgb != matching[1].rgb,
        "Use a distinct shape, color or shade so the instruction selects one object",
    )
    shade = "darker" if obj.rgb == min(o.rgb for o in matching) else "lighter"
    return Selector(obj.color, obj.shape, shade)


@dataclass(frozen=True)
class SceneTask(TaskProgram):
    """An editable program whose wording follows the source task family."""

    source_suite: str = ""
    wording: str = "direct"

    def __post_init__(self):
        super().__post_init__()
        require(
            self.scope == "studio"
            and self.group == "diagnostic"
            and self.arena == surface(self.source_suite),
            "Invalid custom work surface",
        )
        require(
            self.wording == "direct"
            or (
                self.wording == "reversed-mention"
                and self.source_suite == "colors_order_language"
                and len(self.nodes) == 4
            ),
            "Reverse mention needs a four-step order task",
        )

    def clause(self, key):
        node = self.node(key)
        if node.goal.anchor == "platform":
            return f"place {node.selector.describe()} {node.goal.describe()}"
        if (
            self.source_suite == "colors_order_language"
            and node.goal.anchor in FIXTURES["pads"]
        ):
            return f"put {node.selector.describe()} {node.goal.describe()}"
        return super().clause(key)

    @property
    def language(self):
        if self.source_suite == "colors_order_language" and len(self.order) == 4:
            a, b, c, d = map(self.clause, self.order)
            if self.wording == "reversed-mention":
                return f"Before you {b}, {a}. Next {c}, and last {d}."
            return f"First {a}, then {b}, then {c}, and finally {d}."
        if self.source_suite == "colors_twins" and len(self.nodes) == 2:
            first, last = map(self.node, self.order)
            if last.goal.anchor == first.id:
                noun = station.NOUN[first.selector.shape]
                return (
                    f"Move {first.selector.describe()} {first.goal.describe()}, "
                    f"then stack {last.selector.describe()} on that {noun}."
                )
        return super().language


def compile_scene(config):
    """Validate a custom scene, deriving all selectors, IDs and instructions."""
    require(
        type(config) is dict
        and set(config) == KEYS
        and config["kind"] == "scene"
        and config["version"] == VERSION,
        "Invalid Studio scene fields",
    )
    arena = surface(config["suite"])
    arrays = [config[key] for key in ("colors", "shapes", "tones", "positions_mm")]
    require(
        all(type(a) is list for a in arrays)
        and 1 <= len(arrays[0]) <= MAX_ITEMS
        and all(len(a) == len(arrays[0]) for a in arrays),
        "Use one to five objects with matching appearance and coordinate lists",
    )
    items = tuple(
        _object(i, *values) for i, values in enumerate(zip(*arrays, strict=True))
    )
    plan = config["steps"]
    require(
        type(plan) is list and 1 <= len(plan) <= len(items),
        "Choose a nonempty list of steps",
    )
    goals = (
        (*station.RELATIONS, "hold")
        if arena == "station"
        else (*FIXTURES["pads"], "hold")
    )
    nodes = []
    supports = {}
    for entry in plan:
        require(
            type(entry) is list and len(entry) == 2, "Use [object index, destination]"
        )
        slot, goal = entry
        require(
            type(slot) is int and 0 <= slot < len(items) and type(goal) is str,
            "Invalid object index or destination",
        )
        key = f"step{len(nodes)}"
        selector = _selector(items, slot)
        if goal in supports or goal in FIXTURES["pads"]:
            require(
                goal in supports or goal in goals,
                "Choose a destination on this work surface",
            )
            node = Step(
                key, "STACK", selector, Relation("on", supports.get(goal, goal))
            )
        else:
            require(
                goal in goals,
                "Choose a destination on this work surface or an earlier support",
            )
            node = place(key, selector, goal)
        nodes.append(node)
        supports[items[slot].name] = key
    nodes = tuple(nodes)
    # Equal physical starts share a family even across template suites.
    scene_id = station.digest(
        [arena, [(o.color, o.shape, o.rgb, o.xy) for o in items]]
    )[:24]
    require(type(config["wording"]) is str, "Choose a wording template")
    task_id = station.digest([scene_id, plan, config["suite"], config["wording"]])[:24]
    return SceneTask(
        "custom-" + task_id,
        "scene-" + scene_id,
        items,
        nodes,
        order_edges(nodes),
        arena=arena,
        scope="studio",
        group="diagnostic",
        source_suite=config["suite"],
        wording=config["wording"],
    )


def browser_rules():
    """Use the simulator's names, geometry and discrete shades in offline exports."""
    specs = model_specs()
    fixtures = {}
    for name, suite in SURFACES.items():
        fixtures[name] = [
            [*[round(1000 * x, 3) for x in xy], *specs[k]["size_mm"][:2]]
            for k, xy in fixture_layout(suite)
        ]
    goals = {}
    for kind in (*station.RELATIONS, "hold"):
        op = place("step", Selector(), kind)
        goals[kind] = op.goal.describe()
    for loc in PADS:
        key = "pad" + loc
        goals[key] = Relation("on", key).describe()
    return dict(
        limits=LIMITS,
        max_items=MAX_ITEMS,
        tones={
            k: {tone: color8(_material(k, tone)) for tone in TONES}
            for k in station.PALETTE
        },
        nouns=station.NOUN,
        dimensions={
            k: [round(2000 * v) for v in half] for k, half in station.HALF.items()
        },
        goals=goals,
        fixtures=fixtures,
        pads=list(FIXTURES["pads"]),
        station=list(station.RELATIONS),
        centers={
            **{
                # Platform math libraries can differ by an ulp in sin/cos.
                # Keep the exported geometry stable well below the 0.001 mm grid.
                g: [round(1000 * x, 9) for x in station.destination(g)[:2]]
                for g in station.RELATIONS
            },
            **{
                "pad" + k: [round(1000 * x, 9) for x in xyz[:2]]
                for k, xyz in PADS.items()
            },
        },
    )
