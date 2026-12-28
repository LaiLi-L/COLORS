"""The easy track varies initial coordinates. Only colour chooses the lifted cube."""

from collections import Counter
from itertools import combinations
import json
import pytest

import colors
from colors.cubes import CubeTask, HUES, JITTER, SUITE, grade
from colors.cube_trials import cases, summarize, frozen
from colors.station import PALETTE, canonical, digest


def test_cubes_colors_name_preserves_existing_training_and_test_ids():
    from colors.cube_data import plan
    from colors.cubes import STORAGE_ID

    assert SUITE == "CUBES-COLORS"
    assert colors.SUITES.count(SUITE) == 1 and STORAGE_ID not in colors.SUITES
    for split in ("train", "test"):
        ids = [t.episode_id for t in colors.load(SUITE, split=split)]
        for old in (STORAGE_ID, "cubes-colors"):
            assert [t.episode_id for t in colors.load(old, split=split)] == ids
    assert digest(plan()) == (
        "3cff23640546e18d0e24195a416854d706aabb0cf103b2a111f4a7da33545952"
    )


def test_easy_catalog_is_balanced_and_exhaustive():
    suite = colors.load(SUITE)
    assert suite.n_tasks == 20
    assert colors.DIFFICULTIES == ("easy", "moderate", "hard", "extra")
    assert {frozenset(t.colors) for t in suite} == {
        frozenset(s) for s in combinations(HUES, 3)
    }
    assert len({t.family for t in suite}) == 20
    for c in HUES:
        assert sorted(sum(t.colors[i] == c for t in suite) for i in range(3)) == [
            3,
            3,
            4,
        ]
    for t in suite:
        assert t.difficulty == "easy" and t.steps == ((t.target, "hold", "hand"),)
        assert t.item(t.target).color == t.target_color
        assert t.language == f"Pick up the {t.target_color} cube and hold it."
        assert all(
            o.shape == "cube" and o.size == 0.04 and o.rgb == PALETTE[o.color]
            for o in t.objects
        )
    assert [t.colors for t in colors.load(SUITE, seed=51)] == [t.colors for t in suite]


def test_only_positions_change_with_seed():
    for task in colors.load(SUITE):
        for seed in range(24):
            t = task.with_seed(seed)
            assert (
                t.target == task.target
                and t.language == task.language
                and t.family == task.family
            )
            assert t.record() == task.with_seed(seed).record()
            assert t.objects != task.objects
            ordered = sorted(t.objects, key=lambda obj: obj.xy[0])
            assert tuple(o.color for o in ordered) == task.colors
            for obj, xy in zip(ordered, t.positions):
                assert all(abs(x - y) <= JITTER + 1e-9 for x, y in zip(obj.xy, xy))


def test_three_queries_same_scene_and_separate_swap():
    entries = list(cases())
    assert len(entries) == 80 and len(list(cases("train"))) == 60
    assert len({t.episode_id for _, _, t in entries}) == 80
    assert not {t.objects for _, _, t in entries} & {
        t.objects for _, _, t in cases("train")
    }
    assert Counter(t.target_color for _, k, t in entries if k == "main") == {
        c: 10 for c in HUES
    }
    for i, task in enumerate(colors.load(SUITE)):
        chunk = entries[4 * i : 4 * i + 4]
        assert all(n == i for n, _, _ in chunk)
        assert {t.objects for _, _, t in chunk[:3]} == {task.objects}
        assert len({t.target for _, _, t in chunk[:3]}) == 3
        _, kind, swapped = chunk[-1]
        assert kind == "swap" and swapped.group == "diagnostic"
        assert task.target != swapped.target and swapped.language == task.language
        assert [(o.name, o.xy, o.size) for o in task.objects] == [
            (o.name, o.xy, o.size) for o in swapped.objects
        ]
        assert sum(a.rgb != b.rgb for a, b in zip(task.objects, swapped.objects)) == 2


