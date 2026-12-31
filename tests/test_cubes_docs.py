"""Check documentation, playable examples and the distributed dataset index."""

from html.parser import HTMLParser
from itertools import permutations
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from colors.cubes import CHINESE, DEFAULT_SEED, REVISION, tasks
from colors.cube_trials import cases
from colors.station import canonical, digest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SAMPLE = DOCS / "cubes"


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        self.links.extend(v for k, v in attrs if k in {"src", "href"} and v)


def test_local_docs_are_portable():
    files = [
        ROOT / "README.md",
        ROOT / "README.zh-CN.md",
        ROOT / "DATA-LICENSE.md",
        DOCS / "index.html",
        SAMPLE / "index.html",
        *(ROOT / "protocols").glob("*.md"),
        *DOCS.glob("*.md"),
    ]
    for path in files:
        src = path.read_text(encoding="utf8")
        html = Links()
        html.feed(src)
        for link in html.links + re.findall(r"\]\(([^)]+)\)", src):
            parsed = urlsplit(link)
            if parsed.scheme == "https" or not parsed.path:
                continue
            dest = (path.parent / unquote(parsed.path)).resolve()
            assert not parsed.scheme and dest.is_relative_to(ROOT), (path, link)
            assert dest.exists(), (path, link)


def test_task_table_matches_suite():
    src = (DOCS / "tasks.md").read_text(encoding="utf8")
    rows = [line for line in src.splitlines() if re.match(r"\| \d\d \|", line)]
    expected = []
    for i, t in enumerate(tasks()):
        names = [CHINESE[c] for c in (*t.colors, t.target_color)]
        expected.append(f"| {i:02d} | " + " | ".join(names) + " |")
    assert rows == expected


def test_published_shards_match_training_plan():
    from colors.cube_data import DATA_VERSION, plan, validate_receipt

    index = json.loads(
        (ROOT / "colors/resources/index.json").read_text(encoding="utf8")
    )
    assert index["dataset"] == DATA_VERSION and index["plan_digest"] == digest(plan())
    assert len(index["files"]) == 20
    for i, receipt in enumerate(index["files"]):
        validate_receipt(receipt, i)


def test_home_downloads_match_the_cli(tmp_path):
    from colors.fetch import REPO, TRAINING_TAG, fetch_demos
    from scripts.build_pages import _json

    training = _json("training-data.js", "TRAINING")

    data = (DOCS / "catalog.js").read_text(encoding="utf8").strip()
    catalog = json.loads(data.removeprefix("const PORTAL = ").removesuffix(";"))
    assert (catalog["release"], catalog["tag"]) == (f"https://{REPO}", TRAINING_TAG)
    names = set()
    for suite in catalog["suites"]:
        assert "files" not in suite
        files = training.get(suite["id"], {}).get("files", [])
        if not suite["demonstrations"]:
            assert not files
            continue
        plan = fetch_demos(suite["id"], None, root=tmp_path, dry_run=True)
        assert sum(f["episodes"] for f in files) == suite["demonstrations"]
        assert len(training[suite["id"]]["firstShard"]) == suite["splits"]["train"]
        for f, ref in zip(files, plan["files"], strict=True):
            assert all(f[k] == ref[k] for k in ("file", "bytes", "sha256"))
            assert f["tag"] == TRAINING_TAG
            assert f["file"] not in names
            names.add(f["file"])
    assert len(names) == 328


