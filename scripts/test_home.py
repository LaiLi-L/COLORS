"""Exercise the offline project page, media and Studio handoff with no network."""

import argparse
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
WEB_PATH = "downloads/COLORS-Studio-Web.html"
ARCHIVE_PATH = "downloads/COLORS-Studio-0.3.0.html"
READY = "videos.every(v => v.readyState >= 2 && !v.seeking)"


def capture_studio(browser):
    """Capture the actual standalone English UI with its embedded font and artwork."""
    page = browser.new_page(
        offline=True,
        locale="en-US",
        color_scheme="light",
        reduced_motion="reduce",
        viewport={"width": 1440, "height": 900},
        device_scale_factor=1,
    )
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request", lambda r: errors.append(r.url) if r.url.startswith("http") else None
    )
    page.goto((DOCS / WEB_PATH).as_uri())
    page.locator("#title").wait_for()
    page.evaluate("document.fonts.ready")
    page.mouse.move(0, 0)
    assert page.title() == "COLORS Studio Web"
    assert page.inner_text("#title") == "Cube editor"
    assert page.get_attribute("#layout", "aria-pressed") == "true"
    assert page.locator("#blocks [data-block]").count() == 3
    assert page.get_attribute("html", "lang") == "en"
    assert page.get_attribute("html", "data-theme") == "dark"
    assert page.locator("[data-suite]").count() == 9
    screenshot = page.screenshot(animations="disabled")
    assert not errors, errors
    (DOCS / "studio-preview.png").write_bytes(screenshot)
    print("Studio Web preview", sha256(screenshot).hexdigest(), flush=True)
    page.context.close()


def open_page(browser, width, height, *, motion=False):
    context = browser.new_context(
        offline=True,
        reduced_motion="no-preference" if motion else "reduce",
        viewport=dict(width=width, height=height),
    )
    page = context.new_page()
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request", lambda r: errors.append(r.url) if r.url.startswith("http") else None
    )
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto((DOCS / "index.html").as_uri())
    page.wait_for_function("document.querySelectorAll('#table-body tr').length === 20")
    page.evaluate("document.fonts.ready")
    assert page.evaluate("document.fonts.check('555 74px Geist')")
    assert page.locator("html").get_attribute("lang") == "en"
    assert page.title() == page.text_content(".brand") == "COLORS Benchmark"
    assert not errors, errors
    return page, errors


