"""Independent offline event extraction and geometric scoring for station-0.2."""

from math import atan2, cos, sin, hypot, dist, isfinite, pi
from .scoring import touching
from .station import (
    VERSION,
    ANGLE,
    MARKER,
    PAD,
    PAD_HALF,
    PAD_TOP,
    BIN,
    FLOOR,
    RIM,
    INNER,
    HALF,
    HZ,
    RELATIONS,
)

# SI thresholds for this protocol version.
STABLE_TICKS = 6
LIFT_TICKS = 3
LIFT = 0.028
RETRACT = 0.065
MAX_SPEED = 0.012
MAX_OMEGA = 0.20
MAX_DRIFT = 0.002
EDGE = 0.001
PENETRATION = 0.0015


def extents(shape, quat):
    """Conservative observer-frame half extents of the rotated collision hull.

    Quaternions are MuJoCo wxyz. The fixed XY change of basis swaps both the
    body half widths and the output axes. Boxes bound the mesh primitives.
    """
    if shape == "sphere":
        return HALF[shape]
    w, x, y, z = quat
    rot = (
        (1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)),
        (2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)),
        (2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)),
    )
    hx, hy, hz = HALF[shape]
    a, b, c = [sum(abs(r) * size for r, size in zip(row, (hy, hx, hz))) for row in rot]
    return b, a, c


def sector(x, y):
    dx = x - MARKER[0]
    dy = y - MARKER[1]
    if not 0.071 < hypot(dx, dy) < 0.112:
        return None
    for name, theta in ANGLE.items():
        delta = atan2(dy, dx) - theta
        if abs(atan2(sin(delta), cos(delta))) < pi / 8 - 0.025:
            return name
    return None


def placement(frame, name, shape):
    """Relation at one instant. No assumption about the expert or requested goal."""
    xyz = frame["objects"][name]
    x, y, z = xyz
    hx, hy, hz = extents(shape, frame["quat"][name])
    if any("gripper" in other for other in touching(frame, name)):
        return None
    lower = z - hz
    supports = {base for base, item in frame["supports"] if item == name}
    if (
        "platform" in supports
        and abs(lower - PAD_TOP) < PENETRATION
        and abs(x - PAD[0]) + hx <= PAD_HALF - EDGE
        and abs(y - PAD[1]) + hy <= PAD_HALF - EDGE
    ):
        return "on"
    if (
        "tray" in supports
        and abs(lower - FLOOR) < PENETRATION
        and z + hz <= RIM - EDGE
        and abs(x - BIN[0]) + hx <= INNER[0] - EDGE
        and abs(y - BIN[1]) + hy <= INNER[1] - EDGE
    ):
        return "inside"
    if "table_collision" in supports and abs(lower) < PENETRATION:
        if (
            abs(x - MARKER[0]) < hx + 0.023 + EDGE
            and abs(y - MARKER[1]) < hy + 0.023 + EDGE
        ):
            return None
        return sector(x, y)
    return None


def motion_ok(f, n):
    speed, omega = f["speed"][n]
    return (
        speed <= MAX_SPEED
        and omega <= MAX_OMEGA
        and dist(f["ee"], f["objects"][n]) >= RETRACT
    )


def stable(frames, i, n, shape):
    if i < STABLE_TICKS:
        return None
    window = frames[i - STABLE_TICKS : i + 1]
    rel = placement(frames[i], n, shape)
    if rel is None:
        return None
    origin = window[0]["objects"][n]
    if all(
        motion_ok(f, n)
        and dist(f["objects"][n], origin) <= MAX_DRIFT
        and placement(f, n, shape) == rel
        for f in window
    ):
        return rel
    return None


