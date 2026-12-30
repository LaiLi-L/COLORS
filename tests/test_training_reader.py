"""Exercise the training API with a small sparse HDF5 fixture and no simulator."""

from hashlib import sha256
import json

import pytest

import colors
from colors.classic_data import ClassicReader, _shard_counts
from colors.demo_reader import IMAGE, VIEWS
from colors.station import HZ, digest
from colors.training_design import CUBES, VERSION, scenes

np = pytest.importorskip("numpy")
h5py = pytest.importorskip("h5py")


def episode(g):
    scene = scenes(CUBES)[1]
    task = scene.prompts()[0]
    tid, did = scene.refs[0]
    n = 200
    g.attrs.update(
        task_id=tid,
        demo_id=did,
        episode_id=task.episode_id,
        language=task.language,
        task_digest=digest(task.record()),
        camera_stride=5,
        num_samples=n,
        scene=1,
        attempt=0,
        active_steps=109,
    )
    g["time"] = np.arange(n) / HZ
    actions = np.zeros((n, 7))
    actions[:, 0] = np.arange(n) / n
    actions[:59, 6] = -1
    actions[59:, 6] = 1
    g["actions"] = actions
    states = np.zeros((n + 1, 58))
    target = [o.name for o in task.objects].index(task.steps[0][0])
    states[89:, 12 + 7 * target] = 0.15
    g["states"] = states[:-1]
    g["terminal/states"] = states[-1]
    for field, k in (("proprio", 18), ("ee_states", 6)):
        vals = np.broadcast_to(np.arange(n + 1)[:, None], (n + 1, k))
        g["obs/" + field] = vals[:-1]
        g["terminal/" + field] = vals[-1]
    times = np.arange(0, n + 1, 5)
    g["cameras/step"] = times
    for i, field in enumerate(VIEWS):
        views = g.create_dataset(
            "cameras/" + field, (len(times), *IMAGE), dtype="u1", chunks=(1, 56, 56, 3)
        )
        views[:, 0, 0, 0] = times
        views[:, 0, 0, 1] = i
    return scene, task


@pytest.fixture
def sample(tmp_path):
    with h5py.File(tmp_path / "mini.hdf5", "w") as h:
        g = h.create_group("episode")
        scene, task = episode(g)
        yield ClassicReader(g, task, scene, 0, 0)


@pytest.mark.parametrize("steps", [5, 10, 20])
def test_windows_include_first_control_closure_and_last_active_tick(sample, steps):
    data = sample.chunks(steps, wrist=True)
    offsets = np.arange(0, 109, steps)
    assert sample.active_steps == 109
    assert data["mask"].dtype == bool
    assert data["mask"].sum() == 109
    assert np.all(data["actions"][~data["mask"]] == 0)
    np.testing.assert_array_equal(data["time"], offsets / HZ)
    raw = sample.trajectory()["actions"]
    np.testing.assert_array_equal(raw[:109], data["actions"][data["mask"]])
    for i, key in enumerate(("rgb", "wrist_rgb")):
        images = data["obs"][key]
        assert images.dtype == np.uint8
        np.testing.assert_array_equal(images[:, 0, 0, 0], offsets)
        assert (images[:, 0, 0, 1] == i).all()
    assert set(data["obs"]) == {"language", "rgb", "wrist_rgb", "proprio", "ee_states"}
    k, j = divmod(59, steps)
    assert data["actions"][k, j, 6] == 1 and raw[58, 6] == -1
    assert data["mask"][k, j]
    assert "terminal" not in data
    assert "wrist_rgb" not in sample.chunks(steps)["obs"]
    full = sample.chunks(steps, trim_hold=False)
    assert full["mask"].all()
    np.testing.assert_array_equal(full["actions"].reshape(-1, 7), raw)


