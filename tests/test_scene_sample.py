"""Keep the compact scene reader usable without COLORS or a simulator."""

import json

import pytest

np = pytest.importorskip("numpy")
h5py = pytest.importorskip("h5py")
from examples.read_scene import read_scene  # noqa: E402


@pytest.fixture
def scene(tmp_path):
    refs = [{"episode_id": f"episode-{i}"} for i in range(8)]
    (tmp_path / "tasks.json").write_text(json.dumps({"tasks": refs}), encoding="utf8")
    with h5py.File(tmp_path / "scene.hdf5", "w") as file:
        for i, ref in enumerate(refs):
            group = file.create_group(f"data/demo_{i}")
            group.attrs.update(episode_id=ref["episode_id"], language=f"Prompt {i}")
            group["actions"] = i + np.arange(1400).reshape(200, 7)
            group["obs/proprio"] = np.repeat(np.arange(200)[:, None], 18, axis=1)
            ticks = np.arange(0, 201, 20)
            group["cameras/step"] = ticks
            pixels = ticks.astype("uint8")[:, None, None, None]
            group["cameras/agentview_rgb"] = pixels
            group["cameras/eye_in_hand_rgb"] = pixels + 1
    return tmp_path


def test_scene_uses_the_pre_action_pair(scene):
    rows = list(read_scene(scene))
    assert len(rows) == 8
    for i, (ref, item) in enumerate(rows):
        assert ref["episode_id"] == f"episode-{i}"
        assert item["language"] == f"Prompt {i}"
        np.testing.assert_array_equal(item["state"][:, 0], np.arange(0, 200, 20))
        np.testing.assert_array_equal(item["desk"].ravel(), item["state"][:, 0])
        np.testing.assert_array_equal(item["wrist"].ravel(), item["desk"].ravel() + 1)
        assert item["actions"].shape == (10, 20, 7)
        np.testing.assert_array_equal(item["actions"].ravel(), i + np.arange(1400))


@pytest.mark.parametrize(
    "error, reason",
    [
        ("duplicate", "distinct"),
        ("reordered", "order"),
        ("clock", "clock"),
        ("wrist", "Initial observations"),
        ("state", "Initial observations"),
    ],
)
def test_scene_detects_reference_and_alignment_errors(scene, error, reason):
    if error in ("duplicate", "reordered"):
        path = scene / "tasks.json"
        refs = json.loads(path.read_text(encoding="utf8"))["tasks"]
        refs[0], refs[1] = refs[1], refs[0 if error == "reordered" else 1]
        path.write_text(json.dumps({"tasks": refs}), encoding="utf8")
    else:
        key = {
            "clock": "cameras/step",
            "wrist": "cameras/eye_in_hand_rgb",
            "state": "obs/proprio",
        }[error]
        with h5py.File(scene / "scene.hdf5", "r+") as file:
            file[f"data/demo_7/{key}"][0] = 99
    with pytest.raises(ValueError, match=reason):
        list(read_scene(scene))