def test_fixed_slot_cannot_pass_both_interventions():
    rows = []
    for i, k, t in cases():
        slot = t.colors.index(t.target_color)
        rows.append(
            dict(
                task_id=i,
                kind=k,
                color=t.target_color,
                slot=slot,
                strict=slot == 0,
                first_correct=slot == 0,
            )
        )
    r = summarize(rows)
    assert r["main"] == dict(n=60, strict=20, first_correct=20)
    assert r["same_image"] == dict(n=20, all_three_strict=0)
    assert r["swap_check"] == dict(n=20, both_first_correct=0, both_strict=0)


def test_public_evaluation_mixes_queries_and_restores_reporting_order(monkeypatch):
    import importlib

    visited, policy = [], object()

    def left_only(task, client):
        assert client is policy
        visited.append(task.episode_id)
        ok = task.colors[0] == task.target_color
        return dict(episode_id=task.episode_id, strict=ok, first_correct=ok)

    monkeypatch.setattr(
        importlib.import_module("colors.evaluate"), "evaluate", left_only
    )
    result = colors.evaluate_cubes(policy)
    expected = [t.episode_id for _, _, t in cases()]
    assert len(visited) == len(set(visited)) == 80
    assert visited != expected and sorted(visited) == sorted(expected)
    assert [row["episode_id"] for row in result["rows"]] == expected
    assert result["main"]["strict"] == 20 and result["swap_check"]["both_strict"] == 0
    assert result["same_image"]["all_three_strict"] == 0


def test_custom_cubes_keep_sizes_and_exact_anchors():
    for n in range(1, 6):
        t = CubeTask(
            HUES[:n], "red", sizes=tuple(0.032 + i * 0.004 for i in range(n)), jitter=0
        )
        assert t.objects == t.with_seed(914).objects
        assert tuple(o.size for o in sorted(t.objects, key=lambda o: o.xy)) == t.sizes
    t = CubeTask(
        ["blue", "green"], "blue", positions=[[-0.1, 0.08], [0.1, 0.08]], jitter=0
    )
    assert t.item(t.target).xy == (-0.1, 0.08)
    for kw in [
        dict(jitter=-1),
        dict(seed=True),
        dict(seed=1.1),
        dict(positions=((0, 0.06), (0, 0.06))),
        dict(sizes=(0.01, 0.04)),
        dict(sizes=(0.045,)),
        dict(positions=((0, 0), (0.2, 0.03))),
    ]:
        with pytest.raises(ValueError):
            CubeTask(("red", "blue"), "blue", **kw)
    for order, c in [
        (HUES, "green"),
        ((), "blue"),
        (("red", "red"), "red"),
        (("blue", "red"), "purple"),
        (("dark red",), "dark red"),
    ]:
        with pytest.raises(ValueError):
            CubeTask(order, c)
    with pytest.raises(ValueError):
        t.swap_target("blue")
    with pytest.raises(ValueError):
        t.for_color("yellow")


def frame(t, i, held=None):
    p = {o.name: [*o.xy, 0.11 if o.name == held else 0.02] for o in t.objects}
    return dict(
        t=i / 20,
        objects=p,
        quat={n: [1, 0, 0, 0] for n in p},
        speed={n: [0, 0] for n in p},
        ee=[0, 0, 0.15],
        width=0.04 if held else 0.08,
        contacts=[[f"gripper_finger{j}", held] for j in (1, 2)] if held else [],
        supports=[],
    )


