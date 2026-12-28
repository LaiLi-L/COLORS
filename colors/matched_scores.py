"""Descriptive, within-block comparisons for the registered matched series."""

from collections import defaultdict
import re

from .evaluate import horizon
from .matched import BITS, NAME, compare, partition
from .protocol import require
from .station import HZ, RELATIONS


def _events(task, row):
    """Recover the first lift and stable placements from task-independent events."""
    objects = {o.name for o in task.objects}
    last, lifts, places = {}, [], []
    previous = 0
    for event in row["events"]:
        require(isinstance(event, dict), "Invalid event")
        i, kind, obj = event.get("frame"), event.get("event"), event.get("object")
        require(
            type(i) is int
            and previous <= i <= row["actions"]
            and event.get("t") == i / HZ
            and isinstance(obj, str)
            and obj in objects,
            "Invalid event",
        )
        prior = last.get(obj)
        require(
            (kind == "contact" and prior is None)
            or (kind == "lift" and prior in ("contact", "release", "stable_place"))
            or (kind == "release" and prior == "lift")
            or (kind == "stable_place" and prior == "release"),
            "Invalid event sequence",
        )
        previous, last[obj] = i, kind
        if kind == "lift":
            lifts.append((i, obj))
        if kind == "stable_place":
            require(event.get("relation") in RELATIONS, "Invalid placement")
            places.append((obj, event["relation"]))
    first = lifts[0][1] if lifts else None
    if len(lifts) > 1 and lifts[0][0] == lifts[1][0]:
        first = "simultaneous"
    return first, places


def _check_outcome(task, row):
    """Bind a runner verdict to the requested object, destination and clock."""
    from .runner import POLICY_ERRORS

    n, error = row.get("actions"), row.get("policy_error")
    require(
        all(
            isinstance(row.get(key), str) and re.fullmatch("[0-9a-f]{64}", row[key])
            for key in ("initial_physics", "image_digest", "physics")
        )
        and type(n) is int
        and 0 <= n <= horizon(task)
        and (n == horizon(task)) == (error is None)
        and "policy_error" in row
        and "first" in row
        and isinstance(row.get("events"), list)
        and row.get("recovered") is (row["strict"] and not row["first_correct"]),
        "Invalid matched evidence",
    )
    if error is not None:
        require(
            error in POLICY_ERRORS
            and row.get("failure") == error
            and row["first"] is None
            and row.get("final_relation") is None
            and row.get("first_place") is None
            and not row["events"]
            and not any(row[k] for k in ("first_correct", "process", "final")),
            "Invalid policy failure",
        )
        return

    # The station judge permits recovery after a mistaken first lift. The
    # first object and the successful placement can therefore be different.
    first, places = _events(task, row)
    goal = task.cell[2]
    terminal = row.get("final_relation")
    require(
        row["first"] == first
        and row["first_correct"] == (first == task.target)
        and "first_place" in row
        and row["first_place"] in ((places[0], list(places[0])) if places else (None,))
        and "final_relation" in row
        and terminal in (None, *RELATIONS)
        and row["final"] == (terminal == goal)
        and row["process"] == ((task.target, goal) in places)
        and "failure" in row
        and (
            row["failure"] is None
            if row["strict"]
            else row["failure"]
            in (
                "no_selection",
                "structure_lost",
                "wrong_object",
                "no_release",
                "wrong_relation",
                "unstable_or_outside",
            )
        ),
        "Inconsistent matched verdict",
    )


def _checked_rows(items):
    splits = {case.split for case, _ in items}
    require(
        splits in ({"id"}, {"test"}, {"id", "test"}, {"val"}), "Invalid matched splits"
    )
    expected = {
        task.episode_id: (split, i, task)
        for split in splits
        for i, task in enumerate(partition(split))
    }
    require(len(expected) == len(items), "Incomplete matched roster")
    starts, traces, terminals = {}, {}, {}
    for case, row in items:
        task = case.task
        require(
            case.suite == NAME
            and case.kind == "main"
            and type(case.task_id) is int
            and row["episode_id"] == case.key
            and expected.pop(case.key, None) == (case.split, case.task_id, task),
            "Unregistered matched case",
        )
        _check_outcome(task, row)
        start = row["initial_physics"], row["image_digest"]
        require(
            starts.setdefault(task.family, start) == start, "Matched reset mismatch"
        )
        # Identical q/v/action streams on a single reset must give the same
        # task-independent events. A shared trace alone is never a failure.
        trace = row["physics"]
        facts = (start, row["actions"], row["events"])
        require(traces.setdefault(trace, facts) == facts, "Conflicting motion trace")
        if row["policy_error"] is None:
            relation = row["final_relation"]
            require(
                terminals.setdefault((trace, task.target), relation) == relation,
                "Conflicting terminal state",
            )
    require(
        all(len({pair[i] for pair in starts.values()}) == len(starts) for i in (0, 1)),
        "Physical state or image reused across matched scenes",
    )


