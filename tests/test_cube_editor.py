"""Studio cube operations share a physical scene and score measured outcomes."""

from copy import deepcopy
from dataclasses import replace
import json
from math import cos, pi, sin

import pytest

import colors
from colors.cube_trials import cases
from colors.cubes import CubeTask, HUES
from colors.evaluate import horizon, score
from colors.inspection import geometry
from colors.station import digest


def scene(operation="hold", *, size=40):
    return dict(
        version="colors-task-1",
        kind="cubes",
        colors=["red", "green", "blue"],
        target="green",
        seed=43,
        positions_mm=[[-150, 60], [0, 60], [150, 60]],
        sizes_mm=[32, size, 48],
        jitter_mm=10,
        operation=operation,
    )


def collection(*entries):
    return dict(version="colors-task-set-1", kind="task_set", tasks=list(entries))


def test_demo_cli_selects_a_task_set_entry(tmp_path, monkeypatch):
    from colors.cli import main
    from colors.task_config import demo_task

    seen = []
    monkeypatch.setattr("colors.demo.demo", lambda task, *_: seen.append(task))
    monkeypatch.setattr("colors.viewer.write_viewer", lambda *_: None)
    path = tmp_path / "tasks.json"
    doc = collection(scene(), scene("inside"), scene("on"))
    path.write_text(json.dumps(doc), encoding="utf8")
    args = ["demo", "--config", str(path), "--no-video"]
    main(args)
    main([*args, "--task-id", "2"])
    assert seen == [colors.load_task(scene()), colors.load_task(scene("on"))]
    for i in (-1, 3, True):
        with pytest.raises(ValueError, match="task ID"):
            demo_task(path, i)
    path.write_text(json.dumps(scene()), encoding="utf8")
    with pytest.raises(ValueError, match="single Studio"):
        demo_task(path, 0)
    path.write_text(json.dumps(scene()) + " " * 4096, encoding="utf8")
    with pytest.raises(ValueError, match="4 KiB"):
        demo_task(path)


def test_registered_cube_records_are_unchanged():
    # Includes all prompts and colour swaps, with the pre-editor HDF5 bindings.
    for split, expected in (
        ("test", "ea6c27a8db02b2fcbb98ddebad54b148e077d265429c800955075ef77e41ca83"),
        ("train", "0882757260076ee7ee797de3da98968df6312ac3adc35c56a2a9117525d913ed"),
    ):
        assert digest([task.record() for _, _, task in cases(split)]) == expected
    suite = colors.load("CUBES-COLORS", split="train")
    assert (
        digest(
            [
                suite.get_demo_task(tid, did).record()
                for tid in range(20)
                for did in range(50)
            ]
        )
        == "05681b30b76a818d73afb977b2ed93cab92fb665de2f0d90fe09fa103e2633a3"
    )
    with pytest.raises(ValueError):
        replace(suite[0], operation="inside")


def test_operations_share_one_layout_and_survive_reset():
    actions = {
        "hold": ("hand", "Pick up the green cube and hold it."),
        "place": (
            "table",
            "Place the green cube on the table between the tray and the platform.",
        ),
        "inside": ("tray", "Place the green cube in the tray."),
        "on": ("platform", "Place the green cube on the platform."),
    }
    legacy = scene()
    del legacy["operation"]
    original = colors.load_task(legacy)
    assert original == colors.load_task(scene("hold"))
    assert "operation" not in original.record()
    ids = set()
    for op, (anchor, language) in actions.items():
        task = colors.load_task(scene(op))
        assert task.objects == original.objects and task.target == original.target
        assert task.steps == ((task.target, op, anchor),) and horizon(task) == 200
        assert task.language == language and task.record()["language"] == language
        assert task.with_seed(45).operation == task.for_color("red").operation == op
        assert task.with_seed(45).objects == original.with_seed(45).objects
        assert task.record().get("operation", "hold") == op
        ids.add(task.episode_id)
    assert len(ids) == 4
    for op in ["pick", "drop", "Hold", "", None, False, 1, [], {}]:
        with pytest.raises(ValueError):
            colors.load_task(scene(op))
    for key in ("language", "episode_id", "goal", "steps"):
        with pytest.raises(ValueError):
            colors.load_task(dict(scene("on"), **{key: "override"}))


def test_anchor_boundaries_and_sizes_in_millimeters():
    for n in range(1, 6):
        for side in range(32, 49):
            task = colors.load_task(
                dict(
                    scene("place"),
                    colors=list(HUES[:n]),
                    target=HUES[n - 1],
                    jitter_mm=0,
                    positions_mm=[[-250 + i * 85, 0] for i in range(n)],
                    sizes_mm=[side] * n,
                )
            )
            assert len(task.objects) == n and task.item(task.target).size == side / 1000
    with pytest.raises(ValueError, match="space"):
        colors.load_task(
            dict(scene(), jitter_mm=0, positions_mm=[[-250, 0], [-166, 0], [0, 0]])
        )


