"""Exercise authoring, export, import and parts on an offline or local Studio."""

from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile
from tempfile import TemporaryDirectory
import argparse

from playwright.sync_api import sync_playwright
from colors import load_task, load_task_set


def download(page, button):
    with page.expect_download() as found:
        page.locator(button).click()
    item = found.value
    try:
        return item.path().read_bytes()
    finally:
        item.delete()


def read_scene(page):
    config = json.loads(download(page, "#save"))
    task = load_task(config)
    assert task.language == page.text_content("#language")
    assert page.locator("#blocks [data-block]").count() == len(task.objects)
    return config, task


def check_width(page, width):
    page.set_viewport_size(dict(width=width, height=860))
    clipped = page.evaluate("""() => {
        const bad = [];
        if(document.documentElement.scrollWidth>innerWidth+1) bad.push("page");
        for (const key of [".bar","#stepTools","#variants",".stage","#sceneProps",".canvas","#taskSet"]) {
            const node = document.querySelector(key);
            if (node.clientWidth && node.scrollWidth > node.clientWidth + 1)
                bad.push([key, node.scrollWidth, node.clientWidth]);
        }
        return bad;
    }""")
    assert not clipped, (width, clipped)


def run_page(page, address, classic):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(address)
    page.set_default_timeout(9000)
    assert page.locator(".wordmark .studioBeta").inner_text() == "Beta"
    page.locator("#library").click()
    keys = page.locator("[data-suite]").evaluate_all(
        "nodes=>nodes.map(x=>x.dataset.suite)"
    )
    assert len(keys) == 8
    for key in keys[1:]:
        page.locator(f'[data-suite="{key}"]').click()
        original = load_task(json.loads(download(page, "#save")))
        page.locator("#copyTask").click()
        config, task = read_scene(page)
        assert config["suite"] == key and config["kind"] == "scene"
        assert task.steps == original.steps and task.language == original.language
        assert not page.locator("#operation").is_visible()
        assert page.locator("#stepGoal").is_visible()
        page.locator("#x").press("ArrowUp")
        page.locator("#x").press("Tab")
        assert read_scene(page)[0] != config
        page.locator("#undo").click()
        assert read_scene(page)[0] == config
        page.locator("#redo").click()
        page.locator("#reset").click()
        assert read_scene(page)[0] == config
        if key == "colors_pairs":
            other = "cylinder" if page.input_value("#shape") != "cylinder" else "cuboid"
            page.select_option("#shape", other)
            page.select_option("#shade", "far")
            page.locator("#add").click()
            changed, updated = read_scene(page)
            assert len(changed["colors"]) == 5 and len(updated.objects) == 5
            assert "far" in changed["tones"] and other in changed["shapes"]
            page.locator("#remove").click()
            page.locator("#stepAdd").click()
            assert len(read_scene(page)[0]["steps"]) == 2
            page.locator("#stepDelete").click()
            assert len(read_scene(page)[0]["steps"]) == 1
            page.locator("#props").click()
            for fmt in ["stl", "step"]:
                page.locator("#prop" + fmt.upper()).click()
                with ZipFile(BytesIO(download(page, "#downloadProps"))) as z:
                    assert z.testzip() is None
                    assert any(f.endswith(other + "." + fmt) for f in z.namelist()), (
                        z.namelist()
                    )
            page.keyboard.press("Escape")
            block = page.locator("#blocks [data-block]").first
            p = block.bounding_box()
            x, y = p["x"] + p["width"] / 2, p["y"] + p["height"] / 2
            before, _ = read_scene(page)
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x, y + 8, steps=3)
            page.mouse.up()
            assert read_scene(page)[0]["positions_mm"][0] != before["positions_mm"][0]
            page.locator("#undo").click()
            assert read_scene(page)[0] == before
        if key == "colors_core":
            page.locator("#library").click()
            page.locator("#editSplit").click()
            assert page.locator("#newScene").is_visible()
            page.fill("#firstTask", "535")
            page.fill("#lastTask", "540")
            assert page.locator("#createScenes").is_disabled()
            page.fill("#lastTask", "539")
            page.locator("#createScenes").click()
            assert read_scene(page)[0]["suite"] == key
        if key == "colors_order_language":
            page.locator("#reverseMention").click()
            assert read_scene(page)[1].language.startswith("Before you ")
            page.locator('[data-step="1"]').click()
            page.locator("#stepEarlier").click()
            assert read_scene(page)[0]["steps"] == [
                config["steps"][1],
                config["steps"][0],
                *config["steps"][2:],
            ]
            page.locator("#stepLater").click()
            assert read_scene(page)[0]["steps"] == config["steps"]
            page.select_option("#stepGoal", config["steps"][0][1])
            assert read_scene(page)[0]["steps"][1][1] == config["steps"][0][1]
            for locale in ("zh", "en"):
                page.select_option("#locale", locale)
                for width in (320, 360, 390, 768, 800, 960, 1024, 1280, 1440):
                    check_width(page, width)
            page.locator("#stepDelete").click()
            assert read_scene(page)[0]["wording"] == "direct"
        if key == "colors_twins":
            page.locator('[data-step="1"]').click()
            page.locator("#stepEarlier").click()
            assert read_scene(page)[0] == config
            assert page.locator("#message").is_visible()
        page.locator("#library").click()
        current = load_task(json.loads(download(page, "#save")))
        assert current.episode_id == original.episode_id
        print("Checked", key, flush=True)
    page.locator("#newTask").click()
    page.select_option("#sceneTemplate", "colors_length")
    page.select_option("#sourceSplit", "train")
    page.fill("#lastTask", "2")
    n = int(page.inner_text("#setCount"))
    page.locator("#createScenes").click()
    assert int(page.inner_text("#setCount")) == n + 3
    page.locator("#compare").click()
    page.locator('[data-study="colors_order_language"]').click()
    page.locator("#activateB").click()
    source = load_task(json.loads(download(page, "#save")))
    page.locator("#copyTask").click()
    assert source.language == read_scene(page)[1].language
    if not classic:
        page.locator("#compare").click()
        page.locator('[data-study="crossed"]').click()
        page.locator("#activateB").click()
        source = load_task(json.loads(download(page, "#save")))
        page.locator("#copyTask").click()
        assert source.language == read_scene(page)[1].language
        page.locator("#compare").click()
        page.locator("#openTraining").click()
        page.select_option("#trainTask", "119")
        page.select_option("#trainDemo", "49")
        page.evaluate("""Object.defineProperty(navigator, "clipboard", {
            configurable:true, value:{writeText:async s=>{window.fetchText=s}}
        })""")
        page.locator("#trainingFetch").click()
        assert (
            page.evaluate("window.fetchText")
            == "colors-bench fetch --suite colors_matched --task-id 119"
        )
        source = load_task(json.loads(download(page, "#save")))
        page.locator("#copyTask").click()
        assert source.language == read_scene(page)[1].language
    raw = download(page, "#saveSet")
    cfg = json.loads(raw)
    with TemporaryDirectory() as folder:
        path = Path(folder) / "tasks.json"
        path.write_bytes(raw)
        assert len(load_task_set(path)) == len(cfg["tasks"])
        page.once("dialog", lambda d: d.accept())
        page.locator("#upload").set_input_files(path)
        page.wait_for_function(
            "document.querySelector('#message').innerText.includes('Imported')"
        )
        assert json.loads(download(page, "#saveSet")) == cfg
        cfg["tasks"][-1]["steps"][0][1] = "unknown"
        path.write_text(json.dumps(cfg), encoding="utf-8")
        page.locator("#upload").set_input_files(path)
        page.wait_for_function(
            "document.querySelector('#message').innerText.includes('Import failed')"
        )
        assert download(page, "#saveSet") == raw
    assert not errors, errors
    print(
        "Checked mixed set, invalid import, both comparison sides and responsive layouts",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio")
    parser.add_argument("--classic-only", action="store_true")
    parser.add_argument("--channel", default="msedge")
    args = parser.parse_args()
    with sync_playwright() as api:
        browser = api.chromium.launch(channel=args.channel, headless=True)
        page = browser.new_page(
            viewport={"width": 1440, "height": 900}, reduced_motion="reduce"
        )
        address = args.studio
        if not address.startswith("http"):
            page.context.set_offline(True)
            address = Path(address).resolve().as_uri()
        try:
            run_page(page, address, args.classic_only)
        finally:
            browser.close()
