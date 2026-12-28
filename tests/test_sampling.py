"""Metadata-only samplers and safeguards at the HDF5 boundary."""

from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import replace
from itertools import groupby
from types import SimpleNamespace

import pytest

import colors
from colors.sampling import TrainingSampler, WindowRef, read_contrasts, read_windows


def test_only_registered_train_suites():
    for split in ("test", "id", "val", None, "diagnostic"):
        with pytest.raises(ValueError, match="train"):
            TrainingSampler("CUBES-COLORS", split=split)
    for suites in (
        [],
        ("colors_pairs", "colors_pairs"),
        "colors_questions",
        "colors_tiny",
    ):
        with pytest.raises(ValueError, match="published training"):
            TrainingSampler(suites)
    with pytest.raises(ValueError):
        TrainingSampler("colors_pairs", seed=True)
    sampler = TrainingSampler("colors_length")
    for kwargs in (
        {"window": 0},
        {"window": 51, "windows_per_demo": 5},
        {"epoch": -1},
        {"windows_per_demo": False},
        {"visits_per_suite": 0},
    ):
        with pytest.raises(ValueError):
            sampler.balanced(**kwargs)


def test_every_action_once_preserving_short_last_window():
    sampler = TrainingSampler("colors_length", seed=5)
    epoch = list(sampler.coverage(window=32))
    assert epoch == list(sampler.coverage(window=32))
    assert epoch != list(sampler.coverage(window=32, epoch=1))
    assert set(epoch) == set(sampler.coverage(window=32, epoch=1))
    episodes = set()
    lengths = Counter()
    for episode, group in groupby(epoch, key=lambda r: r.episode_id):
        refs = list(group)
        assert episode not in episodes
        episodes.add(episode)
        length = refs[-1].stop
        assert [r.start for r in refs] == list(range(0, length, 32))
        assert sum(r.valid_length for r in refs) == length
        assert refs[-1].valid_length == length % 32
        assert all(r.split == "train" and r.stop <= length for r in refs)
        lengths[length] += 1
    assert lengths == {200: 40, 400: 120}
    assert len(episodes) == 160
    assert sum(r.valid_length for r in epoch) == 56_000


def test_balance_reaches_all_demos_and_rotates_strata():
    sampler = TrainingSampler("colors_length", seed=1)
    slots = defaultdict(list)
    for epoch in range(10):
        rows = list(sampler.balanced(epoch=epoch))
        assert len(rows) == 16 * 4
        assert Counter(r.task_id for r in rows) == {tid: 4 for tid in range(16)}
        for eid, group in groupby(rows, key=lambda r: r.episode_id):
            refs = list(group)
            assert len(refs) == 4
            assert refs[0].start == 0
            assert all(a.stop <= b.start for a, b in zip(refs, refs[1:]))
            slots[eid].append(epoch)
    assert len(slots) == 160
    assert all(len(v) == 1 for v in slots.values())
    # A fixed-duration 200-frame pair has seven disjoint windows. Select four
    # per visit. The second visit must cover the other three non-reset windows.
    pairs = TrainingSampler("colors_pairs", seed=17)
    windows = defaultdict(list)
    for epoch in (0, 1):
        for ref in pairs.balanced(epoch=epoch):
            windows[ref.task_id].append(ref.start)
    assert len(windows) == 180
    assert all(sorted(v) == [0, 0, 32, 64, 96, 128, 160, 192] for v in windows.values())


def test_joint_recipes_require_explicit_consent_for_exposure():
    names = ("colors_pairs", "colors_core")
    with pytest.raises(ValueError, match="Training overlap"):
        TrainingSampler(names)
    sampler = TrainingSampler(names, allow_overlap=True)
    assert sampler.mixtures["colors_pairs"]["exposed"] == 6
    assert sampler.mixtures["colors_pairs"]["overlap"]
    assert Counter(r.suite for r in sampler.balanced(visits_per_suite=13)) == {
        name: 52 for name in names
    }