def _pair_table(pairs, *, same_scene):
    if not pairs:
        return None
    n = len(pairs)
    result = {"n": n}
    for key in ("strict", "first_correct"):
        both = sum(a[key] and b[key] for a, b in pairs)
        a_only = sum(a[key] for a, _ in pairs) - both
        b_only = sum(b[key] for _, b in pairs) - both
        result[key] = dict(
            both=both,
            a_only=a_only,
            b_only=b_only,
            neither=n - both - a_only - b_only,
            discordant=a_only + b_only,
            both_rate=both / n,
        )
    if same_scene:
        valid = [
            (a, b) for a, b in pairs if not (a["policy_error"] or b["policy_error"])
        ]
        result["same_trace"] = dict(
            n=len(valid), equal=sum(a["physics"] == b["physics"] for a, b in valid)
        )
    return result


def _pairs(index, axis):
    """Crossed prompts start at ID. Otherwise use bit 0 or the earlier rotation."""
    pairs = []
    for task, row in index.values():
        other = compare(task, axis)
        if axis == "position":
            a_side = task.family < other.family
        elif task.group != other.group:
            a_side = task.group == "id"
        else:
            a_side = (int(task.variant) & BITS[axis]) == 0
        if a_side:
            require(other.episode_id in index, "Missing matched counterpart")
            pairs.append((row, index[other.episode_id][1]))
    require(len(pairs) * 2 == len(index), "Incomplete paired axis")
    return _pair_table(pairs, same_scene=axis != "position")


def _families(index):
    scenes = defaultdict(list)
    for task, row in index.values():
        scenes[task.family].append(row)

    def joint(size):
        groups = [rows for rows in scenes.values() if len(rows) == size]
        if not groups:
            return None
        return dict(
            n=len(groups),
            all_strict=sum(all(r["strict"] for r in g) for g in groups),
            all_first_correct=sum(all(r["first_correct"] for r in g) for g in groups),
        )

    return dict(
        blocks=len({task.layout_seed for task, _ in index.values()}),
        families=len(scenes),
        episodes=len(index),
        all_eight=joint(8),
        all_four=joint(4),
    )


def _condition(name, index):
    groups = defaultdict(dict)
    for key, (task, row) in index.items():
        groups[task.group][key] = (task, row)
    # An ID-only or test-only crossed scene has no one-word edge. Validation
    # has just one rotation. Omitted contrasts never enter a denominator.
    prompts = name != "crossed" or len(groups) == 2
    rotations = "val" not in groups
    axes = {axis: _pairs(index, axis) if prompts else None for axis in BITS}
    axes["position"] = _pairs(index, "position") if rotations else None
    by_split = {}
    for split, group in groups.items():
        by_split[split] = dict(
            n=len(group),
            strict=sum(r["strict"] for _, r in group.values()),
            first_correct=sum(r["first_correct"] for _, r in group.values()),
            position=_pairs(group, "position") if rotations else None,
        )
    return dict(**_families(index), axes=axes, by_split=by_split)


def paired_scores(items):
    """Summarize checked Case/runner-row pairs, keeping exposure strata separate."""
    _checked_rows(items)
    index = {case.key: (case.task, row) for case, row in items}
    groups = defaultdict(dict)
    for key, (task, row) in index.items():
        crossed = task.group == "val" or compare(task, "color").group != task.group
        name = "crossed" if crossed else f"control_{task.group}"
        groups[name][key] = (task, row)
    return dict(
        **_families(index),
        conditions={name: _condition(name, group) for name, group in groups.items()},
    )
