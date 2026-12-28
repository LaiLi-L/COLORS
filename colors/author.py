"""Readable authoring format for single tasks. It never changes a frozen benchmark."""

from dataclasses import replace
from math import isfinite
from pathlib import Path
from random import Random
import json
from .protocol import require
from .program import (
    NEUTRAL,
    ObjectSpec,
    Relation,
    Selector,
    Step,
    TaskProgram,
    place,
    order_edges,
    restore_program,
)
from .recipes import read_yaml
from .station import PALETTE, HALF, seed_for, digest, canonical

FORMAT = "colors-program-v1"


def fields(obj, required, optional=()):
    require(
        isinstance(obj, dict)
        and set(required) <= set(obj) <= set(required) | set(optional),
        f"Expected {', '.join(required) or 'a selector'}. Optional fields are {', '.join(optional) or 'none'}",
    )


def finite(v):
    return type(v) in (float, int) and isfinite(v)


def material(hue, mix=0):
    require(isinstance(hue, str) and hue in (*PALETTE, "neutral"), "Unknown hue")
    require(finite(mix) and 0 <= mix <= 0.45, "White blend must be in [0, 0.45]")
    return tuple(round(c + (1 - c) * mix, 7) for c in PALETTE.get(hue, NEUTRAL))


def select(spec):
    fields(spec, (), ("color", "shape", "shade", "source"))
    require(
        all(isinstance(v, str) and v for v in spec.values()),
        "Use nonempty selector terms",
    )
    require("shape" not in spec or spec["shape"] in HALF, "Invalid shape selector")
    require(
        "color" not in spec or spec["color"] in (*PALETTE, "neutral"),
        "Invalid hue selector",
    )
    source = Relation(spec["source"], "marker") if "source" in spec else None
    return Selector(spec.get("color"), spec.get("shape"), spec.get("shade"), source)


def step(spec):
    fields(spec, ("id", "select", "goal"), ("anchor", "op"))
    k, goal = spec["id"], spec["goal"]
    require(
        all(
            isinstance(z, str) and z
            for z in (k, goal, spec.get("anchor", "auto"), spec.get("op", "auto"))
        ),
        "Invalid step label",
    )
    node = place(k, select(spec["select"]), goal)
    if "anchor" in spec:
        node = replace(node, goal=Relation(goal, spec["anchor"]))
    if "op" in spec:
        node = Step(node.id, spec["op"].upper(), node.selector, node.goal)
    return node


def compose(cfg):
    """Compile declarative objects, predicates, goals and temporal constraints."""
    fields(
        cfg,
        ("format", "name", "objects", "steps", "order"),
        ("arena", "seed", "before"),
    )
    require(
        cfg["format"] == FORMAT and isinstance(cfg["name"], str) and cfg["name"],
        "Invalid program header",
    )
    seed = cfg.get("seed", 43)
    arena = cfg.get("arena", "station")
    require(
        type(seed) is int and 0 <= seed < 2**63 and isinstance(arena, str),
        "Invalid seed or arena",
    )
    require(
        all(
            isinstance(cfg[k], list) and 1 <= len(cfg[k]) <= 4
            for k in ("objects", "steps")
        ),
        "Expected 1 to 4 objects and steps",
    )
    identities = [f"obj{i}" for i in range(len(cfg["objects"]))]
    Random(seed).shuffle(identities)
    objects = []
    for n, item in zip(identities, cfg["objects"]):
        fields(item, ("color", "shape", "xy"), ("mix",))
        xy = item["xy"]
        require(
            isinstance(xy, list) and len(xy) == 2 and all(finite(x) for x in xy),
            "Expected [x,y] in metres",
        )
        require(
            isinstance(item["shape"], str) and item["shape"] in HALF, "Invalid shape"
        )
        objects.append(
            ObjectSpec(
                n,
                item["color"],
                item["shape"],
                material(item["color"], item.get("mix", 0)),
                tuple(xy),
            )
        )
    nodes = tuple(step(s) for s in cfg["steps"])
    mode = cfg["order"]
    require(
        mode in ("SEQ", "ALL", "BEFORE") and ("before" in cfg) == (mode == "BEFORE"),
        "Use SEQ, ALL or BEFORE with explicit edges",
    )
    if mode == "BEFORE":
        edges = cfg["before"]
        require(
            isinstance(edges, list)
            and edges
            and all(
                isinstance(pair, list)
                and len(pair) == 2
                and all(isinstance(k, str) for k in pair)
                for pair in edges
            ),
            "Invalid before constraints",
        )
        before = tuple(map(tuple, edges))
    else:
        before = order_edges(nodes) if mode == "SEQ" else ()
    items = tuple(sorted(objects, key=lambda o: o.name))
    family = "authored-" + digest((arena, sorted(o.xy for o in items)))[:12]
    return TaskProgram(
        cfg["name"],
        family,
        items,
        nodes,
        before,
        arena,
        "custom",
        "diagnostic",
        seed,
        seed_for("author", seed),
    )


def load_program(path):
    path = Path(path)
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf8"))
        require(isinstance(data, dict), "Expected a program object")
        try:
            return restore_program(data)
        except (KeyError, TypeError, AttributeError) as error:
            raise ValueError("Invalid serialized program") from error
    return compose(read_yaml(path))


def write_program(task, path):
    path = Path(path)
    require(path.suffix.lower() == ".json", "Use a .json destination")
    path.parent.mkdir(parents=True, exist_ok=True)
    data = canonical(task.record()) + "\n"
    if path.exists():
        require(
            path.read_text(encoding="utf8") == data,
            "A different program already exists",
        )
    else:
        with path.open("x", encoding="utf8", newline="\n") as file:
            file.write(data)
    require(load_program(path) == task, "Program failed round-trip verification")
    return path