def test_different_prediction_and_execution_periods(sample):
    data = sample.chunks(13, stride=5)
    for i, t in enumerate(range(0, 109, 5)):
        valid = min(13, 109 - t)
        assert data["mask"][i].sum() == valid
        np.testing.assert_array_equal(
            data["actions"][i, :valid], sample.trajectory(t, t + valid)["actions"]
        )
    # Sparse reads exactly on a camera boundary do not require rendering.
    row = sample.read(55, 56, wrist=True)
    assert row["obs"]["rgb"][0, 0, 0, 0] == 55
    assert row["obs"]["proprio"][0, 0] == 55
    assert "terminal" not in row
    sample20 = sample.decisions(wrist=True)
    assert sample20["terminal"]["wrist_rgb"][0, 0, 0] == 200
    assert sample20["actions"].shape == (10, 20, 7)


def test_invalid_windows_are_rejected(sample):
    for size in (0, -5, True, 1.5, 201, 3):
        with pytest.raises(ValueError):
            sample.chunks(size)
    for stride in (0, -5, True, 1.0, 201, 7):
        with pytest.raises(ValueError):
            sample.chunks(20, stride=stride)
    with pytest.raises(ValueError):
        sample.chunks(10, trim_hold="false")


@pytest.mark.parametrize(
    "mutation", ["duration", "grip", "prompt", "step", "scene", "clock", "target"]
)
def test_wrong_bindings_and_trim_are_rejected(tmp_path, mutation):
    with h5py.File(tmp_path / "bad.h5", "w") as f:
        sc, t = episode(f)
        if mutation == "duration":
            f.attrs["active_steps"] = 60
        if mutation == "grip":
            f["actions"][58, 6] = 0
        if mutation == "prompt":
            f.attrs["language"] = "another instruction"
        if mutation == "step":
            f["cameras/step"][2] = 11
        if mutation == "scene":
            f.attrs["scene"] = 0
        if mutation == "clock":
            f["time"][0] = 0.05
        if mutation == "target":
            f.attrs["task_digest"] = "0" * 64
        with pytest.raises(ValueError):
            ClassicReader(f, t, sc, 0, 0)


def test_partial_install_seals_one_shard_and_never_falls_back(tmp_path, monkeypatch):
    from colors import archive, classic_data

    monkeypatch.setattr(classic_data, "_installed", lambda: None)
    ds = colors.load_training(CUBES, root=tmp_path)
    path, key = ds.location(0, 3)
    count, steps, frames = _shard_counts(CUBES, 0)
    path.parent.mkdir()
    with h5py.File(path, "x") as h:
        data = h.create_group("data")
        data.attrs.update(
            dataset=VERSION,
            suite=CUBES,
            split="train",
            source="scripted",
            total=steps,
            num_demos=count,
            shard=0,
            manifest_digest="a" * 64,
            image_orientation="upright",
            observation_order="pre_action",
            hz=HZ,
            camera_stride=5,
        )
        for i in range(count):
            data.create_group(f"demo_{i}")
        episode(h[key])
    meta = dict(
        version=VERSION,
        suite=CUBES,
        number=0,
        file=path.name,
        bytes=path.stat().st_size,
        episodes=count,
        steps=steps,
        views=frames,
        calls=frames,
        content="b" * 64,
        source="a" * 64,
        attempts=[0] * 50,
        slow=[False] * 50,
        sha256=sha256(path.read_bytes()).hexdigest(),
    )
    receipt = path.with_suffix(".json")
    receipt.write_text(json.dumps(meta), "utf8")
    original = archive.file_hash
    calls = []

    def track(p):
        calls.append(p)
        return original(p)

    monkeypatch.setattr(archive, "file_hash", track)
    assert [row["demo_id"] for row in ds.iter_chunks([(0, 3), (0, 3)])] == [3, 3]
    assert calls == [path]
    # A pinned edition opens a bare shard. Any conflicting local receipt fails.
    pin = {path.name: dict(meta)}
    monkeypatch.setattr(classic_data, "_installed", lambda: pin)
    receipt.rename(receipt.with_suffix(".saved"))
    assert next(ds.iter_chunks([(0, 3)]))["demo_id"] == 3
    receipt.write_text(json.dumps(dict(meta, sha256="0" * 64)), "utf8")
    with pytest.raises(ValueError, match="installed"):
        ds.get_demo_task(0, 3)
    receipt.write_text(json.dumps(meta), "utf8")
    monkeypatch.setattr(classic_data, "_installed", lambda: None)
    with pytest.raises(FileNotFoundError):
        ds.get_demo_task(1, 0)
    with h5py.File(path, "r+") as h:
        h[key]["actions"][0, 2] = 0.25
    with pytest.raises(ValueError, match="checksum"):
        next(ds.iter_chunks([(0, 3)]))
    meta["attempts"][1] = False
    receipt.write_text(json.dumps(meta), "utf8")
    with pytest.raises(ValueError, match="receipt"):
        ds.get_demo_task(0, 3)


