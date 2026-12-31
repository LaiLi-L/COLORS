"""Stage the standalone project site from the public release catalog."""

import argparse
from hashlib import sha256
from html.parser import HTMLParser
from itertools import permutations
import json
from pathlib import Path
import re
from urllib.parse import urlsplit


DOCS = Path(__file__).resolve().parents[1] / "docs"
SCENE_KIT = "downloads/COLORS-One-Scene.zip"
SCENE_KIT_SHA256 = "2f70275e46960516edcddd89f291cd2499e8a913767f104e6dd9069f06480f55"
STUDIO_WEB = "downloads/COLORS-Studio-Web.html"
STUDIO_RELEASE = "downloads/COLORS-Studio-0.3.0.html"
STUDIO_RELEASE_SHA256 = (
    "66087650089fb4a702a665d4eb9e6dca6c9b2d0e602576aeb3bbf5604203d226"
)


def _json(filename, prefix):
    source = (DOCS / filename).read_text(encoding="utf8").strip()
    return json.loads(source.removeprefix("const " + prefix + " = ").removesuffix(";"))


def _embedded(html, key):
    """Read one data block from the standalone Studio template."""
    blocks = re.findall(
        rf'<script id="{key}" type="application/json">([^<]*)</script>', html
    )
    if len(blocks) != 1:
        raise ValueError(f"Expected one Studio data block for {key}")
    return json.loads(blocks[0])


def validate_studio(archive, web, catalog):
    """Verify the original archive and the current standalone task registry."""
    from colors.workbench import comparisons_json, training_json

    if sha256(archive).hexdigest() != STUDIO_RELEASE_SHA256:
        raise ValueError("Studio v0.3.0 archive differs from the published file")
    classic = archive.decode("utf8")
    html = web.decode("utf8")
    if (
        len(web) != catalog["studio"]["bytes"]
        or sha256(web).hexdigest() != catalog["studio"]["sha256"]
    ):
        raise ValueError("Studio Web differs from the catalog")
    paired = _embedded(html, "pairedData")
    training = _embedded(html, "trainingData")
    if (
        _embedded(html, "settings") != _embedded(classic, "settings")
        or paired != json.loads(comparisons_json())
        or training != json.loads(training_json())
        or sum(len(s["demos"]) for s in training["scenes"]) != 6000
        or sum(len(p["prompts"]) for s in paired["scenes"] for p in s["layouts"])
        != 2880
        or len(paired["validation"]) != 120
    ):
        raise ValueError("Expected standalone Studio with the matched registry")
    original = _embedded(classic, "data")
    current = _embedded(html, "data")
    inventories = _embedded(html, "propData")["suites"]
    expected = {s["name"] for s in original} | {paired["name"]}
    if set(inventories) != expected or {s["id"] for s in catalog["suites"]} != expected:
        raise ValueError("Studio prop kits differ from the public suite list")
    for suite in catalog["suites"]:
        for key in ("parts", "markers"):
            if inventories[suite["id"]][key] != suite["props"][key]:
                raise ValueError("Studio and homepage inventories differ")
    # Comparison views add scene identities and public action plans to each row.
    for suite in current:
        for split in suite["sections"].values():
            for row in split:
                row.pop("scene", None)
                for demo in row.get("demos", ()):
                    demo.pop("plan", None)
                for entry in row["variants"].values():
                    entry.pop("plan", None)
    if current != original or [s["name"] for s in original] != [
        s["id"] for s in catalog["suites"] if s["id"] != paired["name"]
    ]:
        raise ValueError("Studio Web or the homepage differs from the public task list")


