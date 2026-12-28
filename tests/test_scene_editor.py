"""Copied tasks, explicit custom semantics and invalid scene boundaries."""

from copy import deepcopy
import json

import pytest

import colors
from colors.program import restore_program
from colors.scene_editor import browser_rules, draft
from colors.task_config import SET_VERSION, VERSION, variants


@pytest.mark.parametrize(
    "name",
    [key for key in colors.list_suites(series="all") if key != "CUBES-COLORS"],
)
def test_editable_sources(name):
    for split, n in colors.describe(name).splits.items():
        suite = colors.load(name, split=split)
        for i in {0, n - 1}:
            task = suite.get_task(i)
            cases = (
                [task]
                if name == "colors_matched"
                else list(variants(name, split, task).values())
            )
            if split == "train":
                cases.append(suite.get_demo_task(i, 0))
            for source in cases:
                before = source.record()
                config = draft(name, source)
                restored = colors.load_task(json.loads(json.dumps(config)))
                assert restored.steps == source.steps
                assert restored.language == source.language
                assert restored.scope == "studio" and restored.group == "diagnostic"
                assert restored.episode_id.startswith("custom-")
                assert source.episode_id != restored.episode_id
                assert (
                    restore_program(json.loads(json.dumps(restored.record())))
                    == restored
                )
                assert source.record() == before


def scene(**changes):
    return {
        "kind": "scene",
        "version": VERSION,
        "suite": "colors_pairs",
        "wording": "direct",
        "colors": ["red", "green", "blue", "orange", "purple"],
        "shapes": ["cube", "cuboid", "cylinder", "triangular_prism", "sphere"],
        "tones": ["base"] * 5,
        "positions_mm": [
            [-220, -110],
            [-110, -110],
            [0, -110],
            [110, -110],
            [220, -110],
        ],
        "steps": [[0, "left"], [2, "obj0"]],
        **changes,
    }


def test_five_objects_and_mixed_references(tmp_path):
    a, b = scene(), scene(steps=[[3, "inside"], [4, "hold"]])
    one = colors.load_task(a)
    two = colors.load_task(b)
    assert (
        one.language
        == "First place the red cube to the left of the center marker, then stack the blue cylinder on the red cube."
    )
    assert (
        two.language
        == "First place the orange triangular prism inside the open tray, then lift and hold the purple sphere above the table."
    )
    assert one.family == two.family and one.episode_id != two.episode_id
    assert len(one.objects) == 5
    cube = colors.task_reference("CUBES-COLORS", 0, split="test")
    path = tmp_path / "tasks.json"
    data = {"version": SET_VERSION, "kind": "task_set", "tasks": [a, cube, b]}
    path.write_text(json.dumps(data), encoding="utf-8")
    assert colors.load_task_set(path) == (one, colors.load_task(cube), two)
    data["tasks"][2]["steps"] = [[0, "obj0"]]
    with pytest.raises(ValueError, match=r"tasks\[2\]"):
        colors.load_task_set(data)


def test_relative_shade_changes_selector_and_id():
    cfg = scene(steps=[[0, "inside"]])
    cfg["colors"][1] = "red"
    cfg["shapes"][1] = "cube"
    with pytest.raises(ValueError):
        colors.load_task(cfg)
    cfg["tones"][1] = "near"
    dark = colors.load_task(cfg)
    cfg["tones"][0] = "far"
    light = colors.load_task(cfg)
    assert "darker red cube" in dark.language
    assert "lighter red cube" in light.language
    assert dark.episode_id != light.episode_id and dark.family != light.family


@pytest.mark.parametrize(
    "updates",
    [
        {"wording": "reversed-mention"},
        {"suite": "CUBES-COLORS"},
        {"suite": "../station"},
        {"version": "bad"},
        {"episode_id": "custom"},
        {"steps": []},
        {"steps": [[True, "right"]]},
        {"steps": [[9, "hold"]]},
        {"steps": [[0, []]]},
        {"steps": [[1, "padA"]]},
        {"steps": [[0, "on"], [0, "inside"]]},
        {"steps": [[2, "obj0"], [0, "on"]]},
        {"steps": [[2, "left"], [0, "obj2"]]},
        {"steps": [[0, "hold"], [1, "right"]]},
        {"steps": [[0, "inside"], [2, "obj0"]]},
        {"steps": [[0, "left"], [2, "obj0"], [1, "obj0"]]},
        {"steps": [[0, "on"], [4, "obj0"]]},
        {"steps": [[0, "left"], [1, "front_left"]]},
        {"steps": [[0, "left"], [1, "obj0"]]},
        {"steps": [[0, "left"], [1, "left"]]},
        {"colors": ["red"] * 6},
        {"tones": ["unknown"] * 5},
        {"shapes": ["asset"] * 5},
    ],
)
def test_reject_invalid_programs(updates):
    with pytest.raises(ValueError):
        colors.load_task(scene(**updates))


@pytest.mark.parametrize(
    "xy",
    [
        [False, -110],
        [0.0001, 5],
        [0, float("nan")],
        [-251, -150],
        [100, -161],
        [-89, 65],
        [-110, -110],
        [-198, 60],
        [218, 77],
        [0, 65],
    ],
)
def test_reject_invalid_positions(xy):
    cfg = scene()
    cfg["positions_mm"][0] = xy
    with pytest.raises(ValueError):
        colors.load_task(cfg)


def test_configuration_is_independent():
    cfg = scene()
    a = colors.load_task(cfg)
    b = deepcopy(cfg)
    b["positions_mm"][0][0] += 0.001
    assert a.episode_id != colors.load_task(b).episode_id
    assert cfg == scene()
    rules = browser_rules()
    assert set(rules["nouns"]) == set(cfg["shapes"])
    assert len(rules["station"]) == 10 and len(rules["pads"]) == 4
    assert rules["max_items"] == 5
    assert rules["centers"]["back_right"] == [62.932503526, 127.932503526]
    assert rules["centers"]["front_right"] == [62.932503526, 2.067496474]
    assert rules["centers"]["behind"] == [0.0, 154.0]
