"""Reproducible full-group sampling, mandatory retry coverage and resource limits."""

from collections import Counter
from concurrent.futures import Future

import pytest

from colors.classic_data import groups
from colors.demonstrations import registered
from colors.training_design import CUBES, CORE, PAIRS, COPIES, scenes
from scripts import classic_sampling as design
from scripts import scene_workers as capacity


def test_probe_plan_is_bound_to_the_task_registry():
    assert (
        design.plan_digest()
        == "52dd2e271125ae65c650f28e8ffaba42c19bf8ed4ff2caa502735df7412d494b"
    )
    selected = 0
    for name in COPIES:
        population = scenes(name)
        sample = [s for s in population if design.base_sample(s)]
        assert len(sample) * 10 == len(population)
        for axis in {s.axis for s in population}:
            assert sum(s.axis == axis for s in sample) * 10 == sum(
                s.axis == axis for s in population
            )
        refs = [ref for s in sample for ref in s.refs]
        assert len(refs) == len(set(refs))
        selected += len(refs)
        tasks = Counter(i for i, _ in refs)
        assert set(tasks) == set(range(len(registered(name))))
        assert max(tasks.values()) - min(tasks.values()) <= 1
        if name == CUBES:
            assert set(Counter((t, d % 3) for t, d in refs).values()) == {5}
        if name in (PAIRS, CORE):
            assert len({s.index // 4 for s in sample}) == len(sample)
            for axis in {s.axis for s in population}:
                assert (
                    len(
                        set(
                            Counter(
                                s.index % 4 for s in sample if s.axis == axis
                            ).values()
                        )
                    )
                    == 1
                )
    assert selected == 1452


def test_retries_are_added_without_replacing_any_draw():
    block = groups(CUBES, 0)
    manifest = dict(number=0, attempts=[0] * len(block), slow=[False] * len(block))
    extra = [s for s in block if not design.required(s, manifest)]
    assert len(extra) == 45
    manifest["slow"][block.index(extra[0])] = True
    manifest["attempts"][block.index(extra[1])] = 1
    picked = [s for s in block if design.required(s, manifest)]
    assert len(picked) == 7 and set(extra[:2]) <= set(picked)
    assert all(s in picked for s in block if design.base_sample(s))


@pytest.mark.parametrize("name", tuple(COPIES))
def test_camera_panel_covers_all_factor_values(name):
    tasks = registered(name)
    chosen = design.camera_tasks(name)
    assert 0 in chosen
    if name not in (CUBES, PAIRS, CORE):
        assert len(chosen) == len(tasks)
        return

    def cover(ids):
        return set(
            wx
            for i in ids
            for wx in enumerate(tasks[i].colors if name == CUBES else tasks[i].cell)
        )

    assert cover(chosen) == cover(range(len(tasks)))


def test_worker_relinquishes_memory_then_resubmits_last_scene(monkeypatch, tmp_path):
    calls = []
    retired = []

    class Immediate:
        def __init__(self, *a, **kw):
            pass

        def submit(self, f, x):
            calls.append(x)
            result = Future()
            if len(calls) == 1:
                result.set_exception(capacity.YieldScene())
            else:
                result.set_result(f(x))
            return result

        def shutdown(self):
            retired.append(True)

    monkeypatch.setattr(capacity, "ProcessPoolExecutor", Immediate)
    monkeypatch.setattr(capacity, "monotonic", lambda: 100 + 20 * len(calls))
    monkeypatch.setattr(capacity, "available_memory", lambda: 10)
    monkeypatch.setenv("COLORS_RESERVE_GB", "5.2")
    assert list(
        capacity.scheduled(
            [(9,)], lambda x: x + 1, workers=2, control=tmp_path, initializer=None
        )
    ) == [10]
    assert calls == [9, 9] and len(retired) >= 2


def test_pausing_while_memory_is_low_exits_without_work(monkeypatch, tmp_path):
    monkeypatch.setenv("COLORS_RESERVE_GB", "5.2")
    monkeypatch.setattr(capacity, "available_memory", lambda: 4.2)
    (tmp_path / "pause").touch()
    assert not capacity.wait_for_memory(tmp_path)
    assert not list(
        capacity.scheduled([(1,)], int, workers=2, control=tmp_path, initializer=None)
    )
    monkeypatch.setenv("COLORS_RESERVE_GB", "-1")
    with pytest.raises(ValueError, match="memory"):
        capacity.memory_reserve()
