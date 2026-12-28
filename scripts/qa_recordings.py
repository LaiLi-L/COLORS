"""Exercise the recording player, paired downloads and Studio import in a browser."""

import argparse
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from math import dist
from pathlib import Path
from time import monotonic
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

import colors


DOCS = Path(__file__).resolve().parents[1] / "docs"
CAMERAS = """[...document.querySelectorAll('video[src]')].every(v =>
    v.readyState >= 2 && !v.seeking && v.videoWidth === 448 &&
    Math.abs(20 * v.currentTime - document.querySelector('#scrub').value) < .2)"""


def wait_for_cameras(page):
    until = monotonic() + 20
    while monotonic() < until:
        if page.evaluate(CAMERAS):
            return
        page.wait_for_timeout(50)
    raise AssertionError("Timed out waiting for both views to reach the control step")


def download(page, selector):
    with page.expect_download() as event:
        page.locator(selector).click()
    data = event.value.path().read_bytes()
    event.value.delete()
    return data


def keyboard(page):
    page.locator("#wrist").click()
    assert page.input_value("#scrub") == "40"
    for key, value in (
        ("ArrowRight", 41),
        ("ArrowLeft", 40),
        ("Home", 0),
        ("End", 200),
        ("ArrowLeft", 199),
    ):
        page.keyboard.press(key)
        assert page.input_value("#scrub") == str(value)
    wait_for_cameras(page)
    page.locator("#changes button").first.click()
    assert page.input_value("#scrub") == "55"
    assert page.locator('#changes [aria-current="true"]').count() == 1
    page.keyboard.press("ArrowRight")
    assert page.input_value("#scrub") == "56"
    assert page.locator('#changes [aria-current="true"]').count() == 0
    page.locator("#back").press("Space")
    assert page.input_value("#scrub") == "55"
    page.keyboard.press("ArrowLeft")
    assert page.input_value("#scrub") == "54"
    page.locator("#filter").fill("red")
    for key in ("Home", "ArrowRight", "End"):
        page.keyboard.press(key)
    assert page.input_value("#scrub") == "54"
    page.locator("#filter").fill("")
    page.locator("#scrub").press("ArrowRight")
    assert page.input_value("#scrub") == "55"
    wait_for_cameras(page)


def verify_pair(page, key, tasks, *, study=False):
    a, b = page.evaluate(
        """([key, ids, study]) => ids.map(id =>
        (study ? CONTROL_SCENE : RECORDINGS.suites[key]).rows.find(r => r.task === id))""",
        [key, tasks, study],
    )
    assert a["start"] == b["start"] and a["ref"] != b["ref"]
    raw = download(page, "#pair-tasks")
    cfg = json.loads(raw)
    assert cfg["tasks"] == [a["ref"], b["ref"]]
    assert [t.language for t in colors.load_task_set(cfg)] == [
        a["language"],
        b["language"],
    ]
    text = download(page, "#pair-csv").decode("utf8")
    rows = list(csv.DictReader(StringIO(text)))
    assert len(rows) == min(len(a["trace"]), len(b["trace"]))
    for t, row in enumerate(rows):
        assert len(row) == 15
        assert (int(row["step"]), float(row["time_s"])) == (t, t / 20)
        for side, rec in zip(("a", "b"), (a, b)):
            assert int(row[side + "_task_id"]) == rec["task"]
            for field, value in zip(
                ("ee_x_mm", "ee_y_mm", "ee_z_mm", "jaw_opening_mm", "gripper_command"),
                rec["trace"][t],
                strict=True,
            ):
                cell = row[side + "_" + field]
                assert (float(cell) if cell else None) == value
        expected = dist(a["trace"][t][:3], b["trace"][t][:3])
        assert abs(float(row["ee_distance_mm"]) - expected) < 0.050001
    current = rows[int(page.input_value("#scrub"))]
    assert page.inner_text("#separation") == current["ee_distance_mm"] + " mm"
    return raw