def test_home_uses_registered_tasks_and_the_offline_release():
    from hashlib import sha256
    from colors import describe, load, list_suites
    from colors.difficulty import suite_profile

    data = (DOCS / "catalog.js").read_text(encoding="utf8").strip()
    catalog = json.loads(data.removeprefix("const PORTAL = ").removesuffix(";"))
    assert catalog["suites"][0]["name"] == "Cubes-Colors"
    assert catalog["suites"][0]["id"] == "CUBES-COLORS"
    assert [row["id"] for row in catalog["suites"]] == sorted(
        list_suites(series="all"), key=lambda name: not describe(name).demonstrations
    )
    from colors import load_task

    for entry in catalog["suites"]:
        spec = describe(entry["id"])
        assert entry["question"] and entry["aim"]
        assert entry["name"] == spec.title
        assert entry["splits"] == spec.splits
        from colors.training_fetch import training_files

        count = sum(x["episodes"] for x in training_files(spec.name)) if spec.demonstrations else 0
        assert entry["demonstrations"] == count
        first = load(spec.name, split=entry["split"])[0]
        assert entry["language"] == first.language
        assert entry["episode_id"] == first.episode_id
        assert load_task(entry["reference"]) == first
        if spec.demonstrations:
            preview = entry["preview"]
            assert preview["difficulty"] == suite_profile(spec.name)
            assert (DOCS / preview["axes"]).is_file()
            assert (DOCS / preview["tag"]).is_file()
            if spec.name != "CUBES-COLORS":
                assert (DOCS / preview["video"]).is_file()
            demo = load(spec.name, split="train").get_demo_task(0, 0)
            assert load_task(entry["demonstration"]) == demo
            assert entry["demo_language"] == demo.language
            assert (DOCS / "demos/inputs" / f"{demo.episode_id}.png").is_file()
        else:
            assert entry["preview"] is None
            assert entry["demonstration"] is None
            assert entry["demo_language"] is None
        assert (DOCS / entry["image"]).is_file()
    for row, t in zip(catalog["rows"], tasks(), strict=True):
        assert load_task(row["reference"]) == t
        assert row["language"] == t.language
        demo = load("CUBES-COLORS").get_demo_task(row["id"], 0)
        assert load_task(row["demonstration"]) == demo
        assert row["demo_language"] == demo.language
        assert (DOCS / "demos/inputs" / f"{demo.episode_id}.png").is_file()
        assert row["slots"] == list(t.colors)
        assert row["target"] == t.target_color and row["episode"] == t.episode_id
        assert (SAMPLE / "inputs" / f"{row['id']:02d}.png").is_file()
    downloads = DOCS / "downloads"
    for filename in ("core.yaml", "my_first_stack.yaml"):
        assert (downloads / filename).read_bytes() == (
            ROOT / "recipes" / filename
        ).read_bytes()
    from colors.workbench import document
    from scripts.build_pages import STUDIO_RELEASE, STUDIO_WEB, validate_studio

    archive = (DOCS / STUDIO_RELEASE).read_bytes()
    web = (DOCS / STUDIO_WEB).read_bytes()
    assert web == document(web=True).encode("utf8")
    validate_studio(archive, web, catalog)
    assert catalog["studio"] == dict(bytes=len(web), sha256=sha256(web).hexdigest())
    assert b"colors_matched" in web and b"studioBeta" in web
    page = (DOCS / "index.html").read_text(encoding="utf8")
    assert page.count(f'href="{STUDIO_WEB}"') == 4
    for entry in ("studio-task", "studio-open", "studio-download", "props-sheet"):
        assert any(
            f'id="{entry}"' in line and f'href="{STUDIO_WEB}"' in line
            for line in page.splitlines()
        )
    assert page.count(f'href="{STUDIO_RELEASE}"') == 1


def test_public_site_has_only_published_data_and_both_studios():
    from scripts.build_pages import (
        SCENE_KIT,
        STUDIO_RELEASE,
        STUDIO_WEB,
        _assets,
        _json,
    )

    catalog = _json("catalog.js", "PORTAL")
    assets = _assets(catalog)
    kits = {
        f"downloads/props/{suite['id']}-{fmt}.zip"
        for suite in catalog["suites"]
        for fmt in ("stl", "step")
    }
    assert len(kits) == 18
    assert {file for file in assets if file.startswith("downloads/")} == {
        *kits,
        SCENE_KIT,
        STUDIO_WEB,
        STUDIO_RELEASE,
        "downloads/cubes.json",
        "downloads/my_first_stack.yaml",
    }
    assert not any(name.endswith((".hdf5", ".md")) for name in assets)
    assert "demos/colors_matched.mp4" in assets
    assert "recordings/colors_matched-119.mp4" in assets
    assert all((DOCS / path).is_file() for path in assets)
    # Pin all six collections, their task-to-shard mappings and action counts.
    assert digest(_json("training-data.js", "TRAINING")) == "8f61fa436dc266eaf5a0bc450d2a26bc62bf5c18ebd688a13173be3bd3d8a261"


def test_home_includes_every_transition_and_local_typeface():
    colors = ("red", "green", "blue")
    hero = DOCS / "hero"
    for color in colors:
        assert (hero / f"{color}.jpg").read_bytes().startswith(b"\xff\xd8")
    for start, end in permutations(colors, 2):
        with (hero / f"{start}-{end}.mp4").open("rb") as video:
            assert video.read(8)[4:] == b"ftyp"
    assert (DOCS / "fonts/geist-latin.woff2").read_bytes().startswith(b"wOF2")
    assert "SIL OPEN FONT LICENSE" in (DOCS / "fonts/OFL.txt").read_text(
        encoding="utf8"
    )


def test_video_instructions_match_frozen_protocol():
    data = (SAMPLE / "data.js").read_text(encoding="utf8").strip()
    sample = json.loads(data.removeprefix("const CUBES = ").removesuffix(";"))
    assert sample["revision"] == REVISION and sample["seed"] == DEFAULT_SEED
    manifest = "".join(canonical(t.record()) + "\n" for _, _, t in cases("test"))
    assert sample["digest"] == digest(manifest)
    assert set(sample) == {"digest", "hues", "hz", "revision", "scenes", "seed"}
    assert len(sample["scenes"]) == 1
    scene = sample["scenes"][0]
    examples = [*scene["main"], scene["swap"]]
    for record, (_, _, t) in zip(examples, list(cases())[:4], strict=True):
        assert record["id"] == t.episode_id and record["lang"] == t.language
        assert record["color"] == t.target_color and record["slots"] == list(t.colors)
        assert record["states"] == 201
        for filename in ("input.png", "start.jpg", "hold.jpg", "clip.mp4"):
            assert (SAMPLE / t.episode_id / filename).stat().st_size > 0
    first, second, third, swap = [
        (SAMPLE / r["id"] / "input.png").read_bytes() for r in examples
    ]
    assert first == second == third and first != swap
