"""Exercise the offline project page without a server or network."""

from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]


def check(browser, root, width, height):
    page = browser.new_page(
        offline=True, reduced_motion="reduce", viewport=dict(width=width, height=height)
    )
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request", lambda r: errors.append(r.url) if r.url.startswith("http") else None
    )
    page.goto((root / "index.html").as_uri())
    page.wait_for_function("document.querySelectorAll('#table-body tr').length===20")
    ready = "videos.every(v => v.readyState >= 2 && !v.seeking)"
    page.wait_for_function(ready)
    assert page.locator("#scene option").count() == 1
    command = page.locator("#command").text_content()
    assert command.startswith("colors-bench demo --suite CUBES-COLORS"), (
        command,
        errors,
    )
    assert command.endswith("--variant red"), command

    def shot(name):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name

    page.locator("#seek").fill("110")
    page.wait_for_function(
        ready + " && videos.every(v=>Math.abs(v.currentTime-5.5)<.05)"
    )
    page.evaluate("window.scrollTo(0,0)")
    shot("intro")
    page.locator("#swap").click()
    assert page.locator("#command").text_content().endswith("--variant swap")
    page.wait_for_function(ready)
    assert page.evaluate("pair[0].color===pair[1].color && pair[0].id!==pair[1].id")
    page.locator("#input").click()
    assert page.locator(".still").first.is_visible()
    page.locator("nav a").nth(1).click()
    page.wait_for_function("document.querySelector('#suite-img').naturalWidth>0")
    shot("bench")
    page.locator("#python-tab").click()
    assert "colors.load" in page.inner_text("#snippet")
    page.locator("#train-tab").click()
    assert "fetch --suite CUBES-COLORS --task-id 0" in page.inner_text("#snippet")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator("#suites button").count() == 8
    for i in (1, 2, 3, 4, 5, 6, 7, 0):
        page.locator("#suites button").nth(i).click()
        page.wait_for_function("document.querySelector('#suite-img').naturalWidth>0")
        assert page.locator("#cube-details").is_visible() == (i == 0)
        assert page.locator("#train-tab").is_visible() == (i < 5)
        assert page.locator("#example").is_visible() == (i != 0)
        suite = page.evaluate(f"PORTAL.suites[{i}]")
        assert page.locator("#suites button").nth(i).text_content() == suite["name"]
        assert page.locator("#suite-title").text_content() == suite["name"]
        assert page.locator("#suite-preview").is_visible() == (i < 5)
        assert page.locator("#suite-tag").is_visible() == (i < 5)
        if i < 5:
            page.wait_for_function(
                "['suite-axes','suite-tag'].every(id=>document.getElementById(id).naturalWidth>0)"
            )
            rating = suite["preview"]["difficulty"]
            assert (
                page.get_attribute("#suite-tag", "alt")
                == rating["value"] + " " + rating["label"]
            )
            href = page.get_attribute("#suite-video", "href")
            if i:
                assert href.endswith(f"demos/{suite['id']}.mp4")
                assert (root / href).is_file()
            else:
                assert href == "#introduction"
            page.locator("#train-tab").click()
            name = suite["id"]
            assert f"replay-demo --suite {name}" in page.inner_text("#snippet")
            assert f"fetch --suite {name}" in page.inner_text("#snippet")
        else:
            assert page.get_attribute("#suite-video", "href") is None
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.select_option("#hue", "red")
    assert page.locator("#table-body tr").count() == 10
    page.select_option("#hue", "")
    page.locator("#shell-tab").click()
    page.locator("#table-body tr").last.locator("button").last.click()
    assert "--task-id 19 " in page.inner_text("#snippet")
    page.locator("#train-tab").click()
    assert "demos --suite CUBES-COLORS --task-id 19 --verify" in page.inner_text(
        "#snippet"
    )
    target = page.evaluate("PORTAL.rows[19].demonstration.episode_id")
    studio = browser.new_page(
        offline=True, reduced_motion="reduce", viewport=dict(width=width, height=height)
    )
    studio.on("pageerror", lambda e: errors.append(str(e)))
    studio.on(
        "request", lambda r: errors.append(r.url) if r.url.startswith("http") else None
    )
    studio.goto(page.locator("#studio-task").evaluate("a => a.href"))
    studio.wait_for_function(
        "id => document.querySelector('#receipt').textContent.includes(id)", arg=target
    )
    assert studio.locator("#number").input_value() == "19"
    assert studio.locator("#demoSelect").input_value() == "0"
    page.locator("#shell-tab").click()
    page.locator("#suites button").nth(4).click()
    target = page.evaluate("PORTAL.suites[4].episode_id")
    studio.goto(page.locator("#studio-task").evaluate("a => a.href"))
    studio.wait_for_function(
        "id => document.querySelector('#receipt').textContent.includes(id)", arg=target
    )
    assert (
        studio.locator("#language").inner_text()
        == page.locator("#example").inner_text()
    )
    studio.close()
    page.locator("#suites button").first.click()
    page.locator("#table-body tr").last.locator("button").first.click()
    page.wait_for_function("document.querySelector('#suite-img').naturalWidth===224")
    assert "--task-id 19" in page.locator("#snippet").inner_text()
    page.locator("nav a").nth(2).click()
    page.wait_for_function("document.querySelector('.studio-preview').naturalWidth>0")
    shot("studio")
    assert page.get_attribute("#studio-open", "href") == page.get_attribute(
        "#studio-download", "href"
    )
    for link in page.locator("a").evaluate_all("els=>els.map(a=>a.href)"):
        parts = urlsplit(link)
        if parts.scheme == "file":
            assert Path(url2pathname(parts.path)).is_file(), link
    assert not errors, errors
    page.locator("#studio-open").click()
    page.locator("#title").wait_for()
    assert page.locator("#title").inner_text() == "Cubes-Colors"
    assert not errors, errors
    print("PASS", root, width, "offline", flush=True)
    page.close()


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="msedge",
            headless=True,
            args=["--disable-gpu", "--disable-background-networking"],
        )
        try:
            for width, height in ((1360, 940), (390, 844)):
                check(browser, ROOT / "docs", width, height)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
