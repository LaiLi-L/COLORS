"""P3 four independent transfers, same objects, same terminal structure, different DAGs."""

from dataclasses import asdict, dataclass
from random import Random
from math import dist
from .protocol import order_split, require
from .station import VERSION, Item, PALETTE, NOUN, seed_for
from .judge import (
    validate,
    extract,
    extents,
    STABLE_TICKS,
    MAX_DRIFT,
    motion_ok,
    PENETRATION,
)
from .scoring import touching

# Roles are semantic and fixed across all programs and folds.
ROLES = {
    "A": ("red", "cube"),
    "B": ("blue", "cylinder"),
    "C": ("yellow", "cuboid"),
    "D": ("green", "triangular_prism"),
}
PADS = {role: (x, 0.086, 0.026) for role, x in zip(ROLES, (-0.18, -0.06, 0.06, 0.18))}
PAD_HALF = 0.046
ORDINAL = {
    "A": "leftmost",
    "B": "second from the left",
    "C": "second from the right",
    "D": "rightmost",
}


def parity(order):
    require(sorted(order) == list(ROLES), "Loop or missing role in permutation")
    return sum(x > y for i, x in enumerate(order) for y in order[i + 1 :]) % 2


def partner(order):
    return order[1] + order[0] + order[2:]


def clause(role):
    c, s = ROLES[role]
    loc = ORDINAL[role]
    anchor = f"{loc} pad" if role in "AD" else f"pad {loc}"
    return f"put the {c} {NOUN[s]} on the {anchor}"


def language(order, template):
    a, b, c, d = [clause(k) for k in order]
    if template == "direct":
        return f"First {a}, then {b}, then {c}, and finally {d}."
    if template == "reversed-mention":
        return f"Before you {b}, {a}. Next {c}, and last {d}."
    if template == "all":
        return "In any order, " + ", ".join((a, b, c, d)) + "."
    if template == "partial":
        return f"Complete all four tasks. {a.capitalize()} before you {c}. {b.capitalize()} before you {d}."
    raise ValueError("Unknown template")


def edges(order, template):
    if template == "all":
        return ()
    if template == "partial":
        return ((order[0], order[2]), (order[1], order[3]))
    return tuple(zip(order, order[1:]))


def check_graph(nodes, before):
    nodes = set(nodes)
    require(
        all(a in nodes and b in nodes and a != b for a, b in before), "Bad dependency"
    )
    pending = {n: {a for a, b in before if b == n} for n in nodes}
    while pending:
        ready = {n for n, parents in pending.items() if not parents}
        require(ready, "Dependency cycle")
        pending = {k: v - ready for k, v in pending.items() if k not in ready}


@dataclass(frozen=True)
class Sequence:
    objects: tuple
    bindings: tuple
    order: str
    family: str
    template: str = "direct"
    split: str = "diagnostic"
    protocol: str = VERSION

    @property
    def episode_id(self):
        return f"{self.family}-{self.template}-{self.order}"

    @property
    def steps(self):
        return tuple((dict(self.bindings)[k], "on", "pad" + k) for k in self.order)

    @property
    def language(self):
        return language(self.order, self.template)

    def record(self):
        return {
            **asdict(self),
            "episode_id": self.episode_id,
            "suite": "sequence-0.1",
            "steps": self.steps,
            "target": self.steps[0][0],
            "before": edges(self.order, self.template),
            "language": self.language,
            "pair_id": self.family + "-" + min(self.order, partner(self.order)),
        }

    def item(self, name):
        return next(o for o in self.objects if o.name == name)

    def make_env(self):
        from .physics import SequenceWorld

        return SequenceWorld(self)


def four(
    order, *, seed=43, scope="sequence", layout=0, template="direct", split="diagnostic"
):
    parity(order)
    key = seed_for("sequence-0.1", seed, scope, layout)
    rng = Random(key)
    xs = [-0.18, -0.06, 0.06, 0.18]
    ids = ["obj0", "obj1", "obj2", "obj3"]
    rng.shuffle(xs)
    rng.shuffle(ids)
    items = []
    for (c, s), x, n in zip(ROLES.values(), xs, ids):
        items.append(
            Item(
                n,
                c,
                s,
                PALETTE[c],
                (
                    round(x + rng.uniform(-0.005, 0.005), 6),
                    round(-0.116 + rng.uniform(-0.01, 0.01), 6),
                ),
            )
        )
    return Sequence(
        tuple(sorted(items, key=lambda o: o.name)),
        tuple(zip(ROLES, ids)),
        order,
        f"{scope}-{key:012x}",
        template,
        split,
    )


