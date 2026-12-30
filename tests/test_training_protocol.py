"""Suite holdouts, complete scene groups and guarded access."""

from contextlib import contextmanager
from dataclasses import replace
import json
from types import SimpleNamespace

import pytest

import colors
from colors.cli import main
from colors.matched import NAME as MATCHED
from colors.station import digest
from colors.training_protocol import CUBES, PAIRS, CORE, ORDER, LENGTH
from colors.training_protocol import SOURCES, _guard, _Row


@pytest.mark.parametrize(
    ("edition", "single", "counts", "groups"),
    [
        (
            "1.0",
            [1000, 180, 180, 120, 160, 6000],
            [7640, 764, 2192, 7640, 7520, 7496],
            [2520, 344, 1464, 2520, 2510, 2376],
        ),
    ],
)
def test_frozen_counts_and_complete_target(edition, single, counts, groups):
    for i, name in enumerate(SOURCES):
        own = colors.training_plan(name, edition=edition)
        joint = colors.training_plan(name, "joint", edition=edition)
        assert own.sources == (name,) and own.protocol == "independent"
        assert own.demonstrations == single[i]
        assert joint.sources == SOURCES and joint.demonstrations == counts[i]
        assert len(set(joint.refs())) == counts[i]
        assert set(own.scene_refs()) == {
            g for g in joint.scene_refs() if g[0][0] == name
        }
        m = joint.manifest()
        assert m["kept_groups"] == groups[i] and m["kept"] == counts[i]
        assert m["held_out"] == [0, 6, 60, 12, 48, 120][i]
        assert m["validation_held_out"] == [0, 6, 60, 0, 0, 0][i]
        assert m["test_exposed_before"] == [0, 6, 51, 0, 12, 101][i]
        assert m["validation_exposed_before"] == [0, 6, 42, 0, 0, 0][i]
        assert (
            m["test_exposed_after"]
            == m["validation_exposed_after"]
            == m["layout_hits_after"]
            == 0
        )
        assert all(
            r["kept"] + r["direct"] + r["companions"] == r["available"]
            for r in m["breakdown"].values()
        )
        if name == LENGTH:
            assert m["breakdown"][ORDER]["kept"] == 0
            assert all(r[0] != ORDER for r in joint.refs())


def test_explicit_refs_never_bypass_a_group_exclusion(tmp_path):
    plan = colors.training_plan(MATCHED, "joint")
    breakdown = plan.manifest()["breakdown"]
    assert sum(r["direct"] for r in breakdown.values()) == 144
    assert sum(r["companions"] for r in breakdown.values()) == 0
    assert breakdown[CORE]["kept"] == 106 and breakdown[PAIRS]["kept"] == 110
    view = plan.open(root=tmp_path)
    assert len(view) == 7496
    witness = (PAIRS, 144, 0)
    whole = colors.training_plan(PAIRS).open(root=tmp_path).same_scene(*witness)
    assert len(whole) == 1
    for blocked in (
        *whole,
        (CORE, -1, 0),
        (CUBES, True, 0),
        (CUBES, 0, 0.0),
        ("colors_twins", 0, 0),
    ):
        for action in (
            view.get_demo_task,
            view.same_scene,
            view.location,
            view.get_demo,
        ):
            with pytest.raises(ValueError):
                action(*blocked)
        with pytest.raises(ValueError):
            next(view.iter_chunks([blocked], verify=False))
        with pytest.raises(ValueError), view.open_demo(*blocked, verify=False):
            pytest.fail("Excluded example reached a reader")
    assert colors.training_plan(CUBES).open(root=tmp_path).same_scene(
        CUBES, 0, 0
    ) == next(view.scene_refs())


def test_distractors_subgoals_and_validation_only_keys():
    row = _Row((), "test", frozenset(), (), "unrelated")
    guard = _guard(PAIRS)
    for protected in (guard.validation, guard.test):
        assert guard.blocked(replace(row, visible=frozenset([next(iter(protected))])))
    for name in (CORE, MATCHED):
        guard = _guard(name)
        step = next(iter(guard.test))
        assert guard.blocked(replace(row, steps=(("x", "y", "on", "padA"), step)))
        assert not guard.blocked(replace(row, steps=((*step[:3], "another_anchor"),)))
    assert _guard(LENGTH).blocked(replace(row, steps=(("x",),) * 3))
    assert not _guard(LENGTH).blocked(replace(row, steps=(("x",),) * 2))
    cubes = _guard(CUBES)
    assert cubes.blocked(replace(row, layout=next(iter(cubes.layouts))))
    assert not cubes.blocked(replace(row, steps=(("blue", "cube", "hold", "hand"),)))


