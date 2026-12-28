"""Studio shares registered tasks with Python and never trusts an imported goal."""

import json
from pathlib import Path
import pytest

import colors
from colors import workbench
from colors.difficulty import suite_profile
from colors.task_config import VERSION

DOCS = Path(__file__).resolve().parents[1] / "docs"


def test_all_offline_references_resolve_to_python_tasks():
    suites = json.loads(workbench.library_json())
    assert tuple(entry["name"] for entry in suites) == colors.list_suites()
    count = 0
    for item in suites:
        name = item["name"]
        assert item["title"] == colors.describe(name).title
        expected = suite_profile(name) if item["category"] == "benchmark" else None
        assert item["difficulty"] == expected
        for part, rows in item["sections"].items():
            assert len(rows) == colors.describe(name).splits[part]
            for tid, row in enumerate(rows):
                assert row["task_id"] == tid
                for key, reference in row["variants"].items():
                    t = colors.load_task(
                        dict(
                            version=VERSION,
                            kind="registered",
                            suite=name,
                            split=part,
                            task_id=tid,
                            variant=key,
                            episode_id=reference["episode_id"],
                        )
                    )
                    assert t.language == reference["language"]
                    assert t.family == reference.get("family", row["family"])
                    if key == "swap":
                        assert t.family != row["family"] and t.group == "diagnostic"
                    assert workbench._objects(t) == reference.get(
                        "objects", row["objects"]
                    )
                    assert len(t.steps) == row["steps"]
                    count += 1
    assert (
        count
        == sum(
            sum(colors.describe(name).splits.values()) for name in colors.list_suites()
        )
        + 100
        + 72
    )


def test_custom_task_round_trip_and_rejects_ambiguous_targets(tmp_path):
    config = json.loads((DOCS / "downloads/cubes.json").read_text(encoding="utf8"))
    t = colors.load_task(config)
    reference = colors.load("CUBES-COLORS")[0]
    assert t.group == "diagnostic" and t.objects == reference.objects
    assert t.language == reference.language
    config["jitter_mm"] = 0
    still = colors.load_task(config)
    assert still.objects == colors.load_task(dict(config, seed=22)).objects
    assert still.objects != t.objects
    one = dict(
        config, colors=["blue"], target="blue", positions_mm=[[12, 61]], sizes_mm=[32]
    )
    o = colors.load_task(one).objects[0]
    assert o.size == 0.032 and o.xy == (0.012, 0.061)
    for change in [
        {"colors": ["red", "red", "blue"]},
        {"target": "purple"},
        {"target": "not-a-colour"},
        {"sizes_mm": [40, True, 40]},
        {"sizes_mm": [40, 49, 40]},
        {"positions_mm": [[0, 60], [1, 60], [2, 60]]},
        {"seed": True},
        {"jitter_mm": 31},
        {"seed": -1},
        {"seed": 2**31},
        {"run": "external-command"},
    ]:
        with pytest.raises(ValueError):
            colors.load_task(dict(config, **change))
    path = tmp_path / "scene.json"
    path.write_text('{"target": "red", "target": "orange"}', encoding="utf8")
    with pytest.raises(ValueError, match="Duplicate"):
        colors.load_task(path)
    path.write_text(" " * 4097, encoding="utf8")
    with pytest.raises(ValueError, match="4 KiB"):
        colors.load_task(path)


def test_all_demonstration_references_bind_the_training_episode():
    count = 0
    for spec in json.loads(workbench.library_json()):
        for split, rows in spec["sections"].items():
            for tid, row in enumerate(rows):
                if split != "train":
                    assert "demos" not in row
                    continue
                assert len(row["demos"]) == spec["demos_per_task"]
                for di, entry in enumerate(row["demos"]):
                    config = dict(
                        version=VERSION,
                        kind="demonstration",
                        suite=spec["name"],
                        task_id=tid,
                        demo_id=di,
                        episode_id=entry["episode_id"],
                    )
                    task = colors.load_task(config)
                    row_data = task.record()
                    assert row_data.get("group", row_data.get("split")) == "train"
                    assert task.language == entry["language"]
                    assert workbench._objects(task) == entry["objects"]
                    if spec["name"] == "CUBES-COLORS":
                        assert (
                            task.seed == entry["seed"]
                            and task.target_color == entry["target"]
                        )
                    count += 1
    assert count == 1640
    for change in [
        dict(episode_id="changed"),
        dict(suite="colors_questions"),
        dict(task_id=True),
        dict(demo_id=0),
        dict(demo_id=99),
        dict(split="test"),
        dict(file="any.hdf5"),
    ]:
        with pytest.raises(ValueError):
            colors.load_task(dict(config, **change))


def test_registered_reference_never_accepts_a_replaced_goal():
    t = colors.load("colors_pairs", split="test")[0]
    config = dict(
        version=VERSION,
        kind="registered",
        suite="colors_pairs",
        split="test",
        task_id=0,
        variant="main",
        episode_id=t.episode_id,
    )
    assert colors.load_task(config) == t
    for change in [
        dict(language="different goal"),
        dict(split="train"),
        dict(task_id=True),
        dict(task_id=-1),
        dict(variant="swap"),
        dict(episode_id="bogus"),
        dict(task_id=1),
        dict(suite="colors_towers"),
    ]:
        with pytest.raises(ValueError):
            colors.load_task(dict(config, **change))


def test_portable_release_stays_identical_to_runtime(tmp_path):
    p = tmp_path / "standalone.html"
    workbench.export(p)
    html = p.read_bytes()
    assert html == (DOCS / "downloads/COLORS-Studio-0.3.0.html").read_bytes()
    assert b"__MARK__" not in html and workbench.mark_uri().encode() in html
    assert (DOCS / "mark.svg").read_bytes() == Path(workbench.__file__).with_name(
        "mark.svg"
    ).read_bytes()
    assert b"__CATALOG__" not in html and b'"token":null' in html
    with pytest.raises(FileExistsError):
        workbench.export(p)
    with pytest.raises(ValueError):
        workbench.export(tmp_path / "bad.txt")
