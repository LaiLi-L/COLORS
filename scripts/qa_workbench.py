"""Headless interaction checks for standalone HTML and loopback Studio."""

import argparse
import json
import os
from math import cos, radians, sin
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

from playwright.sync_api import sync_playwright

from colors import compare, describe
from colors.difficulty import suite_profile
from colors.task_config import load_task, load_task_set, task_reference
from scripts.test_studio import origin, no_overflow


def download(page, folder):
    with page.expect_download() as event:
        page.locator("#save").click()
    path = folder / "task.json"
    event.value.save_as(path)
    config = json.loads(path.read_text(encoding="utf8"))
    task = load_task(path)
    side = page.locator(".side[aria-pressed=true]")
    prompt = (
        side.locator(".sentence") if side.is_visible() else page.locator("#language")
    )
    assert task.language == prompt.text_content()
    assert task.language == page.locator("#language").text_content()
    return path, config, task


def check_task_sets(page, folder):
    """Rebuild a complete cube split as same-start target/action contrasts."""
    picker = page.locator("#taskSelect")
    operation = page.locator("#operation")
    assert picker.input_value() == "0"
    for view in ("layout", "projection"):
        page.locator("#" + view).click()
        for goal in ("place", "inside", "on"):
            pad = page.locator(f'[data-goal="{goal}"]')
            pad.click()
            assert operation.input_value() == goal
            assert download(page, folder)[1]["operation"] == goal
            pad.press("Enter")
            assert operation.input_value() == "hold"
    page.reload()
    page.locator("#library").click()
    page.locator("#addSplit").click()
    assert page.locator("#taskSelect option").count() == 20
    page.locator("#manageSet").click()
    page.locator("#selectAll").check()
    page.select_option("#batchOperation", "inside")
    page.locator("#applyBatch").click()
    for i in (0, 19):
        picker.select_option(str(i))
        assert operation.input_value() == "inside"
        page.locator("#undo").click()
        assert operation.input_value() == "hold"
        page.locator("#redo").click()
    page.locator("#manageSet").click()
    page.locator("#selectAll").check()
    page.select_option("#batchOperation", "grid")
    assert "240" in page.inner_text("#batchSummary")
    page.locator("#applyBatch").click()
    assert page.locator("#taskSelect option").count() == 240
    assert page.locator("#expandActions").is_disabled()
    with page.expect_download() as event:
        page.locator("#saveSet").click()
    path = folder / "tasks.json"
    event.value.save_as(path)
    tasks = load_task_set(path)
    assert len({t.episode_id for t in tasks}) == 240
    for start in range(0, 240, 12):
        group = tasks[start : start + 12]
        assert len({t.language for t in group}) == 12
        assert len({t.seed for t in group}) == 1
        assert all(t.objects == group[0].objects for t in group)
    page.reload()
    page.locator("#upload").set_input_files(path)
    picker.select_option("239")
    assert download(page, folder)[2] == tasks[-1]
    page.locator("#manageSet").click()
    page.locator("#selectAll").check()
    page.select_option("#batchOperation", "grid")
    assert page.locator("#applyBatch").is_disabled()
    page.set_viewport_size(dict(width=360, height=780))
    no_overflow(page)
    page.locator('[data-index="0"].openTask').click()
    assert download(page, folder)[2] == tasks[0]
    page.set_viewport_size(dict(width=1430, height=940))
    page.reload()
    print(
        "checked four goals, 20 scenes and 240 target/action combinations", flush=True
    )


def choose(page, name):
    page.locator(f'[data-suite="{name}"]').click()


def check_view(page, *, angled):
    for key, selected in (
        ("layout", not angled),
        ("projection", angled),
        ("camera", False),
    ):
        assert (
            page.locator("#" + key).get_attribute("aria-pressed")
            == str(selected).lower()
        ), key
    if page.locator("#board").is_visible():
        assert page.locator("#board .ruler .surface").count() == (0 if angled else 1)
        assert bool(page.locator("#board .ruler .grid").count()) == angled


def check_editor_layout(page, count):
    """Check real SVG labels and the controls users need without expanding setup."""
    no_overflow(page)
    assert page.locator("#blocks [data-block]").count() == count
    assert page.locator("#objectList [data-object]").count() == count
    assert page.locator("#variants [data-target]:visible").count() == count
    for control in (
        "add",
        "remove",
        "undo",
        "redo",
        "reset",
        "sizeNumber",
        "size",
        "x",
        "y",
        "target",
        "save",
        "layout",
        "projection",
        "gridToggle",
        "namesToggle",
    ):
        assert page.locator("#" + control).is_visible(), (control, page.viewport_size)
    assert page.locator("#colors [data-hue]:visible").count() == 6
    issues = page.evaluate(
        """n => {
        const errors = [];
        const box = node => node.getBoundingClientRect();
        const area = box(document.querySelector("#board"));
        const labels = [...document.querySelectorAll("#blocks text.label")].map(box);
        if (labels.length !== n) errors.push("missing object labels");
        for (const [i,a] of labels.entries()) {
            if (a.width < 1 || a.height < 1 || a.left < area.left - 1 || a.top < area.top - 1 ||
                a.right > area.right + 1 || a.bottom > area.bottom + 1) errors.push("clipped label " + i);
            if (labels.slice(i+1).some(b => a.left < b.right && b.left < a.right &&
                a.top < b.bottom && b.top < a.bottom)) errors.push("overlapping labels");
        }
        for (const key of [".bar",".stage",".canvas",".boardbar","#editHistory","#objectEditor"]) {
            const el = document.querySelector(key);
            if (el.scrollWidth > el.clientWidth + 1) errors.push("horizontal overflow " + key);
        }
        return errors;
    }""",
        count,
    )
    assert not issues, (page.viewport_size, issues)


