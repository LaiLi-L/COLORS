"""Check the frozen training plan, consumer boundary and failure modes without physics."""

from collections import Counter
import json

import pytest

import colors
from colors.cube_data import (
    DATA_VERSION,
    TRAIN_SEEDS,
    plan,
    training_tasks,
    task_file,
    read_index,
    verify_task,
)
from colors.cubes import SUITE
from colors.station import HZ, HORIZON, digest


def test_frozen_training_has_no_repeated_layout_or_eval_overlap():
    tasks = [t for i in range(20) for t in training_tasks(i)]
    assert {t.seed for t in tasks} == set(range(1001, 1051))
    assert len({t.episode_id for t in tasks}) == 1000
    layouts = {tuple(sorted(obj.xy for obj in t.objects)) for t in tasks}
    assert len(layouts) == 1000
    for seed in (1, 43):
        assert not layouts & {
            tuple(sorted(obj.xy for obj in t.objects))
            for t in colors.load(SUITE, seed=seed)
        }
    for i, task in enumerate(colors.load(SUITE)):
        targets = Counter(t.target_color for t in training_tasks(i))
        assert targets == {c: 16 if c == task.target_color else 17 for c in task.colors}
        assert all(
            t.group == "train" and t.colors == task.colors for t in training_tasks(i)
        )
    assert plan()["tasks"] == [
        [t.episode_id for t in training_tasks(i)] for i in range(20)
    ]


def test_task_lookup_is_explicit(tmp_path, monkeypatch):
    suite = colors.load(SUITE)
    with pytest.raises(FileNotFoundError, match="COLORS_DATA"):
        suite.get_task_demonstration(0, root=tmp_path)
    for i in (-1, True, 20, 0.0):
        with pytest.raises(IndexError):
            suite.get_task_demonstration(i)
    with pytest.raises(ValueError, match="Pre-collected"):
        colors.load("colors_towers").demos(0)
    monkeypatch.setenv("COLORS_DATA", str(tmp_path))
    path = task_file(tmp_path, 1)
    path.touch()
    assert suite.get_task_demonstration(1) == str(path)
    assert colors.load(SUITE, split="train").get_task_demonstration(1) == str(path)


def test_index_rejects_wrong_order_or_plan(tmp_path):
    def row(i):
        return dict(
            task_id=i,
            file=task_file(tmp_path, i).name,
            sha256="0" * 64,
            episodes=50,
            steps=10000,
            bytes=40,
        )

    data = dict(
        dataset=DATA_VERSION,
        plan_digest=digest(plan()),
        files=[row(i) for i in range(20)],
    )
    path = tmp_path / "index.json"
    path.write_text(json.dumps(data))
    assert read_index(tmp_path) == data
    data["files"].reverse()
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="receipt"):
        read_index(tmp_path)
    data["plan_digest"] = "unknown"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="plan"):
        read_index(tmp_path)


