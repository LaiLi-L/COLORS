"""Offline browser checks. Test rows exist only in the isolated browser's memory."""

import argparse
from hashlib import sha256
from base64 import b64encode
import json
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def file(data):
    return dict(
        name="submission.json",
        mimeType="application/json",
        buffer=json.dumps(data, ensure_ascii=False).encode("utf-8"),
    )


def ensure_fit(page):
    result = page.evaluate("""() => {
      const rect = q => document.querySelector(q).getBoundingClientRect();
      const w = innerWidth;
      const visible = e => e.getBoundingClientRect().width>0 && e.getBoundingClientRect().height>0;
      const bad = [...document.querySelectorAll(
        '#board-table td,.board-tools > *,#board-form label,#board-dialog .board-buttons,#main-nav a,.board-modes button'
      )].filter(visible).filter(e => e.scrollWidth > e.clientWidth + 2 || e.getBoundingClientRect().right > w + 1);
      if (w >= 760 && (rect('.brand').right > rect('#main-nav').left ||
          rect('#main-nav').right > rect('.utilities').left)) bad.push(document.querySelector('.mast'));
      if (document.documentElement.scrollWidth > w) bad.push(document.documentElement);
      return bad.map(e=>[e.tagName,e.className,e.textContent.trim().slice(0,22),e.clientWidth,e.scrollWidth]);
    }""")
    assert not result, (page.viewport_size, result)


