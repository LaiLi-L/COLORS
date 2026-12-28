"""Balanced four-way counterfactual tasks on the station-0.2 backend.

A selection block repeats one scene with all four legal target instructions.
Near-neighbour sweeps are separate and keep the designated target fixed.
"""

from dataclasses import dataclass, replace
from itertools import product
from random import Random
from .station import (
    Episode,
    Item,
    VERSION,
    PALETTE,
    BLENDS,
    LEVELS,
    SHAPES,
    COLORS,
    NOUN,
    RELATIONS,
    phrase,
    seed_for,
)
from .protocol import AXES, label


@dataclass(frozen=True)
class Contrast(Episode):
    cue: str = "darker"
    suite: str = "contrast-0.1"
    variant: str = "original"
    group: str = "diagnostic"

    @property
    def language(self):
        color, shape, relation = self.cell
        prefix = "" if self.cue == "hue" else self.cue + " "
        return f"Place the {prefix}{color} {NOUN[shape]} {phrase(relation)}."


def tint(color, level):
    amount = BLENDS[color][LEVELS.index(level)]
    return tuple(round(c + (1 - c) * amount, 7) for c in PALETTE[color])


def quartet(
    cell,
    level="mid",
    *,
    scope="diagnostic",
    layout=0,
    seed=43,
    group="diagnostic",
    cue="darker",
    other=None,
    foil=None,
):
    """All four object identities and their spawn order are independent of the target."""
    color, shape, rel = cell
    if (
        color not in COLORS
        or shape not in SHAPES
        or rel not in RELATIONS
        or level not in LEVELS
    ):
        raise ValueError("Unknown semantic key")
    if cue not in ("darker", "hue"):
        raise ValueError("Unrecognised cue")
    key = seed_for(VERSION, "quartet-v1", scope, seed, tuple(cell), layout, cue)
    app = seed_for("appearance", key)
    family = f"{scope}-{key:012x}"
    rng = Random(key)
    style = Random(app)
    names = [f"obj{i}" for i in range(4)]
    positions = [
        (
            round(x + rng.uniform(-0.005, 0.005), 6),
            round(-0.116 + rng.uniform(-0.010, 0.010), 6),
        )
        for x in (-0.180, -0.060, 0.060, 0.180)
    ]
    rng.shuffle(positions)
    rng.shuffle(names)
    other = other or style.choice([s for s in SHAPES if s != shape])
    if other not in SHAPES or other == shape:
        raise ValueError("Expected two distinct shapes")
    if cue == "hue":
        foil = foil or style.choice([c for c in COLORS if c != color])
        if foil not in COLORS or foil == color:
            raise ValueError("Expected two distinct hues")
        variant = control = PALETTE[foil]
    else:
        foil = color
        variant = tint(color, level)
        # This secondary pair must not identify the primary shape by a fixed mid cue.
        control = tint(color, style.choice(LEVELS))
    attributes = (
        (color, shape, PALETTE[color]),
        (foil, shape, variant),
        (color, other, PALETTE[color]),
        (foil, other, control),
    )
    objects = tuple(
        sorted(
            (
                Item(n, c, s, rgb, pos)
                for n, (c, s, rgb), pos in zip(names, attributes, positions)
            ),
            key=lambda o: o.name,
        )
    )
    return Contrast(
        f"{family}-{level}",
        family,
        tuple(cell),
        level,
        objects,
        *names[:2],
        key,
        app,
        scope,
        cue=cue,
        group=group,
    )


def queries(base):
    """For a given image, enumerate the four distinct correct target descriptions."""
    for o in base.objects:
        (peer,) = [x for x in base.objects if x.name != o.name and x.shape == o.shape]
        cue = (
            "hue"
            if base.cue == "hue"
            else ("darker" if sum(o.rgb) < sum(peer.rgb) else "lighter")
        )
        variant = "q" + str(seed_for(base.family, o.name))
        yield replace(
            base,
            episode_id=f"{base.family}-{variant}",
            variant=variant,
            cell=(o.color, o.shape, base.cell[2]),
            target=o.name,
            distractor=peer.name,
            cue=cue,
        )


def selection_suite(seed=1741, blocks=10):
    for i in range(blocks):
        cell = (COLORS[i % 6], SHAPES[i % 5], RELATIONS[i % 10])
        base = quartet(
            cell,
            scope="questions",
            layout=i,
            seed=seed,
            cue="hue" if i % 2 == 0 else "darker",
            other=SHAPES[(i + 1 + i // 5 % 3) % 5],
        )
        yield from queries(base)


def balance_role(base, slot, name_index):
    """Place the target at a balanced position; permute spawn indices separately."""
    pos = sorted(o.xy for o in base.objects)[slot]
    named = f"obj{name_index}"
    src = base.item(base.target).xy

    def new_name(n):
        return {base.target: named, named: base.target}.get(n, n)

    swapped = [
        replace(o, name=new_name(o.name), xy={pos: src, src: pos}.get(o.xy, o.xy))
        for o in base.objects
    ]
    return replace(
        base,
        target=named,
        distractor=new_name(base.distractor),
        objects=tuple(sorted(swapped, key=lambda o: o.name)),
    )


def challenge(fold=0, layouts=3, seed=43, scope="challenge", levels=LEVELS):
    if (
        fold not in range(5)
        or layouts < 1
        or not set(levels) <= set(LEVELS)
        or not levels
    ):
        raise ValueError("Invalid fold, levels or layout count")
    for tag in range(5):
        group = {0: "test", 2: "id"}.get((tag - fold) % 5)
        if group is None:
            continue
        cells = [c for c in product(*AXES) if label(c) == tag]
        # Balanced independently within each modulo class, stable across fold rotations.
        orders = {}
        for role in ("slot", "name", "foil", "control"):
            perm = cells.copy()
            Random(seed_for("balance", scope, seed, tag, role)).shuffle(perm)
            orders[role] = {c: i for i, c in enumerate(perm)}
        for cell in cells:
            shapes = [s for s in SHAPES if s != cell[1]]
            for i in range(layouts):
                for level in levels:
                    base = quartet(
                        cell,
                        level,
                        scope=scope,
                        layout=i,
                        seed=seed,
                        group=group,
                        other=shapes[(orders["foil"][cell] + i) % 4],
                    )
                    control = LEVELS[(orders["control"][cell] + i) % 3]
                    items = tuple(
                        replace(o, rgb=tint(o.color, control))
                        if o.shape != cell[1] and o.rgb != PALETTE[o.color]
                        else o
                        for o in base.objects
                    )
                    yield balance_role(
                        replace(base, objects=items),
                        (orders["slot"][cell] + i) % 4,
                        (orders["name"][cell] - i) % 4,
                    )


def check_query(task):
    """Resolve the language selector from object attributes without consulting the target ID."""
    color, shape, _ = task.cell
    candidates = [o for o in task.objects if o.shape == shape and o.color == color]
    if task.cue == "hue":
        if len(candidates) != 1:
            raise ValueError("Hue selector ambiguous")
        return candidates[0].name
    if len(candidates) != 2 or task.cue not in ("darker", "lighter"):
        raise ValueError("Invalid comparative")
    dark, light = sorted(candidates, key=lambda x: sum(x.rgb))
    if not all(a < b for a, b in zip(dark.rgb, light.rgb)):
        raise ValueError("No unambiguous lightness ordering")
    return (dark if task.cue == "darker" else light).name