def test_public_reader_rejects_relabeling_and_corruption(tmp_path, monkeypatch):
    h5py = pytest.importorskip("h5py")
    np = pytest.importorskip("numpy")
    from colors.dataset import fingerprint

    path = task_file(tmp_path, 0)
    suite = colors.load(SUITE)
    with h5py.File(path, "w") as file:
        data = file.create_group("data")
        data.attrs.update(
            dataset=DATA_VERSION,
            source="scripted",
            split="train",
            task_id=0,
            num_demos=len(TRAIN_SEEDS),
            total=HORIZON * len(TRAIN_SEEDS),
            hz=HZ,
            observation_order="pre_action",
            image_orientation="upright",
        )
        for k, t in enumerate(training_tasks(0)):
            group = data.create_group(f"demo_{k}")
            group.attrs.update(
                language=t.language,
                seed=t.seed,
                episode_id=t.episode_id,
                num_samples=HORIZON,
            )
        first = data["demo_0"]
        first["actions"] = np.zeros((HORIZON, 7))
        first["time"] = np.arange(HORIZON) / HZ
        for name, prefix in (("obs", (HORIZON,)), ("terminal", ())):
            g = first.create_group(name)
            g["proprio"] = np.zeros(prefix + (18,))
            g["ee_states"] = np.zeros(prefix + (6,), dtype=np.float32)
            for key in ("agentview_rgb", "eye_in_hand_rgb"):
                g.create_dataset(key, shape=prefix + (224, 224, 3), dtype=np.uint8)
    receipt = dict(
        task_id=0,
        file=path.name,
        episodes=50,
        steps=10000,
        sha256=fingerprint(path),
        bytes=path.stat().st_size,
    )
    path.with_suffix(".json").write_text(json.dumps(receipt))
    core = next(suite.demos(0, root=tmp_path))
    assert set(core) == {"actions", "time", "obs", "terminal"}
    assert set(core["obs"]) == {"rgb", "proprio", "language"}
    assert core["obs"]["language"] == training_tasks(0)[0].language
    with suite.open_demo(0, 0, root=tmp_path) as reader:
        start = reader.read(0, 3, wrist=True)
        assert np.array_equal(start["obs"]["rgb"], core["obs"]["rgb"][:3])
        assert "terminal" not in start
        assert "wrist_rgb" in start["obs"]
        assert reader.read(1, 2)["time"][0] == 1 / HZ
        start["actions"][0, 0] = 10
        assert reader.read(0, 1)["actions"][0, 0] == 0
        for pair in ((0, 0), (1, 0), (-1, 1), (0, HORIZON + 1), (False, 2), (0, 2.0)):
            with pytest.raises(ValueError):
                reader.read(*pair)
        with pytest.raises(ValueError):
            next(reader.windows(0))
    assert next(suite.demos(0, root=tmp_path, wrist=True))["obs"][
        "wrist_rgb"
    ].shape == (200, 224, 224, 3)
    from colors.openpi import training_episodes

    episode = next(training_episodes(0, root=tmp_path))
    assert set(episode) == {
        "observation/image",
        "observation/wrist_image",
        "observation/state",
        "actions",
        "prompt",
    }
    assert episode["observation/state"].shape == (200, 8)
    assert episode["observation/state"].dtype == episode["actions"].dtype == np.float32
    assert episode["prompt"] == training_tasks(0)[0].language
    # A portable ZIP is data only. Never extract its source or require a second
    # directory of training shards to consume the selected task.
    from zipfile import ZipFile
    from colors.cube_archive import PREFIX

    archive = tmp_path / "portable.zip"
    catalog = [
        dict(receipt, task_id=i, file=task_file(tmp_path, i).name) for i in range(20)
    ]
    index = dict(dataset=DATA_VERSION, plan_digest=digest(plan()), files=catalog)
    with ZipFile(archive, "w") as z:
        z.writestr("scripts/bogus.py", "raise RuntimeError()")
        z.writestr(PREFIX + "index.json", json.dumps(index))
        z.writestr(PREFIX + path.with_suffix(".json").name, json.dumps(receipt))
        with z.open(PREFIX + path.name, "w", force_zip64=True) as target:
            target.write(path.read_bytes())
        z.writestr("end-marker", "not HDF5 data")
    before = set(tmp_path.iterdir())
    assert verify_task(0, archive) == receipt
    packed = next(training_episodes(0, root=archive))
    for key in episode:
        np.testing.assert_array_equal(packed[key], episode[key])
    assert before == set(tmp_path.iterdir())
    from colors import cube_data

    loose = tmp_path / "independent"
    loose.mkdir()
    monkeypatch.delenv("COLORS_DATA", raising=False)
    monkeypatch.setattr(cube_data, "DEFAULT_ARCHIVE", archive)
    monkeypatch.setattr(cube_data, "DEFAULT_ROOT", loose)
    assert cube_data.demo_root() == archive
    assert cube_data.data_root() == loose
    assert cube_data.demo_root(loose) == loose
    assert next(suite.demos(0))["obs"]["language"] == training_tasks(0)[0].language
    monkeypatch.setenv("COLORS_DATA", str(loose))
    with pytest.raises(FileNotFoundError):
        next(suite.demos(0))
    monkeypatch.delenv("COLORS_DATA")
    (loose / "index.json").write_text(json.dumps(dict(index, other=True)))
    with pytest.raises(ValueError, match="catalogs"):
        cube_data.demo_root()
    task_file(loose, 1).touch()
    assert cube_data.demo_root() == loose
    with pytest.raises(ValueError, match="standalone"):
        suite.get_task_demonstration(0, root=archive)
    with pytest.raises(ValueError, match="Missing"):
        verify_task(1, archive)
    with h5py.File(path, "r+") as file:
        file["data/demo_49"].attrs["language"] = "Wrong instruction."
    with pytest.raises(ValueError, match="Damaged"):
        verify_task(0, tmp_path)
    with pytest.raises(ValueError, match="instruction"):
        next(suite.demos(0, root=tmp_path, verify=False))


def test_zip_member_is_bounded_and_validated(tmp_path):
    from hashlib import sha256
    from zipfile import ZipFile, ZIP_DEFLATED
    from colors.cube_archive import PREFIX, shard

    source = b"0123456789"
    rec = dict(file="test.hdf5", bytes=len(source), sha256=sha256(source).hexdigest())
    archive = tmp_path / "fixture.zip"

    def write(data=source, compression=0, receipt=rec):
        with ZipFile(archive, "w") as z:
            z.writestr("other", b"unrelated")
            z.writestr(PREFIX + "test.json", json.dumps(receipt))
            z.writestr(PREFIX + "test.hdf5", data, compress_type=compression)
            z.writestr("suffix", b"hidden")

    write()
    with shard(archive, rec, verify=True) as stream:
        assert stream.read(2) == b"01"
        assert stream.seek(-1, 1) == 1
        assert stream.read(3) == b"123"
        assert stream.seek(-1, 2) == 9
        assert stream.read(30) == b"9" and not stream.read(1)
        with pytest.raises(ValueError):
            stream.seek(-1)
    for args, error in [
        (dict(data=b"9" * 10), "Damaged"),
        (dict(data=b"abc"), "recorded size"),
        (dict(compression=ZIP_DEFLATED), "uncompressed"),
        (dict(receipt=dict(rec, bytes=3)), "Inconsistent"),
    ]:
        write(**args)
        with pytest.raises(ValueError, match=error), shard(archive, rec, verify=True):
            pytest.fail("Invalid archive accepted")
    write()
    with ZipFile(archive, "a") as z, pytest.warns(UserWarning, match="Duplicate"):
        z.writestr(PREFIX + "test.hdf5", source)
    with (
        pytest.raises(ValueError, match="duplicate"),
        shard(archive, rec, verify=False),
    ):
        pytest.fail("Duplicate archive entry accepted")