def validate(task, frames):
    if task["protocol"] != VERSION:
        raise ValueError("Unexpected protocol")
    objects = {o["name"]: o["shape"] for o in task["objects"]}
    if len(objects) != len(task["objects"]) or task["target"] not in objects:
        raise ValueError("bad object identity")
    if len(frames) < 2:
        raise ValueError("Empty trace")
    for i, f in enumerate(frames):
        if not isfinite(f["t"]) or abs(f["t"] - frames[0]["t"] - i / HZ) > 1e-6:
            raise ValueError("Bad simulation clock")
        if any(set(f[k]) != objects.keys() for k in ("objects", "speed", "quat")):
            raise ValueError("Incomplete object state")
        for n in objects:
            p, q, v = f["objects"][n], f["quat"][n], f["speed"][n]
            if (
                len(p) != 3
                or len(q) != 4
                or len(v) != 2
                or len(f["ee"]) != 3
                or not all(isfinite(x) for x in (*p, *q, *v, *f["ee"], f["width"]))
                or abs(sum(x * x for x in q) - 1) > 0.0001
                or min(v) < 0
            ):
                raise ValueError("Invalid physics sample")
        for a, b in f["supports"]:
            if b not in touching(f, a):
                raise ValueError("Support without contact")
    return objects


def grade(task, frames):
    """v0.2 one-step placement. Recovery allowed. Never consumes an expert stage."""
    shapes = validate(task, frames)
    target = task["target"]
    goal = task["cell"][2]
    if (
        goal not in RELATIONS
        or task["steps"][0][0] != target
        or task["steps"][0][1] != goal
    ):
        raise ValueError("Inconsistent program")
    if placement(frames[0], target, shapes[target]) == goal:
        raise ValueError("Goal already satisfied")
    events, first, first_place, held = extract(frames, shapes, stable)
    process = any(
        e["event"] == "stable_place" and e["object"] == target and e["relation"] == goal
        for e in events
    )
    final_relation = stable(frames, len(frames) - 1, target, shapes[target])
    final = final_relation == goal
    strict = final and process
    first_correct = first == target
    failure = None
    if not strict:
        if first is None:
            failure = "no_selection"
        elif process:
            failure = "structure_lost"
        elif not first_correct:
            failure = "wrong_object"
        elif target in held:
            failure = "no_release"
        elif final_relation:
            failure = "wrong_relation"
        else:
            failure = "unstable_or_outside"
    return dict(
        episode_id=task["episode_id"],
        first=first,
        first_correct=first_correct,
        first_place=first_place,
        final_relation=final_relation,
        final=final,
        process=process,
        strict=strict,
        masked=final and not process,
        recovered=strict and not first_correct,
        failure=failure,
        events=events,
    )


def extract(frames, shapes, relation_fn):
    """Contact, grasp, lift, release and first stable placements, with no plan pointer."""
    seen, held, released = set(), set(), set()
    counts = dict.fromkeys(shapes, 0)
    first = first_place = None
    events = []
    for i, f in enumerate(frames):

        def emit(kind, name, **extra):
            events.append(dict(frame=i, t=i / HZ, event=kind, object=name, **extra))

        lifted_now = []
        for n, shape in shapes.items():
            contacts = touching(f, n)
            fingers = [any("finger" + str(k) in g for g in contacts) for k in (1, 2)]
            if any(fingers) and n not in seen:
                seen.add(n)
                emit("contact", n)
            elevated = f["objects"][n][2] - frames[0]["objects"][n][2] >= LIFT
            supported = any(
                item == n and "gripper" not in base for base, item in f["supports"]
            )
            counts[n] = (
                counts[n] + 1 if all(fingers) and elevated and not supported else 0
            )
            if counts[n] >= LIFT_TICKS and n not in held:
                emit("lift", n)
                held.add(n)
                released.discard(n)
                lifted_now.append(n)
            if n in held and not any(fingers) and f["width"] > 0.052:
                held.remove(n)
                released.add(n)
                emit("release", n)
            if n in released:
                relation = relation_fn(frames, i, n, shape)
                if relation:
                    emit("stable_place", n, relation=relation)
                    first_place = first_place or (n, relation)
                    released.remove(n)
        if first is None and lifted_now:
            first = lifted_now[0] if len(lifted_now) == 1 else "simultaneous"
    return events, first, first_place, held
