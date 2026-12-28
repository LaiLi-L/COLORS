"""Build the exact physical task requested by each training-pool slot."""

from dataclasses import replace
from random import Random
from .protocol import require, AXES, label, order_split
from .program import TaskProgram, Selector, Relation, Step, place, order_edges, NEUTRAL
from .station import Item, PALETTE, seed_for
from .sequence import ROLES, four
from .contrast import quartet, check_query
from .recipes import COST


def build(row, attempt=0):
    require(type(attempt) is int and 0 <= attempt <= 8, "Invalid retry")
    pool = row["pool"]
    require(pool in COST and row["action_steps"] == COST[pool], "Bad pool or horizon")
    seed = row["seed"] if not attempt else seed_for("retry", row["seed"], attempt)
    require(type(row["fold"]) is int and row["fold"] in range(5), "Invalid fold")
    key = tuple(row["key"])
    app = seed_for("attributes", row["seed"])
    layout = Random(seed)
    attrs = Random(app)
    name = row["request_id"] + f"-r{attempt}"
    dark = pool in ("mixed_train_cells", "near_neighbors")
    if dark:
        require(
            len(key) == 3 and (label(key) - row["fold"]) % 5 in (2, 3, 4),
            "Forbidden mixed goal",
        )
        base = quartet(
            key,
            "near" if pool == "near_neighbors" else "mid",
            scope="mix",
            seed=row["seed"],
            group="train",
        )
        if attempt:
            from .eligibility import replant

            base = replant([base], attempt)[0]
        require(check_query(base) == base.target, "Unresolved mixed task")
        return replace(base, episode_id=name)
    (value,) = key
    names = ["obj0", "obj1", "obj2", "obj3"]
    layout.shuffle(names)
    slots = [
        (
            round(x + layout.uniform(-0.005, 0.005), 6),
            round(-0.116 + layout.uniform(-0.010, 0.010), 6),
        )
        for x in (-0.18, -0.06, 0.06, 0.18)
    ]
    layout.shuffle(slots)
    arena = "collector"
    if pool == "order_only":
        require(
            value in order_split()[0], "Held-out permutation in the order-only pool"
        )
        ref = four(value, scope="neutral-train", seed=seed, split="train")
        objects = tuple(replace(o, color="neutral", rgb=NEUTRAL) for o in ref.objects)
        nodes = tuple(
            Step(k, "STACK", Selector(shape=ROLES[k][1]), Relation("on", "pad" + k))
            for k in value
        )
        arena = "pads"
    else:
        relation = "collect"
        if pool == "color_only":
            require(value in AXES[0], "Unknown target hue")
            choices = [value, *attrs.sample([c for c in AXES[0] if c != value], 3)]
            specs = [(c, "cube") for c in choices]
            sel = Selector(color=value)
        elif pool == "shape_only":
            require(value in AXES[1], "Unknown target shape")
            choices = [value, *attrs.sample([s for s in AXES[1] if s != value], 3)]
            specs = [("neutral", s) for s in choices]
            sel = Selector(shape=value)
        else:
            require(pool in ("relation_only", "operation_only"), "Unknown atomic task")
            names = ["obj0"]
            specs = [("neutral", "cube")]
            sel = Selector()
            if pool == "relation_only":
                require(value in AXES[2], "Unknown destination")
                relation = value
            else:
                ops = {
                    "pick": "hold",
                    "place": "collect",
                    "stack": "on",
                    "insert": "inside",
                }
                require(value in ops, "Unknown operation")
                relation = ops[value]
            arena = "collector" if relation == "collect" else "station"
        nodes = (place("transfer", sel, relation),)
        objects = tuple(
            sorted(
                (
                    Item(n, c, s, PALETTE.get(c, NEUTRAL), xy)
                    for (c, s), n, xy in zip(specs, names, slots)
                ),
                key=lambda o: o.name,
            )
        )
    return TaskProgram(
        name, name, objects, nodes, order_edges(nodes), arena, pool, "train", seed, app
    )


def smoke():
    for i, (pool, key) in enumerate(
        [
            ("color_only", "blue"),
            ("shape_only", "triangular_prism"),
            ("relation_only", "back_right"),
            ("operation_only", "pick"),
            ("operation_only", "place"),
            ("operation_only", "stack"),
            ("operation_only", "insert"),
            ("order_only", "ABCD"),
            ("mixed_train_cells", ("red", "cube", "front")),
            ("near_neighbors", ("green", "cuboid", "on")),
        ]
    ):
        yield dict(
            pool=pool,
            key=(key,) if isinstance(key, str) else key,
            layout=0,
            seed=seed_for("smoke", i),
            fold=0,
            request_id=f"dev-{i}",
            action_steps=COST[pool],
        )
