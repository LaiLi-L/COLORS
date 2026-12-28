"""Check documentation, playable examples and the distributed dataset index."""

from html.parser import HTMLParser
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


def test_home_uses_registered_tasks_and_the_offline_release():
    from hashlib import sha256
    from colors import describe, load, list_suites
    from colors.difficulty import suite_profile

    data = (DOCS / "catalog.js").read_text(encoding="utf8").strip()
    catalog = json.loads(data.removeprefix("const PORTAL = ").removesuffix(";"))
    assert catalog["suites"][0]["name"] == "Cubes-Colors"
    assert catalog["suites"][0]["id"] == "CUBES-COLORS"
    assert [row["id"] for row in catalog["suites"]] == list(list_suites())
    from colors import load_task

    for entry in catalog["suites"]:
        spec = describe(entry["id"])
        assert entry["name"] == spec.title
        assert entry["splits"] == spec.splits
        assert entry["demonstrations"] == spec.demonstrations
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
            assert load_task(entry["demonstration"]) == load(
                spec.name, split="train"
            ).get_demo_task(0, 0)
        else:
            assert entry["preview"] is None
            assert entry["demonstration"] is None
        assert (DOCS / entry["image"]).is_file()
    for row, t in zip(catalog["rows"], tasks(), strict=True):
        assert load_task(row["reference"]) == t
        assert load_task(row["demonstration"]) == load("CUBES-COLORS").get_demo_task(
            row["id"], 0
        )
        assert row["slots"] == list(t.colors)
        assert row["target"] == t.target_color and row["episode"] == t.episode_id
        assert (SAMPLE / "inputs" / f"{row['id']:02d}.png").is_file()
    downloads = DOCS / "downloads"
    for filename in ("core.yaml", "my_first_stack.yaml"):
        assert (downloads / filename).read_bytes() == (
            ROOT / "recipes" / filename
        ).read_bytes()
    archive = (downloads / "COLORS-Studio-0.3.0.html").read_bytes()
    assert catalog["studio"] == dict(
        bytes=len(archive), sha256=sha256(archive).hexdigest()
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
