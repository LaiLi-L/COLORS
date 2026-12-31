"""Registry, distribution and training-only demonstration boundaries."""

import json
from dataclasses import replace

import pytest

import colors
from colors.catalog import CORE_ROOT
from colors.cli import main
from colors.cube_data import training_tasks
from colors.demonstrations import shard_metadata, shard_tasks, validate_shard


def test_replay_errors_group_the_correct_positions_and_velocities():
    from colors.playback import _field_errors

    peak = [0.0] * 18
    peak[6], peak[7], peak[15], peak[16] = 1.0, 2.0, 3.0, 4.0
    assert _field_errors(peak) == dict(
        arm_position_rad=1.0,
        finger_position_m=2.0,
        arm_velocity_rad_s=3.0,
        finger_velocity_m_s=4.0,
    )


def test_release_catalog_reproduces_frozen_records(capsys):
    report = colors.verify_catalog()
    assert len(report) == 8
    assert len(colors.list_suites(category="benchmark")) == 5
    assert len(colors.list_suites(category="diagnostic")) == 3
    assert (
        report["colors_pairs"]["checks"]["heldout_visible_as_training_distractors"] == 0
    )
    assert report["colors_core"]["checks"]["pair_coverage"] == {
        "01": 30,
        "02": 60,
        "12": 50,
    }
    assert report["CUBES-COLORS"]["checks"]["main"] == 60
    assert report["colors_length"]["checks"]["training_layouts"] == 10
    main(["list", "--json"])
    data = json.loads(capsys.readouterr().out)
    assert tuple(d["name"] for d in data) == colors.list_suites(series="all")
    assert sum(d["demonstrations"] for d in data) == 20520
    for d in data:
        if d["category"] == "benchmark":
            files = colors.training_files(d["name"])
            assert d["demonstrations"] == sum(f["episodes"] for f in files)
            assert d["demonstrations"] == d["splits"]["train"] * d["demos_per_task"]
    main(["list", "--series", "classic", "--json"])
    classic = json.loads(capsys.readouterr().out)
    assert tuple(d["name"] for d in classic) == colors.list_suites(series="classic")
    assert sum(d["demonstrations"] for d in classic) == 14520
    assert colors.describe("cubes-colors").name == "CUBES-COLORS"
    with pytest.raises(ValueError):
        colors.describe("colors_tiny")
    with pytest.raises(ValueError):
        colors.list_suites(category="other")


def test_manifest_may_not_supply_train_data():
    with pytest.raises(ValueError):
        colors.load("colors_core", manifest=CORE_ROOT, split="train")
    assert len(colors.load("colors_core", split="test")) == 540
    assert len(colors.load("colors_core", split="val")) == 60
    assert len(colors.load("colors_core", split="train")) == 180
    with pytest.raises(ValueError):
        colors.load("colors_core", split="id").demos(0)
    with pytest.raises(ValueError):
        colors.load("colors_questions").demos(0)
    with pytest.raises(ValueError):
        colors.load("colors_order_language", split="train", fold=1).get_demo_task(0)


def test_demo_task_ids_and_layouts_are_training_only():
    cubes = colors.load("CUBES-COLORS")
    assert cubes.get_demo_task(2, 49) == training_tasks(2)[49]
    assert len(cubes.demo_groups(0)) == 50
    for i in (-1, 50, True, 1.2):
        with pytest.raises(IndexError):
            cubes.get_demo_task(0, i)
    order = colors.load("colors_order_language", split="train")
    tasks = [order.get_demo_task(0, i) for i in range(10)]
    assert tasks[0] == order[0]
    assert len({t.family for t in tasks}) == 10
    assert {t.language for t in tasks} == {order[0].language}
    assert order.demo_groups(0)[9] == "data/demo_9"
    pairs = colors.load("colors_pairs", split="train")
    assert pairs.demo_groups(21) == ("data/demo_1",)
    assert pairs.get_demo_task(21) == pairs[21]
    altered = colors.load("colors_pairs", split="train")
    altered.tasks = (replace(altered[0], episode_id="unregistered"),)
    with pytest.raises(ValueError, match="registered"):
        altered.demo_groups(0)


def test_station_shard_read_and_tamper(tmp_path):
    h5py = pytest.importorskip("h5py")
    np = pytest.importorskip("numpy")
    from colors.dataset import fingerprint
    from colors.station import digest
    from colors.demonstrations import receipt, shard_name

    suite = colors.load("colors_pairs", split="train")
    name = suite.name
    tasks = shard_tasks(name, 0)
    path = tmp_path / shard_name(name, 0)
    metadata = shard_metadata(name, tasks, 0)
    with h5py.File(path, "x") as file:
        data = file.create_group("data")
        data.attrs.update(metadata)
        for i, task in enumerate(tasks):
            g = data.create_group(f"demo_{i}")
            g.attrs.update(
                task_id=i,
                language=task.language,
                num_samples=200,
                episode_id=task.episode_id,
                task_digest=digest(task.record()),
            )
        g = data["demo_2"]
        for key, prefix in (("obs", (200,)), ("terminal", ())):
            g.create_dataset(
                key + "/agentview_rgb",
                shape=prefix + (224, 224, 3),
                dtype="u1",
                fillvalue=10,
            )
            g.create_dataset(
                key + "/proprio", shape=prefix + (18,), dtype="f8", fillvalue=0
            )
        g["time"] = np.arange(200) / 20
        g["actions"] = np.zeros((200, 7))
        validate_shard(data, metadata, tasks)
    info = dict(
        file=path.name,
        suite=name,
        manifest_digest=metadata["manifest_digest"],
        bytes=path.stat().st_size,
        episodes=20,
        steps=4000,
        sha256=fingerprint(path),
    )
    path.with_suffix(".json").write_text(json.dumps(info))
    assert receipt(path, metadata) == info
    sample = suite.get_demo(2, root=tmp_path)
    assert sample["obs"]["language"] == suite[2].language
    assert set(sample["obs"]) == {"rgb", "language", "proprio"}
    assert sample["obs"]["rgb"].shape == (200, 224, 224, 3)
    assert sample["terminal"]["rgb"].shape == (224, 224, 3)
    with suite.open_demo(2, root=tmp_path) as episode:
        assert len(episode) == 200 and episode.language == suite[2].language
        assert "terminal" not in episode.read(0, 1)
        assert episode.read(199)["terminal"]["rgb"].shape == (224, 224, 3)
        assert [len(p["actions"]) for p in episode.windows(49)] == [49, 49, 49, 49, 4]
    with pytest.raises(ValueError, match="closed"):
        episode.read(0, 1)
    with h5py.File(path, "r+") as h:
        h["data/demo_2"].attrs["language"] = "wrong"
    with pytest.raises(ValueError, match="receipt"):
        suite.get_demo(2, root=tmp_path)
    with pytest.raises(ValueError, match="instruction"):
        suite.get_demo(2, root=tmp_path, verify=False)
