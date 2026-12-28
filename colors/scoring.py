"""Offline judge for tiny-0.1. Only observed contact, poses and clock are used."""

import json
from math import atan2, dist, hypot, pi
from pathlib import Path
from .benchmark import SIDES, load


def touching(frame, name):
    return {b if a == name else a for a, b in frame["contacts"] if name in (a, b)}


def at_goal(f, step):
    name, relation, anchor = step
    x, y, z = f["objects"][name]
    contacts = touching(f, name)
    if any("gripper" in g for g in contacts):
        return False
    if relation == "on":
        return (
            anchor in contacts
            and abs(z - 0.048) < 0.004
            and abs(x - SIDES[anchor]) < 0.021
            and abs(y - 0.115) < 0.021
        )
    dx = x * (1 if relation == "right" else -1)
    dy = y - 0.115
    return (
        "table_collision" in contacts
        and abs(z - 0.020) < 0.004
        and 0.085 < hypot(dx, dy) < 0.16
        and abs(atan2(dy, dx)) < pi / 8 - 0.025
    )


def stable(frames, i, step):
    if i < 5:
        return False
    window = frames[i - 5 : i + 1]
    name = step[0]
    return window[-1]["t"] - window[0]["t"] >= 0.24999 and all(
        at_goal(f, step)
        and dist(f["objects"][name], window[0]["objects"][name]) < 0.002
        and dist(f["ee"], f["objects"][name]) > 0.065
        for f in window
    )


def judge(task, frames):
    steps = task["steps"]
    if len(frames) < 2 or any(
        abs(b["t"] - a["t"] - 0.05) > 1e-6 for a, b in zip(frames, frames[1:])
    ):
        raise ValueError("Missing samples or inconsistent 20 Hz clock")
    events = []

    def emit(kind, name):
        events.append(
            dict(frame=i, t=round(f["t"] - frames[0]["t"], 3), event=kind, object=name)
        )

    names = tuple(frames[0]["objects"])
    held, seen, released, placed = set(), set(), set(), []
    counts = dict.fromkeys(names, 0)
    first = None
    for i, f in enumerate(frames):
        for name in names:
            contact = touching(f, name)
            fingers = [any("finger" + j in g for g in contact) for j in "12"]
            if any(fingers) and name not in seen:
                emit("contact", name)
                seen.add(name)
            lifted = f["objects"][name][2] > frames[0]["objects"][name][2] + 0.028
            counts[name] = counts[name] + 1 if all(fingers) and lifted else 0
            if counts[name] >= 3 and name not in held:
                emit("lift", name)
                held.add(name)
                released.discard(name)
                first = first or name
            if name in held and not any(fingers) and f["width"] > 0.052:
                emit("release", name)
                held.remove(name)
                released.add(name)
        for step in steps:
            n = step[0]
            if n in released and n not in placed and stable(frames, i, step):
                emit("stable_place", n)
                placed.append(n)
    expected = [s[0] for s in steps]
    final = all(stable(frames, len(frames) - 1, s) for s in steps)
    process = placed == expected
    prefix = 0
    for a, b in zip(placed, expected):
        if a != b:
            break
        prefix += 1
    return dict(
        episode_id=task["episode_id"],
        first=first,
        first_correct=first == expected[0],
        final=final,
        process=process,
        strict=final and process,
        masked=final and not process,
        prefix=prefix / len(steps),
        events=events,
        failure=None
        if final and process
        else "no_selection"
        if first is None
        else "wrong_order"
        if placed and placed != expected[: len(placed)]
        else "wrong_object"
        if first != expected[0]
        else "unstable_or_wrong_place"
        if not final
        else "incomplete",
    )


def report(folder):
    folder = Path(folder)
    tasks = [
        json.loads(line)
        for line in (folder / "manifest.jsonl").read_text().splitlines()
    ]
    if not tasks or not any(
        tasks == json.loads(json.dumps([t.record() for t in load(s).tasks]))
        for s in ("colors_tiny", "colors_towers")
    ):
        raise ValueError("Missing, reordered or modified frozen tasks")
    rows = []
    policies = set()
    for task in tasks:
        path = folder / task["episode_id"]
        meta = json.loads((path / "run.json").read_text())
        policies.add(meta["policy"])
        if meta["task"] != task:
            raise ValueError("Task mismatch")
        states = json.loads((path / "states.json").read_text())
        if len(states) != meta["steps"] + 1 or meta["steps"] != 183 * len(
            task["steps"]
        ):
            raise ValueError("Incomplete action horizon")
        rows.append(judge(task, states))
    if len(policies) != 1:
        raise ValueError("Mixed policies")
    (folder / "results.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows)
    )
    summary = {
        k: sum(r[k] for r in rows)
        for k in ["first_correct", "final", "process", "strict", "masked"]
    }
    summary.update(
        policy=policies.pop(),
        missing=0,
        n=len(rows),
        cells_passed=len(
            {tuple(t["cell"]) for t, r in zip(tasks, rows) if r["strict"]}
        ),
    )
    if len(tasks) == 2 and {t["episode_id"] for t in tasks} == {
        "towers-AB",
        "towers-BA",
    }:
        summary["paired_pass"] = int(all(r["strict"] for r in rows))
    (folder / "summary.json").write_text(json.dumps(summary, indent=2))
    print(folder, summary)
    return rows