def test_load_mixed_tasks_preserves_order_and_repeats(tmp_path):
    entries = [
        scene("inside"),
        colors.task_reference("CUBES-COLORS", 0, variant="swap"),
        colors.task_reference("CUBES-COLORS", 1, demo_id=49),
        colors.task_reference("colors_matched", 0, split="test"),
        colors.task_reference("colors_matched", 0, demo_id=1),
        scene("on"),
        scene("inside"),
    ]
    document = collection(*entries)
    path = tmp_path / "tasks.json"
    data = json.dumps(document).encode("utf8")
    path.write_bytes(data.ljust(1024 * 1024))
    expected = tuple(colors.load_task(entry) for entry in entries)
    assert colors.load_task_set(path) == colors.load_task_set(document) == expected
    assert len(colors.load_task_set(collection(*([scene()] * 256)))) == 256
    with pytest.raises(ValueError, match="4 KiB"):
        colors.load_task(path)
    path.write_bytes(data.ljust(1024 * 1024 + 1))
    with pytest.raises(ValueError, match="1 MiB"):
        colors.load_task_set(str(path))
    path.write_text(
        '{"version":"colors-task-set-1","kind":"task_set","tasks":[{"kind":"cubes","kind":"other"}]}',
        encoding="utf8",
    )
    with pytest.raises(ValueError, match="Duplicate"):
        colors.load_task_set(path)


def test_task_set_rejects_nested_collections_paths_and_tampered_references(tmp_path):
    path = tmp_path / "hidden.json"
    path.write_text(json.dumps(scene()), encoding="utf8")
    good = collection(scene("place"))
    for doc in [
        {},
        [],
        collection(),
        collection(*([scene()] * 257)),
        dict(good, tasks=scene()),
        dict(good, version="colors-task-1"),
        dict(good, kind="cubes"),
        dict(good, id="ui"),
    ]:
        with pytest.raises(ValueError):
            colors.load_task_set(doc)
    for bad in [
        good,
        str(path),
        path,
        None,
        [],
        scene("drop"),
        dict(scene("on"), id="foreign"),
        dict(colors.task_reference("CUBES-COLORS", 0), episode_id="wrong"),
        dict(colors.task_reference("CUBES-COLORS", 0, demo_id=0), demo_id=True),
        dict(
            colors.task_reference("colors_matched", 0, split="id"), language="override"
        ),
    ]:
        with pytest.raises(ValueError, match=r"tasks\[1\]"):
            colors.load_task_set(collection(scene(), bad))


# Measured supports and object positions are independent of the production
# goal table, so a swap of the two fixtures is detectable here.
GOALS = {
    "place": ("table_collision", 0, -0.105, 0),
    "inside": ("tray", -0.155, -0.105, 0.006),
    "on": ("platform", 0.155, -0.105, 0.027),
}


def trace(task, *, dx=0, dy=0, yaw=0):
    name = task.target
    base, x, y, z = GOALS[task.operation]
    initial = {o.name: [*o.xy, o.size / 2] for o in task.objects}
    samples = []
    for i in range(11):
        held = 1 <= i <= 3
        frame = dict(
            t=i / 20,
            ee=[0, 0, 0.18],
            width=0.04 if held else 0.08,
            objects=deepcopy(initial),
            quat={n: [1, 0, 0, 0] for n in initial},
            speed={n: [0, 0] for n in initial},
            contacts=[],
            supports=[],
        )
        if held:
            frame["objects"][name][2] += 0.1
            frame["contacts"] = [[f"gripper_finger{j}", name] for j in (1, 2)]
        if i >= 4:
            frame["objects"][name] = [x + dx, y + dy, z + task.item(name).size / 2]
            frame["quat"][name] = [cos(yaw / 2), 0, 0, sin(yaw / 2)]
            frame["contacts"] = [[base, name]]
            frame["supports"] = [[base, name]]
        samples.append(frame)
    return samples


@pytest.mark.parametrize("op", GOALS)
@pytest.mark.parametrize("side", [32, 40, 48])
def test_stable_placement_and_inspection(op, side):
    task = colors.load_task(scene(op, size=side))
    frames = trace(task)
    result = score(task, frames)
    assert result["strict"] and result["process"] and result["final"]
    assert result["first_place"] == (task.target, op) and result["failure"] is None
    assert [e["event"] for e in result["events"]] == [
        "contact",
        "lift",
        "release",
        "stable_place",
    ]
    assert not score(task, frames[:-1])["strict"]
    other = task.for_color("blue")
    assert score(other, frames)["failure"] == "wrong_object"
    for wrong in GOALS.keys() - {op}:
        assert (
            score(replace(task, operation=wrong), frames)["failure"] == "wrong_relation"
        )
    measured = geometry(task, frames[-1])
    assert measured["goal"] == op and measured["side_mm"] == side
    assert measured["destination_mm"] == pytest.approx(
        [1000 * v for v in GOALS[op][1:]]
    )
    if op == "place":
        assert measured["allowed_radius_mm"] == [0, 20] and measured["radius_mm"] == 0
    else:
        assert min(measured["clearance_mm"]) > 0


