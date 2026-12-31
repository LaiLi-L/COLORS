"""Rebuild the design without the simulator. Exercise both camera clocks."""

from dataclasses import replace
import json

import pytest

import colors
from colors.cli import main
from colors.matched import NAME, blocks, layout_attempts, train_groups, VERSION
from colors.matched_checks import slot
from colors.matched_data import (
    MatchedReader,
    TICKS,
    VIEWS,
    same_scene,
    validate_structure,
)


def test_registered_series_is_separate_from_classic():
    assert colors.list_suites(series="matched") == (NAME,)
    assert colors.list_suites(series="all") == colors.list_suites() + (NAME,)
    assert colors.list_suites(series="matched", category="diagnostic") == ()
    assert colors.describe(NAME).demonstrations == 6000
    assert colors.describe(NAME).demos_per_task == 50
    report = colors.verify_catalog(NAME)[NAME]
    assert report["protocol"] == VERSION
    assert report["counts"] == dict(train=120, val=120, id=1440, test=1440)
    assert report["checks"]["marginal_counts"] == {
        "01": {"distinct": 24, "count": 5},
        "02": {"distinct": 60, "count": 2},
        "12": {"distinct": 40, "count": 3},
    }
    assert report["checks"]["pairs_per_axis"] == 1440
    assert report["checks"]["training_layouts"] == 1140
    assert report["checks"]["episodes"] == 6000
    assert len(colors.evaluation_plan(NAME)) == 2880


def test_matched_control_and_registered_references():
    train = colors.load(NAME, split="train")
    starts = train.get_task_init_states(4)
    assert len(starts) == len(set(starts)) == 50
    for i, obj in enumerate(starts):
        assert train.get_demo_task(4, i).objects == obj
    assert len(same_scene(0, 0)) == 4
    assert len(same_scene(4, 26)) == 8
    assert (44, 26) in same_scene(4, 26)
    for split in ("train", "id", "test", "val"):
        t = colors.load(NAME, split=split)[0]
        ref = colors.task_reference(NAME, split=split)
        assert colors.load_task(ref) == t
        if split in ("id", "test"):
            assert ref["kind"] == "matched"
            for key in ("color", "shape", "space", "position"):
                peer = colors.compare(t, key)
                assert colors.compare(peer, key) == t
                assert (peer.language == t.language) == (key == "position")
                if key == "position":
                    assert slot(peer) != slot(t)
            with pytest.raises(ValueError):
                colors.load_task(dict(ref, extra=1))
            with pytest.raises(ValueError):
                colors.compare(replace(t, target="obj9"), "shape")
        else:
            with pytest.raises(ValueError):
                colors.compare(t, "color")
    assert colors.load_task(
        colors.task_reference(NAME, 4, demo_id=49)
    ) == train.get_demo_task(4, 49)
    with pytest.raises(ValueError):
        colors.load(NAME, split="test").get_demo_task(0)
    for invalid in (-1, 50, True, 0.1):
        with pytest.raises(IndexError):
            train.get_demo_task(0, invalid)
    for kw in (dict(seed=0), dict(fold=0), dict(split="eval"), dict(template="direct")):
        with pytest.raises(ValueError):
            colors.load(NAME, **kw)
    plan = colors.fetch_demos(NAME, 0, dry_run=True)
    assert [r["file"] for r in plan["files"]] == ["Primitives-Contrasts_000.hdf5"]


def test_fixed_layout_retries_and_mixture():
    key = blocks("train")[0].key
    for bad in (
        [],
        {blocks("eval")[0].key: 1},
        {blocks("val")[0].key: 1},
        {"other": 1},
        {key: 0},
        {key: 64},
        {key: True},
    ):
        with pytest.raises(ValueError):
            layout_attempts(bad)
    assert layout_attempts({key: 1}) == {key: 1}
    r = colors.check_mixture(NAME, [NAME])
    assert r["held_out"] == 120 and r["exposed"] == 0 and not r["overlap"]
    assert r["sources"][NAME]["episodes"] == 6000
    assert colors.check_mixture(NAME, ["colors_core"])["exposed"] > 0


def test_commands(capsys):
    main(["list", "--series", "matched", "--json"])
    assert [r["name"] for r in json.loads(capsys.readouterr().out)] == [NAME]
    main(["compare", "--axis", "position", "--json"])
    pair = json.loads(capsys.readouterr().out)
    assert colors.compare(colors.load_task(pair["A"]), "position") == colors.load_task(
        pair["B"]
    )
    main(["task", "--suite", NAME, "--split", "test", "--task-id", "3"])
    assert colors.load(NAME, split="test")[3].language in capsys.readouterr().out
    main(["list", "--all", "--json"])
    rows = json.loads(capsys.readouterr().out)
    assert (
        len([r for r in rows if r["name"] == NAME and r["category"] == "benchmark"])
        == 1
    )


def _episode(group, task):
    np = pytest.importorskip("numpy")
    group.attrs["language"] = task.language
    group.create_dataset("actions", data=np.tile(np.arange(200)[:, None] / 200, (1, 7)))
    group.create_dataset("time", data=np.arange(200) / 20)
    for name, width in (
        ("states", 71),
        ("robot_states", 8),
        ("obs/proprio", 18),
        ("obs/ee_states", 6),
        ("obs/joint_states", 7),
        ("obs/gripper_states", 2),
    ):
        group.create_dataset(name, data=np.tile(np.arange(200)[:, None], (1, width)))
        if name in ("states", "obs/proprio", "obs/ee_states"):
            group.create_dataset(
                "terminal/" + name.split("/")[-1], data=np.full(width, 200)
            )
    for k in ("dones", "rewards"):
        group.create_dataset(k, data=np.arange(200) == 199)
    group.create_dataset("cameras/step", data=TICKS)
    for j, k in enumerate(VIEWS):
        d = group.create_dataset("cameras/" + k, shape=(11, 224, 224, 3), dtype="u1")
        d[:, 0, 0, 0] = np.array(TICKS) + j


