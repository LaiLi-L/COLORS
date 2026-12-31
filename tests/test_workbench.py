"""Studio shares registered tasks with Python and never trusts an imported goal."""

import base64
import hashlib
import json
from contextlib import contextmanager
from pathlib import Path
import pytest

import colors
from colors import workbench
from colors.difficulty import suite_profile
from colors.task_config import VERSION

DOCS = Path(__file__).resolve().parents[1] / "docs"


def test_classic_web_embeds_only_the_available_catalog(monkeypatch, tmp_path):
    def unexpected():
        raise AssertionError(
            "An offline classic export should not load the training roster"
        )

    monkeypatch.setattr(workbench, "training_json", unexpected)
    html = workbench.document(classic_only=True)
    assert "<title>COLORS Studio Web</title>" in html
    assert workbench.library_json() in html
    assert json.loads(workbench.comparisons_json(classic_only=True))["scenes"] == []
    assert '<script id="trainingData" type="application/json">null</script>' in html
    for token in (
        "Primitives-Contrasts",
        "colors_matched",
        "matched-1.0",
        "grid-train-",
        "grid-eval-",
        "matchedStudies",
        "openTraining",
        "__SERIES__",
        "__TITLE__",
    ):
        assert token not in html
    result = workbench.export(tmp_path / "classic.html", classic_only=True)
    assert result.read_text(encoding="utf8") == html


def test_compare_includes_both_rotations_and_exact_evaluation_references():
    from colors.matched import blocks, scenes, BITS

    library = json.loads(workbench.comparisons_json())
    assert library["bits"] == BITS
    assert library["difficulty"] == suite_profile("colors_matched")
    expected = {
        t.episode_id
        for block in blocks("eval")
        for group in scenes(block)
        for t in group
    }
    received = set()
    for scene in library["scenes"]:
        assert scene["regime"] in ("crossed", "control")
        a, b = scene["layouts"]
        assert a["objects"] != b["objects"]
        for layout in (a, b):
            prompts = layout["prompts"]
            assert len(prompts) == 8
            for i, prompt in enumerate(prompts):
                task = colors.load_task(prompt["ref"])
                assert task.episode_id not in received
                received.add(task.episode_id)
                assert task.group == prompt["split"]
                assert task.language == prompt["language"]
                assert list(task.cell) == prompt["cell"]
                assert [list(step) for step in task.steps] == prompt["plan"]
                assert workbench._objects(task) == layout["objects"]
                for j, key in enumerate(["color", "shape", "space"]):
                    target = prompts[i ^ BITS[key]]
                    assert [
                        k for k in range(3) if target["cell"][k] != prompt["cell"][k]
                    ] == [j]
                    assert (target["split"] == prompt["split"]) == (
                        scene["regime"] == "control"
                    )
        for reference, swap in zip(a["prompts"], b["prompts"], strict=True):
            assert reference["language"] == swap["language"]
            assert reference["split"] == swap["split"]
    assert received == expected


def test_study_library_tracks_python_task_ids_in_all_four_splits():
    source = json.loads(workbench.comparisons_json())
    training = colors.load(source["name"], split="train")
    assert source["training"][0] == len(training)
    for i, task in enumerate(training):
        assert task == training.get_demo_task(i, 0)
    validation = colors.load(source["name"], split="val")
    for row, task in zip(source["validation"], validation, strict=True):
        assert row == {
            "episode_id": task.episode_id,
            "objects": workbench._objects(task),
            "plan": [list(step) for step in task.steps],
            "language": task.language,
            "cell": list(task.cell),
        }
    for split in ("id", "test"):
        rows = [
            row["ref"]
            for scene in source["scenes"]
            for layout in scene["layouts"]
            for row in layout["prompts"]
            if row["split"] == split
        ]
        assert rows == [
            colors.task_reference(source["name"], i, split=split)
            for i in range(len(colors.load(source["name"], split=split)))
        ]


def test_workbench_embeds_the_homepage_font_with_its_license():
    html = workbench.document()
    directory = DOCS / "fonts"
    assert (
        base64.b64encode((directory / "geist-latin.woff2").read_bytes()).decode("ascii")
        in html
    )
    assert (directory / "OFL.txt").read_text(encoding="utf8").strip() in html
    for token in (
        "__FONT__",
        "__PAIRS__",
        "__SCENE__",
        "__COMPARISONS__",
        "__TRAINING__",
        "__OFL__",
    ):
        assert token not in html


def test_training_scene_index_resolves_every_demo_and_shares_its_start():
    catalog = json.loads(workbench.training_json())
    suite = colors.load(catalog["name"], split="train")
    prompts = catalog["prompts"]
    spec = colors.describe(suite.name)
    assert len(prompts) == spec.splits["train"]
    assert catalog["repeats"] == spec.demos_per_task
    received = set()
    starts = set()
    counts = set()
    for scene in catalog["scenes"]:
        assert scene["family"] not in starts
        starts.add(scene["family"])
        objects = [
            dict(catalog["styles"][style], xy=[x, y]) for style, x, y in scene["slots"]
        ]
        tasks = set()
        for tid, did, suffix in scene["demos"]:
            task = suite.get_demo_task(tid, did)
            assert (tid, did) not in received and tid not in tasks
            received.add((tid, did))
            tasks.add(tid)
            assert task.family == scene["family"]
            assert task.episode_id == scene["family"] + suffix
            assert list(task.cell) == prompts[tid]["cell"]
            assert task.language == prompts[tid]["language"]
            assert workbench._objects(task) == objects
        counts.add(len(tasks))
    assert counts == {4, 8}
    assert len(received) == spec.demonstrations


