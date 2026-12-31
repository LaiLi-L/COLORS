"""Check the public one-factor demonstration links against the frozen registry."""

from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from itertools import product
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

import colors
from scripts.build_control_scene import validate
from scripts.build_pages import DOCS, SCENE_KIT, SCENE_KIT_SHA256, _json


@pytest.fixture(scope="module")
def study():
    data = _json("recordings-study.js", "CONTROL_SCENE")
    validate(data)
    return data


def test_offline_kit(study):
    raw = (DOCS / SCENE_KIT).read_bytes()
    assert sha256(raw).hexdigest() == SCENE_KIT_SHA256
    for page in ("index.html", "recordings.html"):
        assert f'href="{SCENE_KIT}"' in (DOCS / page).read_text(encoding="utf8")
    with ZipFile(BytesIO(raw)) as kit:
        assert kit.testzip() is None
        prefix = "One-Scene/"
        assert kit.read(prefix + "README.md") == (DOCS / "scene-sample.md").read_text("utf8").encode()
        assert b"/releases/tag/v1.2.0" in kit.read(prefix + "README.md")
        for line in kit.read(prefix + "SHA256SUMS.txt").decode().splitlines():
            expected, path = line.split("  ", 1)
            assert sha256(kit.read(prefix + path)).hexdigest() == expected
        checks = kit.read(prefix + "CHECKSUMS.txt").decode().splitlines()
        paths = set()
        for line in checks:
            expected, name = line.split("  ", 1)
            assert not name.startswith("/") and ".." not in name and "\\" not in name
            assert sha256(kit.read(prefix + name)).hexdigest() == expected
            paths.add(prefix + name)
        assert len(paths) == len(checks) == len(kit.namelist()) - 1
        assert set(kit.namelist()) == paths | {prefix + "CHECKSUMS.txt"}
        tasks = json.loads(kit.read(prefix + "tasks.json"))["tasks"]
        assert tasks == [row["ref"] for row in study["rows"]]
        for row in study["rows"]:
            video = kit.read(prefix + "videos/" + Path(row["video"]).name)
            assert sha256(video).hexdigest() == row["sha256"]
        for lang in ("en", "zh"):
            base = prefix + "layout/" + lang
            for fmt in ("STL", "STEP"):
                with ZipFile(BytesIO(kit.read(base + "-" + fmt + ".zip"))) as props:
                    assert props.testzip() is None
                    assert props.read("layout.html") == kit.read(base + ".html")
            for paper in ("Letter", "A4"):
                assert kit.read(base + "-" + paper + ".pdf").startswith(b"%PDF-")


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