def studio(context, base, raw):
    page = context.new_page()
    page.goto(base + "downloads/COLORS-Studio-Web.html")
    page.locator("#upload").set_input_files(
        dict(name="pair.json", mimeType="application/json", buffer=raw)
    )
    n = len(json.loads(raw)["tasks"])
    expect(page.locator("#setCount")).to_have_text(str(n))
    page.select_option("#taskSelect", str(n - 1))
    assert page.input_value("#taskSelect") == str(n - 1)
    assert json.loads(download(page, "#saveSet")) == json.loads(raw)
    page.close()


def scene(page, ctx, base):
    page.locator("#study").click()
    expect(page.locator("#axes")).to_be_visible()
    expect(page.locator("#takes button")).to_have_count(8)
    wait_for_cameras(page)
    assert page.input_value("#against") == "44"
    assert page.input_value("#scrub") == "55"
    assert page.locator("#prompts mark").all_text_contents() == ["red", "blue"]
    assert page.locator("#reconstruction").is_visible()
    items = page.evaluate("CONTROL_SCENE.rows")
    archive = download(page, "#all-tasks")
    assert json.loads(archive)["tasks"] == [r["ref"] for r in items]
    assert [r.language for r in colors.load_task_set(json.loads(archive))] == [
        r["language"] for r in items
    ]
    studio(ctx, base, archive)
    path = page.locator("#scene-pack").evaluate("a => a.href")
    assert path == page.locator("#sample").evaluate("a => a.href")
    assert path.endswith("downloads/samples/colors_matched-control-8.zip")
    assert "read_scene.py" in page.text_content("#sample-read")
    if not base.startswith("file:"):
        sample = download(page, "#scene-pack")
        assert sha256(sample).hexdigest() == page.evaluate(
            "CONTROL_SCENE.download.sha256"
        )
        with ZipFile(BytesIO(sample)) as zip_file:
            assert zip_file.testzip() is None
            assert json.loads(zip_file.read("tasks.json")) == json.loads(archive)
    for language in ("zh-CN", "en"):
        page.locator("#locale").click()
        assert page.get_attribute("html", "lang") == language
        for width in (320, 375, 390, 768, 1024, 1366):
            page.set_viewport_size(dict(width=width, height=844))
            assert page.evaluate(
                """document.documentElement.scrollWidth <= innerWidth &&
                [...document.querySelectorAll('#axes,#player,#changes,#pair-tools,#transport')]
                .every(e=>e.scrollWidth<=e.clientWidth+1)"""
            )
    for row in items:
        tid = row["task"]
        page.locator(f'#takes [data-task="{tid}"]').click()
        for axis in ("color", "shape", "goal"):
            page.locator(f'#axes [data-axis="{axis}"]').click()
            wait_for_cameras(page)
            assert page.input_value("#scrub") == "55"
            target = int(page.input_value("#against"))
            second = next(r for r in items if r["task"] == target)
            assert [k for k in ("color", "shape", "goal") if row[k] != second[k]] == [
                axis
            ]
            assert page.locator("#prompts p").all_text_contents() == [
                "A" + row["language"],
                "B" + second["language"],
            ]
            assert page.locator("#prompts mark").count() == 2
            assert page.locator('#axes [aria-pressed="true"]').count() == 1
            assert page.locator("#a").get_attribute("src") == row["video"]
            assert page.locator("#b").get_attribute("src") == second["video"]
            assert f"open_demo({tid}, {row['ref']['demo_id']})" in page.text_content(
                "#example-code"
            )
    raw = verify_pair(page, "colors_matched", [tid, target], study=True)
    studio(ctx, base, raw)
    page.locator("#wrist").click()
    page.keyboard.press("ArrowRight")
    page.evaluate("""Object.defineProperty(navigator,'clipboard',{configurable:true,
        value:{writeText:async text=>{window.copied=text}}})""")
    page.locator("#copyLink").click()
    fragment = page.evaluate("window.copied.split('#')[1]")
    assert (
        "study=control" in fragment
        and "step=56" in fragment
        and "view=wrist" in fragment
    )
    page.goto(base + "recordings.html#" + fragment)
    wait_for_cameras(page)
    assert page.locator("#a").get_attribute("src") == row["video"]
    assert page.locator("#b").get_attribute("src") == second["video"]
    assert page.input_value("#scrub") == "56"
    assert page.get_attribute("#wrist", "aria-pressed") == "true"
    page.locator("#study").click()
    expect(page.locator("#takes button")).to_have_count(120)
    assert page.locator("#axes").is_hidden()
    assert page.locator("#reconstruction").is_hidden()
    assert page.locator("#scene-pack").is_hidden()
    assert "read_demo.py" in page.text_content("#sample-read")
    assert page.locator("#a").get_attribute("src").endswith(f"-{tid:03d}.mp4")
    print(
        "8 prompts, 24 single-factor changes, exact demo references and share links passed",
        flush=True,
    )