@pytest.mark.parametrize(
    ("suite", "mode", "sources"),
    [
        ("colors_twins", "independent", None),
        (PAIRS, "global", None),
        (MATCHED, "independent", [PAIRS, MATCHED]),
        (MATCHED, "joint", []),
        (MATCHED, "joint", [MATCHED]),
        (MATCHED, "joint", [MATCHED, MATCHED]),
        (MATCHED, "joint", [MATCHED, "colors_compass"]),
        (PAIRS, "joint", [MATCHED, CORE]),
        (PAIRS, "joint", PAIRS),
        (LENGTH, "joint", [ORDER, LENGTH]),
        (CUBES, "joint", [CUBES, CUBES.lower()]),
    ],
)
def test_invalid_selection(suite, mode, sources):
    with pytest.raises(ValueError):
        colors.training_plan(suite, mode, sources=sources)


def test_recompute_instead_of_trusting_imports(tmp_path, capsys):
    path = tmp_path / "train.json"
    main(
        [
            "train-plan",
            "--suite",
            MATCHED,
            "--protocol",
            "joint",
            "--json",
            "--sources",
            MATCHED,
            PAIRS,
            "--out",
            str(path),
        ]
    )
    receipt = json.loads(capsys.readouterr().out)
    plan = colors.read_training_plan(path)
    assert receipt == plan.manifest()
    assert plan == colors.training_plan(MATCHED, "joint", sources=[PAIRS, MATCHED])
    assert plan.demonstrations == 6110 and plan.sources == (PAIRS, MATCHED)
    with pytest.raises(FileExistsError):
        plan.write(path)
    receipt["kept"] += 1
    receipt.pop("checksum")
    receipt["checksum"] = digest(receipt)
    path.write_text(json.dumps(receipt), "utf8")
    with pytest.raises(ValueError, match="differs"):
        colors.read_training_plan(path)
    with pytest.raises(ValueError, match="changed"):
        replace(plan, _groups=plan._groups[:-1]).open(root=tmp_path)


def test_manifest_and_observation_are_bound_even_without_file_hashing(
    tmp_path, monkeypatch
):
    plan = colors.training_plan(CUBES)
    view = plan.open(root=tmp_path)
    ref = next(view.refs())
    reader = view._reader(CUBES)
    wrong = reader.get_demo_task(1, 0)

    @contextmanager
    def wrong_demo(*args, **kwargs):
        yield SimpleNamespace(_task=wrong, language=wrong.language)

    monkeypatch.setattr(reader, "get_demo_task", lambda *_: wrong)
    monkeypatch.setattr(reader, "open_demo", wrong_demo)
    with pytest.raises(ValueError, match="does not match"):
        view.get_demo_task(*ref)
    with pytest.raises(ValueError, match="does not match"):
        next(view.iter_chunks([ref], verify=False))


def test_evaluation_binding_and_legacy_runs(tmp_path):
    from colors import runner
    from colors.station import canonical

    plan = colors.training_plan(CUBES)
    roster = colors.evaluation_plan(CUBES)
    old = runner._config(roster, None, False, "policy")
    new = runner._config(roster, None, False, "policy", plan)
    assert "training" not in old and new["training"] == plan.binding()
    assert digest(old) != digest(new)
    with pytest.raises(ValueError, match="target"):
        runner._config(roster, None, False, "policy", colors.training_plan(PAIRS))
    (tmp_path / "cases").mkdir()
    for config in (old, new):
        (tmp_path / "run.json").write_text(canonical(config), "utf8")
        assert colors.audit_evaluation(tmp_path)["completed"] == 0
    new["training"]["protocol"] = "joint"
    (tmp_path / "run.json").write_text(canonical(new), "utf8")
    with pytest.raises(ValueError):
        colors.audit_evaluation(tmp_path)


def test_published_binding_rejects_unknown_editions():
    plan = colors.training_plan(MATCHED, "joint")
    assert plan.edition == "1.0"
    assert plan.checksum == "db892ea56d45bc6f10173470bd52a6ec4186bc814da55303db736f8220017c1e"
    with pytest.raises(ValueError, match="edition"):
        colors.training_plan(MATCHED, "joint", edition="9.9")


def test_complete_shard_read_when_data_installed():
    import os

    if not all(os.environ.get(k) for k in ("COLORS_DATA", "COLORS_MATCHED_DATA")):
        pytest.skip("Requires the six demonstration suites")
    from examples.protocol_training import first_resets, batches

    plan = colors.training_plan(MATCHED, "joint")
    view = plan.open()
    refs = [group[0] for group in first_resets(view)]
    assert tuple(r[0] for r in refs) == SOURCES
    for ref, batch in zip(refs, batches(view, refs=refs, wrist=True), strict=True):
        assert batch["action"].shape[1:] == (20, 7)
        assert batch["language"][0] == view.get_demo_task(*ref).language
        assert (~batch["action_is_pad"]).any()
