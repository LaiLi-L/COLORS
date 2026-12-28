"""Verify Studio's printable layouts against the scene ZIP and Python registry."""

import argparse
import csv
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
from urllib.parse import quote
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

from colors import load_task, task_reference
from colors.cubes import SUITE
from colors.props import fixture_layout, mm, model_specs
from colors.workbench import _objects
from scripts.qa_scene_editor import download


def csv_rows(archive, name):
    return list(csv.DictReader(StringIO(archive.read(name).decode("utf-8-sig"))))


def check_kit(data, sheet, ref):
    task = load_task(ref)
    suite = ref.get("suite", "colors_matched") if ref["kind"] != "cubes" else SUITE
    with ZipFile(BytesIO(data)) as z:
        assert z.testzip() is None and z.read("layout.html") == sheet
        rows = csv_rows(z, "layout.csv")
        markers = csv_rows(z, "markers.csv")
        parts = {p["id"]: p for p in csv_rows(z, "parts.csv")}
    assert len(rows) == len(task.objects)
    view = {item["id"]: item for item in _objects(task)}
    footprints = {}
    for index, row in enumerate(rows):
        key = row["object_id"]
        part = parts[row["part_id"]]
        assert row["rgb_hex"] == part["rgb_hex"]
        xy = [float(row[k + "_mm"]) for k in "xy"]
        size = [float(part[k + "_mm"]) for k in "xy"]
        if ref["kind"] == "cubes":
            assert row["position_type"] == "anchor"
            assert int(row["jitter_mm"]) == ref["jitter_mm"]
            assert xy == ref["positions_mm"][index]
            assert size == [ref["sizes_mm"][index]] * 2
        else:
            assert row["position_type"] == "initial"
            assert xy == view[key]["xy"] and row["color"] == view[key]["color"]
        footprints[key] = (xy, size)
    models = model_specs()
    for i, ((key, position), row) in enumerate(
        zip(fixture_layout(suite), markers, strict=True)
    ):
        name = models[key]["name"] + (f" {i + 1}" if key == "pad" else "")
        center = list(map(mm, position))
        assert row["name"] == name
        assert [float(row[k + "_mm"]) for k in "xy"] == center
        footprints[name] = (center, models[key]["size_mm"][:2])
    return footprints