def _assets(catalog):
    files = {
        "index.html",
        "recordings.html",
        "recordings.css",
        "recordings.js",
        "recordings-data.js",
        "recordings-study.js",
        "samples.js",
        "home.css",
        "home.js",
        "leaderboard.css",
        "training-data.js",
        "leaderboard-data.js",
        "leaderboard.js",
        "catalog.js",
        "mark.svg",
        "fonts/geist-latin.woff2",
        "fonts/OFL.txt",
        "studio-preview.png",
        "cubes/data.js",
        "cubes/viewer.js",
        "downloads/cubes.json",
        "downloads/my_first_stack.yaml",
        SCENE_KIT,
        STUDIO_WEB,
        STUDIO_RELEASE,
    }
    colors = ("red", "green", "blue")
    files.update(f"hero/{c}.jpg" for c in colors)
    files.update(f"hero/{a}-{b}.mp4" for a, b in permutations(colors, 2))
    for scene in _json("cubes/data.js", "CUBES")["scenes"]:
        for row in [*scene["main"], scene["swap"]]:
            for part in ("clip.mp4", "hold.jpg", "start.jpg", "input.png"):
                files.add("cubes/" + row["id"] + "/" + part)
    for suite in catalog["suites"]:
        files.add(suite["image"])
        for fmt in ("stl", "step"):
            key = suite["id"]
            if not key.replace("-", "").replace("_", "").isalnum():
                raise ValueError("Unexpected suite key")
            name = f"downloads/props/{key}-{fmt}.zip"
            row = suite["props"]["files"][fmt]
            if row["file"] != name:
                raise ValueError("Unexpected prop path")
            files.add(name)
        preview = suite.get("preview")
        if preview:
            files.update((preview["tag"], preview["axes"]))
            if preview["video"]:
                files.update(
                    (preview["video"], preview["video"].replace(".mp4", ".jpg"))
                )
    for row in catalog["rows"]:
        files.add(f"cubes/inputs/{row['id']:02d}.png")
    for row in [*catalog["suites"], *catalog["rows"]]:
        demo = row.get("demonstration")
        if demo:
            files.add("demos/inputs/" + demo["episode_id"] + ".png")
    selection = _json("recordings-data.js", "RECORDINGS")
    benchmark = {s["id"] for s in catalog["suites"] if s["demonstrations"]}
    if selection["hz"] != 20 or set(selection["suites"]) != benchmark:
        raise ValueError("Recordings and benchmark catalog differ")
    study = _json("recordings-study.js", "CONTROL_SCENE")
    if (
        study["suite"] != "colors_matched"
        or study["hz"] != selection["hz"]
        or len(study["rows"]) != 8
        or len({r["start"] for r in study["rows"]}) != 1
        or len({r["task"] for r in study["rows"]}) != 8
        or len({(r["color"], r["shape"], r["goal"]) for r in study["rows"]}) != 8
        or any(
            len({r[k] for r in study["rows"]}) != 2 for k in ("color", "shape", "goal")
        )
    ):
        raise ValueError("Invalid control scene")
    for key, info in [*selection["suites"].items(), (study["suite"], study)]:
        for item in info["rows"]:
            tid = item["task"]
            demo = item["ref"]["demo_id"]
            video = item["video"]
            if (
                type(tid) is not int
                or tid < 0
                or type(demo) is not int
                or not (0 <= demo < 50)
                or (demo > 0) != (info is study)
                or item["ref"]["suite"] != key
                or item["ref"]["task_id"] != tid
            ):
                raise ValueError("Unexpected recording reference")
            suffix = f"-d{demo}" if demo else ""
            expected = f"recordings/{key}-{tid:03d}{suffix}.mp4"
            if video != expected and not (
                tid == demo == 0 and video == f"demos/{key}.mp4"
            ):
                raise ValueError("Unexpected recording path")
            path = DOCS / video
            if (
                path.resolve() != path
                or sha256(path.read_bytes()).hexdigest() != item["sha256"]
            ):
                raise ValueError("Recording differs from the gallery manifest")
            files.update((video, video[:-4] + ".jpg"))
    return files


class Links(HTMLParser):
    def __init__(self, names):
        super().__init__()
        self.names = names

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key not in ("href", "src") or not value:
                continue
            url = urlsplit(value)
            if url.scheme or url.netloc:
                if url.scheme != "https" or url.netloc != "github.com" or key == "src":
                    raise ValueError(f"Unexpected external resource on {tag}")
            elif url.path and url.path not in self.names:
                raise ValueError(f"Missing resource {url.path}")