def check(page, root, report=None, summary=None):
    page.goto(
        (root / "index.html").resolve().as_uri()
        + "?rank=colors_matched&training=joint&edition=1.0#leaderboard"
    )
    page.evaluate("document.fonts.ready")
    assert page.locator("#board-suite").input_value() == "colors_matched"
    assert page.locator("[data-mode=joint]").get_attribute("aria-pressed") == "true"
    assert page.inner_text("#board-n") == "2,880"
    assert "16,952" in page.inner_text("#board-description")
    data = page.evaluate("COLORS_BOARD")
    assert data["editions"] == data["published"] == ["1.2"]
    assert page.locator("#board-edition").is_disabled()
    assert len(data["suites"]) == 6
    page.locator("#board-share").click()
    share = page.evaluate("window.savedText")
    assert (
        share == "index.html?rank=colors_matched&training=joint&edition=1.2#leaderboard"
    )
    page.locator("#board-rules summary").click()
    page.locator("#board-copy").click()
    assert 'training_plan("colors_matched", "joint", edition="1.2")' in page.evaluate(
        "window.savedText"
    )
    page.locator("#board-rules summary").click()

    for lang in ("en", "zh-CN"):
        if lang == "zh-CN":
            page.locator("#locale").click()
        assert page.get_attribute("html", "lang") == lang
        for edition in data["editions"]:
            if len(data["editions"]) > 1:
                page.select_option("#board-edition", edition)
            for s in data["suites"]:
                page.select_option("#board-suite", s["name"])
                for kind in ("independent", "joint"):
                    page.locator(f"[data-mode={kind}]").click()
                    assert f"{s['plans'][edition][kind]['kept']:,}" in page.inner_text(
                        "#board-description"
                    )
                    assert f"{s['primary'] + s['control']:,}" == page.inner_text(
                        "#board-n"
                    )
                    assert f"{s['primary']:,}" == page.inner_text("#board-primary-n")
                    assert f"{s['control']:,}" == page.inner_text("#board-control-n")
                    example = page.text_content("#board-example")
                    assert s["name"] in example, (s["name"], example)
                    assert page.locator("#board-matrix i").count() in {
                        64,
                        72,
                        80,
                        108,
                        120,
                    }
        if len(data["editions"]) > 1:
            page.select_option("#board-edition", "1.2")
        page.select_option("#board-suite", "colors_length")
        page.locator("[data-mode=independent]").click()
        # Local only. No traffic and no real issues, even when this exercises the final button.
        page.locator("#board-submit").click()
        upload = page.locator("#board-input")
        page.locator("#board-form button[type=submit]").click()
        assert page.inner_text("#board-feedback")
        suite = next(s for s in data["suites"] if s["name"] == "colors_length")
        base = report or dict(
            schema=data["schema"],
            suite="colors_length",
            edition="1.2",
            protocol="independent",
            plan=suite["plans"]["1.2"]["independent"]["checksum"],
            policy="a" * 64,
            results="b" * 64,
            primary=21,
            control=8,
            model="Test-0.5",
            team="Team Tests",
            parameters=100000,
            evidence="https://github.com/example/project",
        )
        for bad in (
            dict(base, primary=49),
            dict(base, control=-1),
            dict(base, edition="1.0"),
            dict(base, edition="1.1"),
            dict(base, protocol="joint"),
            dict(base, plan="0" * 64),
            dict(base, policy="local/file"),
        ):
            upload.set_input_files(file(bad))
            expect(page.locator("#board-feedback")).not_to_be_empty()
            assert page.locator("#board-preview").is_hidden()
        if summary:
            upload.set_input_files(file(dict(summary, secret="private value")))
            page.locator("#board-preview").wait_for()
            assert "/48" in page.inner_text("#board-preview") and not page.input_value(
                "#board-model"
            )
            upload.set_input_files(file(dict(summary, complete=False)))
            page.locator("#board-preview").wait_for(state="hidden")
        upload.set_input_files(file(dict(base, secret="private value")))
        page.locator("#board-preview").wait_for()
        assert page.input_value("#board-model") == base["model"]
        page.fill("#board-url", "https://github.com/project/repo?token=redacted")
        page.locator("#board-download").click()
        assert page.inner_text("#board-feedback")
        page.fill("#board-url", base["evidence"])
        with page.expect_download() as d:
            page.locator("#board-download").click()
        assert d.value.suggested_filename == "report.json"
        assert json.loads(d.value.path().read_bytes()) == base
        d.value.delete()
        page.locator("#board-logo").set_input_files(file({"bad": True}))
        expect(page.locator("#board-feedback")).not_to_be_empty()
        assert page.locator("#board-logo-note").is_hidden()
        page.locator("#board-logo").set_input_files(root / "hero" / "red.jpg")
        page.locator("#board-logo-note").wait_for()
        assert page.locator("#board-mark img").count() == 1
        with page.expect_download() as logo:
            page.locator("#board-logo-save").click()
        assert logo.value.suggested_filename == "logo.png"
        pixels = logo.value.path().read_bytes()
        assert pixels[:8] == b"\x89PNG\r\n\x1a\n" and pixels[16:24] == bytes.fromhex(
            "0000006000000060"
        )
        logo.value.delete()
        page.evaluate(
            "value=>{window.exampleLogo=value}", b64encode(pixels).decode("ascii")
        )
        with page.expect_download() as marked:
            page.locator("#board-download").click()
        assert json.loads(marked.value.path().read_bytes()) == dict(
            base, logo_sha256=sha256(pixels).hexdigest()
        )
        marked.value.delete()
        page.locator("#board-logo-remove").click()
        assert page.locator("#board-mark").inner_text() == base["team"][0].upper()
        page.locator("#board-form button[type=submit]").click()
        url = page.evaluate("window.opened.pop()")
        assert "private" not in url and "secret" not in url
        assert url.startswith("https://github.com/LaiLi-L/COLORS/issues/new?")
        body = parse_qs(urlsplit(url).query)["body"][0]
        assert json.loads(body.split("~~~json\n")[1].split("\n~~~")[0]) == base
        page.keyboard.press("Escape")
        assert page.locator("#board-dialog").is_hidden()
        assert page.evaluate("window.opened.length") == 0
        if lang == "zh-CN":
            page.locator("#locale").click()
    print(
        "PASS EN/ZH, all suites and editions, import, blocked inputs, download and GitHub draft",
        flush=True,
    )

    # Only the in-memory test document receives rows. The source data asset stays unchanged.
    page.evaluate("""() => {
       COLORS_BOARD.results.length=0;
       for(const [i,score] of [41,41,20].entries()) COLORS_BOARD.results.push({
          suite:"colors_length", edition:"1.2", protocol:"independent", rank:[1,1,3][i],
          model:"Fixture " + (i+1) + " · " + "x".repeat(36), team:"Test <safe>", issue:20+i,
          logo_png:i==0 ? window.exampleLogo : null,
          verified_on:"2000-01-01", primary:score, control:9, parameters:7000000,
          evidence:"https://github.com/example/project"
       });
       document.dispatchEvent(new Event('colors:locale'));
    }""")
    assert page.locator("#board-rows tr").count() == 3
    assert page.locator("#board-rows td:first-child").all_text_contents() == [
        "1",
        "1",
        "3",
    ]
    assert "85.4%" in page.inner_text("#board-rows")
    assert page.locator("#board-rows safe").count() == 0
    assert page.locator("#board-rows .board-mark img").count() == 1
    assert page.locator("#board-rows .board-mark").nth(1).inner_text() == "T"
    assert page.locator("#board-empty").is_hidden()
    for width in (
        1440,
        1211,
        1100,
        1091,
        976,
        975,
        931,
        930,
        899,
        840,
        768,
        760,
        759,
        640,
        570,
        430,
        390,
        360,
        320,
    ):
        page.set_viewport_size(dict(width=width, height=860 if width >= 640 else 780))
        for _ in range(2):
            ensure_fit(page)
            page.locator("#locale").click()
        if width in (1100, 768, 570, 390, 320):
            page.locator("#board-submit").click()
            ensure_fit(page)
            page.keyboard.press("Escape")
    page.locator("[data-mode=joint]").click()
    assert page.locator("#board-rows tr").count() == 0
    page.locator("#board-guide").click()
    assert page.locator("#board-rules").evaluate("e=>e.open")
    print("PASS 19 viewport widths and tied results in an isolated page", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT / "docs")
    p.add_argument("--report", type=Path)
    p.add_argument("--summary", type=Path)
    p.add_argument(
        "--browser", choices=["msedge", "firefox", "webkit"], default="msedge"
    )
    a = p.parse_args()
    with sync_playwright() as pw:
        if a.browser == "msedge":
            browser = pw.chromium.launch(
                channel="msedge",
                headless=True,
                args=["--disable-gpu", "--disable-background-networking"],
            )
        else:
            browser = getattr(pw, a.browser).launch(headless=True)
        try:
            page = browser.new_page(
                offline=True,
                locale="en-US",
                reduced_motion="reduce",
                viewport=dict(width=1360, height=940),
            )
            page.add_init_script("""window.opened=[];
              window.open=(url)=>{window.opened.push(url);return null;};
              Object.defineProperty(navigator,'clipboard',{value:{writeText:async s=>{window.savedText=s}}});""")
            page.set_default_timeout(5500)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "request",
                lambda r: errors.append(r.url) if r.url.startswith("http") else None,
            )
            check(
                page,
                a.root,
                json.loads(a.report.read_bytes()) if a.report else None,
                json.loads(a.summary.read_bytes()) if a.summary else None,
            )
            assert not errors, errors
        finally:
            browser.close()


if __name__ == "__main__":
    main()