def test_hold_geometry_keeps_the_original_fields():
    task = CubeTask(("red",), "red")
    f = dict(objects={task.target: [0.0, 0.06, 0.1]}, supports=[])
    assert geometry(task, f) == dict(
        goal="hold", color="red", position_mm=[0.0, 60.0, 100.0], supports=[]
    )


@pytest.mark.parametrize(
    "op,offset", [("inside", dict(dy=0.033)), ("on", dict(dx=0.023))]
)
def test_rotated_collision_box_and_size_change_clearance(op, offset):
    small = colors.load_task(scene(op, size=32))
    large = colors.load_task(scene(op, size=48))
    assert score(small, trace(small, **offset))["strict"]
    assert not score(large, trace(large, **offset))["strict"]
    rotated = trace(small, yaw=pi / 4, **offset)
    assert not score(small, rotated)["strict"]
    assert min(geometry(small, rotated[-1])["clearance_mm"]) < 0


def test_release_selection_and_terminal_support_are_independent():
    task = colors.load_task(scene("place"))
    n = task.target
    assert score(task, trace(task, dx=0.020))["strict"]
    assert score(task, trace(task, dy=-0.020))["strict"]
    assert not score(task, trace(task, dx=0.015, dy=-0.015))["strict"]
    assert not score(task, trace(task, dx=0.021))["strict"]
    frames = trace(task)
    for f in frames:
        f["width"] = 0.04
    assert score(task, frames)["failure"] == "no_release"
    frames = trace(task)
    for f in frames[1:4]:
        f["contacts"] = []
    bad = score(task, frames)
    assert bad["masked"] and not bad["strict"] and bad["failure"] == "no_selection"
    for change in ("supports", "gripper", "speed", "drift", "retract", "height"):
        frames = trace(task)
        end = deepcopy(frames[-1])
        end["t"] += 0.05
        if change == "supports":
            end["supports"] = []
        if change == "gripper":
            end["contacts"].append(["gripper_finger1", n])
        if change == "speed":
            end["speed"][n][1] = 0.4
        if change == "drift":
            end["objects"][n][0] += 0.004
        if change == "retract":
            end["ee"] = end["objects"][n]
        if change == "height":
            end["objects"][n][2] += 0.005
        lost = score(task, frames + [end])
        assert lost["process"] and not lost["strict"] and not lost["final"]
        assert lost["failure"] == "structure_lost"


def test_wrist_clearance_only_changes_editor_picks_at_the_workspace_edges():
    pytest.importorskip("robosuite")
    from colors.physics import _cube_orientation

    for split in ("train", "test"):
        for _, _, task in cases(split):
            assert _cube_orientation(task, task.target) is None
    for x, y in [(0, 0), (155, 0), (-155, 60)]:
        task = CubeTask(("red",), "red", positions=((x / 1000, y / 1000),), jitter=0)
        assert _cube_orientation(task, task.target) is None
    for xy in [(-0.155, 0), (-0.170, 0.160)]:
        task = CubeTask(("red",), "red", positions=(xy,), jitter=0)
        assert _cube_orientation(task, task.target).tolist() == [
            [0, 1, 0],
            [1, 0, 0],
            [0, 0, -1],
        ]
    for side, y in [(32, 75), (40, 71), (48, 67)]:
        config = scene(size=side)
        config.update(positions_mm=[[-150, 60], [0, y], [150, 60]], jitter_mm=0)
        task = colors.load_task(config)
        assert _cube_orientation(task, task.target) is not None
        config["positions_mm"][1][1] -= 2
        task = colors.load_task(config)
        assert _cube_orientation(task, task.target) is None


@pytest.mark.parametrize(
    "op,side,target_mm",
    [
        ("hold", 32, [-155, 0]),
        ("hold", 48, [-125, 75]),
        ("place", 40, None),
        ("inside", 48, [-155, 0]),
        ("on", 48, [-170, 160]),
    ],
)
def test_real_mujoco_action_is_specific_to_the_command(op, side, target_mm):
    pytest.importorskip("robosuite")
    config = scene(op, size=side)
    if target_mm is not None:
        config.update(positions_mm=[[-250, 0], target_mm, [150, 60]], jitter_mm=0)
    task = colors.load_task(config)
    with task.make_env() as world:
        frames = [world.state()]
        for action in world.actions():
            world.step(action)
            frames.append(world.state())
        assert 0 < world.d.maxuse_arena < world.m.narena // 2
        assert world.m.narena == 32 * 1024**2
        assert not any(world.d.warning.number)
    assert len(frames) == 201
    assert score(task, frames)["strict"]
    for alternate in {"hold", "place", "inside", "on"} - {op}:
        assert not score(replace(task, operation=alternate), frames)["strict"]
