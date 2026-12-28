from dataclasses import replace
import json
from pathlib import Path
import pytest
from colors.atomic import build, smoke
from colors.contrast import Contrast
from colors.station import Item, PALETTE, canonical
from colors.program import TaskProgram, Selector, Relation, place, Step, restore_program
from colors.program_score import completion_order
from colors.recipes import read_yaml, plan, phase
from colors.production import prepare, exposure
from colors.evaluate import horizon

RECIPES = Path(__file__).parents[1] / "recipes"


def test_seven_pools():
    for r in smoke():
        task = build(r)
        assert task.record() == build(r).record()
        assert task.family != build(r, 1).family
        assert horizon(task) == r["action_steps"]
        if isinstance(task, Contrast):
            continue
        assert restore_program(json.loads(canonical(task.record()))) == task
        if task.scope == "color_only":
            assert len({o.color for o in task.objects}) == 4
            assert len({o.shape for o in task.objects}) == 1
        if task.scope == "shape_only":
            assert len({o.shape for o in task.objects}) == 4
            assert len({o.rgb for o in task.objects}) == 1
        if task.scope == "order_only":
            assert len(task.nodes) == 4 and all(
                o.color == "neutral" for o in task.objects
            )
        changed = task.record()
        changed["language"] = "A different goal"
        with pytest.raises(ValueError, match="Altered"):
            restore_program(changed)


def stack():
    objects = (
        Item("obj0", "red", "cube", PALETTE["red"], (-0.1, -0.11)),
        Item("obj1", "green", "cylinder", PALETTE["green"], (0.1, -0.11)),
    )
    base = place("base", Selector("red"), "left")
    top = Step("top", "STACK", Selector(shape="cylinder"), Relation("on", "base"))
    return TaskProgram("stack", "stack", objects, (top, base), (("base", "top"),))


def test_order_and_support_checks():
    t = stack()
    assert t.order == ("base", "top")
    assert t.steps == (("obj0", "left", "marker"), ("obj1", "on", "obj0"))
    assert t.language.startswith("First place the red object")
    with pytest.raises(ValueError, match="cycle"):
        replace(t, before=t.before + (("top", "base"),))
    with pytest.raises(ValueError, match="completed support"):
        replace(t, before=())
    with pytest.raises(ValueError, match="Unstable"):
        replace(t, objects=(replace(t.objects[0], shape="sphere"), t.objects[1]))
    with pytest.raises(ValueError, match="one initial"):
        replace(t, nodes=(replace(t.nodes[0], selector=Selector()), t.nodes[1]))
    with pytest.raises(ValueError, match="Conflicting goal"):
        replace(t, nodes=(place("top", Selector("green"), "left"), t.nodes[1]))
    with pytest.raises(ValueError, match="clearance"):
        replace(t, objects=(t.objects[0], replace(t.objects[1], xy=t.objects[0].xy)))
    with pytest.raises(ValueError, match="same object"):
        replace(t, nodes=(place("top", Selector("red"), "right"), t.nodes[1]))


def test_process_order_cannot_be_repaired():
    ids = ("a", "b", "c")
    edges = (("a", "b"),)
    r = completion_order(ids, edges, [(15, "b"), (20, "a"), (23, "b"), (25, "c")])
    assert (
        not r["process"]
        and r["first_error"]["missing"] == ["a"]
        and r["valid_fraction"] == 2 / 3
    )
    assert r["prefix"] is None
    assert completion_order(ids, edges, [(15, "c"), (18, "a"), (25, "b")])["process"]
    assert not completion_order(ids, edges, [(15, "c"), (18, "a"), (18, "b")])[
        "process"
    ]


def test_curriculum_multiset_and_set_ops(tmp_path):
    base = read_yaml(RECIPES / "core.yaml")
    a, b, _ = plan(base)
    c, d, _ = plan(read_yaml(RECIPES / "curriculum.yaml"))
    assert b["multiset_digest"] == d["multiset_digest"] and a != c
    assert all(phase(r) == "atomic" for r in c[:180])
    frozen = tmp_path / "plan"
    prepare(RECIPES / "core.yaml", frozen)
    assert prepare(frozen, tmp_path / "imported")[0] == a
    f = frozen / "requests.jsonl"
    f.write_text(f.read_text().replace("red", "blue", 1))
    with pytest.raises(ValueError, match="changed"):
        prepare(frozen, tmp_path / "rejected")
    t = base["train"]
    t["sources"] = [
        dict(
            pool="mixed_train_cells",
            weight=1,
            select={
                "difference": [
                    {
                        "intersection": [
                            {"union": [{"color": ["red"]}, {"color": ["green"]}]},
                            {"shape": ["cube", "sphere"]},
                        ]
                    },
                    {"relation": ["on", "inside"]},
                ]
            },
        )
    ]
    t["budget"]["total"] = 5
    rows, _, _ = plan(base)
    assert all(
        r["key"][0] in ("red", "green")
        and r["key"][1] in ("cube", "sphere")
        and r["key"][2] not in ("on", "inside")
        for r in rows
    )
    t["sources"][0]["select"] = {"cells": [["red", "cube", "left"]]}
    with pytest.raises(ValueError, match="Empty training"):
        plan(base)


def test_forbidden_hidden_step_in_training():
    t = stack().record()
    t["steps"] = list(t["steps"]) + [("obj0", "left", "marker")]
    with pytest.raises(ValueError, match="Held-out subgoal"):
        exposure([dict(task=t, observed_lifts=["obj0", "obj1"])], fold=0)
    row = list(smoke())[-1]
    with pytest.raises(ValueError, match="Forbidden"):
        build(dict(row, key=("red", "cube", "left")))


def test_demo_acceptance_allows_both_orders_and_rejects_extra_lifts():
    from colors.generator import sample
    from colors.production import follows_plan

    for mode in (2, 3):
        t = sample(seed=4, operation=3, sequence=mode).task
        a, b = [p[0] for p in t.steps]
        assert follows_plan(t, [a, b], [a, b]) == (True, True)
        assert follows_plan(t, [b, a], [b, a]) == (mode == 2, True)
        assert follows_plan(t, [a, a, b], [a, b]) == (False, False)
        assert follows_plan(t, [a, b], [b, a]) == (True, False)
    t = sample(operation=1, sequence=1).task
    assert follows_plan(t, [t.target], []) == (True, True)
