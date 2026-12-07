"""Page split, in a real browser: the /app shell mounts its features from the features folder and every feature it had before still shows.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_app_features_split.py

The contract is the one in tests/service/test_app_features_split_routes.py (routes /app-features.js and /app-features.css, a folder
src/intendora/web/static/features/, `mount(app)` per feature). What is pinned here is what a person sees at 390 by 844:
  * the page loads with no console error, no page error, no failed request and no answer of 400 or more;
  * the page asks for the two feature answers and gets 200 (the only checks that fail before the split);
  * every feature the shell had before the split still has its visible effect (each effect read from main.js on main at the time of writing):
      the board            81 cells, each once, in `[data-view="overview"]`
      the panel and sheet  a tap on a square opens `[role="dialog"]` whose keys carry `data-action`
      the notice           a Done shows `#notice` with `Recorded.` and an `Undo` key; Undo reverses it
      the menu             `#menu-button` opens `[role="menu"]` with `Settings`
      a Goal's own 9x9     `Open goal grid` shows a breadcrumb `[data-breadcrumb]` naming `Overview`
      the marked-AI list   `[data-list="marked-through-ai"]` sits above the board when something was marked through an AI
      the setup questions  on an empty store the page shows `Start with your main Goal` in place of any square
"""

import contextlib
import json
import os
import socket
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from support_panel_and_notice_pages import open_panel_of
from support_polling import let_the_page_idle, poll_until

from conftest import ROOT, mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

TZ = ZoneInfo("Europe/Lisbon")
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
CLOCK = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
PHONE = {"width": 390, "height": 844}
AI_LIST = '[data-list="marked-through-ai"]'
BOARD = ".board"
HABIT = "h-cook-supper"
STEP = "s-clean-out"
STATIC = ROOT / "src" / "intendora" / "web" / "static"


