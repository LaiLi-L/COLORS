"""Exercise the exported bundle or a local instance with a headless local browser."""

from contextlib import contextmanager
from pathlib import Path
from time import monotonic
import subprocess
from uuid import uuid4
import sys
import json
import os
import re
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def origin(source, *, installed=None):
    if source != "--live":
        page = Path(source).resolve()
        yield page.as_uri(), page.parent
        return
    work = ROOT / "runs/qa-studio-final"
    work.mkdir(parents=True, exist_ok=True)
    if installed is not None:
        command = [
            str(installed.resolve()),
            "-I",
            "-B",
            str(ROOT / "scripts/qa_host.py"),
        ]
    else:
        py = (
            ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        )
        command = [str(py), "-m", "scripts.qa_host"]
    stop = work / ("qa-" + uuid4().hex + ".stop")
    with (work / "server.log").open("a") as log:
        with subprocess.Popen(
            [*command, str(work / "records"), str(stop)],
            cwd=work if installed else ROOT,
            env=dict(
                os.environ,
                OPENBLAS_NUM_THREADS="1",
                OMP_NUM_THREADS="1",
                MKL_NUM_THREADS="1",
                PYTHONUTF8="1",
            ),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=log,
            text=True,
        ) as child:
            try:
                url = child.stdout.readline().strip()
                assert re.fullmatch(r"http://127\.0\.0\.1:\d+", url), url
                yield url, work
            finally:
                if child.poll() is None:
                    stop.touch()
                    child.wait(timeout=180)


def no_overflow(page):
    result = page.evaluate("[document.documentElement.scrollWidth,innerWidth]")
    assert result[0] <= result[1], result


def until(page, expression, timeout=30000):
    """Poll on the test side. Playwright's wait_for_function requires eval in-page."""
    deadline = monotonic() + timeout / 1000
    while monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"Condition timed out: {expression}")


def ready(page):
    until(
        page,
        "document.getElementById('busy').hidden && (!document.getElementById('alert').hidden||!!window.document.querySelector('#marks button'))",
        timeout=180000,
    )
    assert not page.locator("#alert").is_visible(), page.locator("#alert").inner_text()
    until(page, "document.getElementById('view').naturalWidth>0")


