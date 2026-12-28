"""Check the public one-factor demonstration links against the frozen registry."""

from copy import deepcopy
from hashlib import sha256
from itertools import product
from pathlib import Path

import pytest

import colors
from scripts.build_control_scene import validate
from scripts.build_pages import _json


@pytest.fixture(scope="module")
def study():
    data = _json("recordings-study.js", "CONTROL_SCENE")
    validate(data)
    return data


def test_playable_training_scene(study):
    docs = Path(__file__).resolve().parents[1] / "docs"
    rows = study["rows"]
    tasks = colors.load_task_set(
        {
            "kind": "task_set",
            "version": "colors-task-set-1",
            "tasks": [r["ref"] for r in rows],
        }
    )
    assert {t.cell for t in tasks} == set(
        product(("red", "blue"), ("cube", "cuboid"), ("on", "front_right"))
    )
    assert len({t.episode_id for t in tasks}) == 8
    for task, row in zip(tasks, rows, strict=True):
        assert task.scope == "train" and task.objects == tasks[0].objects
        assert row["trace"][0] == rows[0]["trace"][0]
        assert row["changes"][0] == 55
        assert row["trace"][54][-1] < 0 < row["trace"][55][-1]
        assert row["trace"][-1][-1] is None
        path = docs / row["video"]
        assert path.with_suffix(".jpg").is_file()
        assert path.stat().st_size == row["bytes"]
        assert sha256(path.read_bytes()).hexdigest() == row["sha256"]
        for axis in range(3):
            assert (
                sum(
                    [i for i in range(3) if task.cell[i] != other.cell[i]] == [axis]
                    for other in tasks
                )
                == 1
            )


@pytest.mark.parametrize(
    "field", ["ref", "goal", "video", "start", "language", "trace"]
)
def test_gallery_fails_on_inconsistent_provenance(study, field):
    data = deepcopy(study)
    a, b = data["rows"][:2]
    if field == "ref":
        a["ref"]["demo_id"] = 0
    elif field == "trace":
        a["trace"].pop()
    elif field == "start":
        a["start"] = "unrelated"
    else:
        a[field] = b[field]
    with pytest.raises(ValueError):
        validate(data)