@contextlib.contextmanager
def service(seed=True, blank=False):
    """The demo grid (or an empty store) under uvicorn. With `seed`, one Done is reported through an AI."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(os.path.join(tempfile.mkdtemp(), "store"))
    if not blank:
        with open(Path(__file__).parent.parent / "fixtures" / "demo-grid.json") as f:
            mod("loader").load_grid(store, json.load(f), now=LOADED_AT)
        if seed:
            out = mod("ops.record").record_event(
                store,
                {"kind": "done", "node_id": STEP, "idempotency_key": "ai-split-1"},
                actor="person",
                via="ai:Claude Code",
                now=datetime(2026, 12, 7, 9, 5, tzinfo=TZ),
            )
            assert out["ok"], out
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    try:
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


class Page:
    def __init__(self, browser, url, wait_for='[role="gridcell"][data-node]'):
        self.url = url
        self.context = browser.new_context(viewport=PHONE, has_touch=True, is_mobile=True, timezone_id="Europe/Lisbon")
        self.page = self.context.new_page()
        self.page.set_default_timeout(10000)
        self.errors, self.failed, self.answers = [], [], []
        self.page.on("pageerror", lambda e: self.errors.append(f"pageerror: {e}"))
        self.page.on("console", lambda m: self.errors.append(f"console: {m.text}") if m.type == "error" else None)
        self.page.on("requestfailed", lambda r: self.failed.append(f"{r.method} {r.url} {r.failure}"))
        self.page.on("response", lambda r: self.answers.append((r.status, r.url.removeprefix(url))))
        self.page.goto(url + "/app", wait_until="load")
        self.page.wait_for_selector(wait_for)

    def close(self):
        self.context.close()

    def tap_square(self, node_id):
        """The panel of a square on the overview: a Goal's from inside its 3x3 (decision 0013), any other square's from the square itself."""
        open_panel_of(self.page, f'[data-view="overview"] [data-node="{node_id}"]', phone=True)
        self.page.wait_for_selector('[role="dialog"]', state="visible")

    def keys(self):
        return self.page.eval_on_selector_all(
            '[role="dialog"] button', "els => els.map(e => e.getAttribute('data-action') || e.textContent.trim())"
        )


# ------------------------------------------------------------------ the split itself (fails until the builder makes it true)
def test_the_page_asks_for_the_two_feature_answers_and_gets_them(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            seen = {path: status for status, path in p.answers}
            assert seen.get("/app-features.js") == 200, f"the page never loaded /app-features.js: {sorted(seen)}"
            assert seen.get("/app-features.css") == 200, f"the page never loaded /app-features.css: {sorted(seen)}"
            features = [path for _s, path in p.answers if path.startswith("/static/features/")]
            assert features, "no feature file was loaded from /static/features/"
            assert all(s == 200 for s, path in p.answers if path.startswith("/static/features/"))
        finally:
            p.close()


# ------------------------------------------------------------------ everything the shell had before still mounts
def test_the_page_loads_with_no_error_and_no_failed_request(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            let_the_page_idle(p.page)
            assert p.errors == [], p.errors
            assert p.failed == [], p.failed
            assert [(s, u) for s, u in p.answers if s >= 400] == []
        finally:
            p.close()


def test_the_board_holds_all_81_cells_each_once(browser):
    with service(seed=False) as url:
        p = Page(browser, url)
        try:
            cells = p.page.eval_on_selector_all(
                f'[data-view="overview"] {BOARD} [data-cell]', "els => els.map(e => e.dataset.cell)"
            )
            if not cells:
                cells = p.page.eval_on_selector_all(f"{BOARD} [data-cell]", "els => els.map(e => e.dataset.cell)")
            assert len(cells) == 81 and len(set(cells)) == 81, (len(cells), len(set(cells)))
            assert p.page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        finally:
            p.close()


def test_a_tap_on_a_square_opens_the_panel_and_a_done_shows_the_notice_with_undo(browser):
    with service(seed=False) as url:
        p = Page(browser, url)
        try:
            p.tap_square(HABIT)
            assert "done" in p.keys(), p.keys()  # noqa: SIM118
            with p.page.expect_response(lambda r: r.url.endswith("/api/ops/record_event")) as done:
                p.page.locator('[role="dialog"] button[data-action="done"]').tap()
            assert done.value.json()["ok"] is True
            notice = p.page.locator("#notice")
            p.page.wait_for_function(
                "document.getElementById('notice') && document.getElementById('notice').textContent.includes('Recorded')"
            )
            assert notice.get_attribute("role") == "status"
            undo = p.page.locator('#notice button[data-action="undo"]')
            assert undo.count() == 1
            with p.page.expect_response(lambda r: r.url.endswith("/api/ops/reverse_event")) as undone:
                undo.tap()
            assert undone.value.json()["ok"] is True
            assert p.errors == [], p.errors
        finally:
            p.close()


def test_the_menu_button_opens_the_menu_with_its_working_rows_and_its_one_settings_row(browser):
    with service(seed=False) as url:
        p = Page(browser, url)
        try:
            assert p.page.locator("#main-menu").is_hidden()  # the allowed twin: closed until asked
            p.page.locator("#menu-button").tap()
            p.page.wait_for_selector('[role="menu"]', state="visible")
            names = p.page.eval_on_selector_all('[role="menu"] [role="menuitem"]', "els => els.map(e => e.textContent)")
            assert any("Setup questions" in n for n in names), names  # a row that works is there
            assert len([n for n in names if "Settings" in n]) == 1, (
                names
            )  # 12a2 builds the Settings screen and registers its one row
        finally:
            p.close()


def test_open_goal_grid_shows_the_breadcrumb_with_overview(browser):
    with service(seed=False) as url:
        p = Page(browser, url)
        try:
            assert p.page.locator("[data-breadcrumb]").count() == 0  # the main grid has none
            # decision 0013: a press on a Goal travels to its 3x3; its panel opens from the key beside the arrows
            p.page.locator('[data-view="overview"] [data-node="g-meals"]').first.tap()
            p.page.wait_for_selector('[data-view="block"] [data-action="goal_panel"]', state="visible")
            p.page.locator('[data-view="block"] [data-action="goal_panel"]').tap()
            p.page.wait_for_selector('[role="dialog"]', state="visible")
            assert "open_goal_grid" in p.keys(), p.keys()  # noqa: SIM118
            p.page.locator('[role="dialog"] button[data-action="open_goal_grid"]').tap()
            p.page.wait_for_selector("[data-breadcrumb]", state="visible")
            assert "Overview" in p.page.locator("[data-breadcrumb]").inner_text()
        finally:
            p.close()


def test_what_was_marked_through_an_ai_is_listed_above_the_board_and_not_when_nothing_was(browser):
    with service(seed=True) as url:
        p = Page(browser, url)
        try:
            assert p.page.locator(AI_LIST).count() == 1, "the marked-through-AI list does not show"
            above = p.page.evaluate(
                """() => { const l = document.querySelector('[data-list="marked-through-ai"]');
                  const b = document.querySelector('.board');
                  return !!(l.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING); }"""
            )
            assert above, "the list does not come before the board"
            lb, bb = p.page.locator(AI_LIST).bounding_box(), p.page.locator(BOARD).first.bounding_box()
            assert lb["y"] + lb["height"] <= bb["y"] + 1
        finally:
            p.close()
    with service(seed=False) as url:  # must-allow twin: nothing marked, no list
        p = Page(browser, url)
        try:
            assert p.page.locator(AI_LIST).count() == 0
        finally:
            p.close()


def test_an_empty_store_shows_the_setup_start_in_place_of_the_grid(browser):
    with service(blank=True) as url:
        p = Page(browser, url, wait_for="#setup")
        try:
            p.page.locator("#setup").wait_for(state="visible")
            assert p.page.locator('[role="gridcell"][data-node]').count() == 0
            assert p.errors == [], p.errors
        finally:
            p.close()


# ------------------------------------------------------------------ features from the other open steps, once they are on main
def _on_main(text):
    return any(text in p.read_text(encoding="utf-8") for p in STATIC.rglob("*.js"))


def test_a_goals_panel_offers_confirm_achieved_when_that_feature_is_on_main(browser):
    """GR32: g-meals is a pillar, which is never reached and offers no Confirm achieved; the feature is pinned on g-pantry (a goal set aside for later, which is still reached), and the pillar is pinned to offer none."""
    if not _on_main("Confirm achieved"):
        pytest.skip("Confirm achieved is not on main yet")
    with service(seed=False) as url:
        p = Page(browser, url)
        try:
            p.tap_square("g-meals")
            names = p.page.eval_on_selector_all('[role="dialog"] button', "els => els.map(e => e.textContent.trim())")
            assert not any("Confirm achieved" in n for n in names), names
        finally:
            p.close()
        p = Page(browser, url)
        try:
            p.tap_square("g-pantry")
            names = p.page.eval_on_selector_all('[role="dialog"] button', "els => els.map(e => e.textContent.trim())")
            assert any("Confirm achieved" in n for n in names), names
        finally:
            p.close()


def test_the_offline_worker_keeps_both_feature_answers_when_it_is_on_main(browser):
    if not (STATIC / "sw.js").is_file():
        pytest.skip("the offline worker is not on main yet")
    with service(seed=False) as url:
        p = Page(browser, url)
        try:
            p.page.evaluate("navigator.serviceWorker.ready.then(() => true)")
            kept = lambda path: p.page.evaluate(  # noqa: E731
                "async (path) => { for (const n of await caches.keys()) { if (await (await caches.open(n)).match(path)) return true; } return false; }",
                path,
            )
            poll_until(lambda: kept("/app-features.js") and kept("/app-features.css"), 5, 0.1)
            assert kept("/app-features.js"), "/app-features.js is not kept for offline"
            assert kept("/app-features.css"), "/app-features.css is not kept for offline"
            assert kept("/static/js/main.js")  # the allowed twin
        finally:
            p.close()