def test_balanced_tasks_across_epoch_boundaries():
    sampler = TrainingSampler("colors_length", seed=3)
    counts = Counter()
    for epoch in range(16):
        rows = list(
            sampler.balanced(windows_per_demo=1, visits_per_suite=7, epoch=epoch)
        )
        assert len(rows) == 7 and all(r.start == 0 for r in rows)
        counts.update(r.task_id for r in rows)
    assert counts == {tid: 7 for tid in range(16)}


def test_read_once_per_episode_and_recheck_changed_files(tmp_path, monkeypatch):
    from colors import sampling

    shard = tmp_path / "data.hdf5"
    shard.write_bytes(b"first")
    opens = []
    checks = []

    class Reader:
        def __len__(self):
            return 200

        def read(self, start, stop, *, wrist):
            return start, stop, wrist

    @contextmanager
    def open_demo(tid, di, *, root, verify):
        assert root == tmp_path and not verify
        opens.append((tid, di))
        yield Reader()

    suite = SimpleNamespace(
        get_demo_task=lambda tid, di: SimpleNamespace(episode_id=f"train{tid}"),
        get_task_demonstration=lambda tid, root: shard,
        open_demo=open_demo,
    )

    def fetch(name, tid, *, root, dry_run):
        assert dry_run
        checks.append(tid)
        return dict(files=[dict(status="verified")])

    monkeypatch.setattr(sampling, "_train", lambda name: suite)
    monkeypatch.setattr(sampling, "fetch_demos", fetch)
    ref = WindowRef("colors_pairs", 0, 0, "train0", 0, 32, 32)
    refs = [
        ref,
        replace(ref, start=192, stop=200),
        replace(ref, task_id=1, episode_id="train1"),
        ref,
    ]
    source = read_windows(refs, root=tmp_path, wrist=True)
    assert next(source) == (ref, (0, 32, True))
    assert next(source) == (refs[1], (192, 200, True))
    assert next(source) == (refs[2], (0, 32, True))
    assert opens == [(0, 0), (1, 0)] and checks == [0]
    shard.write_bytes(b"modified")
    assert list(source) == [(ref, (0, 32, True))]
    assert checks == [0, 0]
    for wrong in (
        replace(ref, split="test"),
        replace(ref, task_id=False),
        replace(ref, episode_id="test0"),
        replace(ref, stop=33),
        replace(ref, stop=0),
        replace(ref, window=True),
    ):
        with pytest.raises(ValueError):
            list(read_windows([wrong], root=tmp_path))


def test_training_refs_keep_exact_prompt_id():
    s = colors.load("CUBES-COLORS", split="train")
    refs = TrainingSampler("CUBES-COLORS").balanced(windows_per_demo=1)
    for ref in refs:
        assert s.get_demo_task(ref.task_id, ref.demo_id).episode_id == ref.episode_id


def test_grasp_boundary_follows_motion_and_not_a_fixed_step():
    np = pytest.importorskip("numpy")
    from colors.sampling import _hold_stop

    for close in (5, 23, 67):
        commands = np.full(150, -1.0)
        commands[close:] = 1.0
        grip = np.zeros((150, 2))
        grip[:, 0] = 0.075
        grip[close + 3 :, 0] = 0.04
        xyz = np.zeros((150, 3))
        xyz[close + 7 :, 2] = 0.12
        end = close + 7 + 20
        assert _hold_stop(commands, xyz, grip) == end
        # Later actions, including re-opening, do not change the earlier boundary.
        commands[end:] = -1
        xyz[end + 1 :, 2] = 0
        assert _hold_stop(commands, xyz, grip) == end
        # A closed empty gripper or an early release cannot count as a stable hold.
        grip[close:, 0] = 0.005
        assert _hold_stop(commands, xyz, grip) == 150
        grip[close:, 0] = 0.04
        commands[end - 1] = -1
        assert _hold_stop(commands, xyz, grip) == 150
        commands[end - 1] = 1
        xyz[end - 1, 1] = 0.002
        assert _hold_stop(commands, xyz, grip) == 150


