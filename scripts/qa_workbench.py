"""Headless interaction checks for standalone HTML and loopback Studio."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from colors import describe
from colors.difficulty import suite_profile
from colors.task_config import load_task
from scripts.test_studio import origin, no_overflow


def download(page, folder):
    with page.expect_download() as event:
        page.locator("#save").click()
    path = folder / "task.json"
    event.value.save_as(path)
    config = json.loads(path.read_text(encoding="utf8"))
    task = load_task(path)
    assert task.language == page.locator("#language").inner_text()
    return path, config, task


def choose(page, name):
    page.locator(f'[data-suite="{name}"]').click()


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
    page.locator("#focusMode").click()
    assert page.locator("#focusMode").get_attribute("aria-pressed") == "true"
    page.keyboard.press("Escape")
    assert page.locator("#focusMode").get_attribute("aria-pressed") == "false"
    for key in ["gridToggle", "namesToggle"]:
        toggle = page.locator("#" + key)
        toggle.click()
        assert toggle.get_attribute("aria-pressed") == "false"
        toggle.click()
    no_overflow(page)


def check_library(page, folder, recordings):
    assert page.locator("[data-suite]").count() == 8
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


def check_editor(page, folder):
    page.locator("#copyTask").click()
    page.locator("#add").click()
    page.locator("#add").click()
    assert page.locator("#add").is_disabled()
    page.locator("#align").click()
    page.locator("#size").focus()
    page.locator("#size").press("End")
    page.locator("#roll").click()
    page.locator('[data-hue="purple"]').click()
    page.locator("#target").click()
    path, before, t = download(page, folder)
    assert (
        len(t.objects) == 5
        and before["sizes_mm"][4] == 48
        and t.target_color == "purple"
    )
    page.locator("#locale").select_option("en")
    assert download(page, folder)[1] == before
    page.locator("#locale").select_option("zh")
    box = page.locator('[data-block="4"]').bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x, y - 20, steps=5)
    page.mouse.up()
    path, after, t = download(page, folder)
    assert after["positions_mm"][4][1] > before["positions_mm"][4][1], after
    page.locator("#undo").click()
    _, restored, t = download(page, folder)
    assert restored == before
    page.locator("#y").fill("158")
    page.locator("#y").press("Tab")
    assert page.locator("#message.warn").is_visible()
    assert page.locator("#y").input_value() == "60"
    page.locator("#remove").click()
    assert page.locator("[data-block]").count() == 4
    page.locator("#upload").set_input_files(path)
    page.locator('[data-block="4"]').wait_for()
    assert download(page, folder)[1] == before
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
        "checked 1–5 cubes, colour, size, drag, undo, bounds and JSON round trip",
        flush=True,
    )


def run(
    source,
    *,
    snapshot=None,
    channel="msedge",
    recordings=False,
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
            page = browser.new_page(
                viewport={"width": 1430, "height": 940}, accept_downloads=True
            )
            page.set_default_timeout(20000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "request",
                lambda r: errors.append("Unexpected remote request")
                if r.url.startswith(("http:", "https:"))
                and not r.url.startswith(url + "/")
                and r.url != url
                else None,
            )
            page.goto(url)
            page.locator("#title").wait_for()
            assert page.locator("#title").inner_text() == "Cubes-Colors"
            assert page.locator("#track.easy").inner_text() == "1.2 easy"
            assert page.locator("#axes b").all_text_contents() == ["1.6"] + ["1.0"] * 5
            no_overflow(page)
            if snapshot:
                page.screenshot(path=str(snapshot))
            for node in page.locator("[data-suite]").all():
                node.click()
                check_suite(page, node)
            choose(page, "CUBES-COLORS")
            check_preferences(page, folder)
            check_library(page, folder, recordings)
            check_editor(page, folder)
            page.locator("#library").click()
            for width in (1080, 800, 390, 340):
                page.set_viewport_size(dict(width=width, height=820))
                for name in [
                    "colors_core",
                    "colors_order_language",
                    "colors_twins",
                    "CUBES-COLORS",
                ]:
                    choose(page, name)
                    assert (
                        page.locator(f'[data-suite="{name}"]').get_attribute(
                            "aria-pressed"
                        )
                        == "true"
                    )
                    no_overflow(page)
                page.locator("#edit").click()
                no_overflow(page)
                page.locator("#library").click()
            page.set_viewport_size(dict(width=1430, height=940))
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
                page.locator("#verdict button").first.click()
                assert int(page.locator("#time").input_value()) > 0
                assert page.locator("#playPause").inner_text() == "播放"
                page.locator("#edit").click()
                page.locator("#run").click()
                page.locator("#verdict:not([hidden])").wait_for(timeout=300000)
                assert page.locator("#frame").evaluate("(e)=>e.naturalWidth") > 0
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
    args = parser.parse_args()
    if not (args.live or args.path):
        parser.error("Supply an offline HTML file or --live")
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
        installed=args.installed,
        data_only=args.data_only,
    )
