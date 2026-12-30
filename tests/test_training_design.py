"""Training schedules, separate from the v1.0 task registries and data files."""

from collections import Counter

import pytest
import colors
from colors.classic_data import groups, locate, shard_count
from colors.demonstrations import registered
from colors.training_design import COPIES, CORE, CUBES, LENGTH, ORDER, PAIRS, scenes
from colors.binary import pair_group
from colors.contrast import check_query
from colors.corpus import layout_key


@pytest.mark.parametrize(
    "name,count,resets,prompts,shards",
    [
        (CUBES, 3000, 1000, 3, 20),
        (PAIRS, 2880, 1440, 2, 36),
        (CORE, 2880, 1440, 2, 36),
        (ORDER, 2880, 240, 12, 80),
        (LENGTH, 2880, 180, 16, 36),
    ],
)
def test_training_grid_without_data_or_simulator(
    tmp_path, name, count, resets, prompts, shards
):
    train = colors.load_training(name, root=tmp_path)
    assert len(train) == len(registered(name))
    assert train.demonstrations == count
    assert len(scenes(name)) == resets
    assert all(len(s.refs) == prompts for s in scenes(name))
    refs = tuple(train.refs())
    assert len(refs) == len(set(refs)) == count
    assert set(refs) == {
        (tid, did) for tid in range(len(train)) for did in range(COPIES[name])
    }
    assert shard_count(name) == shards
    for shard in range(shards):
        path = None
        j = 0
        for scene in groups(name, shard):
            for i, ref in enumerate(scene.refs):
                assert locate(name, *ref) == (shard, j, scene, i)
                assert train.same_scene(*ref) == scene.refs
                f, group = train.location(*ref)
                path = f if path is None else path
                assert path == f and group == f"data/demo_{j}"
                j += 1
    with pytest.raises(IndexError):
        train.location(0, COPIES[name])
    with pytest.raises(IndexError):
        train.location(-1)
    with pytest.raises(ValueError):
        train.location(1.0)
    with pytest.raises(FileNotFoundError):
        train.get_demo_task(0, 0)


def test_one_reset_three_instructions_and_frozen_vocabulary(tmp_path):
    ds = colors.load_training(CUBES, root=tmp_path)
    assert colors.describe(CUBES).demonstrations == 1000
    labels = Counter()
    layouts = set()
    for s in scenes(CUBES):
        rows = s.prompts()
        tid, first = s.refs[0]
        assert s.refs == ((tid, first), (tid, first + 1), (tid, first + 2))
        assert all(r.objects == rows[0].objects and r.operation == "hold" for r in rows)
        assert tuple(r.target_color for r in rows) == ds.tasks[tid].colors
        assert len({r.language for r in rows}) == 3
        labels.update(r.target_color for r in rows)
        layouts.add(layout_key(rows[0].record()))
    assert len(layouts) == 1000 and len(labels) == 6 and set(labels.values()) == {500}


@pytest.mark.parametrize(
    "name,counts",
    [
        (PAIRS, dict(color=320, shape=320, destination=800)),
        (CORE, dict(shape=720, destination=720)),
    ],
)
def test_balanced_contrasts_preserve_the_holdout(name, counts):
    roster = registered(name)
    assert Counter(s.axis for s in scenes(name)) == counts
    slots, ids = Counter(), Counter()
    for s in scenes(name):
        a, b = s.prompts(1 if s.index % 5 == 0 else 0)
        assert a.objects == b.objects
        assert a.language != b.language
        assert sum(x != y for x, y in zip(a.cell, b.cell, strict=True)) == 1
        assert (a.target == b.target) == (s.axis == "destination")
        for t, tid in zip((a, b), s.task_ids, strict=True):
            assert t.target == check_query(t)
            assert t.language == roster[tid].language
            if name == PAIRS:
                assert all(
                    pair_group((o.color, o.shape), 0) in (2, 3, 4) for o in t.objects
                )
            slot = sorted(o.xy for o in t.objects).index(t.item(t.target).xy)
            slots[tid, slot] += 1
            ids[tid, t.target] += 1
    assert len(slots) == len(ids) == len(roster) * 4
    assert set(slots.values()) == set(ids.values()) == {4}


@pytest.mark.parametrize("name,lengths", [(ORDER, {4}), (LENGTH, {1, 2})])
def test_sequences_keep_orders_across_layout_retries(name, lengths):
    base = registered(name)
    for s in scenes(name)[::19]:
        a, b = s.prompts(0), s.prompts(1)
        assert tuple(t.language for t in a) == tuple(t.language for t in base)
        assert {len(t.steps) for t in a} == lengths
        assert all(t.objects == a[0].objects for t in a)
        assert a[0].objects != b[0].objects
        assert tuple(t.order for t in a) == tuple(t.order for t in b)

        def signature(t):
            return tuple(
                (o.color, o.shape) for o in sorted(t.objects, key=lambda o: o.xy)
            )

        assert signature(a[0]) == signature(b[0])
    with pytest.raises(ValueError):
        scenes(name)[0].prompts(64)


def test_six_suite_accounting_is_separate_from_release(tmp_path, monkeypatch):
    grid = colors.load_training("colors_matched", root=tmp_path)
    assert grid.version == "matched-1.0"
    assert len(grid) == 120 and len(list(grid.refs())) == 6000
    assert len(grid.same_scene(0, 0)) in (4, 8)
    assert (
        grid.demonstrations
        + sum(
            colors.load_training(name, root=tmp_path).demonstrations for name in COPIES
        )
        == 20520
    )
    monkeypatch.delenv("COLORS_CLASSIC_DATA", raising=False)
    monkeypatch.delenv("COLORS_TRAINING_DATA", raising=False)
    monkeypatch.setenv("COLORS_DATA", str(tmp_path))
    default = tmp_path / "training-1.2"
    assert colors.load_training(CUBES).root == default
    target = colors.fetch_training(CUBES, dry_run=True)["root"]
    assert target == str(default / "Cubes-Colors") and not default.exists()
    with pytest.raises(ValueError):
        colors.load_training("colors_tiny", root=tmp_path)
    monkeypatch.setenv("COLORS_CLASSIC_DATA", str(tmp_path))
    assert colors.load_training(CUBES).root == tmp_path
    (default / CUBES).mkdir(parents=True)
    assert colors.load_training(CUBES).root == default
    monkeypatch.setenv("COLORS_TRAINING_DATA", str(tmp_path / "chosen"))
    assert colors.load_training(CUBES).root == tmp_path / "chosen"
