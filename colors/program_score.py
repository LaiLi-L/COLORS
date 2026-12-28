"""Program scoring on measured contacts and time samples only."""

from math import cos, pi, dist
from .judge import (
    STABLE_TICKS,
    MAX_DRIFT,
    PENETRATION,
    LIFT,
    LIFT_TICKS,
    EDGE,
    motion_ok,
    extents,
    placement,
    extract,
    validate,
)
from .scoring import touching
from .program import DROP_XY, DROP_HALF, closure
from .sequence import on_pad
from .protocol import require


def detect(frame, name, shapes, arena):
    if any("gripper" in g for g in touching(frame, name)):
        return None
    x, y, z = frame["objects"][name]
    hx, hy, hz = extents(shapes[name], frame["quat"][name])
    for base, item in frame["supports"]:
        if item != name or base not in shapes:
            continue
        cx, cy, cz = frame["objects"][base]
        _, _, hh = extents(shapes[base], frame["quat"][base])
        if (
            shapes[base] in ("cube", "cuboid")
            and abs(z - hz - cz - hh) < 0.002
            and dist((x, y), (cx, cy)) <= 0.008
        ):
            return "on:" + base
    if arena == "pads":
        return on_pad(frame, name, shapes[name])
    if arena == "collector":
        if (
            any(b == "table_collision" and n == name for b, n in frame["supports"])
            and abs(z - hz) < PENETRATION
            and max(abs(x - DROP_XY[0]) + hx, abs(y - DROP_XY[1]) + hy)
            <= DROP_HALF - EDGE
        ):
            return "collect"
        return None
    return placement(frame, name, shapes[name])


def held_above(frames, i, name, *, ticks=LIFT_TICKS):
    """Final PICK requires sustained bilateral contact and no support below."""
    if i < ticks:
        return False
    for f in frames[i - ticks + 1 : i + 1]:
        contacts = touching(f, name)
        if not all(any(f"finger{j}" in g for g in contacts) for j in (1, 2)):
            return False
        if f["objects"][name][2] - frames[0]["objects"][name][2] < LIFT:
            return False
        if any(n == name and "gripper" not in base for base, n in f["supports"]):
            return False
    return True


def aligned(frame, name):
    # The long body x axis is parallel to observer y up to an unsigned rotation.
    _, _, y, z = frame["quat"][name]
    return abs(1 - 2 * (y * y + z * z)) >= cos(5 * pi / 180)


def completion_order(ids, before, completions):
    """Check earlier timestamps, preserving the first premature completion permanently."""
    valid = set()
    done = {}
    first_error = None
    prefix = 0
    for tick, identifier in completions:
        require(identifier in ids, "Unknown completed step")
        if identifier in done:
            continue
        unmet = [
            a
            for a, b in before
            if b == identifier and (a not in valid or done[a] >= tick)
        ]
        if unmet and first_error is None:
            first_error = dict(frame=tick, step=identifier, missing=unmet)
        if not unmet:
            valid.add(identifier)
        if not first_error:
            prefix += 1
        done[identifier] = tick
    is_chain = len(closure(before)) == len(ids) * (len(ids) - 1) // 2
    return dict(
        done=list(done),
        first_error=first_error,
        prefix=prefix / len(ids) if is_chain else None,
        valid_fraction=len(valid) / len(ids),
        process=len(valid) == len(ids) and first_error is None,
    )


def grade_program(task, frames):
    shapes = validate(task.record(), frames)
    binding = task.bindings
    reverse = {n: k for k, n in binding.items()}
    align = {binding[s.id] for s in task.nodes if s.op == "ALIGN"}
    goals = {}
    for s in task.nodes:
        r = s.goal
        rel = r.kind
        if r.anchor in binding:
            rel = "on:" + binding[r.anchor]
        elif r.anchor.startswith("pad"):
            rel = r.anchor
        goals[binding[s.id]] = rel
    for n, rel in goals.items():
        require(
            detect(frames[0], n, shapes, task.arena) != rel, "Initially satisfied goal"
        )

    def stable(stream, i, n, shape):
        if i < STABLE_TICKS:
            return None
        rel = detect(stream[i], n, shapes, task.arena)
        if not rel:
            return None
        window = stream[i - STABLE_TICKS : i + 1]
        if all(
            motion_ok(f, n)
            and dist(window[0]["objects"][n], f["objects"][n]) <= MAX_DRIFT
            and detect(f, n, shapes, task.arena) == rel
            and (n not in align or aligned(f, n))
            for f in window
        ):
            return rel
        return None

    events, first, first_place, held = extract(frames, shapes, stable)
    completed = []
    for e in events:
        n = e["object"]
        ok = e["event"] == "lift" and goals.get(n) == "hold"
        ok |= e["event"] == "stable_place" and e["relation"] == goals.get(n)
        if ok:
            completed.append((e["frame"], reverse[n]))
    progress = completion_order(tuple(binding), task.before, completed)
    end = len(frames) - 1
    final_by_name = {
        n: (
            held_above(frames, end, n)
            if r == "hold"
            else stable(frames, end, n, shapes[n]) == r
        )
        for n, r in goals.items()
    }
    final = all(final_by_name.values())
    eligible = {
        n for k, n in binding.items() if not any(b == k for _, b in task.before)
    }
    strict = final and progress["process"]
    failure = None
    if not strict:
        if first is None:
            failure = "no_selection"
        elif progress["first_error"]:
            failure = "precedence"
        elif progress["process"]:
            failure = "structure_lost"
        elif first not in eligible:
            failure = "wrong_object"
        elif held and not any(g == "hold" for g in goals.values()):
            failure = "no_release"
        else:
            failure = "missing_goal"
    return dict(
        episode_id=task.episode_id,
        first=first,
        first_correct=first in eligible,
        first_place=first_place,
        final=final,
        final_by_name=final_by_name,
        strict=strict,
        masked=final and not progress["process"],
        recovered=strict and first not in eligible,
        failure=failure,
        events=events,
        **progress,
    )
