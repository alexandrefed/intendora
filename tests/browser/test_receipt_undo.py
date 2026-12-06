"""The confirmation receipt's Undo works inside its window and is not offered after it; a marked-through-AI row names its square.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_receipt_undo.py

THE DOM CONTRACT (every selector below already exists on main, only the behaviour is new):
  * The receipt is `[role="dialog"][data-sheet="confirm"] [data-part="receipt"]`; its key is `button[data-action="undo"]`, text `Undo`.
    Tapping it within the receipt's window (10 seconds from the receipt appearing, as the plain notice's Undo has) sends exactly ONE
    write, `POST /api/ops/reopen` with `{node_id: <the confirmed node>, idempotency_key}`, and nothing else. When the answer comes
    back ok its patch is applied without a reload: the Milestone is on its square again (same cell as before), the successor is no
    longer on the grid, the receipt is gone, and no `[role="alert"]` with words is shown. The service holds the Milestone as not
    achieved again (`GET /api/node/<id>`, `GET /api/day`).
  * After the window the receipt does not show a live Undo: the key is absent or hidden, or it is disabled (`disabled` or
    `aria-disabled="true"`) and the receipt says in words that it can no longer be undone here. Never an enabled-looking key that
    does nothing.
  * A row of "Marked through your AI" (`[data-ai-event]`) reads `Marked through <connection>: <the square's title>, <time>` and its
    `button[data-action="undo-ai-event"]` has the accessible name `Undo: <the square's title>`, also for a square that is NOT on
    today's grid (a Step off the grid). Where the title comes from is the builder's choice (the day read's header row, see
    tests/service/test_receipt_undo_service.py, or a read by the page): the test only reads the page.

The window is read through Playwright's fake clock (`context.clock`), so no test sleeps for 10 seconds: it is fast-forwarded.
Viewports: 390x844 touch and 1280x800.

  * The receipt's `History` key opens `[data-view="history"]`, the view the panel's History key opens, for the confirmed node only:
    its rows (`[data-history-event]`) are exactly the events `GET /api/history?node_id=<node>` lists, none of another square's, and
    opening it sends no write. THIS ARM IS RED ON MAIN UNTIL THE HISTORY PAGE (10e2: `features/history.js`, its `open-history`
    listener) IS MERGED; it is green once that is merged into this branch.
"""

import contextlib
import json
import os
import socket
import tempfile
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_grid_pages import wait_until
from support_writes import persons_writes
from test_confirm_sheet import RECEIPT
from test_confirm_sheet import Page as ConfirmPage

from conftest import mod
from support_confirm_sheet import get_json, serve_9d

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

NODE = "m-dinner-party"
SUCCESSOR = "m-dinner-party-2"
UNDO = RECEIPT + ' button[data-action="undo"]'
WINDOW_MS = 10_000
DESKTOP = {"width": 1280, "height": 800}
PHONE = {"width": 390, "height": 844}

UNDO_STATE = """() => {
  const box = document.querySelector('[data-sheet="confirm"] [data-part="receipt"]');
  const b = box && box.querySelector('button[data-action="undo"]');
  if (!b) return { shown: false, why: 'absent' };
  const r = b.getBoundingClientRect(), s = getComputedStyle(b);
  if (b.hidden || s.display === 'none' || s.visibility === 'hidden' || r.width === 0 || r.height === 0)
    return { shown: false, why: 'hidden' };
  return { shown: true, disabled: b.disabled || b.getAttribute('aria-disabled') === 'true', text: box.innerText.toLowerCase() };
}"""
EXPIRED_WORDS = ("no longer", "too late", "expired", "can't be undone", "cannot be undone", "has passed", "window")


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def url(tmp_path):
    with serve_9d(tmp_path) as served:
        yield served