def test_contrasts_needs_only_one_hdf5_and_a_trusted_index(tmp_path, monkeypatch):
    from colors import demonstrations as demo
    from colors.dataset import fingerprint

    name = "colors_matched"
    directory = tmp_path / name
    directory.mkdir()
    assert colors.load_training(name, root=tmp_path).root == directory
    path = directory / demo.shard_name(name, 0)
    path.write_bytes(b"single local test fixture")
    expected = dict(
        suite=name,
        manifest_digest="a" * 64,
        num_demos=50,
        total=10000,
        dataset=demo.MATCHED_VERSION,
    )
    record = dict(
        suite=name,
        file=path.name,
        bytes=path.stat().st_size,
        manifest_digest=expected["manifest_digest"],
        sha256=fingerprint(path),
        episodes=50,
        steps=10000,
    )
    pin = tmp_path / "resources" / demo.MATCHED_INDEX
    pin.parent.mkdir()
    pin.write_text(json.dumps(dict(dataset=demo.MATCHED_VERSION, files=[record])))
    monkeypatch.setattr(demo, "__file__", str(tmp_path / "demonstrations.py"))
    assert demo.receipt(path, expected) == record
    path.with_suffix(".json").write_text(json.dumps(dict(record, sha256="1" * 64)))
    with pytest.raises(ValueError, match="installed"):
        demo.receipt(path, expected)
    local = directory / demo.MATCHED_INDEX
    local.write_bytes(pin.read_bytes())
    train = colors.load_training(name, root=tmp_path)
    assert train._evidence(path) == local
    assert demo.receipt(path, expected) == record
    path.write_bytes(b"different local test data")
    with pytest.raises(ValueError, match="receipt"):
        demo.receipt(path, expected)


def test_installed_classic_index_is_complete_and_ordered(tmp_path, monkeypatch):
    from colors import classic_data as c

    path = tmp_path / "resources" / c.INDEX
    path.parent.mkdir()
    monkeypatch.setattr(c, "__file__", str(tmp_path / "classic_data.py"))
    rows = [
        dict(file=c.shard_name(name, n))
        for name in c.COPIES
        for n in range(c.shard_count(name))
    ]
    assert len(rows) == 208
    for items in (rows, rows[:-1], rows[::-1], rows[:-1] + [rows[0]]):
        path.write_text(
            json.dumps(dict(dataset=VERSION, files=items, digest=digest(items)))
        )
        if items == rows:
            assert len(c._installed.__wrapped__()) == 208
        else:
            with pytest.raises(ValueError, match="index"):
                c._installed.__wrapped__()
    sidecar = dict(
        renderer="local",
        **{
            k: None
            for k in (
                "version",
                "suite",
                "number",
                "file",
                "bytes",
                "sha256",
                "episodes",
                "steps",
                "views",
                "calls",
                "content",
                "source",
                "attempts",
                "slow",
            )
        },
    )
    assert "renderer" not in c.public_receipt(sidecar)


def test_index_refuses_an_incomplete_collection():
    from scripts.index_classic import index

    with pytest.raises(ValueError, match="Complete"):
        index(None, {}, dict(version=VERSION, coverage_complete=False))