def fits(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.evaluate(
        """[...document.querySelectorAll('dialog[open], #top, .snippet, .transport, .hero-copy, .toolbar, .suite-body, .identifier')]
          .every(el => el.scrollWidth <= el.clientWidth + 3)"""
    ), page.viewport_size


def navigate(page, section):
    if page.locator("#menu").is_visible():
        page.locator("#menu").click()
        assert page.locator("#main-nav").is_visible()
    page.locator(f'#main-nav a[href="#{section}"]').click()
    page.wait_for_function(
        "id => document.querySelector('#main-nav [aria-current]').hash === '#' + id",
        arg=section,
    )
    assert page.get_attribute("#menu", "aria-expanded") == "false"


def select_suite(page, k):
    if page.locator("#choose-suite").is_visible():
        page.select_option("#choose-suite", str(k))
    else:
        page.locator("#suites button").nth(k).click()
    page.wait_for_function("document.querySelector('#suite-img').naturalWidth > 0")
    assert page.locator("#choose-suite").input_value() == str(k)
    assert page.locator("#suites button").nth(k).get_attribute("aria-pressed") == "true"


def check_replay(page):
    assert page.evaluate("videos.every(v => !v.hasAttribute('src'))")
    assert page.locator("#scene option").count() == 1
    command = page.locator("#command").text_content()
    assert command.startswith("colors-bench demo --suite CUBES-COLORS")
    assert command.endswith("--variant red")
    assert page.evaluate("videos.every(v => v.paused)")
    page.locator('[data-color="red"]').press("ArrowRight")
    assert page.inner_text("#target-word") == "green"
    assert page.get_attribute("#motion", "src") is None
    page.locator('[data-color="blue"]').click()
    assert page.locator("#target-word").inner_text() == "blue"
    assert page.get_attribute("#pose", "src") == "hero/blue.jpg"
    assert page.get_attribute("#motion", "src") is None
    page.locator("#watch").click()
    page.wait_for_function("playing && frame > 1 && pair[0].color === 'blue'")
    assert page.evaluate(
        "document.getElementById('transport').getBoundingClientRect().bottom <= innerHeight"
    )
    page.locator("#seek").fill("110")
    page.wait_for_function(
        READY + " && videos.every(v=>Math.abs(v.currentTime-5.5)<.05)"
    )
    assert (
        page.eval_on_selector("#seek", "el => el.style.getPropertyValue('--played')")
        == "55%"
    )
    page.locator("#locale").click()
    assert page.locator("#target-word").inner_text() == "蓝色"
    assert page.locator("#play").inner_text() == "播放"
    assert page.evaluate("!playing && frame === 110 && pair[0].color === 'blue'")
    page.locator("#locale").click()
    assert page.locator("#play").inner_text() == "Play"
    page.locator("#stage .targets button").first.click()
    assert page.evaluate("pair[0].color === 'red' && pair[1].color !== 'red'")
    page.locator("#swap").click()
    assert page.locator("#command").text_content().endswith("--variant swap")
    page.wait_for_function(READY)
    assert page.evaluate("pair[0].color===pair[1].color && pair[0].id!==pair[1].id")
    page.locator("#input").click()
    page.wait_for_function(
        "[...document.querySelectorAll('.still')].every(i=>i.naturalWidth===224)"
    )
    assert page.locator(".still").first.is_visible()
    assert not page.locator("#transport").is_visible()
    page.locator("#input").click()
    page.locator("#prompt").click()
    fits(page)


def check_packages(page):
    page.locator("#install").click()
    for key in ("base", "data", "sim"):
        page.locator(f'[data-package="{key}"]').click()
        code = page.inner_text("#install-code")
        spec = "" if key == "base" else f"[{key}]"
        assert f'pip install "colors-bench{spec} @ ' in code
        assert "v1.2.0/colors_bench-1.2.0-py3-none-any.whl" in code
        if key == "sim":
            assert "doctor --sim" in code
        if key == "data":
            assert "fetch --suite Cubes-Colors" in code
        fits(page)
    page.keyboard.press("Escape")
    assert not page.locator("#install-dialog").is_visible()
    assert page.evaluate("document.activeElement.id === 'install'")


def check_downloads(page):
    page.evaluate("""Object.defineProperty(navigator, "clipboard", {value: {
        writeText: async value => {
            if (window.denyCopy) throw new Error('Denied');
            window.copied = value;
        }
    }})""")
    page.locator("#download-data").click()
    assert page.locator("#data-dialog").is_visible()
    assert page.locator("#data-suite option").count() == 6
    assert page.input_value("#data-edition") == "1.2"
    assert "150 demos" in page.inner_text("#data-size")
    assert "--suite Cubes-Colors --edition 1.2 --shard 0 --root DATA" in page.inner_text(
        "#data-command"
    )
    page.select_option("#data-suite", "colors_core")
    page.select_option("#data-file", "0")
    assert page.get_attribute("#file-link", "download") == (
        "Primitives-Color-Shape-Space_000.hdf5"
    )
    assert "--suite Primitives-Color-Shape-Space " in page.inner_text("#data-command")
    page.select_option("#data-suite", "colors_matched")
    page.select_option("#data-file", "9")
    assert page.get_attribute("#file-link", "href").endswith(
        "/v1.2.0/Primitives-Contrasts_009.hdf5"
    )
    page.select_option("#data-file", "10")
    assert page.get_attribute("#file-link", "href").endswith(
        "/v1.2.0/Primitives-Contrasts_010.hdf5"
    )
    page.locator('[data-scope="suite"]').click()
    assert page.is_visible("#tray-upgrade")
    assert "6,000 demos" in page.inner_text("#data-size")
    page.locator("#tray-upgrade summary").click()
    page.locator("#copy-update").click()
    assert "--updates --root DATA" in page.evaluate("window.copied")
    page.locator('[data-scope="all"]').click()
    assert page.inner_text("#data-size") == "20,520 demos · 328 files · 49.35 GB"
    assert page.inner_text("#data-command").count("--edition 1.2 --all --root DATA") == 6
    page.locator("#data-browser summary").click()
    rows = page.evaluate("PORTAL.suites.flatMap(s=>TRAINING[s.id]?.files || [])")
    base = page.evaluate("PORTAL.release + '/releases/download/'")
    urls = [base + r["tag"] + "/" + r["file"] for r in rows]
    assert len(set(urls)) == 328 and all("/v1.2.0/" in u for u in urls)
    assert page.locator("#data-files a").evaluate_all("els=>els.map(a=>a.href)") == urls
    hashes = [f"{r['sha256']}  {r['file']}" for r in rows]
    for selector, expected in (("#url-list", urls), ("#checksum-list", hashes)):
        with page.expect_download() as event:
            page.locator(selector).click()
        assert event.value.path().read_text(encoding="utf8").splitlines() == expected
    fits(page)
    page.locator("#data-browser summary").click()
    page.locator('[data-scope="file"]').click()
    page.select_option("#data-suite", "CUBES-COLORS")
    page.select_option("#data-edition", "1.0")
    assert "50 demos" in page.inner_text("#data-size")
    page.locator("#copy-url").click()
    assert page.evaluate("copied === document.querySelector('#file-link').href")
    page.select_option("#data-suite", "colors_pairs")
    assert page.inner_text("#copy-url") == "Copy link"
    page.select_option("#data-file", "20")
    assert page.inner_text("#data-file option:checked") == "20–39"
    command = "colors-bench fetch --suite colors_pairs --task-id 20"
    assert page.inner_text("#data-command") == command
    page.evaluate("window.denyCopy = true")
    page.locator("#copy-url").click()
    assert page.locator("#file-url").is_visible()
    assert page.evaluate(
        "getSelection().toString() === document.querySelector('#file-link').href"
    )
    page.evaluate("window.denyCopy = false")
    assert page.get_attribute("#file-link", "href").endswith(
        "/colors_pairs_01_demo.hdf5"
    )
    page.locator("#with-install").check()
    assert 'pip install "colors-bench[data] @ ' in page.inner_text("#data-command")
    page.locator("#copy-data").click()
    assert page.evaluate(
        "copied === document.querySelector('#data-command').textContent"
    )
    page.locator("#with-install").uncheck()
    assert page.inner_text("#copy-data") == "Copy"
    page.locator("#data-import summary").click()
    assert page.inner_text("#import-command") == command + " --source . --root ."
    fits(page)
    page.locator('[data-scope="suite"]').click()
    assert not page.locator("#split-advice").is_visible()
    assert (
        page.inner_text("#data-command")
        == "colors-bench fetch --suite colors_pairs --all"
    )
    page.locator("#data-browser summary").click()
    assert page.locator("#data-files a").count() == 9
    assert not page.locator("#file-link").is_visible()
    page.locator('[data-scope="all"]').click()
    assert page.locator("#split-advice").is_visible()
    assert "101 of the 120" in page.inner_text("#split-advice")
    assert page.get_attribute("#mix-guide", "href") == "training-protocols.md"
    assert page.inner_text("#data-size") == "7,640 demos · 186 files · 16.34 GB"
    assert page.inner_text("#data-command").count(" --all") == 6
    assert page.inner_text("#import-command").count(" --source . --root .") == 6
    files = page.evaluate("PORTAL.suites.flatMap(s => s.files)")
    base = page.evaluate("PORTAL.release + '/releases/download/'")
    urls = [base + f["tag"] + "/" + f["file"] for f in files]
    assert sum(f["tag"] == "v0.3.0" for f in files) == 66
    assert sum(f["tag"] == "v1.0.0" for f in files) == 120
    digests = [f"{f['sha256']}  {f['file']}" for f in files]
    assert (
        page.locator("#data-files a").evaluate_all("els => els.map(a=>a.href)") == urls
    )
    for selector, expected in (("#url-list", urls), ("#checksum-list", digests)):
        with page.expect_download() as event:
            page.locator(selector).click()
        assert event.value.path().read_text(encoding="utf8").splitlines() == expected
    fits(page)
    page.keyboard.press("Escape")
    assert page.evaluate("document.activeElement.id === 'download-data'")
    page.select_option("#data-edition", "1.2", force=True)


def check_kit(page, suite, *, chinese=False):
    kit = suite["props"]
    assert page.locator("#props-suite").input_value() == suite["id"]
    assert page.text_content("#props-suite option:checked") == suite["name"]
    assert "mm" in page.inner_text("#props-list thead")
    expected = []
    for part in kit["parts"]:
        dimensions = " × ".join(str(n).removesuffix(".0") for n in part["size_mm"])
        expected.append(
            [part["zh" if chinese else "name"], dimensions, str(part["qty"])]
        )
    assert (
        expected
        and page.locator("#props-parts tr").evaluate_all(
            "rows => rows.map(r => [...r.cells].map(c => c.textContent))"
        )
        == expected
    )
    count = sum(part["qty"] for part in kit["parts"])
    unit = "件道具" if chinese else ("part" if count == 1 else "parts")
    assert page.inner_text("#props-total") == f"{count} {unit}"
    assert page.eval_on_selector(
        "#props-list", "el => el.scrollWidth <= el.clientWidth + 1"
    )
    fits(page)


def check_props(page):
    """Each benchmark and diagnostic has a separate kit."""
    suites = page.evaluate("PORTAL.suites")
    assert len(suites) == page.locator("#props-suite option").count() == 9
    assert page.locator("#props-suite optgroup").count() == 2
    data_state = """() => ['data-suite','data-file','data-command','file-link'].map(id => {
        const e = document.getElementById(id);
        return e.value ?? e.getAttribute('href') ?? e.textContent;
    })"""
    before = page.evaluate(data_state)
    archive_names = {f.name for f in (DOCS / "downloads/props").glob("*.zip")}
    for index, suite in enumerate(suites):
        select_suite(page, index)
        page.locator("#suite-props").click()
        assert page.locator("#props-dialog").is_visible()
        assert not page.locator("#data-dialog").is_visible()
        if index == 0:
            assert (
                page.get_attribute("#props-format [aria-pressed=true]", "data-format")
                == "stl"
            )
        check_kit(page, suite)
        assert page.get_attribute("#props-sheet", "href") == page.get_attribute(
            "#studio-task", "href"
        ).replace("#task=", "#setup=")
        page.locator("#props-check summary").click()
        for fmt in ("stl", "step"):
            page.locator(f'#props-format [data-format="{fmt}"]').click()
            assert (
                page.get_attribute("#props-format [aria-pressed=true]", "data-format")
                == fmt
            )
            meta = suite["props"]["files"][fmt]
            name = f"{suite['id']}-{fmt}.zip"
            assert name in archive_names, name
            assert meta["file"] == "downloads/props/" + name
            assert page.get_attribute("#props-link", "href") == meta["file"]
            assert page.get_attribute("#props-link", "download") == name
            assert page.inner_text("#props-link") == "Download " + fmt.upper()
            assert page.inner_text("#props-file") == name
            content = (DOCS / meta["file"]).read_bytes()
            assert len(content) == meta["bytes"] > 0
            assert (
                sha256(content).hexdigest()
                == meta["sha256"]
                == page.inner_text("#props-sha")
            )
            fits(page)
        page.keyboard.press("Escape")
        assert page.evaluate("document.activeElement.id === 'suite-props'")

    # Switching kits inside the modal must not retarget a demo or HDF5 download.
    page.locator("#locale").click()
    page.locator("#suite-props").click()
    assert page.inner_text("#props-title") == "下载 3D 道具包"
    for suite in suites:
        page.select_option("#props-suite", suite["id"])
        check_kit(page, suite, chinese=True)
        sheet = page.get_attribute("#props-sheet", "href")
        assert sheet.startswith(WEB_PATH + "#setup=")
        if suite != suites[-1]:
            assert (
                page.locator("#props-sheet").evaluate(
                    "a => JSON.parse(decodeURIComponent(a.hash.slice(7)))"
                )
                == suite["reference"]
            )
        assert page.inner_text("#props-link") == "下载 STEP"
        assert (
            page.get_attribute("#props-link", "href")
            == suite["props"]["files"]["step"]["file"]
        )
    page.locator("#props-dialog [data-dismiss]").click()
    page.locator("#locale").click()
    assert page.inner_text("#suite-title") == suites[-1]["name"]
    assert before == page.evaluate(data_state)


def check_suites(page):
    assert page.locator("#suites button").count() == 9
    assert "20,520" in page.inner_text("#overview")
    for i in range(9):
        select_suite(page, i)
        suite = page.evaluate("i => PORTAL.suites[i]", i)
        assert page.locator("#cube-details").is_visible() == (i == 0)
        assert page.locator("#train-tab").is_visible() == (i < 6)
        assert page.locator("#suite-download").is_visible() == (i < 6)
        assert page.locator("#suites button").nth(i).text_content() == suite["name"]
        assert page.inner_text("#suite-title") == suite["name"]
        if suite["demonstrations"]:
            suite["demonstrations"] = page.evaluate("k=>TRAINING[k].demonstrations", suite["id"])
            n = suite["splits"]["train"]
            count = page.inner_text("#count")
            assert count.startswith(f"{suite['demonstrations']:,} demos · {n} ")
            assert count.endswith(f"× {suite['demonstrations'] // n}")
        assert page.is_visible("#contrast-study") == (suite["id"] == "colors_matched")
        assert page.locator("#suite-preview").is_visible() == (i < 6)
        assert page.locator("#suite-tag").is_visible() == (i < 6)
        page.locator("#shell-tab").click()
        assert page.inner_text("#example") == suite["language"]
        assert "--split " + suite["split"] in page.inner_text("#snippet")
        assert page.get_attribute("#suite-img", "src") == suite["image"]
        page.locator("#python-tab").click()
        assert "colors.load" in page.inner_text("#snippet")
        assert (
            page.evaluate(
                "JSON.parse(decodeURIComponent(document.querySelector('#studio-task').hash.slice(6)))"
            )
            == suite["reference"]
        )
        if i < 6:
            page.wait_for_function(
                "['suite-axes','suite-tag'].every(id=>document.getElementById(id).naturalWidth>0)"
            )
            rating = suite["preview"]["difficulty"]
            assert (
                page.get_attribute("#suite-tag", "alt")
                == rating["value"] + " " + rating["label"]
            )
            assert page.eval_on_selector(
                "#suite-title + #suite-tag",
                """badge => {
                    const a = badge.previousElementSibling.getBoundingClientRect();
                    const b = badge.getBoundingClientRect();
                    if (b.width < 90 || b.height < 28) return false;
                    if (b.top >= a.bottom) return innerWidth < 760;
                    return b.left > a.right && Math.abs(a.top+a.height/2-b.top-b.height/2) <= 1;
                }""",
            ), suite["name"]
            href = page.get_attribute("#suite-video", "href")
            if i:
                assert href == f"demos/{suite['id']}.mp4"
                page.locator("#suite-video").click()
                page.wait_for_function(
                    "document.getElementById('demo-film').currentTime > 0"
                )
                if suite["id"] == "colors_matched":
                    assert "04 + 44 · Demo 26" in page.inner_text("#media-title")
                    assert page.locator("#media-title .media-ref").count() == 1
                    assert "red or blue" in page.inner_text("#media-caption")
                    assert (
                        page.get_attribute("#film-study", "href")
                        == "recordings.html#study=control"
                    )
                    assert page.locator("#film-study").is_visible()
                    assert page.locator("#film-kit").is_visible()
                    assert (
                        page.get_attribute("#film-kit", "href")
                        == "downloads/COLORS-One-Scene.zip"
                    )
                else:
                    assert page.locator("#film-study").is_hidden()
                    assert page.locator("#film-kit").is_hidden()
                    assert page.inner_text("#media-caption") == suite["demo_language"]
                fits(page)
                page.locator("#media-dialog [data-dismiss]").click()
                page.wait_for_function(
                    "!document.getElementById('demo-film').hasAttribute('src')"
                )
            else:
                assert href == "#demo"
            page.locator("#train-tab").click()
            assert f"replay-demo --suite {suite['id']}" in page.inner_text("#snippet")
            assert f"fetch --suite {suite['id']}" in page.inner_text("#snippet")
            assert page.inner_text("#example") == suite["demo_language"]
            assert suite["demonstration"]["episode_id"] in page.get_attribute(
                "#suite-img", "src"
            )
            page.wait_for_function(
                "document.querySelector('#suite-img').naturalWidth === 224"
            )
            assert (
                page.evaluate(
                    "JSON.parse(decodeURIComponent(document.querySelector('#studio-task').hash.slice(6)))"
                )
                == suite["demonstration"]
            )
            if i == 2:
                page.locator("#locale").click()
                page.locator("#suite-download").click()
                assert page.locator("#data-suite").input_value() == suite["id"]
                assert page.inner_text("#data-title") == "下载训练数据"
                assert "2,880 条示教" in page.inner_text("#data-size")
                fits(page)
                page.keyboard.press("Escape")
                assert page.inner_text("#aim") == suite["aim"]
                assert page.inner_text("#example") == suite["demo_language"]
                assert page.get_attribute("#train-tab", "aria-pressed") == "true"
                page.locator("#locale").click()
        else:
            assert page.get_attribute("#suite-video", "href") is None
        fits(page)
    if page.locator("#menu").is_visible():
        page.locator("#menu").click()
    page.locator("#nav-data").click()
    assert page.locator('[data-scope="all"]').get_attribute("aria-pressed") == "true"
    page.keyboard.press("Escape")
    assert page.get_attribute("#menu", "aria-expanded") == "false"


def check_handoff(page, errors):
    select_suite(page, 0)
    page.locator(".task-list summary").click()
    page.select_option("#hue", "red")
    assert page.locator("#table-body tr").count() == 10
    page.locator("#locale").click()
    assert page.locator("#hue").input_value() == "red"
    assert page.locator("#table-body tr").count() == 10
    page.locator("#locale").click()
    page.select_option("#hue", "")
    last = page.locator("#table-body tr").last.locator("button")
    last.nth(1).click()
    assert "--task-id 19 " in page.inner_text("#snippet")
    assert page.get_attribute("#suite-img", "src") == "cubes/inputs/19.png"
    last.last.click()
    assert "get_task(19)" in page.inner_text("#snippet")
    last.first.click()
    assert page.locator("#data-dialog").is_visible()
    assert page.input_value("#data-edition") == "1.0"
    assert page.locator("#data-file").input_value() == "19"
    assert page.get_attribute("#file-link", "href").endswith("/cubes_19_demo.hdf5")
    page.keyboard.press("Escape")
    assert "demos --suite CUBES-COLORS --task-id 19 --verify" in page.inner_text(
        "#snippet"
    )
    target = page.evaluate("PORTAL.rows[19].demonstration.episode_id")
    assert target in page.get_attribute("#suite-img", "src")
    studio = page.context.new_page()
    studio.on("pageerror", lambda e: errors.append(str(e)))
    studio.on(
        "request", lambda r: errors.append(r.url) if r.url.startswith("http") else None
    )
    assert page.get_attribute("#studio-task", "href").startswith(WEB_PATH + "#task=")
    studio.goto(page.locator("#studio-task").evaluate("a => a.href"))
    studio.wait_for_function(
        "id => document.querySelector('#receipt').textContent.includes(id)", arg=target
    )
    assert studio.locator("#number").input_value() == "19"
    assert studio.locator("#demoSelect").input_value() == "0"
    assert studio.inner_text("#language") == page.inner_text("#example")
    page.locator("#shell-tab").click()
    select_suite(page, 4)
    target = page.evaluate("PORTAL.suites[4].episode_id")
    studio.goto(page.locator("#studio-task").evaluate("a => a.href"))
    studio.wait_for_function(
        "id => document.querySelector('#receipt').textContent.includes(id)", arg=target
    )
    assert studio.inner_text("#language") == page.inner_text("#example")
    studio.close()


def check(browser, width, height):
    page, errors = open_page(browser, width, height)
    fits(page)
    check_replay(page)
    navigate(page, "benchmark")
    check_packages(page)
    check_downloads(page)
    check_props(page)
    check_suites(page)
    check_handoff(page, errors)
    navigate(page, "studio")
    page.wait_for_function("document.querySelector('.studio-preview').naturalWidth>0")
    page.locator(".screenshot").click()
    assert page.locator("#studio-zoom").is_visible()
    page.keyboard.press("Escape")
    assert page.get_attribute("#studio-open", "href") == WEB_PATH
    assert page.get_attribute("#studio-download", "href") == WEB_PATH
    assert page.get_attribute("#studio-archive", "href") == ARCHIVE_PATH
    assert "v1.0.0" in page.inner_text("#quickstart")
    guides = (
        ""
        if page.url.startswith("file:")
        else "https://github.com/LaiLi-L/COLORS/blob/main/docs/"
    )
    assert page.get_attribute("#studio-guide", "href") == guides + "studio.md"
    assert (
        page.get_attribute("#studio-install", "href")
        == guides + "installation.md#install-from-the-source-tree-with-uv"
    )
    page.locator("#locale").click()
    assert page.get_attribute("#studio-guide", "href") == guides + "studio.md#中文说明"
    assert (
        page.get_attribute("#studio-install", "href")
        == guides + "getting-started.md#从源码安装"
    )
    fits(page)
    page.locator("#locale").click()
    for summary in page.locator(".release summary").all():
        summary.click()
        fits(page)
    # file: links can open directly, so verify their bytes and download attributes here.
    for link in ("#studio-download", "#studio-archive"):
        assert page.locator(link).evaluate("a => a.hasAttribute('download')")
    assert sha256((DOCS / WEB_PATH).read_bytes()).hexdigest() in page.inner_text(
        "#studio-sha"
    )
    for link in page.locator("a").evaluate_all("els=>els.map(a=>a.href)"):
        parts = urlsplit(link)
        if parts.scheme == "file":
            assert Path(url2pathname(parts.path)).is_file(), link
    assert not errors, errors
    page.locator("#studio-open").click()
    page.locator("#title").wait_for()
    assert page.locator("#title").inner_text() == "Cube editor"
    assert page.get_attribute("#edit", "aria-pressed") == "true"
    page.locator("#library").click()
    assert page.locator("#title").inner_text() == "Cubes-Colors"
    assert page.title() == "COLORS Studio Web"
    assert page.locator("[data-suite]").count() == 9
    page.locator('[data-suite="colors_matched"]').click()
    assert page.locator("#title").inner_text() == "Primitives-Contrasts"
    assert page.locator("#splits button").count() == 4
    page.locator("#compare").click()
    assert page.get_attribute("#compare", "aria-pressed") == "true"
    page.locator('[data-study="colors_compass"]').click()
    assert page.inner_text("#title") == "Destination"
    page.select_option("#locale", "zh")
    assert page.get_attribute("html", "lang") == "zh-CN"
    page.select_option("#locale", "en")
    assert page.get_attribute("html", "lang") == "en"
    assert not errors, errors
    print(
        "PASS",
        width,
        "offline suites, downloads, media, installation, Studio",
        flush=True,
    )
    page.context.close()


def check_study_links(browser):
    page, errors = open_page(browser, 320, 710)
    url = (DOCS / "index.html").as_uri()
    page.goto(url + "?suite=colors_matched#benchmark")
    assert page.inner_text("#suite-title") == "Primitives-Contrasts"
    assert "120 instructions × 50" in page.inner_text("#count")
    assert page.get_attribute("#contrast-study a", "href").endswith(
        "#study=control&task=4&with=3&step=55&view=desk"
    )
    fits(page)
    page.locator("#locale").click()
    assert "120 条指令 × 50" in page.inner_text("#count")
    assert page.get_attribute("#reset-guide", "href") == "replay-checks.md#中文说明"
    page.locator("#suite-download").click()
    assert page.input_value("#data-suite") == "colors_matched"
    page.locator('[data-scope="all"]').click()
    assert "101 种" in page.inner_text("#split-advice")
    assert page.get_attribute("#mix-guide", "href") == "training-protocols.zh-CN.md"
    fits(page)
    page.locator('[data-scope="file"]').click()
    assert not page.is_visible("#split-advice")
    page.keyboard.press("Escape")
    page.goto(url + "?suite=unknown#benchmark")
    assert page.inner_text("#suite-title") == "Cubes-Colors"
    assert not errors, errors
    page.context.close()


def check_motion(browser):
    page, errors = open_page(browser, 1280, 800, motion=True)
    assert page.evaluate(
        "videos.every(v => v.paused) && !document.querySelector('#motion').currentSrc"
    )
    for color in ("green", "red", "blue", "green", "blue", "red"):
        page.locator(f'[data-color="{color}"]').click()
        page.wait_for_function(
            "document.querySelector('#motion.running')?.currentTime > 0"
        )
        page.wait_for_function("!document.querySelector('#motion').hasAttribute('src')")
        assert page.get_attribute("#pose", "src") == f"hero/{color}.jpg"
        assert page.inner_text("#target-word") == color
    page.evaluate("""() => {
        window.clips = [];
        const video = document.querySelector('#motion');
        video.addEventListener('playing', () => clips.push(video.getAttribute('src')));
        for (const color of ['blue', 'red', 'green']) document.querySelector('[data-color=' + color + ']').click();
    }""")
    page.wait_for_function("!document.querySelector('#motion').hasAttribute('src')")
    assert page.evaluate("Array.from(new Set(clips))") == [
        "hero/red-blue.mp4",
        "hero/blue-green.mp4",
    ]
    assert page.get_attribute("#pose", "src") == "hero/green.jpg"
    page.locator("#nav-data").click()
    for mode in ("suite", "all", "file"):
        page.locator(f'[data-scope="{mode}"]').click()
    page.wait_for_function(
        "document.querySelector('#data-dialog').getAnimations().length === 0"
    )
    assert page.locator("#file-link").is_visible()
    page.keyboard.press("Escape")
    page.locator("#watch").click()
    page.wait_for_function("playing && frame > 5")
    assert page.evaluate("pair[0].color === 'green'")
    # A locator click can scroll the sticky header back to its original position.
    switch = page.locator("#locale").bounding_box()
    page.mouse.click(switch["x"] + 10, switch["y"] + 10)
    assert page.evaluate("playing && pair[0].color === 'green'")
    page.wait_for_function(
        "document.getElementById('transport').getBoundingClientRect().bottom <= innerHeight"
    )
    navigate(page, "benchmark")
    page.wait_for_function("!playing")
    page.reload()
    page.wait_for_function("document.documentElement.lang === 'zh-CN'")
    assert not errors, errors
    print(
        "PASS all six hero transitions, replay visibility and locale persistence",
        flush=True,
    )
    page.context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--props-only",
        action="store_true",
        help="Check the 18 prop archives and bilingual selectors",
    )
    mode.add_argument(
        "--capture-studio",
        action="store_true",
        help="Refresh the 1440×900 Studio Web screenshot",
    )
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="msedge",
            headless=True,
            args=["--disable-gpu", "--disable-background-networking"],
        )
        try:
            if args.capture_studio:
                capture_studio(browser)
                return
            if args.props_only:
                for width, height in ((1280, 800), (768, 900), (360, 800), (320, 640)):
                    page, errors = open_page(browser, width, height)
                    check_props(page)
                    assert not errors, errors
                    page.context.close()
                    print("PASS", width, "9 prop kits, STL and STEP, EN/ZH", flush=True)
                return
            for width, height in ((1360, 940), (390, 844)):
                check(browser, width, height)
            check_study_links(browser)
            check_motion(browser)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
