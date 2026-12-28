"""Small, counterfactual physical task packs for the first-run experience."""

from dataclasses import dataclass, replace
from math import dist
from .station import Episode, episode, phrase, RELATIONS
from .contrast import quartet
from .judge import extract, validate, stable, STABLE_TICKS, MAX_DRIFT, motion_ok
from .scoring import touching


@dataclass(frozen=True)
class Twins(Episode):
    variant: str = "original"

    @property
    def top(self):
        return next(o.name for o in self.objects if o.shape == "cylinder")

    @property
    def steps(self):
        return ((self.target, self.cell[2], "marker"), (self.top, "on", self.target))

    @property
    def language(self):
        return f"Move the darker red cube {phrase(self.cell[2])}, then stack the red cylinder on that cube."

    def make_env(self):
        from .physics import TwinsWorld

        return TwinsWorld(self)


def twins(seed=43):
    b = episode(("red", "cube", "left"), "near", scope="twins", seed=seed)
    objects = tuple(
        replace(o, shape="cylinder") if o.shape != "cube" else o for o in b.objects
    )
    original = Twins(
        **{**vars(b), "objects": objects, "episode_id": b.family + "-original"}
    )
    yield original
    colors = {b.target: b.item(b.distractor).rgb, b.distractor: b.item(b.target).rgb}
    swapped = replace(
        original,
        objects=tuple(replace(o, rgb=colors.get(o.name, o.rgb)) for o in objects),
        target=b.distractor,
        distractor=b.target,
        variant="color-swap",
        episode_id=b.family + "-color-swap",
    )
    yield swapped
    yield replace(
        swapped,
        cell=("red", "cube", "right"),
        variant="right",
        episode_id=b.family + "-right",
    )


def compass(seed=43):
    b = quartet(
        ("blue", "cylinder", "left"),
        scope="compass",
        seed=seed,
        other="cube",
        cue="hue",
        foil="red",
    )
    for r in RELATIONS:
        yield replace(
            b, cell=(*b.cell[:2], r), episode_id=b.family + "-" + r, variant=r
        )


def supported(frame, upper, base):
    high, low = [frame["objects"][n] for n in (upper, base)]
    return (
        any(a == base and b == upper for a, b in frame["supports"])
        and not any("gripper" in g for g in touching(frame, upper))
        and abs(high[2] - low[2] - 0.04) < 0.002
        and dist(high[:2], low[:2]) <= 0.008
    )


def grade_twins(task, frames):
    shapes = validate(task, frames)
    target = task["target"]
    (top,) = [k for k, v in shapes.items() if v == "cylinder"]
    goal = task["cell"][2]
    if task["steps"][1][2] != target:
        raise ValueError("Broken object reference")

    def relation(frames, i, n, shape):
        if n != top:
            return stable(frames, i, n, shape)
        if i < STABLE_TICKS:
            return None
        win = frames[i - STABLE_TICKS : i + 1]
        for base in shapes:
            if base != top and all(
                supported(f, n, base)
                and motion_ok(f, n)
                and dist(f["objects"][n], win[0]["objects"][n]) <= MAX_DRIFT
                for f in win
            ):
                return "on:" + base
        return None

    events, first, _, _ = extract(frames, shapes, relation)
    goals = [(target, goal), (top, "on:" + target)]
    completed = {}
    for e in events:
        if e["event"] == "stable_place":
            pair = e["object"], e["relation"]
            if pair in goals:
                completed.setdefault(pair, e["frame"])
    final = all(relation(frames, len(frames) - 1, n, shapes[n]) == r for n, r in goals)
    process = len(completed) == 2 and completed[goals[0]] < completed[goals[1]]
    return dict(
        episode_id=task["episode_id"],
        first=first,
        first_correct=first == target,
        process=process,
        final=final,
        strict=final and process,
        masked=final and not process,
        events=events,
        prefix=1
        if process
        else 0.5
        if goals[0] in completed and list(completed)[0] == goals[0]
        else 0,
    )
