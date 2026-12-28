"""Open the bundled sample and the optional full gallery with networking disabled."""

import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright


def check(browser, target, width, height):
    page = browser.new_page(
        viewport=dict(width=width, height=height), offline=True, reduced_motion="reduce"
    )
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request", lambda r: errors.append(r.url) if r.url.startswith("http") else None
    )
    page.goto(target.as_uri())
    ready = "videos.every(v => v.readyState>=2 && !v.seeking)"
    page.wait_for_function(ready)
    assert page.evaluate(
        "videos.every(v => v.paused && v.videoWidth===960 && v.videoHeight===640)"
    )
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    total = page.locator("#scene option").count()
    assert total in (1, 20)
    assert page.locator("#catalog").is_visible() == (total == 20)
    assert "CUBES-COLORS --task-id 0" in page.locator("#command").inner_text()
    assert (
        page.locator("article .sentence").nth(0).inner_text()
        == "Pick up the red cube and hold it."
    )
    page.locator("#play").click()
    page.wait_for_function("frame>=14 && playing")
    page.locator("#play").click()
    assert page.evaluate("videos.every(v => v.paused)")
    page.locator(".events button").nth(1).click()
    page.wait_for_function(
        ready + " && videos.every(v=>Math.abs(v.currentTime-3.7)<0.05)"
    )
    page.locator("article").nth(1).locator(".targets button").nth(2).click()
    page.wait_for_function(ready)
    assert page.evaluate("pair[1].color==='blue' && frame===74")
    assert page.evaluate("videos.every(v => Math.abs(v.currentTime-3.7)<0.05)")
    page.locator("#seek").fill("110")
    page.wait_for_function(
        ready + " && videos.every(v=>Math.abs(v.currentTime-5.5)<0.05)"
    )
    page.evaluate("window.scrollTo(0,0)")
    page.locator("#input").click()
    page.wait_for_function(
        "Array.from(document.querySelectorAll('.still')).every(i=>i.naturalWidth===224)"
    )
    assert page.evaluate(
        "pair[0].lang!==pair[1].lang && pair[0].slots.join()===pair[1].slots.join()"
    )
    assert (
        page.locator(".still").first.is_visible()
        and not page.locator("#play").is_visible()
    )
    page.locator("#swap").click()
    assert page.evaluate(
        "pair[0].lang===pair[1].lang && pair[0].slots.join()!==pair[1].slots.join()"
    )
    page.locator("#input").click()
    page.wait_for_function(ready)
    page.evaluate("window.scrollTo(0,0)")
    if total > 1:
        page.locator("#prev").click()
        assert "task-id 19 " in page.locator("#command").inner_text()
        page.locator("#next").click()
        assert page.locator("#scene").input_value() == "0"
        if width > 800:
            for i in range(total):
                page.locator("#scene").select_option(str(i))
                page.wait_for_function(ready)
                assert page.evaluate("pair[0].lang===pair[1].lang && !fallback")
                page.locator("#prompt").click()
                page.wait_for_function(ready)
                assert page.evaluate("pair[0].lang!==pair[1].lang && !fallback")
                page.locator("#swap").click()
    page.locator("#prompt").click()
    page.locator("#speed").select_option("4")
    page.locator("#back").click()
    page.wait_for_function("frame===200 && !playing")
    assert page.evaluate("videos.every(v=>v.paused && Math.abs(v.currentTime-10)<0.05)")
    page.evaluate("showStill()")
    page.wait_for_function(
        "Array.from(document.querySelectorAll('.still')).every(i=>i.naturalWidth===960)"
    )
    assert (
        page.locator(".still").first.is_visible()
        and not page.locator("#play").is_visible()
    )
    assert not errors, errors
    print("OK", target, width, total, flush=True)
    page.close()


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=root / "docs/cubes")
    target = parser.parse_args().folder.resolve() / "index.html"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="msedge",
            headless=True,
            args=["--disable-gpu", "--disable-background-networking"],
        )
        try:
            for width, height in [(1360, 900), (390, 844)]:
                check(browser, target, width, height)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
