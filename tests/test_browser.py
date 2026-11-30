"""Drive the real HTML view in headless Chromium through the preview host.

Optional: needs ``pip install playwright`` and a Chromium/Chrome browser
(``playwright install chromium``, or set CLASSDASH_CHROME to a Chrome binary).
Skipped automatically when unavailable.
"""

import os

import pytest

playwright = pytest.importorskip("playwright.sync_api")

from classdash_mcp.preview import start_preview  # noqa: E402

pytestmark = pytest.mark.browser

EVIL = "roll,name,Maths\nX1,<img src=x onerror=\"window.pwned=1\">,20\nX2,Safe Name,80\n"


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    data = tmp_path_factory.mktemp("data")
    (data / "evil.csv").write_text(EVIL)
    httpd, bridge = start_preview(0, data_dir=data)
    base = f"http://127.0.0.1:{httpd.server_address[1]}/"
    with playwright.sync_playwright() as p:
        kw = {"executable_path": os.environ["CLASSDASH_CHROME"]} if os.environ.get("CLASSDASH_CHROME") else {}
        try:
            browser = p.chromium.launch(args=["--no-sandbox"], **kw)
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no Chromium available: {exc}")
        pg = browser.new_page(viewport={"width": 1366, "height": 900})
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        yield base, pg
        browser.close()
    httpd.shutdown()
    bridge.close()


def open_view(base, pg, query=""):
    pg.goto(base + query)
    view = pg.frame_locator("#view")
    view.locator("#kpis .kpi").first.wait_for(timeout=15000)
    return view


def test_handshake_and_first_render(page):
    base, pg = page
    view = open_view(base, pg)
    assert "48" in view.locator("#kpis").inner_text()
    assert view.locator("#chart-subjects g.bar").count() == 5
    log = pg.locator("#log").inner_text()
    assert "ui/initialize" in log and "ui/notifications/initialized" in log and "size-changed" in log
    assert int(pg.eval_on_selector("#view", "e => parseInt(e.style.height)")) > 150
    assert pg.errors == []


def test_subject_change_calls_app_only_tool(page):
    base, pg = page
    view = open_view(base, pg)
    view.locator("#subject").select_option("Theory of Computation")
    view.locator("#risk-title", has_text="Theory of Computation").wait_for(timeout=10000)
    assert '"name":"get_subject_stats"' in pg.locator("#log").inner_text()


def test_pass_mark_slider_and_message(page):
    base, pg = page
    view = open_view(base, pg, "?dataset=mca-sem2-sample")
    view.locator("#pass").fill("50")
    view.locator("#pass").dispatch_event("change")
    view.locator("#status", has_text="pass mark 50").wait_for(timeout=10000)
    view.locator("#ask-btn").click()
    pg.locator("#chat .bubble", has_text="revision plan").wait_for(timeout=10000)


def test_dark_theme_from_host_context(page):
    base, pg = page
    view = open_view(base, pg, "?theme=dark")
    assert view.locator("html").get_attribute("data-theme") == "dark"


def test_student_names_are_rendered_as_text(page):
    base, pg = page
    view = open_view(base, pg, "?dataset=evil")
    assert "<img" in view.locator("#risk").inner_text()
    assert view.locator("#risk img").count() == 0
    assert view.locator("html").evaluate("() => window.pwned === undefined")