class Receipt(ConfirmPage):
    """The confirmation page of the 9d tests, with a fake clock so the receipt's window can be fast-forwarded, and every request kept."""

    def __init__(self, browser, url, viewport):
        self.phone = viewport == "phone"
        self.url = url
        self.context = browser.new_context(
            viewport=PHONE if self.phone else DESKTOP, has_touch=self.phone, is_mobile=self.phone
        )
        self.context.clock.install()  # time still runs; `fast_forward` jumps it
        self.page = self.context.new_page()
        self.page.set_default_timeout(10000)
        self.requests = []
        self.page.on("request", lambda r: self.requests.append(r))
        self.page.goto(url + "/app", wait_until="load")
        self.page.wait_for_selector('[role="gridcell"][data-node]')
        self.page.evaluate("window.__same_page = true")

    def writes(self):
        return persons_writes(self.requests)

    def posts(self, op):
        return [r for r in self.requests if r.method == "POST" and r.url.endswith(f"/api/ops/{op}")]

    def confirm(self, node_id):
        cell = self.open_confirm(node_id)
        self.press(self.key("Yes, achieved"))
        self.page.wait_for_selector(RECEIPT, state="visible")
        return cell

    def forward(self, ms):
        self.page.clock.fast_forward(ms)

    def undo_state(self):
        return self.page.evaluate(UNDO_STATE)


@pytest.fixture(params=["phone", "desktop"])
def both(request, browser, url):
    p = Receipt(browser, url, request.param)
    yield p
    p.close()


# ------------------------------------------------------------------ 1. Undo inside the window
def test_undo_inside_the_window_sends_one_reopen_and_puts_the_milestone_back(both):
    cell = both.confirm(NODE)
    assert both.node_at(cell) == SUCCESSOR, "the confirmation did not seat the successor"
    assert both.wait(lambda: len(both.writes()) == 1)
    before = len(both.writes())
    assert before == 1, "the confirmation is one write"
    both.forward(5_000)  # still inside the window
    state = both.undo_state()
    assert state["shown"] and not state["disabled"], f"the receipt's Undo is not live inside its window: {state}"
    both.press(both.page.locator(UNDO))
    assert both.wait(lambda: len(both.posts("reopen")) == 1), "Undo sent no reopen"
    body = both.posts("reopen")[0].post_data_json
    assert body["node_id"] == NODE and body.get("idempotency_key"), body
    assert both.wait(lambda: both.node_at(cell) == NODE), "the Milestone is not back on its square"
    both.page.evaluate(
        "new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))"
    )  # a quiet moment: nothing else may be sent
    both.page.wait_for_load_state("networkidle")
    after = both.writes()
    assert len(after) == before + 1 and after[-1].url.endswith("/api/ops/reopen"), [w.url for w in after]
    assert both.on_grid(SUCCESSOR) == 0, "the successor is still in the Milestone's place"
    assert both.page.locator(RECEIPT).count() == 0, "the receipt is still showing"
    assert all(not (t or "").strip() for t in both.page.locator('[role="alert"]').all_inner_texts())
    assert both.page.evaluate("window.__same_page") is True, "the page was reloaded"
    node = get_json(both.url, f"/api/node/{NODE}")["node"]
    assert node.get("status") != "achieved", node  # a node that had no status before the confirm comes back without one
    ids = {n["node_id"] for n in get_json(both.url, "/api/day")["nodes"]}
    assert NODE in ids and SUCCESSOR not in ids, ids


# ------------------------------------------------------------------ 2. after the window
def test_after_the_window_the_receipt_does_not_offer_a_live_undo(both):
    """must-refuse. Its must-allow twins are the test above and the one below (the same key, live inside the window)."""
    both.confirm(NODE)
    both.forward(WINDOW_MS + 2_000)
    state = both.undo_state()
    if state["shown"]:
        assert state["disabled"], f"a live-looking Undo is still offered after its window: {state}"
        assert any(w in state["text"] for w in EXPIRED_WORDS), (
            f"a disabled Undo with no words about it: {state['text']!r}"
        )
    assert both.posts("reopen") == []


def test_just_before_the_window_ends_undo_is_still_live(both):
    """must-allow beside the refusal above: a page that hides the key at once cannot pass."""
    both.confirm(NODE)
    both.forward(WINDOW_MS - 3_000)
    state = both.undo_state()
    assert state["shown"] and not state["disabled"], state
    both.press(both.page.locator(UNDO))
    assert both.wait(lambda: len(both.posts("reopen")) == 1)


# ------------------------------------------------------------------ 2b. History from the receipt
HISTORY_VIEW = '[data-view="history"]'
HISTORY_ROWS = HISTORY_VIEW + " [data-history-event]"