def test_unavailable_training_file_explains_how_to_configure_the_local_reader(
    tmp_path, monkeypatch
):
    pytest.importorskip("h5py")
    monkeypatch.setenv("COLORS_DATA", str(tmp_path))
    monkeypatch.delenv("COLORS_MATCHED_DATA", raising=False)
    config = colors.task_reference("colors_matched", 0, demo_id=0)
    with pytest.raises(workbench.MissingRecording, match="COLORS_TRAINING_DATA") as error:
        workbench.recorded(config)
    assert str(tmp_path) not in str(error.value)


@pytest.mark.parametrize("dense", [False, True])
def test_training_viewer_reads_only_stored_camera_ticks(monkeypatch, dense):
    np = pytest.importorskip("numpy")
    ref = colors.task_reference("colors_matched", 0, demo_id=0)
    task = colors.load_task(ref)

    class Reader:
        language = task.language

        def __len__(self):
            return 200

        def trajectory(self):
            assert not self.dense
            controls = np.zeros((200, 7))
            controls[::20, 6] = np.arange(10) / 10
            controls[55:60, 6] = -1
            proprio = np.zeros((201, 18))
            proprio[:, 7] = np.arange(201) / 10000
            proprio[:, 8] = -proprio[:, 7]
            return dict(
                actions=controls,
                obs=dict(proprio=proprio[:-1]),
                terminal=dict(proprio=proprio[-1]),
            )

        def decisions(self, *, wrist):
            assert wrist and not self.dense
            controls = self.trajectory()["actions"].reshape(10, 20, 7)
            return dict(
                time=np.arange(10),
                actions=controls,
                obs=dict(rgb=np.arange(10), wrist_rgb=np.arange(11, 21)),
                terminal=dict(rgb=10, wrist_rgb=21),
            )

        def windows(self, n, *, wrist):
            assert wrist and self.dense and n == 50
            for start in range(0, 200, n):
                t = np.arange(start, start + n)
                actions = np.zeros((n, 7))
                actions[:, 6] = t / 200
                proprio = np.zeros((n + 1, 18))
                proprio[:, 7] = np.arange(start, start + n + 1) / 10000
                proprio[:, 8] = -proprio[:, 7]
                sample = dict(
                    actions=actions,
                    obs=dict(rgb=t, wrist_rgb=t + 201, proprio=proprio[:-1]),
                )
                if start + n == 200:
                    sample["terminal"] = dict(
                        rgb=200, wrist_rgb=401, proprio=proprio[-1]
                    )
                yield sample

    @contextmanager
    def recorded_start(suite, task_id, demo_id):
        assert suite.name == "colors_matched" and suite.split == "train"
        assert (task_id, demo_id) == (0, 0)
        reader = Reader()
        reader.dense = dense
        yield reader

    monkeypatch.setattr(
        type(colors.load_training("colors_matched")), "open_demo", recorded_start
    )
    monkeypatch.setattr(workbench, "_encode", int)
    preview = workbench.recorded(ref)
    assert preview["episode_id"] == task.episode_id
    assert (
        preview["fps"] == (4 if dense else 1)
        and preview["camera_hz"] == (20 if dense else 1)
        and preview["control_hz"] == 20
        and preview["actions"] == 200
    )
    first = list(range(0, 201, 5)) if dense else list(range(11))
    offset = 201 if dense else 11
    assert preview["frames"] == first
    assert preview["wrist"] == [t + offset for t in first]
    assert preview["gripper"] == [t / first[-1] for t in first[:-1]]
    assert preview["frame_steps"] == list(range(0, 201, 5 if dense else 20))
    assert preview["source"] == "recording"
    assert len(preview["gripper_commands"]) == 200
    assert preview["opening_mm"] == pytest.approx(np.arange(201) / 5)
    assert preview["command_steps"] == ([] if dense else [55, 60])
    assert preview["verdict"] is None


def test_command_edges_retain_exact_time_between_images():
    values = [-1] * 53 + [1] * 24 + [0] + [1] * 80 + [-1] * 42
    trace = workbench._transport(values, [80.0] * 201, 20)
    assert trace["command_steps"] == [53, 158]
    assert trace["frame_steps"] == list(range(0, 201, 20))
    assert trace["opening_mm"][53] == 80 and trace["gripper_commands"][53] == 1
    assert trace["frame_steps"][-1] == len(trace["gripper_commands"])
    for openings in ([80.0] * 200, [80.0] * 200 + [float("nan")]):
        with pytest.raises(ValueError, match="clock"):
            workbench._transport(values, openings, 20)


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


def test_studio_download_and_catalog_share_one_build():
    from scripts.build_pages import _json

    web = (DOCS / "downloads/COLORS-Studio-Web.html").read_bytes()
    catalog = _json("catalog.js", "PORTAL")
    assert catalog["tag"] == "v1.2.0"
    assert catalog["studio"] == {"bytes": len(web), "sha256": hashlib.sha256(web).hexdigest()}


def test_portable_export_stays_identical_to_current_web_runtime(tmp_path):
    p = tmp_path / "standalone.html"
    workbench.export(p)
    html = p.read_bytes()
    web = (DOCS / "downloads/COLORS-Studio-Web.html").read_bytes()
    assert web.count(b"<title>COLORS Studio Web</title>") == 1
    assert html == web.replace(
        b"<title>COLORS Studio Web</title>", b"<title>COLORS Studio</title>"
    )
    assert b"__MARK__" not in html and workbench.mark_uri().encode() in html
    assert (DOCS / "mark.svg").read_bytes() == Path(workbench.__file__).with_name(
        "mark.svg"
    ).read_bytes()
    assert b"__CATALOG__" not in html and b'"token":null' in html
    with pytest.raises(FileExistsError):
        workbench.export(p)
    with pytest.raises(ValueError):
        workbench.export(tmp_path / "bad.txt")
