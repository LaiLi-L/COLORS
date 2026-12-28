from pathlib import Path
import json
import pytest
from colors.recipes import allocate, compile_recipe, read_yaml, plan
from colors.protocol import audit_file, label

RECIPE = Path(__file__).parents[1] / "recipes/core.yaml"


def test_no_bool_predicate_or_duplicate_keys(tmp_path):
    cfg = read_yaml(RECIPE)
    assert (
        cfg["catalog"]["relations"][-2] == "on"
        and cfg["eval"]["freeze_manifest"] is True
    )
    with pytest.raises(ValueError, match="repeated"):
        p = tmp_path / "bad.yaml"
        p.write_text("name: a\nname: b")
        read_yaml(p)


def test_preview_and_production(tmp_path):
    p = tmp_path / "plan"
    d = compile_recipe(RECIPE)
    assert d["planned_episodes"] == 360 and d["planned_action_steps"] == 72000
    assert d["evaluation_families"] == 360 and d["policy_runs"] == 1080
    assert d["quota"] == {
        "mixed_train_cells": 180,
        "shape_only": 60,
        "relation_only": 60,
        "color_only": 60,
    }
    assert d == compile_recipe(RECIPE, p)
    assert audit_file(p / "manifest.jsonl")["sizes"] == d["semantic_cells"]
    requests = list(map(json.loads, (p / "requests.jsonl").read_text().splitlines()))
    assert len({r["request_id"] for r in requests}) == 360
    mixed = [r for r in requests if r["pool"] == "mixed_train_cells"]
    assert len({tuple(r["key"]) for r in mixed}) == 180
    assert not any(label(r["key"]) in (0, 1) for r in mixed)
    assert compile_recipe(RECIPE, seed=44)["plan_digest"] != d["plan_digest"]
    assert compile_recipe(RECIPE, fold=3)["training_covers_all_cells"]
    assert not compile_recipe(RECIPE, budget=12)["training_covers_all_cells"]
    with pytest.raises(FileExistsError):
        compile_recipe(RECIPE, p)


def test_action_budget_capacity():
    cfg = read_yaml(RECIPE)
    t = cfg["train"]
    t["budget"] = dict(unit="action_steps", total=72000)
    rows, report, _ = plan(cfg)
    assert len(rows) == 360 and not report["shortages"]
    t["budget"]["total"] = 72001
    assert plan(cfg)[1]["shortages"]
    t["budget"] = dict(unit="accepted_episodes", total=1000)
    rows, report, _ = plan(cfg)
    assert report["shortages"]["shape_only"]["missing_episodes"] == 107
    assert len({r["request_id"] for r in rows}) == len(rows)
    t["sources"] = [dict(pool="order_only", weight=1)]
    assert plan(cfg)[1]["planned_action_steps"] == 144 * 800


def test_tie_break_and_stage_enforcement():
    sources = [dict(pool=x, weight=1) for x in "abc"]
    assert allocate(5, sources) == dict(a=2, b=2, c=1)
    cfg = read_yaml(RECIPE)
    cfg["split"]["exclusions_apply_to"] = "first_stage"
    with pytest.raises(ValueError, match="partition"):
        plan(cfg)