def test_decision_boundaries_and_terminal(tmp_path):
    h5py = pytest.importorskip("h5py")
    np = pytest.importorskip("numpy")
    task = train_groups()[0][1]
    with h5py.File(tmp_path / "demo.h5", "w") as f:
        g = f.create_group("demo")
        _episode(g, task)
        validate_structure(g)
        reader = MatchedReader(g, task)
        assert not reader.dense
        sample = reader.decisions(wrist=True)
        assert sample["actions"].shape == (10, 20, 7)
        assert np.array_equal(
            sample["actions"].reshape(-1, 7), reader.trajectory()["actions"]
        )
        assert sample["actions"][4, 0, 0] == 0.4
        assert sample["time"][4] == 4 and sample["obs"]["proprio"][4, 0] == 80
        assert sample["obs"]["rgb"][4, 0, 0, 0] == 80
        assert sample["obs"]["wrist_rgb"][4, 0, 0, 0] == 81
        assert sample["terminal"]["rgb"][0, 0, 0] == 200
        assert "terminal" not in reader.read(80, 81, wrist=True)
        assert set(reader.read(0, 1)["obs"]) == {"rgb", "language", "proprio"}
        for invalid in ((-1, 1), (1, 1), (0, 201), (True, 2)):
            with pytest.raises(ValueError):
                reader.read(*invalid)
        g["cameras/step"][1] = 19
        with pytest.raises(ValueError, match="timestamps"):
            validate_structure(g)
        g["cameras/step"][1] = 20
        for k in VIEWS:
            g.create_dataset(
                "obs/" + k, shape=(200, 224, 224, 3), dtype="u1", fillvalue=9
            )
            g.create_dataset(
                "terminal/" + k, shape=(224, 224, 3), dtype="u1", fillvalue=19
            )
        dense = MatchedReader(g, task)
        validate_structure(g)
        assert dense.dense and len(dense.camera_steps) == 201
        last = dense.read(199, wrist=True)
        assert last["obs"]["wrist_rgb"][0, 0, 0, 0] == 9
        assert last["terminal"]["wrist_rgb"][0, 0, 0] == 19
    with pytest.raises(ValueError, match="closed"):
        reader.decisions()


def test_frozen_approaches_preserve_training_families_and_replay_panel():
    pytest.importorskip("h5py")
    from colors.matched import motion_profile, settled_scenes
    from scripts.replay_matched import panel

    groups = train_groups()
    settled = settled_scenes()
    assert len(settled) == 108
    adjusted = {
        (i, j)
        for i, demos in enumerate(groups)
        for j, task in enumerate(demos)
        if task.family in settled
    }
    assert len(adjusted) == 596
    assert adjusted <= set(panel())
    for i, j in adjusted:
        task = groups[i][j]
        assert motion_profile(task) == motion_profile(task, settled=True)
        assert motion_profile(task)["timing"][:2] == (32, 30)
    held_out = colors.load(NAME, split="test")[0]
    assert motion_profile(held_out) == {}
    with pytest.raises(ValueError, match="evaluation"):
        motion_profile(held_out, settled=True)


def test_preclose_guard_checks_every_frame_and_gripper_phase():
    np = pytest.importorskip("numpy")
    from scripts.collect_matched import approach_ok

    task = train_groups()[0][0]
    states = np.zeros((201, 71))
    objects = states[:, 10:38].reshape(201, 4, 7)
    for i, obj in enumerate(task.objects):
        x, y = obj.xy
        objects[:, i, :4] = [-y, x, 0.02, 1]
    slot = next(i for i, o in enumerate(task.objects) if o.name == task.target)
    pose = np.zeros((201, 8))
    pose[:, :2] = objects[:, slot, :2]
    actions = np.zeros((200, 7))
    actions[62:165, 6] = 1

    def ok():
        return approach_ok(task, states, pose, actions, settled=True)

    assert ok()
    objects[60, slot, 0] += 0.003
    assert not ok()  # The object returns to its initial position before closing.
    objects[60, slot] = objects[0, slot]
    objects[61, slot, 3:7] = [0, 1, 0, 0]
    assert not ok()
    objects[61, slot] = objects[0, slot]
    pose[62, 1] += 0.006
    assert not ok()
    pose[62] = pose[0]
    objects[63, slot, 0] += 0.03
    assert ok()
    actions[61, 6] = 1
    with pytest.raises(ValueError, match="gripper timing"):
        ok()


def test_matched_graphics_and_example():
    from pathlib import Path
    from scripts.suite_cards import heading

    root = Path(__file__).resolve().parents[1]
    title, assets = heading(NAME)
    assert all(
        title in (root / p).read_text(encoding="utf8")
        for p in ("README.md", "README.zh-CN.md")
    )
    assert all(
        (root / "docs" / name).read_text(encoding="utf8") == svg
        for name, svg in assets.items()
    )
    assert (root / "docs/demos/colors_matched.mp4").stat().st_size > 10_000
