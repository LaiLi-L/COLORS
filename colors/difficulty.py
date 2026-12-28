"""Design difficulty. Frozen task records and the generator's filters use the raw score."""

from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from math import isfinite, log2, sqrt

from .cubes import SUITE as CUBES
from .protocol import require


def score(*, color, shape, space, operation, sequence):
    """Return the unscaled five-axis score used for task selection."""
    require(
        type(color) in (int, float) and 0 <= color <= 1 and isfinite(color),
        "color must be a finite number from 0 to 1",
    )
    levels = shape, space, operation, sequence
    require(
        all(type(v) is int and 1 <= v <= 5 for v in levels),
        "shape, space, operation and sequence must be integer levels from 1 to 5",
    )
    return round(sum(levels) + 1 + 4 * color, 10)


def manipulated_objects(steps):
    """Count distinct manipulated IDs, without counting goal anchors."""
    return len({target for target, _, _ in steps})


def coefficient(*, color, shape, space, operation, sequence, objects):
    """Emphasize difficult axes independently of the sampling score."""
    score(color=color, shape=shape, space=space, operation=operation, sequence=sequence)
    require(
        type(objects) is int and 1 <= objects <= 5,
        "Expected 1 to 5 manipulated objects",
    )
    squared = (4 * Decimal(str(color))) ** 2 + sum(
        (level - 1) ** 2 for level in (shape, space, operation, sequence, objects)
    )
    value = 1 + (squared / 6).sqrt()
    return float(value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def named_color_choice(candidates):
    """Choice among distinct basic colors with one pick-and-hold target."""
    require(type(candidates) is int and 2 <= candidates <= 5, "Expected 2 to 5 colors")
    return coefficient(
        color=log2(candidates / 2) / 4,
        shape=1,
        space=1,
        operation=1,
        sequence=1,
        objects=1,
    )


CUBE_COLORS = named_color_choice(3)


SHAPES = dict(cube=1, sphere=2, triangular_prism=3, cylinder=4, cuboid=5)


def display(v):
    return str(Decimal(str(v)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _axes(name, task):
    if name == CUBES:
        return log2(len(set(task.colors))), 1, 1, 1, 1, 1
    objects = task.objects
    targets = {step[0] for step in task.steps}
    shapes = [1]
    for obj in objects:
        if obj.name in targets:
            for other in objects:
                if obj.color == other.color and obj.shape != other.shape:
                    shapes.extend([SHAPES[obj.shape], SHAPES[other.shape]])
    color = (
        dict(far=1, mid=3, near=5)[task.level]
        if name == "colors_core"
        else max(1, log2(len({o.color for o in objects})))
    )
    operation = max(
        4 if op == "inside" else 3 if op == "on" else 2 for _, op, _ in task.steps
    )
    sequence = {1: 1, 2: 3, 3: 4, 4: 5}[len(task.steps)]
    return color, max(shapes), 1, operation, sequence, manipulated_objects(task.steps)


@lru_cache(maxsize=5)
def summarize(name):
    """Aggregate registered test episodes, independently of training or replay."""
    from .benchmark import load
    from .catalog import describe

    spec = describe(name)
    require(spec.category == "benchmark", "No registered difficulty profile")
    name = spec.name
    if name == CUBES:
        from .cube_trials import cases

        tasks = (task for _, kind, task in cases() if kind == "main")
    else:
        tasks = load(name, split="test")
    rows = [_axes(name, task) for task in tasks]
    levels = [
        1 + sqrt(sum((v - 1) ** 2 for v in col) / len(rows)) for col in zip(*rows)
    ]
    overall = 1 + sqrt(sum((v - 1) ** 2 for v in levels) / 6)
    return len(rows), tuple(levels), overall


def suite_profile(name):
    """Use identical rounding and label thresholds in Studio and documentation."""
    n, levels, overall = summarize(name)
    value = display(overall)
    tier = min(3, int(float(value)) - 1)
    return dict(
        count=n,
        axes=[display(v) for v in levels],
        value=value,
        label=("easy", "moderate", "hard", "extra")[tier],
    )