def test_the_receipts_history_opens_that_nodes_history_and_nothing_else(both):
    """The node's own events are listed (must-allow) and no other square's are (must-refuse); reading History writes nothing."""
    both.confirm(NODE)
    assert both.wait(lambda: len(both.writes()) == 1)
    mine = {e["id"] for e in get_json(both.url, f"/api/history?node_id={NODE}")["events"]}
    others = {e["id"] for e in get_json(both.url, "/api/history?node_id=h-lists")["events"]}
    assert mine and others and not (mine & others), "the seed is meant to hold another square's events too"
    both.press(both.page.get_by_role("button", name="History", exact=True).first)
    assert both.wait(lambda: both.page.locator(HISTORY_ROWS).count() > 0), "History did not open for the receipt"
    shown = set(both.page.eval_on_selector_all(HISTORY_ROWS, "els => els.map(e => e.dataset.historyEvent)"))
    assert shown == mine, f"not exactly this node's events: extra {shown - mine}, missing {mine - shown}"
    assert not (shown & others), "another square's events are listed"
    assert len(both.writes()) == 1, "opening History wrote something"
    assert both.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "the page scrolls sideways"


# ------------------------------------------------------------------ 3. a marked-through-AI row names its square
TZ = ZoneInfo("Europe/Lisbon")
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
CLOCK = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
AI = "ai:Claude Code"
OFF_GRID, OFF_TITLE = "s-buy-knife", "Buy a good chef's knife"
ON_GRID, ON_TITLE = "s-clean-out", "Clear out the shelf of expired jars"
LIST = '[data-list="marked-through-ai"]'


@contextlib.contextmanager
def ai_service():
    """The demo grid under uvicorn, with a Done reported through an AI on a Step on today's grid and one on a Step that is not."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(os.path.join(tempfile.mkdtemp(), "store"))
    with open(os.path.join(os.path.dirname(__file__), "..", "fixtures", "demo-grid.json")) as f:
        mod("loader").load_grid(store, json.load(f), now=LOADED_AT)
    record = mod("ops.record").record_event
    ender = record(
        store,
        {"kind": "done", "node_id": "h-plan-week", "idempotency_key": "quiet-run-ender"},
        actor="person",
        via="web",
        now=datetime(2026, 12, 6, 10, 0, tzinfo=TZ),
    )  # fmt: skip  (one Done the day before, so the page offers no low-capacity day)
    assert ender["ok"], ender
    for n, (node, hour) in enumerate(((ON_GRID, 9), (OFF_GRID, 10)), 1):
        out = record(
            store, {"kind": "done", "node_id": node, "idempotency_key": f"ai-title-{n}"},
            actor="person", via=AI, now=datetime(2026, 12, 7, hour, 5, tzinfo=TZ),
        )  # fmt: skip
        assert out["ok"], out
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    wait_until(lambda: server.started, seconds=15)
    assert server.started, "the service did not start"
    try:
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_an_ai_row_names_a_square_that_is_not_on_the_grid_and_one_that_is(browser, viewport):
    with ai_service() as url:
        phone = viewport is PHONE
        ctx = browser.new_context(viewport=viewport, has_touch=phone, is_mobile=phone, timezone_id="Europe/Lisbon")
        page = ctx.new_page()
        page.set_default_timeout(10000)
        try:
            page.goto(url + "/app", wait_until="load")
            page.wait_for_selector(LIST)
            on_grid_ids = page.eval_on_selector_all(".board [data-node]", "els => els.map(e => e.dataset.node)")
            assert OFF_GRID not in on_grid_ids, "the seed is meant to be a square that is not on the grid"
            assert ON_GRID in on_grid_ids
            rows = page.eval_on_selector_all(
                f"{LIST} [data-ai-event]",
                """els => els.map(e => ({ text: e.innerText.replace(/\\s+/g, ' ').trim(),
                  name: (e.querySelector('button[data-action="undo-ai-event"]').getAttribute('aria-label') || '').trim() }))""",
            )
            assert len(rows) == 2, rows
            for title in (
                ON_TITLE,
                OFF_TITLE,
            ):  # the on-grid one is the must-allow that passes today; the off-grid one is the fault
                row = next((r for r in rows if title in r["text"]), None)
                assert row is not None, f"no row names {title!r}: {rows}"
                assert row["text"].startswith(f"Marked through Claude Code: {title}, "), row
                assert row["name"] == f"Undo: {title}", row
        finally:
            ctx.close()