def test_hold_requires_one_second_and_the_named_cube():
    t = colors.load(SUITE)[0]
    other = next(o.name for o in t.objects if o.name != t.target)
    good = [frame(t, i, t.target if i >= 4 else None) for i in range(25)]
    assert grade(t, good)["strict"]
    assert not grade(t, good[:-1])["strict"]
    late_release = good + [frame(t, len(good))]
    assert grade(t, late_release)["failure"] == "not_held"
    wrong = [frame(t, i, other if i >= 1 else None) for i in range(25)]
    assert grade(t, wrong)["failure"] == "wrong_object"
    wrong[4:] = good[4:]
    result = grade(t, wrong)
    assert result["final"] and not result["strict"] and not result["first_correct"]
    good[-1]["contacts"].append(["table_collision", t.target])
    good[-1]["supports"] = [["table_collision", t.target]]
    assert not grade(t, good)["final"]


def test_manifest_must_reproduce_the_registered_layout(tmp_path):
    from colors.cube_trials import configuration
    from colors.station import VERSION

    entries = list(cases())
    tasks = [t.record() for _, _, t in entries]

    def save():
        raw = "".join(canonical(t) + "\n" for t in tasks)
        (tmp_path / "manifest.jsonl").write_text(raw)
        (tmp_path / "resolved.json").write_text(
            json.dumps(
                dict(
                    policy="scripted",
                    n=len(entries),
                    protocol=VERSION,
                    config=configuration("test", 43),
                    manifest_digest=digest(raw),
                )
            )
        )

    save()
    assert frozen(tmp_path)[1] == entries
    header = tmp_path / "resolved.json"
    changed = json.loads(header.read_text())
    changed["config"]["seed"] = None
    header.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match="protocol"):
        frozen(tmp_path)
    tasks[0]["language"] = "Pick up the other cube."
    save()
    with pytest.raises(ValueError, match="instruction"):
        frozen(tmp_path)


def test_simulated_reset_matches_fresh_world_and_keeps_colours():
    pytest.importorskip("robosuite")
    np = pytest.importorskip("numpy")
    t = colors.load(SUITE)[0]
    with colors.make(t) as env:
        original, info = env.reset()
        assert set(original) == {"rgb", "proprio", "language"} and info == {
            "horizon": 200
        }
        assert original["rgb"].shape == (224, 224, 3) and original["proprio"].shape == (
            18,
        )
        moved, _ = env.reset()
        assert not np.array_equal(original["rgb"], moved["rgb"])
        assert original["language"] == moved["language"] == t.language
        with t.with_seed(t.seed + 1).make_env() as fresh:
            independent = fresh.render()
            np.testing.assert_array_equal(env.render(), independent)
        np.testing.assert_array_equal(env.render(), independent)
        assert independent.std() > 10
        for o in t.objects:
            np.testing.assert_allclose(
                env._world.m.geom(o.name + "_vis").rgba[:3], o.rgb
            )
        for opts in (dict(seed=t.seed), dict(options={"state": t.objects})):
            obs, _ = env.reset(**opts)
            np.testing.assert_array_equal(obs["rgb"], original["rgb"])
        with pytest.raises(ValueError):
            env.reset(seed=t.seed, options={"state": t.objects})
        states = [env._world.state()]
        for action in env._world.actions():
            env._world.step(action)
            states.append(env._world.state())
        assert grade(t, states)["strict"]
        assert not grade(t.for_color(t.colors[1]), states)["strict"]


def test_partial_cube_run_replays_and_forbids_test_export(tmp_path):
    pytest.importorskip("robosuite")
    from colors.cube_trials import run
    from colors.dataset import export
    from colors.inspection import inspect

    root = tmp_path / "partial"
    report = run(root, limit=1)
    assert report["missing"] == 79 and report["main"]["strict"] == 1
    assert not (root / "summary.json").exists()
    with pytest.raises(ValueError, match="train partition"):
        export(root, tmp_path / "leak", limit=1)
    original = colors.load(SUITE)[0]
    replay = inspect(root, original.episode_id, tmp_path / "view", video=False)
    assert replay["geometry"]["color"] == "red"
    assert replay["checked_states"] == 201 and replay["verdict"]["strict"]
    assert (tmp_path / "view/index.html").is_file()