def check_geometry(paper, footprints):
    # getBBox reads the vector drawings before screen scaling. Account for
    # the browser's downward Y axis and the centre of each CAD footprint.
    geometry = paper.evaluate("""() => {
        const data = [];
        for (const svg of document.querySelectorAll("body > svg")) {
          const {width, height} = svg.viewBox.baseVal;
          const frame = svg.querySelector("clipPath rect");
          const group = svg.querySelector("[clip-path] > g");
          const m = group.transform.baseVal.consolidate().matrix;
          const bounds = frame.getBBox();
          const label = svg.dataset.tile;
          const ruler = svg.querySelector("[data-ruler] path");
          const shapes = {};
          for (const item of group.querySelectorAll("[data-part]")) {
            const a = item.transform.baseVal.consolidate().matrix;
            const box = item.firstElementChild.getBBox();
            shapes[item.dataset.part] = [
              a.e, -a.f, box.width, box.height, box.x, box.y
            ];
          }
          data.push({width,height,label,
            physical:["width","height"].map(k=>svg.getAttribute(k)),
            mm:ruler.getTotalLength(), left:-m.e,top:m.f,
            w:bounds.width,h:bounds.height,shapes});
        }
        return data;
    }""")
    n = len(geometry)
    assert n in (4, 6)
    cols = n // 2
    start = geometry[0]
    for i, tile in enumerate(geometry):
        assert tile["label"] == "AB"[i // cols] + str(i % cols + 1)
        assert tile["physical"] == [f"{tile[k]}mm" for k in ("width", "height")]
        assert tile["mm"] == 100
        assert tile["w"] == start["w"] and tile["h"] == start["h"]
        assert tile["left"] == start["left"] + i % cols * tile["w"]
        assert tile["top"] == start["top"] - i // cols * tile["h"]
        assert set(tile["shapes"]) == set(footprints)
        for key, ((x, y), (w, h)) in footprints.items():
            expected = [x, y, w, h, -w / 2, -h / 2]
            values = tile["shapes"][key]
            assert (
                max(abs(a - b) for a, b in zip(values, expected, strict=True)) < 0.001
            )
            assert (
                start["left"]
                <= x - w / 2
                <= x + w / 2
                <= start["left"] + cols * tile["w"]
            )
            assert (
                start["top"] - 2 * tile["h"] <= y - h / 2 <= y + h / 2 <= start["top"]
            )
    return n


def exercise(browser, address):
    ctx = browser.new_context(
        offline=address.startswith("file:"), reduced_motion="reduce"
    )
    errors = []
    ctx.on("weberror", lambda e: errors.append(str(e.error)))
    page = ctx.new_page()
    page.set_default_timeout(25000)
    paper = ctx.new_page()
    page.goto(address + "#library")
    names = page.locator("[data-suite]").evaluate_all(
        "els=>els.map(el=>el.dataset.suite)"
    )
    assert len(set(names)) == 9
    refs = [task_reference(name) for name in names]
    refs += [
        task_reference("colors_matched", 4, demo_id=26),
        task_reference("colors_matched", 119, split="val"),
        task_reference("colors_matched", 1439, split="id"),
        task_reference(SUITE, 0, split="test", variant="swap"),
        task_reference(SUITE, 0, demo_id=49),
    ]
    # The editor exports pre-jitter anchors. The two distinct extreme widths
    # help detect any silent substitution of the default 40 mm model.
    refs.append(
        dict(
            version="colors-task-1",
            kind="cubes",
            colors=["red", "blue", "green"],
            target="red",
            positions_mm=[[-240, 10], [0, 150], [240, 10]],
            sizes_mm=[32, 40, 48],
            seed=31,
            jitter_mm=10,
        )
    )
    counts = set()
    for i, ref in enumerate(refs):
        locale = ("en", "zh")[i % 2]
        page.select_option("#locale", locale)
        page.set_viewport_size(dict(width=(1366, 390, 320)[i % 3], height=844))
        if ref["kind"] == "cubes":
            page.locator("#upload").set_input_files(
                dict(
                    name="editor.json",
                    mimeType="application/json",
                    buffer=json.dumps(ref).encode(),
                )
            )
            expect(page.locator("#edit")).to_have_attribute("aria-pressed", "true")
            page.locator("#props").click()
        else:
            page.goto(address + "#setup=" + quote(json.dumps(ref), safe=""))
        expect(page.locator("#propDialog")).to_be_visible()
        assert page.evaluate("""["#propDialog",".propFoot",".propList"].every(
            q=>{ const el=document.querySelector(q);return el.scrollWidth <= el.clientWidth + 1; })""")
        sheet = download(page, "#downloadSheet")
        assert b"<script" not in sheet.lower() and b"default-src 'none'" in sheet
        assert b"file:///" not in sheet.lower() and b"localhost" not in sheet.lower()
        for fmt in ("STL", "STEP"):
            page.locator("#prop" + fmt).click()
            footprints = check_kit(download(page, "#downloadProps"), sheet, ref)
        paper.set_content(sheet.decode("utf8"))
        assert not paper.locator("script,iframe,object,a,link,img").count()
        assert paper.get_attribute("html", "lang") == (
            "en" if locale == "en" else "zh-CN"
        )
        n = check_geometry(paper, footprints)
        counts.add(n)
        for fmt in ("A4", "Letter"):
            pdf = paper.pdf(format=fmt, landscape=n == 4, display_header_footer=False)
            assert (
                pdf.startswith(b"%PDF-")
                and len(re.findall(rb"/Type\s*/Page\b", pdf)) == n
            )
        page.locator("#propSuite").click()
        expect(page.locator("#downloadSheet")).to_be_hidden()
        page.keyboard.press("Escape")
        assert json.loads(download(page, "#save")) == ref
        print("Checked", i + 1, ref.get("suite", ref["kind"]), n, "tiles", flush=True)
    assert counts == {4, 6} and not errors, errors
    ctx.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "studio", nargs="?", default="docs/downloads/COLORS-Studio-Web.html"
    )
    parser.add_argument("--channel", default="msedge")
    args = parser.parse_args()
    src = args.studio
    if not src.startswith(("http://", "https://")):
        src = Path(src).resolve().as_uri()
    with sync_playwright() as api:
        browser = api.chromium.launch(channel=args.channel, headless=True)
        try:
            exercise(browser, src)
        finally:
            browser.close()
