"""Optional Playwright review. Every external request must fail the test."""
from pathlib import Path
import os
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from trace_review import read_json, render  # noqa: E402


def check(engine, browser, folder):
    url = "https://worksheet.test/"
    samples = ROOT / "examples"
    files = {"trace.html": samples / "trace.html"}
    matrix, report = (read_json(samples / f) for f in ("board.json", "four-steps.json"))
    assert render(matrix, report) == files["trace.html"].read_bytes()
    cases = {
        "no.html": dict(report, row_operations=[]),
        "good.html": dict(report, row_operations=[["add", 1, 0, -10]]),
        "single.html": dict(report, row_operations=[["add", 1, 0, -11]]),
        "long.html": dict(report, row_operations=[["add", 1, 0, str(2**499)]] * 2),
    }
    for name, sample in cases.items():
        files[name] = folder / name
        files[name].write_bytes(render(matrix, sample))

    local = engine != "chromium"
    context = browser.new_context(offline=not local, locale="zh-CN", viewport={"width": 1152, "height": 850})
    errors = []

    def route(r):
        address = r.request.url.split("#")[0]
        for key, file in files.items():
            if local and address == file.as_uri():
                return r.continue_()
            if not local and address == url + key:
                return r.fulfill(path=file, content_type="text/html; charset=utf-8")
        errors.append(address)
        return r.abort()

    context.route("**/*", route)
    axe = os.environ.get("AXE_SOURCE") if engine == "chromium" else None
    if axe:
        context.add_init_script(path=axe)
    page = context.new_page()
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("console", lambda m: errors.append(m.text[:160]) if m.type == "error" else None)
    page.set_default_timeout(8000)
    loc = page.locator

    def open_page(key, fragment=""):
        page.goto((files[key].as_uri() if local else url + key) + fragment)
        expect(loc("html")).to_have_attribute("lang", "zh-CN" if fragment == "#zh" else "en")

    def layout(width):
        page.set_viewport_size({"width": width, "height": 850})
        bad = page.evaluate("""()=>Array.from(document.querySelectorAll('html,.cases,.board,.fact,li,button,code,#proof'))
            .filter(e=>e.clientWidth && e.scrollWidth>e.clientWidth+1).map(e=>e.tagName+'#'+e.id)""")
        assert not bad, (engine, page.url, width, bad)

    def accessibility():
        if axe:
            issues = page.evaluate("""async()=>{const r=await axe.run(document,{runOnly:{type:"tag",
             values:["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]}})
             return r.violations.map(v=>[v.id,v.nodes.map(n=>n.target)])}""")
            assert not issues, issues

    for zh in (False, True):
        page.emulate_media(color_scheme="dark" if zh else "light")
        start = "#zh" if zh else "#en"
        open_page("trace.html", start)
        expect(loc("#candidates li")).to_have_count(4)
        expect(loc("#prompt")).to_contain_text("2")
        for width in (1440, 1152, 821, 820, 531, 530, 390, 320):
            layout(width)
        accessibility()
        for a, b, step in (("4", "6", 2), ("4", "8", 1), ("3", "2", 3), ("3", "1", 4)):
            first = loc("#choices button").filter(has=loc("strong", has_text=a))
            first.focus()
            first.press("Enter")
            expect(loc("#prompt")).to_be_focused()
            expect(loc("#candidates li.off")).to_have_count(2)
            loc("#choices button").filter(has=loc("strong", has_text=b)).click()
            expect(loc("#proof")).to_be_visible()
            expect(loc("#candidates li.only b")).to_contain_text(str(step))
            expect(loc("#prompt")).to_contain_text(str(step))
            expect(loc("#answers p")).to_have_count(2)
            expect(loc("#state")).to_have_class("badge alert")
            layout(320)
            if step == 2:
                expect(loc("#proof .new")).to_have_text("6 × 2/3 = 4")
                accessibility()
                loc("#language").click()
                expect(loc("html")).to_have_attribute("lang", "en" if zh else "zh-CN")
                expect(loc("#proof .new")).to_have_text("6 × 2/3 = 4")
                loc("#language").click()
                expect(loc("html")).to_have_attribute("lang", "zh-CN" if zh else "en")
            loc("#undo").click()
            expect(loc("#answers p")).to_have_count(1)
            loc("#other").click()
            expect(loc("#candidates li.off")).to_have_count(4)
            expect(loc("#choices")).to_be_hidden()
            loc("#reset").click()
            expect(loc("#candidates li.off")).to_have_count(0)
        loc("#other").click()
        accessibility()
        assert page.url.endswith(start)
        page.reload()
        expect(loc("#choices button")).to_have_count(2)
        assert not page.evaluate("document.querySelector('input, textarea, [contenteditable]') !== null")
        for key in cases:
            open_page(key, start)
            layout(320)
            if key == "good.html":
                expect(loc("#fact")).to_be_hidden()
                expect(loc("#state")).to_have_class("badge")
            if key == "single.html":
                expect(loc("#proof .new")).to_contain_text("10")
            if key == "no.html":
                expect(loc("#panel")).to_be_hidden()
            if key == "long.html":
                expect(loc("#choices button")).to_have_count(2)
                loc("#choices button").first.click()
                layout(320)
            accessibility()
    context.close()
    assert not errors, errors
    print(engine, "passed in English and Chinese with 4 paths, undo, conflicts, 8 widths and no network")


if __name__ == "__main__":
    name = os.getenv("TEST_ENGINE", "chromium")
    assert name in ("chromium", "firefox", "webkit")
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        instance = getattr(pw, name).launch(executable_path=os.getenv(name.upper() + "_PATH"))
        check(name, instance, Path(tmp))
        instance.close()
