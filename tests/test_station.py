"""Regression tests for the station protocol, including deliberately invalid evidence."""

from dataclasses import replace
from math import sin, cos, pi
from itertools import product
import pytest
from colors.station import HALF, MARKER, BIN, FLOOR, PAD, PAD_TOP, destination, episode
from colors.judge import sector, placement, grade, extents
from colors.contrast import challenge, selection_suite, check_query
from colors.preflight import inspect_design
from colors.protocol import AXES
from colors.baselines import RULES, select


def still(pos, base, shape="cube"):
    return dict(
        t=0,
        objects={"obj": pos},
        quat={"obj": [1, 0, 0, 0]},
        speed={"obj": [0, 0]},
        supports=[[base, "obj"]],
        contacts=[[base, "obj"]],
        ee=[0.0, 0.0, 0.25],
        width=0.08,
    )


@pytest.mark.parametrize("shape,rel", list(product(AXES[1], AXES[2])))
def test_geometry(shape, rel):
    x, y, z = destination(rel)
    frame = still(
        [x, y, z + HALF[shape][2]],
        {"on": "platform", "inside": "tray"}.get(rel, "table_collision"),
    )
    assert placement(frame, "obj", shape) == rel
    frame["supports"] = []
    assert placement(frame, "obj", shape) is None
    frame["supports"] = frame["contacts"].copy()
    frame["contacts"].append(("gripper0_right_finger2_pad_collision", "obj"))
    assert placement(frame, "obj", shape) is None


def test_clearance_and_edges():
    for k in range(8):
        angle = (k + 0.5) * pi / 4
        assert (
            sector(MARKER[0] + cos(angle) * 0.089, MARKER[1] + sin(angle) * 0.089)
            is None
        )
    assert sector(0.0, 0.065) is None
    assert sector(0.14, 0.065) is None
    f = still([PAD[0] + 0.027, PAD[1], PAD_TOP + 0.02], "platform")
    assert placement(f, "obj", "cube") is None
    f = still([BIN[0] + 0.038, BIN[1], FLOOR + 0.02], "tray")
    assert placement(f, "obj", "cuboid") == "inside"
    f["quat"]["obj"] = [2**-0.5, 0, 0, 2**-0.5]
    assert extents("cuboid", f["quat"]["obj"]) == pytest.approx([0.032, 0.020, 0.020])
    assert placement(f, "obj", "cuboid") is None


def fake_trace():
    task = episode(("red", "cube", "on")).record()
    n = task["target"]
    names = [o["name"] for o in task["objects"]]
    f = []
    for i in range(24):
        pos = {k: [-0.12, -0.12, 0.02] for k in names}
        q = {k: [1, 0, 0, 0] for k in names}
        v = {k: [0, 0] for k in names}
        contacts = []
        supports = []
        width = 0.08
        if 3 <= i <= 9:
            pos[n] = [-0.12, -0.12, 0.13]
            width = 0.04
            contacts = [(n, "gripper_finger1"), ("gripper_finger2", n)]
        if i >= 10:
            pos[n] = [*PAD, 0.02 + PAD_TOP]
            supports = [("platform", n)]
            contacts = supports.copy()
        f.append(
            dict(
                t=i / 20,
                objects=pos,
                quat=q,
                speed=v,
                contacts=contacts,
                supports=supports,
                ee=[0.0, 0.0, 0.24],
                width=width,
            )
        )
    return task, f


def test_strict_and_impact():
    task, f = fake_trace()
    ok = grade(task, f)
    assert ok["first_correct"] and ok["strict"]
    assert [e["event"] for e in ok["events"]] == [
        "contact",
        "lift",
        "release",
        "stable_place",
    ]
    f[-1]["speed"][task["target"]][0] = 0.2
    lost = grade(task, f)
    assert (
        lost["failure"] == "structure_lost" and lost["process"] and not lost["strict"]
    )
    assert not grade(task, f[:16])["final"]
    for s in f[3:10]:
        s["contacts"].pop()
    f[-1]["speed"][task["target"]][0] = 0.0
    masked = grade(task, f)
    assert not masked["first_correct"] and masked["masked"] and not masked["process"]


def test_invalid_evidence():
    task, f = fake_trace()
    with pytest.raises(ValueError, match="clock"):
        grade(task, f[:4] + f[5:])
    f[-1]["contacts"] = []
    with pytest.raises(ValueError, match="Support"):
        grade(task, f)
    f[3]["width"] = float("nan")
    with pytest.raises(ValueError, match="Invalid physics"):
        grade(task, f)


def test_same_frame_controls():
    all_tasks = list(selection_suite())
    assert len(all_tasks) == 40
    for i in range(0, 40, 4):
        group = all_tasks[i : i + 4]
        assert len({t.objects for t in group}) == 1
        assert len({t.language for t in group}) == len({t.target for t in group}) == 4
        assert all(t.target == check_query(t) for t in group)
        observed = {
            o.name: dict(lab=[sum(o.rgb), *o.rgb[:2]]) for o in group[0].objects
        }
        for rule in RULES:
            assert (
                sum(
                    select(rule, t.record()["objects"], observed) == t.target
                    for t in group
                )
                == 1
            )


def test_challenge_coverage_and_counterbalance():
    role = {}
    for k in range(5):
        tasks = list(challenge(fold=k, layouts=1))
        families, summary = inspect_design(tasks, k, 1)
        assert len(tasks) == 360 and len(families) == 120
        assert summary["id"]["n"] == summary["test"]["n"] == 180
        for t in tasks:
            seen = role.setdefault(t.episode_id, {})
            seen[t.group] = t
    assert len(role) == 3 * 300
    assert all(replace(x["id"], group="test") == x["test"] for x in role.values())


def test_diagnose_broken_sweeps():
    tasks = list(challenge(layouts=1))
    tasks[0] = replace(tasks[0], appearance_seed=-1)
    with pytest.raises(ValueError, match="nuisance"):
        inspect_design(tasks, 0, 1)
    with pytest.raises(ValueError, match="Repeated"):
        inspect_design(tasks + [tasks[0]], 0, 1)
    with pytest.raises(ValueError, match="Incomplete"):
        inspect_design(tasks[1:], 0, 1)