def check_default_editor(page):
    page.locator("#edit[aria-pressed=true]").wait_for()
    page.evaluate("document.fonts.ready")
    root = page.locator("html")
    assert root.get_attribute("lang") == "en"
    assert root.get_attribute("data-theme") == "dark"
    assert page.locator("#theme").get_attribute("aria-checked") == "true"
    assert page.inner_text("#title") == "Cube editor"
    assert page.inner_text("#layout") == "Top view"
    assert page.inner_text("#projection") == "Angled"
    assert page.inner_text("#camera") == "Simulation"
    assert page.locator("#undo").is_disabled() and page.locator("#redo").is_disabled()
    assert page.locator("#gridToggle").get_attribute("aria-pressed") == "true"
    assert page.locator("#namesToggle").get_attribute("aria-pressed") == "true"
    assert page.locator("#board .ruler").first.evaluate(
        "e => Number(getComputedStyle(e).opacity) > 0"
    )
    check_view(page, angled=False)
    check_editor_layout(page, 3)


def check_task_link(page, url, folder, errors):
    """Cold-open a deep link so a default editor cannot hide the requested task."""
    ref = task_reference("CUBES-COLORS", 0, split="test", variant="green")
    linked = page.context.new_page()
    linked.on("pageerror", lambda exc: errors.append(str(exc)))
    try:
        linked.goto(url + "#task=" + quote(json.dumps(ref), safe=""))
        linked.locator("#library[aria-pressed=true]").wait_for(timeout=10000)
        assert linked.locator("#edit").get_attribute("aria-pressed") == "false"
        assert (
            linked.locator('[data-variant="green"]').get_attribute("aria-pressed")
            == "true"
        )
        assert download(linked, folder)[1] == ref
        invalid = dict(ref, episode_id="wrong")
        linked.evaluate(
            "hash => {location.hash=hash}",
            "#task=" + quote(json.dumps(invalid), safe=""),
        )
        linked.locator("#message.warn").wait_for(timeout=5000)
        assert download(linked, folder)[1] == ref
    finally:
        linked.close()


def check_workspace(page, classic_only, editor_only=False):
    """Protect the instruction dock and compare controls at laptop heights."""
    original = page.viewport_size
    page.emulate_media(reduced_motion="reduce")
    try:
        page.evaluate("document.fonts.ready")
        for width, height in [(1280, 720), (1366, 768), (1440, 900)]:
            page.set_viewport_size({"width": width, "height": height})
            controls = ["#edit", "#library"]
            if not editor_only:
                controls += ["#compare", '[data-study="colors_order_language"]']
            if not classic_only and not editor_only:
                controls += ['[data-study="crossed"]', "#openTraining"]
            for action in controls:
                page.locator(action).click()
                if action == "#edit":
                    check_editor_layout(page, 3)
                if action == "#library":
                    page.locator("#projection").click()
                    check_view(page, angled=True)
                issues = page.evaluate("""() => {
                    const errors = [];
                    for (const key of [".stage", ".canvas", "#pairView", "#axes"]) {
                        const e = document.querySelector(key);
                        if (e.clientWidth && (e.scrollWidth > e.clientWidth + 1 ||
                            e.scrollHeight > e.clientHeight + 1)) errors.push(key);
                    }
                    for (const count of document.querySelectorAll("#comparisons small")) {
                        if (count.clientHeight > parseFloat(getComputedStyle(count).lineHeight)+1)
                            errors.push("wrapped count");
                    }
                    const labels = [...document.querySelectorAll(".board text.label")]
                        .filter(n => n.getClientRects().length).map(n => n.getBoundingClientRect());
                    for (const [i,a] of labels.entries()) {
                        if (labels.slice(i+1).some(b => a.left < b.right && b.left < a.right &&
                            a.top < b.bottom && b.top < a.bottom)) errors.push("overlapping labels");
                    }
                    return errors;
                }""")
                assert not issues, (width, height, action, issues)
                if action == "#library":
                    # Cubes sit behind the tray. Their names must stay on the
                    # open side, clear of the tray's rear rim in angled view.
                    names = page.locator("#blocks text.label")
                    assert names.count() == 3
                    gaps = names.evaluate_all("""items => {
                        const shapes = document.querySelectorAll("#blocks > g");
                        return items.map((e,i) => shapes[i].getBBox().y -
                            (e.getBBox().y + e.getBBox().height));
                    }""")
                    assert min(gaps) > 0, (width, height, gaps)
                    page.locator("#layout").click()
                    check_view(page, angled=False)
            page.locator("#library").click()
    finally:
        page.set_viewport_size(original)
        page.emulate_media(reduced_motion="no-preference")


def check_suite(page, node):
    spec = describe(node.get_attribute("data-suite"))
    title = page.locator("#title").text_content()
    assert title == node.locator("strong").text_content()
    if spec.category == "benchmark":
        assert title == spec.title
        profile = suite_profile(spec.name)
        assert page.inner_text("#track") == profile["value"] + " " + profile["label"]
        assert page.locator("#axes b").all_text_contents() == profile["axes"]
        assert page.locator("#axes").is_visible()
    else:
        assert page.locator("#axes").is_hidden()
        assert not page.locator("#axes span").count()
        assert not page.locator("#track").get_attribute("class")