def test_grasp_is_optional_train_prefix_and_does_not_replace_coverage(monkeypatch):
    from colors import sampling

    calls = []

    def fake_stops(root):
        calls.append(root)
        return {(i, j): 115 for i in range(20) for j in range(50)}

    monkeypatch.setattr(sampling, "_grasp_stops", fake_stops)
    with pytest.raises(ValueError, match="Cubes-Colors alone"):
        TrainingSampler("colors_core").grasp()
    sampler = TrainingSampler("CUBES-COLORS")
    refs = list(sampler.grasp(window=32))
    assert len(refs) == 4000
    assert sum(r.start == 0 for r in refs) == 1000
    assert sum(r.valid_length for r in refs) == 115000
    assert {r.stop for r in refs} == {32, 64, 96, 115}
    assert set(refs) == set(sampler.grasp(window=32, epoch=1))
    assert len(calls) == 1
    assert sum(r.valid_length for r in sampler.coverage()) == 200000


@pytest.mark.parametrize(
    "name,expected",
    [("colors_order_language", {4: 30}), ("colors_length", {1: 10, 2: 30})],
)
def test_four_prompts_per_layout_balance_every_instruction_position(name, expected):
    sampler = TrainingSampler(name, seed=7)
    suite = colors.load(name, split="train")
    groups = list(sampler.contrasts())
    assert groups == list(sampler.contrasts())
    assert groups != list(sampler.contrasts(epoch=1))
    assert {frozenset(g) for g in groups} == {
        frozenset(g) for g in sampler.contrasts(epoch=1)
    }
    seen = set()
    lengths = Counter()
    for group in groups:
        assert len(group) == 4
        tasks = [suite.get_demo_task(r.task_id, r.demo_id) for r in group]
        assert all(r.start == 0 and r.stop == r.window == 32 for r in group)
        assert all(t.objects == tasks[0].objects for t in tasks)
        assert len({t.language for t in tasks}) == 4
        assert len({len(t.steps) for t in tasks}) == 1
        lengths[len(tasks[0].steps)] += 1
        for k in range(len(tasks[0].steps)):
            assert len({t.steps[k][0] for t in tasks}) == 4
        for task, ref in zip(tasks, group):
            assert task.episode_id == ref.episode_id and task.episode_id not in seen
            seen.add(task.episode_id)
    assert lengths == expected
    assert seen == {r.episode_id for r in sampler.coverage()}


def test_reject_unpaired_or_crossed_contrasts():
    pytest.importorskip("numpy")
    for names in (
        "CUBES-COLORS",
        "colors_pairs",
        "colors_core",
        ("colors_core", "colors_length"),
    ):
        with pytest.raises(ValueError, match="same-scene"):
            TrainingSampler(names).contrasts()
    groups = TrainingSampler("colors_length").contrasts()
    a, b = next(groups), next(groups)
    for bad in (
        a[:3],
        a[:3] + a[:1],
        a[:3] + b[:1],
        a[:3] + (replace(a[3], start=2),),
        a[:3] + (replace(a[3], stop=30),),
    ):
        with pytest.raises(ValueError, match="four training|Mismatched"):
            next(read_contrasts([bad]))


def test_check_actual_reset_inputs_and_ignore_later_motion(monkeypatch):
    np = pytest.importorskip("numpy")
    from colors import sampling

    group = next(TrainingSampler("colors_order_language").contrasts())
    changed = None

    def fake_read(refs, *, root, wrist):
        for index, ref in enumerate(refs):
            obs = {
                k: np.asarray([[1], [index]])
                for k in ("rgb", "wrist_rgb", "proprio", "ee_states")
            }
            obs["language"] = f"Instruction {index}"
            if index == 3 and changed is not None:
                if changed == "language":
                    obs[changed] = "Instruction 0"
                else:
                    obs[changed][0] = 0
            yield ref, dict(obs=obs)

    monkeypatch.setattr(sampling, "read_windows", fake_read)
    batch = next(read_contrasts([group], wrist=True))
    assert tuple(r for r, _ in batch) == group
    for changed in ("rgb", "proprio", "wrist_rgb", "ee_states", "language"):
        with pytest.raises(ValueError, match="reset inputs"):
            next(read_contrasts([group], wrist=True))
