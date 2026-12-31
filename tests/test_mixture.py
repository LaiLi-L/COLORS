"""Regression tests for cross-suite leakage in the released training plans."""

import json
import pytest
import colors
from colors.cli import main
from colors.mixture import TARGETS


@pytest.mark.parametrize(
    "suite,held_out,expected",
    list(
        zip(
            [s for s in TARGETS if s in colors.list_suites()],
            [6, 60, 12, 48],
            [[2, 0, 6, 1, 1], [0, 36, 0, 0, 0], [0, 0, 0, 0, 0], [0, 0, 0, 12, 0]],
            strict=True,
        )
    ),
)
def test_exposure(suite, held_out, expected):
    names = colors.list_suites(category="benchmark")
    r = colors.check_mixture(suite, names)
    assert r["held_out"] == held_out and r["exposed"] == max(expected)
    assert [r["sources"][s]["exposed"] for s in names] == expected
    assert all(not row["shared_layouts"] for row in r["sources"].values())
    assert not colors.check_mixture(suite, [suite])["overlap"]
    if suite == "colors_length":
        row = r["sources"]["colors_order_language"]
        assert (
            row["including_contiguous_segments"] == 36 and row["longer_than_two"] == 2880
        )
        assert len(row["segment_witnesses"]) == 24


def test_contrast_training_coverage():
    target = "colors_matched"
    sources = colors.list_suites(category="benchmark", series="all")
    report = colors.check_mixture(target, sources)
    assert (report["held_out"], report["exposed"]) == (120, 101)
    assert not any(row["shared_layouts"] for row in report["sources"].values())
    counts = {s: row["exposed"] for s, row in report["sources"].items()}
    assert {k: v for k, v in counts.items() if v} == {
        "colors_pairs": 70,
        "colors_core": 74,
    }
    assert not colors.check_mixture(target, [target])["overlap"]


def test_cli_exposure_witness_and_exit_code(capsys):
    args = [
        "check-mix",
        "--suite",
        "colors_pairs",
        "--json",
        "--fail-on-overlap",
        "--train",
        "colors_pairs",
    ]
    main(args)
    assert not json.loads(capsys.readouterr().out)["overlap"]
    with pytest.raises(SystemExit) as exc:
        main([*args, "colors_core"])
    assert exc.value.code == 1
    result = json.loads(capsys.readouterr().out)
    from colors.fetch import RESOURCES
    from colors.training_design import planned_tasks, read_plan

    plan = read_plan(RESOURCES / "classic-plan.json")
    assert result["classic_checksum"] == plan["checksum"]
    tasks = {(tid, did): t for tid, did, t in planned_tasks(plan, "colors_core")}
    for w in result["sources"]["colors_core"]["witnesses"]:
        t = tasks[w["task_id"], w["demo_id"]]
        assert w["episode_id"] == t.episode_id
        assert w["key"] in [[o["color"], o["shape"]] for o in t.record()["objects"]]
    for bad in ([], ["colors_core"] * 2, ["colors_twins"], "colors_pairs"):
        with pytest.raises(ValueError):
            colors.check_mixture("colors_pairs", bad)