def check_preferences(page, folder):
    root = page.locator("html")
    assert root.get_attribute("lang") == "en"
    assert root.get_attribute("data-theme") == "dark"
    assert page.evaluate(
        "document.fonts.ready.then(() => document.fonts.check('520 18px Geist'))"
    )
    assert page.locator(".wordmark img").evaluate("e => e.naturalWidth > 0")
    assert page.locator("#library").inner_text().strip() == "Task library"
    page.locator("#theme").click()
    assert root.get_attribute("data-theme") == "light"
    assert page.locator("#theme").get_attribute("aria-checked") == "false"
    page.locator('[data-variant="green"]').click()
    _, original, _ = download(page, folder)
    page.locator("#locale").select_option("zh")
    assert root.get_attribute("lang") == "zh-CN"
    assert page.locator("#library").inner_text().strip() == "任务库"
    assert download(page, folder)[1] == original
    page.locator("#theme").click()
    assert root.get_attribute("data-theme") == "dark"
    page.locator("#focusMode").click()
    assert page.locator("#focusMode").get_attribute("aria-pressed") == "true"
    page.keyboard.press("Escape")
    assert page.locator("#focusMode").get_attribute("aria-pressed") == "false"
    for key, initial in (
        ("gridToggle", True),
        ("namesToggle", True),
        ("projection", False),
    ):
        toggle = page.locator("#" + key)
        assert toggle.get_attribute("aria-pressed") == str(initial).lower()
        toggle.click()
        assert toggle.get_attribute("aria-pressed") == str(not initial).lower()
        toggle.click()
        assert toggle.get_attribute("aria-pressed") == str(initial).lower()
    check_view(page, angled=False)
    assert download(page, folder)[1] == original
    no_overflow(page)


def check_comparisons(page, folder, classic_only=False):
    original = download(page, folder)[1]
    page.locator("#openCompare").click()
    assert download(page, folder)[1] == original
    assert page.locator("#libraryStudies [data-study]").count() == 7
    for name, factors in (
        ("CUBES-COLORS", ("color", "swap")),
        ("colors_core", ("contrast",)),
        ("colors_questions", ("target",)),
        ("colors_compass", ("space",)),
        ("colors_twins", ("space", "layout")),
        ("colors_order_language", ("order", "wording")),
        ("colors_length", ("length",)),
    ):
        page.locator(f'[data-study="{name}"]').click()
        _, config, first = download(page, folder)
        assert config["suite"] == name
        for key in factors:
            page.locator(f'[data-factor="{key}"]').click()
            page.locator("#activateB").click()
            _, other, second = download(page, folder)
            assert (
                other["suite"] == name and other["episode_id"] != config["episode_id"]
            )
            if key in {"layout", "swap", "contrast"}:
                assert (
                    first.language == second.language
                    and first.objects != second.objects
                )
            else:
                assert (
                    first.objects == second.objects
                    and first.language != second.language
                )
            if key == "wording":
                assert first.steps == second.steps
            no_overflow(page)

    if classic_only:
        assert page.title() == "COLORS Studio Web"
        assert page.locator("[data-study]").count() == 7
        assert not page.locator("#matchedStudies,#openTraining").count()
        page.locator("#library").click()
        assert download(page, folder)[1] == original
        print("checked classic web comparisons and library state", flush=True)
        return
    for regime in ("crossed", "control"):
        page.locator(f'[data-study="{regime}"]').click()
        profile = suite_profile("colors_matched")
        assert page.inner_text("#track") == profile["value"] + " " + profile["label"]
        assert page.locator("#axes b").all_text_contents() == profile["axes"]
        assert page.locator("#pickA option").count() == 8
        assert page.locator("#pickB option").count() == 4
        page.locator("#nextScene").click()
        assert page.locator("#sceneSelect").input_value() == "1"
        page.locator("#pickA").select_option("7")
        _, config, first = download(page, folder)
        assert config["kind"] == "matched"
        for key in ("shape", "color", "space", "layout"):
            page.locator(f'[data-factor="{key}"]').click()
            page.locator("#activateB").click()
            _, other, second = download(page, folder)
            assert second == compare(first, "position" if key == "layout" else key)
            assert (
                page.locator("#viewB").get_attribute("data-episode")
                == second.episode_id
            )
            assert other["episode_id"] in page.inner_text("#receipt")
            assert (first.group == second.group) == (
                regime == "control" or key == "layout"
            )
        page.locator("#flip").click()
        assert download(page, folder)[1] == config
        page.locator("#activateA").click()
        path, swapped, _ = download(page, folder)
        assert swapped == other
        page.locator("#prevScene").click()
        page.locator("#upload").set_input_files(path)
        page.locator("#message").wait_for()
        assert download(page, folder)[1] == swapped
        page.locator("#pickB").select_option(index=2)
        assert page.locator("#activateB").get_attribute("aria-pressed") == "true"
        selected = download(page, folder)[1]
        page.locator("#upload").set_input_files(
            dict(
                name="invalid.json",
                mimeType="application/json",
                buffer=json.dumps(dict(selected, language="override")).encode(),
            )
        )
        page.locator("#message.warn").wait_for()
        assert download(page, folder)[1] == selected
        page.locator("#locale").select_option("en")
        assert download(page, folder)[1] == selected
        page.locator("#locale").select_option("zh")
    page.locator("#library").click()
    assert download(page, folder)[1] == original
    page.locator("#compare").click()
    assert download(page, folder)[1] == selected
    page.locator("#library").click()
    print(
        "checked single-factor comparisons, A/B references and independent library state",
        flush=True,
    )


