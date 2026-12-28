"""Verify the featured scene and deliberately break one condition at a time."""

from zipfile import ZipFile

import pytest

from scripts.build_pages import DOCS, SCENE_KIT

np = pytest.importorskip("numpy")
pytest.importorskip("h5py")
from examples import check_resets as checker  # noqa: E402


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    root = tmp_path_factory.mktemp("scene")
    with ZipFile(DOCS / SCENE_KIT) as kit:
        for name in ("scene.hdf5", "tasks.json"):
            (root / name).write_bytes(kit.read("One-Scene/" + name))
    return tuple(checker.scene_rows(root))


def test_eight_prompts(sample):
    assert checker.check(reversed(sample)) == dict(
        demonstrations=8,
        scenes=1,
        prompts_per_scene={8: 1},
        target_slots_left_to_right=[2] * 4,
        destination_pairs=4,
        first_close_step={55: 8},
    )


@pytest.mark.parametrize("field", ["desk", "wrist", "state"])
def test_initial_input_changes(sample, field):
    ref, original = sample[1]
    modified = original[field].copy()
    modified.flat[0] = 1 if modified.flat[0] == 0 else 0
    rows = list(sample)
    rows[1] = ref, dict(original, **{field: modified})
    with pytest.raises(ValueError, match="Reset or timing"):
        checker.check(rows)


def test_coverage_and_language(sample):
    with pytest.raises(ValueError, match="Repeated example"):
        checker.check((*sample[:-1], sample[0]))
    with pytest.raises(ValueError, match="Incomplete instruction"):
        checker.check(sample[:-1])
    ref, _ = sample[1]
    with pytest.raises(ValueError, match="Wrong instruction"):
        checker.check([sample[0], (ref, sample[0][1])])
    with pytest.raises(ValueError, match="number of scenes"):
        checker.check(sample, full=True)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("early", "Reset or timing"),
        ("grasp", "Grasp commands differ"),
        ("duplicate", "Identical commands"),
        ("open", "No close command"),
        ("bad", "Invalid actions"),
    ],
)
def test_destination_pair(sample, change, reason):
    # Tasks 3 and 4 move the same cube to two different destinations.
    ref, original = sample[1]
    actions = original["actions"].copy()
    if change == "early":
        actions[2, 14, -1] = 1
    elif change == "grasp":
        actions[2, 15, 0] += 0.01
    elif change == "duplicate":
        actions[:] = sample[0][1]["actions"]
    elif change == "open":
        actions[..., -1] = -1
    else:
        actions[-1, -1, 2] = np.nan
    rows = list(sample)
    rows[1] = ref, dict(original, actions=actions)
    with pytest.raises(ValueError, match=reason):
        checker.check(rows)


def test_intended_image_overlap(monkeypatch):
    shared = {k: (k, k) for k in range(120)}
    images = {
        "val": {k: (k, k) for k in range(360, 390)},
        "id": {**shared, **{k: (k, k) for k in range(120, 240)}},
        "test": {**shared, **{k: (k, k) for k in range(240, 360)}},
    }
    monkeypatch.setattr(checker, "camera_pairs", images.__getitem__)
    train = {-1: (-1, -1)}
    result = checker.check_splits(train)
    assert result.pop("id_test") == 120
    assert len(result) == 5 and not any(result.values())
    with pytest.raises(ValueError, match="train and val"):
        checker.check_splits({-1: (360, 360)})
    # Swapping two images preserves cardinalities but destroys the pairings.
    images["test"][0], images["test"][1] = shared[1], shared[0]
    with pytest.raises(ValueError, match="id and test"):
        checker.check_splits(train)
    images["test"][1] = shared[1]
    with pytest.raises(ValueError, match="Repeated test"):
        checker.check_splits(train)
