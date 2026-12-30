"""Guard the data-only training workflow, plan attribution, and bounded collection."""

from collections import Counter
import json

import pytest

import colors
from colors.station import digest
from colors.training_design import COPIES, CUBES, ORDER, VERSION, scenes, read_plan
from scripts.scene_workers import workers_for


def test_resampling_changes_only_training_coordinates(tmp_path):
    a = scenes(CUBES)[0].prompts(0)
    b = scenes(CUBES)[0].prompts(1)
    assert [t.language for t in a] == [t.language for t in b]
    assert a[0].objects != b[0].objects
    assert a[0].episode_id != b[0].episode_id


def test_mixture_uses_bound_expanded_plan(tmp_path):
    data = {s: dict(attempts=[0] * len(scenes(s)), bindings="0" * 64) for s in COPIES}
    data[ORDER]["attempts"][0] = 1
    rows = []
    for scene, attempt in zip(scenes(ORDER), data[ORDER]["attempts"], strict=True):
        for (t, d), task in zip(scene.refs, scene.prompts(attempt), strict=True):
            rows.append((t, d, digest(task.record())))
    data[ORDER]["bindings"] = digest(rows)
    path = tmp_path / "plan.json"

    def write():
        path.write_text(
            json.dumps(
                dict(version=VERSION, suites=data, checksum=digest((VERSION, data)))
            ),
            "utf8",
        )

    write()
    result = colors.check_mixture("colors_length", [ORDER], classic_plan=path)
    assert result["classic_version"] == VERSION
    row = result["sources"][ORDER]
    assert row["episodes"] == row["longer_than_two"] == 2880
    assert row["exposed"] == 12 and row["including_contiguous_segments"] == 36
    assert row["shared_layouts"] == 0
    data[ORDER]["attempts"][0] = 0
    write()
    with pytest.raises(ValueError, match="definitions changed"):
        colors.check_mixture("colors_length", [ORDER], classic_plan=path)
    data[ORDER]["attempts"].pop()
    write()
    with pytest.raises(ValueError, match="Incomplete training plan"):
        read_plan(path)
    path.write_text(
        path.read_text().replace('"attempts": [0', '"attempts": [1'), "utf8"
    )
    with pytest.raises(ValueError, match="checksum"):
        read_plan(path)


def test_worker_limit_adapts_at_boundaries():
    assert workers_for(12, 0, 1.0) == 0
    assert workers_for(12, 6, 1.1) == 3
    assert workers_for(12, 5, 1.9) == 4
    assert workers_for(12, 4, 2.7) == 4
    assert workers_for(12, 4, 6.0) == 5
    assert workers_for(2, 4, 6.0) == 2


def test_nonoverlapping_scene_shuffle_and_masks(tmp_path):
    np = pytest.importorskip("numpy")
    from examples.training_windows import shuffled_refs, tensors_for_episode

    for name in (*COPIES, "colors_matched"):
        ds = colors.load_training(name, root=tmp_path)
        owners = {}
        for worker in range(3):
            for pair in shuffled_refs(ds, 17, workers=3, rank=worker):
                assert pair not in owners
                owners[pair] = worker
        assert Counter(owners.keys()) == Counter(ds.refs())
        assert all(len({owners[ref] for ref in refs}) == 1 for refs in ds.scene_refs())
        assert list(shuffled_refs(ds, 17)) == list(shuffled_refs(ds, 17))
        assert list(shuffled_refs(ds, 17)) != list(shuffled_refs(ds, 18))
    sample = dict(
        time=np.array([0, 1]),
        actions=np.zeros((2, 7, 7)),
        mask=np.ones((2, 7), bool),
        obs=dict(
            language="Test",
            proprio=np.zeros((2, 18)),
            rgb=np.zeros((2, 12, 13, 3), np.uint8),
        ),
        task_id=7,
        demo_id=6,
    )
    sample["mask"][1, -2:] = False
    batch = tensors_for_episode(sample)
    assert batch["action_is_pad"].sum() == 2 and batch["action_is_pad"][1, -1]
    assert batch["observation.images.desk"].shape == (2, 3, 12, 13)
    assert set(batch) == {
        "action",
        "observation.images.desk",
        "language",
        "action_is_pad",
        "observation.state",
    }
    assert batch["action"].dtype == np.float32 and batch["language"] == ["Test"] * 2