def _entry(page, catalog):
    prefix = catalog["release"] + "/blob/v1.2.0/"
    page = re.sub(
        r'href="[^"]+\.md" data-guide="([^"]+)"',
        lambda m: f'href="{prefix}{m[1]}" data-guide="{m[1]}"',
        page,
    )
    page = page.replace('href="../protocols/', 'href="' + prefix + "protocols/")
    page = re.sub(
        r'href="([a-z-]+\.md)"', lambda m: f'href="{prefix}docs/{m[1]}"', page
    )
    page = page.replace(
        '<meta charset="utf-8">',
        """<meta charset="utf-8">
  <meta name="referrer" content="no-referrer">
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; object-src 'none'; form-action 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:">""",
    )
    return page.encode("utf8")


def stage(output, *, samples=None):
    from scripts.build_leaderboard import board_data, javascript

    from scripts.build_training_catalog import inventory

    catalog = _json("catalog.js", "PORTAL")
    training = inventory()
    if (
        catalog["release"] != "https://github.com/LaiLi-L/COLORS"
        or catalog["tag"] != "v1.2.0"
        or catalog["dataset"] != "1.2"
        or {s["id"]: s["demonstrations"] for s in catalog["suites"] if s["demonstrations"]}
        != {name: row["demonstrations"] for name, row in training.items()}
        or any("files" in suite for suite in catalog["suites"])
        or any(f["tag"] != catalog["tag"] for s in training.values() for f in s["files"])
    ):
        raise ValueError("Unexpected dataset release mapping")
    files = _assets(catalog)
    contents = {".nojekyll": b""}
    for name in sorted(files):
        path = DOCS / name
        if (
            path.resolve() != path
            or not path.is_relative_to(DOCS)
            or not path.is_file()
        ):
            raise ValueError(f"Invalid path {name}")
        data = path.read_bytes()
        if name in ("index.html", "recordings.html"):
            data = _entry(data.decode("utf8"), catalog)
            if samples is not None:
                data = data.replace(
                    b"</head>", b'<meta name="samples-base" content="./">\n</head>'
                )
            Links(files).feed(data.decode("utf8"))
        contents[name] = data
    from scripts.build_training_catalog import javascript as training_inventory

    if contents["training-data.js"].decode("utf8").splitlines() != training_inventory().splitlines():
        raise ValueError("Training downloads differ from the published indexes")
    approved = javascript(board_data()).encode("utf8")
    if contents["leaderboard-data.js"].replace(b"\r\n", b"\n") != approved:
        raise ValueError("Leaderboard differs from the reviewed records")
    sample_index = _json("samples.js", "SAMPLES")
    if set(sample_index) != {s["id"] for s in catalog["suites"] if s["demonstrations"]}:
        raise ValueError("Sample list and benchmark catalog differ")
    if samples is not None:
        root = Path(samples).resolve()
        scene = _json("recordings-study.js", "CONTROL_SCENE")["download"]
        sample_index["colors_matched-control-8"] = scene
        for name, record in sample_index.items():
            file = name + (
                ".zip" if name == "colors_matched-control-8" else "-sample.zip"
            )
            path = root / file
            if record["file"] != file or path.resolve() != path or path.parent != root:
                raise ValueError("Unexpected sample path")
            raw = path.read_bytes()
            if (
                len(raw) != record["bytes"]
                or sha256(raw).hexdigest() != record["sha256"]
            ):
                raise ValueError("Sample does not match manifest")
            contents["downloads/samples/" + file] = raw
    if sha256(contents[SCENE_KIT]).hexdigest() != SCENE_KIT_SHA256:
        raise ValueError("Offline scene kit differs from the published archive")
    validate_studio(contents[STUDIO_RELEASE], contents[STUDIO_WEB], catalog)
    for suite in catalog["suites"]:
        for fmt in ("stl", "step"):
            row = suite["props"]["files"][fmt]
            raw = contents[row["file"]]
            if len(raw) != row["bytes"] or sha256(raw).hexdigest() != row["sha256"]:
                raise ValueError("Prop archive differs from the suite manifest")
    output.mkdir(parents=True, exist_ok=False)
    for name, data in contents.items():
        p = output / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return {k: sha256(v).hexdigest() for k, v in contents.items()}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument(
        "--samples", type=Path, help="Embed packages made by scripts.build_samples"
    )
    args = p.parse_args()
    hashes = stage(args.output, samples=args.samples)
    print(len(hashes), "site files", hashes["index.html"])