def check_training(page, folder, matched_recordings=False):
    page.locator("#compare").click()
    page.locator("#openTraining").click()
    spec = describe("colors_matched")
    assert page.locator("#trainTask option").count() == spec.splits["train"]
    assert page.locator("#trainDemo option").count() == spec.demos_per_task
    if matched_recordings:
        for demo in (0, 1):
            check_matched_recording(page, demo)
            page.locator("#layout").click()
    for demo, count in ((0, 4), (spec.demos_per_task - 1, 8)):
        page.locator("#trainTask").select_option("0")
        page.locator("#trainDemo").select_option(str(demo))
        assert page.inner_text("#cameraRate") == (
            "2 × 20 Hz" if demo == 0 else "2 × 1 Hz"
        )
        assert page.locator("#trainPrompt option").count() == count
        _, original, start = download(page, folder)
        assert original["task_id"] == 0 and original["demo_id"] == demo
        assert original["kind"] == "demonstration" and original["suite"] == spec.name
        prompts = set()
        for index in range(count):
            page.locator("#trainPrompt").select_option(str(index))
            path, selected, task = download(page, folder)
            assert task.family == start.family and task.objects == start.objects
            assert selected["episode_id"] == task.episode_id
            assert str(selected["task_id"]) == page.locator("#trainTask").input_value()
            assert str(selected["demo_id"]) == page.locator("#trainDemo").input_value()
            assert task.language not in prompts
            prompts.add(task.language)
        page.locator("#nextPrompt").click()
        assert page.locator("#trainPrompt").input_value() == "0"
        page.locator("#prevPrompt").click()
        assert page.locator("#trainPrompt").input_value() == str(count - 1)
    page.locator('[data-study="crossed"]').click()
    page.locator("#upload").set_input_files(path)
    page.locator("#message").wait_for()
    assert page.locator("#openTraining").get_attribute("aria-pressed") == "true"
    assert download(page, folder)[1] == selected
    page.locator("#trainTask").select_option(str(spec.splits["train"] - 1))
    _, last, _ = download(page, folder)
    assert last["demo_id"] == 0 and last["task_id"] == spec.splits["train"] - 1
    page.locator("#library").click()
    page.locator("#compare").click()
    assert download(page, folder)[1] == last
    page.locator("#library").click()
    print(
        "checked matched training, 4/8 co-located prompts and demo references",
        flush=True,
    )