def check(source):
    live = source == "--live"
    with origin(source) as (url, folder), sync_playwright() as p:
        browser = p.chromium.launch(
            channel="msedge",
            headless=True,
            args=["--disable-gpu", "--disable-background-networking"],
        )
        for width, height in [(1360, 930), (390, 844)]:
            page = browser.new_page(
                viewport=dict(width=width, height=height), accept_downloads=True
            )
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url + "/generator" if live else url)
            ready(page)
            no_overflow(page)
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(
                path=str(folder / f"studio-{width}.png"), full_page=width < 500
            )
            page.locator("#how").click()
            assert page.locator("#guide").is_visible()
            page.keyboard.press("Escape")
            assert not page.locator("#guide").is_visible()
            if live:
                page.locator("#operation").select_option("5")
                page.locator("#sequence").select_option("1")
                page.locator("#generate").click()
                page.wait_for_selector("#alert:visible")
                assert "没有可行任务" in page.locator("#alert").inner_text()
                page.locator("#operation").select_option("2")
                page.locator("#shape").select_option("4")
                page.locator("#space").select_option("3")
                page.locator("#seed").fill("325")
                page.locator("#free").uncheck()
                page.locator("#color").evaluate(
                    "e=>{e.value='0.56';e.dispatchEvent(new Event('input'))}"
                )
                page.locator("#generate").click()
                ready(page)
                assert page.evaluate("current.axes.color") == 0.56
                assert page.locator("#total").inner_text() == "13.24"
                assert page.evaluate("current.verdict===null")
                original = page.evaluate("current.episode_id")
                identity = page.evaluate(
                    "[current.family,current.language,current.target,current.foil]"
                )
                distances = []
                for level in (0, 0.5, 1):
                    page.locator(f"#variants [data-mix='{level}']").click()
                    ready(page)
                    assert page.evaluate("current.axes.color") == level
                    assert (
                        page.evaluate(
                            "[current.family,current.language,current.target,current.foil]"
                        )
                        == identity
                    )
                    assert page.locator("#variants [aria-pressed=true]").count() == 1
                    distances.append(page.evaluate("current.measure.delta_e76"))
                assert distances[0] > distances[1] > distances[2]
                for _ in range(3):
                    page.locator("#prev").click()
                assert page.evaluate("current.episode_id") == original
                assert page.locator("#color").input_value() == "0.56"
                assert page.locator("#seed").input_value() == "325"
                assert page.locator("#hue").input_value() == ""
                no_overflow(page)
            else:
                page.locator("#lower").fill("25")
                page.locator("#lower").press("Tab")
                assert page.locator("#empty").is_visible()
                page.locator("#clear-empty").click()
                page.locator("#shape").select_option("2")
                assert page.evaluate("list.every(s=>s.axes.shape===2) && list.length>0")
                page.locator("#reset").click()
            ready(page)
            page.locator("#input").click()
            until(page, "document.getElementById('view').naturalWidth===224")
            page.locator("#scene").click()
            until(page, "document.getElementById('view').naturalWidth===480")
            bad, good = page.evaluate(
                "[order.indexOf(current.foil),order.indexOf(current.allowed_first[0])]"
            )
            page.locator("#choices button").nth(bad).click()
            assert page.locator("#feedback.wrong").count()
            page.locator("#marks button").nth(good).click()
            assert "选对了" in page.locator("#feedback").inner_text()
            page.locator("#reveal").click()
            assert page.locator("#marks .correct").count() >= 1
            with page.expect_download() as downloaded:
                page.locator("#download").click()
            path = downloaded.value.path()
            data = json.loads(path.read_text(encoding="utf8"))
            page.locator("#english summary").click()
            assert data["language"] == page.locator("#prompt").inner_text(), (
                data["language"],
                page.locator("#prompt").inner_text(),
            )
            page.locator("#english summary").click()
            assert data["episode_id"] == page.evaluate("current.episode_id")
            assert page.evaluate("command(current)").startswith(
                "colors-bench generate --index"
            )
            if live:
                page.locator("#play").click()
                until(page, "document.getElementById('busy').hidden", timeout=240000)
                assert page.evaluate("current.verdict && current.verdict.strict"), (
                    page.locator("#alert").inner_text()
                )
                assert page.locator("#video").is_visible()
                total = 1
            else:
                total = page.evaluate("list.length")
            for i in range(total):
                if i:
                    page.locator("#next").click()
                if not live:
                    page.locator("#play").click()
                if page.evaluate("current.video"):
                    until(
                        page,
                        "document.getElementById('video').readyState>=1",
                        timeout=16000,
                    )
                    duration, expected = page.evaluate(
                        "[document.getElementById('video').duration,current.seconds]"
                    )
                    assert abs(duration - expected) < 0.1, (duration, expected)
                    page.locator("#events button").last.click()
                    until(
                        page,
                        "Math.abs(document.getElementById('video').currentTime-current.verdict.events.at(-1).frame/20)<.08",
                    )
                else:
                    page.locator("#events button").last.click()
                    until(
                        page,
                        "document.getElementById('view').complete && document.getElementById('view').naturalWidth>0",
                    )
                page.locator("#last").click()
                until(
                    page,
                    "document.getElementById('view').complete && document.getElementById('view').naturalWidth===480",
                )
                no_overflow(page)
                assert not errors, errors
            assert not errors, errors
            if not live and page.evaluate("current.video"):
                page.locator("#play").click()
                page.evaluate(
                    "document.getElementById('video').dispatchEvent(new Event('error'))"
                )
                until(
                    page,
                    "mode==='key' && document.getElementById('view').naturalWidth===480",
                )
                assert "关键帧" in page.locator("#alert").inner_text()
                page.locator("#events button").last.click()
                until(
                    page,
                    "document.getElementById('view').src.endsWith('frame-'+current.verdict.events.at(-1).frame+'.jpg') && document.getElementById('view').naturalWidth===480",
                )
                assert not errors, errors
            print(width, total, "Studio programs verified", flush=True)
            page.close()
        browser.close()


if __name__ == "__main__":
    check(sys.argv[1])