def exercise(browser, base):
    local = base.startswith("file:")
    ctx = browser.new_context(offline=local, reduced_motion="reduce")
    errors = []
    ctx.on("weberror", lambda error: errors.append(str(error.error)))
    page = ctx.new_page()
    page.set_default_timeout(20000)
    path = base + "recordings.html#suite="
    page.goto(path + "colors_matched&task=0&with=5&step=40&view=wrist")
    wait_for_cameras(page)
    keyboard(page)
    for lang in ("en", "zh-CN"):
        if page.get_attribute("html", "lang") != lang:
            page.locator("#locale").click()
        assert page.get_attribute("html", "lang") == lang
        for width in (320, 390, 768, 915, 1366):
            page.set_viewport_size(dict(width=width, height=844))
            assert page.evaluate(
                """document.documentElement.scrollWidth <= innerWidth &&
                [...document.querySelectorAll('#pair-tools,#player,#changes,#transport')]
                .every(e => e.scrollWidth <= e.clientWidth + 1) &&
                [...document.querySelectorAll('.viewchoice button')]
                .every(e => e.getBoundingClientRect().height < 35)"""
            )
    page.locator("#locale").click()
    for suite, x, y in (
        ("colors_matched", 0, 5),
        ("colors_order_language", 1, 2),
        ("colors_length", 0, 3),
    ):
        page.goto(path + f"{suite}&task={x}&with={y}&step=55&view=wrist")
        expect(page.locator("#collection")).to_have_value(suite)
        wait_for_cameras(page)
        raw = verify_pair(page, suite, [x, y])
        studio(ctx, base, raw)
        page.locator("#pair-swap").click()
        assert page.input_value("#scrub") == "55"
        assert page.input_value("#against") == str(x)
        assert page.get_attribute("#wrist", "aria-pressed") == "true"
        wait_for_cameras(page)
        verify_pair(page, suite, [y, x])
        print(
            suite, "both directions, all rows and Studio round trip passed", flush=True
        )
    page.locator("#compare").click()
    assert page.locator("#pair-tools").is_hidden()
    original = list(csv.DictReader(StringIO(download(page, "#csv").decode("utf8"))))
    assert len(original[-1]) == 7 and original[-1]["gripper_command"] == ""
    scene(page, ctx, base)
    assert not errors, errors
    ctx.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--channel", default="msedge", help="Chromium channel or 'chromium'"
    )
    parser.add_argument(
        "--site", default=DOCS, type=Path, help="Local static site root"
    )
    parser.add_argument(
        "--live", action="store_true", help="Test the public project page"
    )
    args = parser.parse_args()
    base = (
        "https://laili-l.github.io/COLORS/"
        if args.live
        else args.site.resolve().as_uri() + "/"
    )
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=args.channel, headless=True)
        try:
            exercise(browser, base)
        finally:
            browser.close()