def check_transport(page, fps, changes):
    """Check independent camera and control clocks without loading HDF5 in the browser driver."""
    cursor = page.locator("#time")
    image = page.locator("#frameStamp")
    stride = 20 // fps
    cursor.fill("1")
    page.locator("#firstFrame").click()
    assert cursor.get_attribute("data-step") == image.get_attribute("data-step") == "0"
    page.locator("#both").click()
    page.evaluate(
        "Promise.all(['frame','wristFrame'].map(id=>document.getElementById(id).decode()))"
    )
    assert page.evaluate(
        "['frame','wristFrame'].every(id=>document.getElementById(id).naturalWidth===224)"
    )
    desk, wrist = (
        page.locator("#" + i).get_attribute("src") for i in ("frame", "wristFrame")
    )
    assert desk and wrist and desk != wrist
    assert page.locator("#commandChanges").is_hidden()
    page.locator("#commandToggle").click()
    buttons = page.locator("#commandChanges [data-command-step]")
    assert [
        int(el.get_attribute("data-command-step")) for el in buttons.all()
    ] == changes
    for button, step in zip(buttons.all(), changes):
        button.click()
        assert cursor.get_attribute("data-step") == str(step)
        assert image.get_attribute("data-step") == str(step // stride * stride)
        assert page.inner_text("#stamp").startswith(f"{step / 20:.2f} / ")
        assert "mm" in page.inner_text("#opening")
        page.locator("#nextFrame").click()
        assert cursor.get_attribute("data-step") == str((step // stride + 1) * stride)
        page.keyboard.press("ArrowLeft")
        assert cursor.get_attribute("data-step") == str(step // stride * stride)
    page.locator("#commandToggle").click()
    page.keyboard.press("End")
    end = str(int(cursor.get_attribute("max")) * stride)
    assert cursor.get_attribute("data-step") == image.get_attribute("data-step") == end
    assert "无动作" in page.inner_text("#action")
    page.keyboard.press("Home")
    page.locator("#desk").click()
    assert page.locator("#frame").get_attribute("src") == desk
    page.locator("#speed").select_option("0.5")
    cursor.press("Space")
    page.locator('#time[data-step]:not([data-step="0"])').wait_for()
    cursor.press("Space")
    assert page.inner_text("#playPause") == "播放"
    page.locator("#speed").select_option("1")


def check_matched_recording(page, demo):
    page.locator("#trainDemo").select_option(str(demo))
    rate, fps = (20, 4) if demo == 0 else (1, 1)
    page.locator("#recording").click()
    page.locator("#streams:not([hidden]), #message.warn").first.wait_for(timeout=180000)
    assert page.locator("#streams").is_visible(), page.locator(
        "#message"
    ).text_content()
    assert page.locator("#time").get_attribute("max") == str(10 * fps)
    assert page.inner_text("#viewNote").startswith(f"{fps} fps")
    assert page.locator("#recordingClock").is_visible()
    assert page.inner_text("#recordingClock") == f"双相机 {rate} Hz · 控制 20 Hz"
    check_transport(page, fps, [55, 158] if demo == 0 else [58, 166])
    page.locator("#time").fill(str(4 * fps))
    assert "步 80" in page.inner_text("#action")
    desk = page.locator("#frame").get_attribute("src")
    page.locator("#wrist").click()
    assert page.locator("#frame").get_attribute("src") != desk
    assert page.locator("#time").input_value() == str(4 * fps)
    page.locator("#desk").click()
    assert page.locator("#frame").get_attribute("src") == desk
    page.locator("#time").fill(str(10 * fps))
    assert "无动作" in page.inner_text("#action")
    assert not page.locator("#verdict").is_visible()
    print(
        f"checked matched HDF5 desk and wrist cameras at {rate} Hz through the terminal frame",
        flush=True,
    )


def check_matched_simulation(page, folder):
    page.locator("#compare").click()
    page.locator('[data-study="crossed"]').click()
    page.locator('[data-factor="shape"]').click()
    page.locator("#activateB").click()
    _, config, _ = download(page, folder)
    with page.expect_request("**/api/simulate") as request:
        page.locator("#run").click()
    assert request.value.post_data_json == config
    page.locator("#verdict:not([hidden])").wait_for(timeout=300000)
    assert "严格通过" in page.locator("#verdict").inner_text()
    assert page.locator("#time").get_attribute("max") == "200"
    assert page.inner_text("#viewNote").startswith("20 fps")
    page.locator("#layout").click()
    page.locator("#activateA").click()
    assert page.locator("#verdict").is_hidden()
    assert page.locator("#frame").get_attribute("src") is None
    print("checked selected matched task and 20 Hz simulation", flush=True)


def check_library(page, folder, recordings, classic_only):
    assert page.locator("[data-suite]").count() == (8 if classic_only else 9)
    for node in page.locator("[data-suite]").all():
        node.click()
        check_suite(page, node)
        for partition in page.locator("#splits button").all():
            partition.click()
            _, cfg, t = download(page, folder)
            assert cfg["episode_id"] == t.episode_id
            no_overflow(page)
    choose(page, "colors_order_language")
    page.locator('[data-variant="paraphrase"]').click()
    _, cfg, t = download(page, folder)
    assert cfg["variant"] == "paraphrase" and t.language.startswith("Before you")
    choose(page, "CUBES-COLORS")
    page.locator("#splits button").first.click()
    page.locator("#demoSelect").select_option("49")
    path, saved, t = download(page, folder)
    assert saved["demo_id"] == 49 and t.seed == 1050
    page.locator("#demoSelect").select_option("")
    assert page.locator("[data-variant]").count() == 3
    page.locator("#upload").set_input_files(path)
    page.locator("#message").wait_for()
    assert page.locator("#demoSelect").input_value() == "49"
    if recordings:
        page.locator("#recording").click()
        page.locator("#streams:not([hidden])").wait_for(timeout=180000)
        check_transport(page, 4, [55])
        page.locator("#time").fill("10")
        assert "步 50" in page.locator("#action").inner_text()
        assert page.locator("#playPause").inner_text() == "播放"
        desk = page.locator("#frame").get_attribute("src")
        page.locator("#wrist").click()
        assert page.locator("#frame").get_attribute("src") != desk
        assert page.locator("#time").input_value() == "10"
        page.locator("#desk").click()
        assert page.locator("#frame").get_attribute("src") == desk
        page.locator("#time").fill("40")
        assert "无动作" in page.locator("#action").inner_text()
        assert not page.locator("#verdict").is_visible()
    print(
        "checked import of a training reference and camera playback",
        recordings,
        flush=True,
    )
    choose(page, "CUBES-COLORS")
    page.locator("#number").fill("19")
    page.locator("#number").press("Enter")
    assert page.locator("#next").is_disabled()
    assert "task_id = 19" in page.locator("#receipt").inner_text()
    page.locator("#number").fill("20")
    page.locator("#number").press("Enter")
    assert page.locator("#number").input_value() == "19"
    page.locator("#number").fill("0")
    page.locator("#number").press("Enter")
    assert page.locator("#back").is_disabled()
    page.locator('[data-variant="green"]').click()
    assert "green" in page.locator("#language").inner_text()
    page.locator('[data-variant="swap"]').click()
    path, cfg, t = download(page, folder)
    assert cfg["variant"] == "swap" and t.group == "diagnostic"
    page.locator("#next").click()
    page.locator("#upload").set_input_files(path)
    page.locator("#message").wait_for()
    assert page.locator('[data-variant="swap"]').get_attribute("aria-pressed") == "true"
    print(
        "checked catalog, splits, prompts, swaps and task reference import", flush=True
    )


def check_target_picker(page, folder):
    original = download(page, folder)[1]
    assert original["kind"] == "cubes" and original["target"] == "red"
    green = page.locator('#variants [data-target="green"]')
    green.click()
    assert green.get_attribute("aria-pressed") == "true"
    green_slot = original["colors"].index("green")
    assert page.locator(f'[data-block="{green_slot}"] .aim').is_visible()
    assert download(page, folder)[1] == dict(original, target="green")
    page.locator("#undo").click()
    assert download(page, folder)[1] == original
    assert page.locator("#undo").is_disabled() and page.locator("#redo").is_enabled()
    # Two identical distractors are allowed, but neither can be the target.
    blue_slot = original["colors"].index("blue")
    page.locator(f'[data-object="{blue_slot}"]').click()
    page.locator('[data-hue="green"]').click()
    assert green.is_disabled() and page.locator("#target").is_disabled()
    assert page.locator("#redo").is_disabled()
    duplicate = download(page, folder)[1]
    assert duplicate["target"] == "red" and duplicate["colors"].count("green") == 2
    page.locator("#undo").click()
    assert download(page, folder)[1] == original


def drag_path(page, slot, distance, *, angled=False):
    """Project an independent vertical ground displacement onto the display."""
    check_view(page, angled=angled)
    block = page.locator(f'#blocks [data-block="{slot}"]')
    block.scroll_into_view_if_needed()
    box = block.locator("rect").first.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    assert page.evaluate(
        """([x,y]) => document.elementFromPoint(x,y)
        ?.closest("[data-block]")?.dataset.block""",
        [x, y],
    ) == str(slot)
    scale = page.locator("#board").evaluate("e => e.getScreenCTM().a")
    angle, tilt = (radians(16), radians(46)) if angled else (0, radians(90))
    dx = scale * distance * sin(angle)
    dy = -scale * distance * cos(angle) * sin(tilt)
    return x, y, dx, dy


def mouse_drag(page, *, cancel=False):
    x, y, dx, dy = drag_path(page, 2, 36)
    page.mouse.move(x, y)
    page.mouse.down()
    try:
        page.mouse.move(x + dx, y + dy, steps=7)
        assert abs(int(page.locator("#y").input_value()) - 96) <= 1
        if cancel:
            page.keyboard.press("Escape")
            # Moving while the button is still held must not revive the drag.
            page.mouse.move(x, y + dy / 2, steps=3)
    finally:
        page.mouse.up()


def check_edit_history(page, folder, before):
    """Exercise real input. Do not refocus or click Export between key presses."""
    assert before["positions_mm"][2] == [0, 60]

    def position():
        return [int(page.locator("#" + axis).input_value()) for axis in ("x", "y")]

    mouse_drag(page)
    x, y = position()
    assert abs(x) <= 1 and abs(y - 96) <= 1, (x, y)
    assert page.locator('[data-block="2"]').get_attribute("aria-pressed") == "true"
    page.keyboard.press("ArrowRight")
    assert position() == [x + 1, y]
    page.keyboard.press("Shift+ArrowUp")
    assert position() == [x + 1, y + 10]
    assert page.locator('[data-block="2"]').evaluate(
        "el => document.activeElement === el"
    )
    page.keyboard.press("Delete")
    assert page.locator("[data-block]").count() == 4
    removed = download(page, folder)[1]
    for field in ("colors", "sizes_mm", "positions_mm"):
        assert removed[field] == before[field][:2] + before[field][3:]

    page.keyboard.press("Control+z")
    adjusted = before["positions_mm"].copy()
    adjusted[2] = [x + 1, y + 10]
    assert download(page, folder)[1] == dict(before, positions_mm=adjusted)
    page.keyboard.press("Control+Shift+z")
    assert download(page, folder)[1] == removed
    assert page.locator("#redo").is_disabled()
    page.locator("#undo").click()  # deletion
    assert position() == [x + 1, y + 10]
    page.keyboard.press("Control+z")  # ten-millimeter nudge
    assert position() == [x + 1, y]
    page.keyboard.press("Control+z")  # one-millimeter nudge
    assert position() == [x, y]
    page.locator("#undo").click()  # seven pointer moves are one edit
    assert download(page, folder)[1] == before
    selected = page.locator('#blocks [aria-pressed="true"]').get_attribute("data-block")

    mouse_drag(page, cancel=True)
    assert download(page, folder)[1] == before
    assert (
        page.locator('#blocks [aria-pressed="true"]').get_attribute("data-block")
        == selected
    )
    assert page.locator("#redo").is_enabled()
    page.locator("#redo").click()
    adjusted[2] = [x, y]
    assert download(page, folder)[1] == dict(before, positions_mm=adjusted)
    page.locator("#undo").click()
    assert download(page, folder)[1] == before


def check_editor(page, folder):
    page.locator("#copyTask").click()
    assert page.locator("#undo").is_disabled() and page.locator("#redo").is_disabled()
    page.locator("#add").click()
    page.locator("#add").click()
    assert page.locator("#add").is_disabled()
    if not page.locator("#align").is_visible():
        page.locator("#initialization summary").click()
    page.locator("#align").click()
    check_editor_layout(page, 5)
    size = page.locator("#sizeNumber")
    size.select_text()
    size.press("Delete")
    assert page.locator("[data-block]").count() == 5
    size.fill("37")
    size.press("Tab")
    assert size.input_value() == page.locator("#size").input_value() == "37"
    assert page.locator("#side").text_content().strip() == "37 mm"
    shape = page.locator('[data-block="4"] .planCube')
    assert abs(shape.evaluate("e=>e.getBBox().width") - 37) < 0.01
    assert download(page, folder)[1]["sizes_mm"][4] == 37
    size.fill("49")
    size.press("Enter")
    assert page.locator("#message.warn").is_visible() and size.input_value() == "37"
    size.fill("44")
    size.press("Escape")
    assert size.input_value() == "37"
    page.locator("#size").focus()
    page.locator("#size").press("End")
    assert size.input_value() == "48"
    assert abs(shape.evaluate("e=>e.getBBox().width") - 48) < 0.01
    assert page.locator("#side").text_content().strip() == "48 mm"
    page.locator("#roll").click()
    page.locator('[data-hue="purple"]').click()
    page.locator("#target").click()
    _, before, t = download(page, folder)
    assert (
        len(t.objects) == 5
        and before["sizes_mm"][4] == 48
        and t.target_color == "purple"
    )
    page.locator("#locale").select_option("en")
    assert download(page, folder)[1] == before
    check_editor_layout(page, 5)
    page.locator("#locale").select_option("zh")
    check_edit_history(page, folder, before)
    desktop = page.viewport_size
    for width in (800, 340):
        page.set_viewport_size(dict(width=width, height=820))
        check_editor_layout(page, 5)
    page.set_viewport_size(desktop)
    page.locator("#y").fill("158")
    page.locator("#y").press("Tab")
    assert page.locator("#message.warn").is_visible()
    assert page.locator("#y").input_value() == "60"
    path, restored, _ = download(page, folder)
    assert restored == before
    page.locator("#remove").click()
    assert page.locator("[data-block]").count() == 4
    assert page.locator("#redo").is_disabled()
    page.locator("#upload").set_input_files(path)
    page.locator('[data-block="4"]').wait_for()
    assert download(page, folder)[1] == before
    assert page.locator("#undo").is_disabled() and page.locator("#redo").is_disabled()
    page.locator("#upload").set_input_files(
        dict(
            name="bad.json", mimeType="application/json", buffer=b'{"version":"broken"}'
        )
    )
    page.locator("#message.warn").wait_for()
    assert download(page, folder)[1] == before
    for _ in range(4):
        page.locator("#remove").click()
    assert page.locator("#remove").is_disabled()
    assert len(download(page, folder)[2].objects) == 1
    no_overflow(page)
    print(
        "checked 1–5 cubes, size, target, drag, 1/10 mm nudges, Delete, undo, redo, Esc and JSON",
        flush=True,
    )


def check_phone_drag(page, folder):
    """Move the central cube 68 mm towards the back in both projections."""
    check_default_editor(page)
    initialization = page.locator("#initialization")
    assert not initialization.evaluate("e=>e.open")
    assert page.locator("#align").is_hidden()
    for _ in range(2):
        page.locator("#add").click()
    initialization.locator("summary").click()
    page.locator("#align").click()
    initialization.locator("summary").click()
    check_editor_layout(page, 5)
    initial = download(page, folder)[1]
    assert initial["positions_mm"][2] == [0, 60]
    touch = page.context.new_cdp_session(page)
    try:
        for angled in (False, True):
            if angled:
                page.locator("#projection").click()
            check_editor_layout(page, 5)
            x, y, dx, dy = drag_path(page, 2, 68, angled=angled)
            for i in range(7):
                touch.send(
                    "Input.dispatchTouchEvent",
                    dict(
                        type="touchStart" if i == 0 else "touchMove",
                        touchPoints=[dict(x=x + dx * i / 6, y=y + dy * i / 6)],
                    ),
                )
            touch.send(
                "Input.dispatchTouchEvent", dict(type="touchEnd", touchPoints=[])
            )
            moved = download(page, folder)[1]
            a, b = moved["positions_mm"][2]
            assert abs(a) <= 2 and abs(b - 128) <= 2, moved["positions_mm"]
            expected = initial["positions_mm"].copy()
            expected[2] = [a, b]
            assert moved == dict(initial, positions_mm=expected)
            page.locator("#undo").click()
            assert download(page, folder)[1] == initial
        page.locator("#projection").click()
        check_view(page, angled=False)
    finally:
        touch.detach()
    print("checked mobile touch drag in angled and top views", flush=True)


def run(
    source,
    *,
    snapshot=None,
    channel="msedge",
    recordings=False,
    matched_recordings=False,
    classic_only=False,
    editor_only=False,
    installed=None,
    data_only=False,
):
    with (
        origin(source, installed=installed) as (url, _),
        sync_playwright() as driver,
        TemporaryDirectory() as tmp,
    ):
        folder = Path(tmp)
        browser = driver.chromium.launch(
            channel=channel,
            headless=True,
            args=["--disable-gpu", "--disable-background-networking"],
        )
        try:
            errors = []
            context = browser.new_context(
                viewport={"width": 1430, "height": 940},
                accept_downloads=True,
                reduced_motion="reduce",
            )
            page = context.new_page()
            page.set_default_timeout(20000)
            page.on("pageerror", lambda e: errors.append(str(e)))

            def check_request(request):
                if request.url.startswith(("http:", "https:")) and not (
                    request.url.startswith(url + "/") or request.url == url
                ):
                    errors.append("Unexpected remote request")

            context.on("request", check_request)
            page.goto(url)
            check_default_editor(page)
            if snapshot:
                page.screenshot(path=str(snapshot))
            check_task_sets(page, folder)
            check_target_picker(page, folder)
            check_task_link(page, url, folder, errors)
            assert page.locator("#edit").get_attribute("aria-pressed") == "true"
            page.locator("#library").click()
            assert page.locator("#title").inner_text() == "Cubes-Colors"
            assert page.locator("#track.easy").inner_text() == "1.2 easy"
            assert page.locator("#axes b").all_text_contents() == ["1.6"] + ["1.0"] * 5
            no_overflow(page)
            print(
                "checked default dark editor, target picker and cold-open registered task links",
                flush=True,
            )
            check_workspace(page, classic_only, editor_only)
            if not editor_only:
                for node in page.locator("[data-suite]").all():
                    node.click()
                    check_suite(page, node)
            choose(page, "CUBES-COLORS")
            check_preferences(page, folder)
            if not editor_only:
                check_comparisons(page, folder, classic_only)
                if not classic_only:
                    check_training(page, folder, matched_recordings)
                check_library(page, folder, recordings, classic_only)
            check_editor(page, folder)
            page.locator("#library").click()
            suites = ["CUBES-COLORS"]
            if not editor_only:
                suites = [
                    "colors_core",
                    "colors_order_language",
                    "colors_twins",
                ] + suites
                if not classic_only:
                    suites.insert(0, "colors_matched")
            for width in (1080, 800, 450, 390, 381, 340, 320):
                page.set_viewport_size(dict(width=width, height=820))
                for name in suites:
                    choose(page, name)
                    assert (
                        page.locator(f'[data-suite="{name}"]').get_attribute(
                            "aria-pressed"
                        )
                        == "true"
                    )
                    no_overflow(page)
                # Resume the one-cube edit after checking every library view.
                assert page.locator("#title").inner_text() == "Cubes-Colors"
                page.locator("#edit").click()
                check_editor_layout(page, 1)
                page.locator("#library").click()
            page.set_viewport_size(dict(width=1430, height=940))
            phone = browser.new_page(
                viewport=dict(width=360, height=800),
                has_touch=True,
                reduced_motion="reduce",
            )
            phone.on("pageerror", lambda e: errors.append(str(e)))
            phone.on("request", check_request)
            phone.goto(url)
            check_phone_drag(phone, folder)
            phone.close()
            if editor_only:
                assert not errors, errors
                print(
                    "checked compact editor, small screens and no external requests",
                    flush=True,
                )
                return
            if data_only:
                assert page.locator("#render").is_hidden()
                assert page.locator("#generator").is_hidden()
                assert page.locator("#mode").inner_text() == "本地示教"
                print("checked data-only installation without a simulator", flush=True)
            elif source == "--live":
                page.locator("#render").click()
                page.locator("#photo:not([hidden])").wait_for(timeout=240000)
                page.locator("#run").click()
                page.locator("#verdict:not([hidden])").wait_for(timeout=300000)
                assert "严格通过" in page.locator("#verdict").inner_text()
                event = page.locator("#verdict button").first
                seconds = float(event.inner_text().split()[-1].removesuffix("s"))
                event.click()
                cursor = page.locator("#time")
                step = int(cursor.get_attribute("data-step"))
                assert step == round(20 * seconds) > 0
                assert round(float(cursor.input_value()) * 5) == step
                assert int(page.locator("#frameStamp").get_attribute("data-step")) == (
                    step // 5 * 5
                )
                assert page.locator("#playPause").inner_text() == "播放"
                page.locator("#edit").click()
                page.locator("#run").click()
                page.locator("#verdict:not([hidden])").wait_for(timeout=300000)
                assert page.locator("#frame").evaluate("(e)=>e.naturalWidth") > 0
                check_matched_simulation(page, folder)
            else:
                page.locator("#run").click()
                assert page.locator("#guide").is_visible()
                page.keyboard.press("Escape")
            assert not errors, errors
            print(
                "checked responsive layout, no external requests and",
                source,
                flush=True,
            )
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument(
        "--installed", type=Path, help="isolated Python with the wheel installed"
    )
    parser.add_argument(
        "--data-only", action="store_true", help="require the data-only Studio controls"
    )
    parser.add_argument(
        "--demos", type=Path, help="also preview a local CUBES-COLORS task 0 HDF5"
    )
    parser.add_argument("--channel", default="msedge")
    parser.add_argument(
        "--editor-only",
        action="store_true",
        help="check the editor, links, touch and responsive controls without simulations",
    )
    parser.add_argument(
        "--classic-only",
        action="store_true",
        help="verify the standalone Studio Web classic catalog",
    )
    parser.add_argument(
        "--matched-recording",
        action="store_true",
        help="check dense and sparse matched demos of task 0 under COLORS_DATA",
    )
    args = parser.parse_args()
    if not (args.live or args.path):
        parser.error("Supply an offline HTML file or --live")
    if args.classic_only and args.live:
        parser.error("Use --classic-only with a standalone HTML export")
    if args.editor_only and (args.data_only or args.demos or args.matched_recording):
        parser.error("Playback checks require the full test run without --editor-only")
    if args.matched_recording and not args.live:
        parser.error("Matched camera playback requires --live and local demonstrations")
    if args.data_only and not (args.live and args.demos and args.installed):
        parser.error("Data-only acceptance needs --live, --demos and --installed")
    if args.demos:
        if not args.live or not args.demos.is_dir():
            parser.error("Supply --live and a local data directory for --demos")
        os.environ["COLORS_DATA"] = str(args.demos.resolve())
    run(
        "--live" if args.live else args.path,
        snapshot=args.snapshot,
        channel=args.channel,
        recordings=bool(args.demos),
        matched_recordings=args.matched_recording,
        classic_only=args.classic_only,
        editor_only=args.editor_only,
        installed=args.installed,
        data_only=args.data_only,
    )