def orders(
    fold=0, scope="sequence", layout=0, template="direct", seed=43, partition="eval"
):
    require(fold in (0, 1), "Parity fold must be 0 or 1")
    require(partition in ("train", "val", "eval"), "Unknown P3 partition")
    require(
        template in ("direct", "reversed-mention"), "Parity requires strict ordering"
    )
    groups = order_split()
    todo = (
        [
            (p, "id" if bit == fold else "test")
            for bit, group in enumerate(groups)
            for p in group
        ]
        if partition == "eval"
        else [(p, partition) for p in groups[fold]]
    )
    Random(seed_for(scope, layout, fold, partition, template)).shuffle(todo)
    for order, split in todo:
        yield four(
            order,
            seed=seed,
            scope=scope + "-" + partition,
            layout=layout,
            template=template,
            split=split,
        )


def on_pad(f, name, shape):
    if any("gripper" in contact for contact in touching(f, name)):
        return None
    x, y, z = f["objects"][name]
    a, b, h = extents(shape, f["quat"][name])
    for role, (px, py, pz) in PADS.items():
        pad = "pad" + role
        if (
            any(base == pad and held == name for base, held in f["supports"])
            and abs(z - h - pz) < PENETRATION
            and max(abs(x - px) + a, abs(y - py) + b) < PAD_HALF - 0.001
        ):
            return pad
    return None


def stable_pad(frames, i, name, shape):
    if i < STABLE_TICKS:
        return None
    pad = on_pad(frames[i], name, shape)
    if not pad:
        return None
    win = frames[i - STABLE_TICKS : i + 1]
    if all(
        motion_ok(f, name)
        and dist(f["objects"][name], win[0]["objects"][name]) <= MAX_DRIFT
        and on_pad(f, name, shape) == pad
        for f in win
    ):
        return pad
    return None


def ordered_progress(events, binding, before):
    """Check prerequisite completion on an earlier tick, never erase an early violation."""
    check_graph(binding, before)
    by_name = {name: role for role, name in binding.items()}
    require(len(by_name) == len(binding), "Aliased objects")
    done = {}
    valid = set()
    first_error = None
    prefix = 0
    for ev in events:
        if ev["event"] != "stable_place":
            continue
        role = by_name[ev["object"]]
        if role in done or ev["relation"] != "pad" + role:
            continue
        tick = ev["frame"]
        missing = [
            a for a, b in before if b == role and (a not in valid or done[a] >= tick)
        ]
        if missing and first_error is None:
            first_error = {"frame": tick, "role": role, "missing": missing}
        if not missing:
            valid.add(role)
        if not first_error:
            prefix += 1
        done[role] = tick
    return dict(
        done="".join(done),
        first_error=first_error,
        prefix=prefix / len(binding),
        valid_fraction=len(valid) / len(binding),
        process=len(valid) == len(binding) and first_error is None,
    )


def grade_sequence(task, frames):
    shapes = validate(task, frames)
    binding = dict(task["bindings"])
    require(
        set(binding) == set(ROLES) and set(binding.values()) == set(shapes),
        "Bad role map",
    )
    for o in task["objects"]:
        key = next(k for k, n in binding.items() if n == o["name"])
        require((o["color"], o["shape"]) == ROLES[key], "Role relabelling")
        require(on_pad(frames[0], o["name"], o["shape"]) is None, "Already on a pad")
    require(
        [list(e) for e in edges(task["order"], task["template"])]
        == [list(e) for e in task["before"]],
        "Inconsistent DAG",
    )
    events, first, _, _ = extract(frames, shapes, stable_pad)
    progress = ordered_progress(events, binding, task["before"])
    final = all(
        stable_pad(frames, len(frames) - 1, n, shapes[n]) == "pad" + role
        for role, n in binding.items()
    )
    process = progress["process"]
    eligible = {
        n for role, n in binding.items() if all(b != role for a, b in task["before"])
    }
    lifts = [e["object"] for e in events if e["event"] == "lift"]
    return dict(
        episode_id=task["episode_id"],
        first=first,
        first_correct=first in eligible,
        final=final,
        strict=process and final,
        masked=final and not process,
        lifts=lifts,
        events=events,
        **progress,
    )
