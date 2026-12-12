"""Slice 9b: the person sees what was marked through their AI since they last opened the app, and undoes each one.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_marked_through_ai.py

Sources: Story 8.2 of the epics (the list shows above the grid when the app opens, one tap closes it and moves the
cursor, Undo per row, no list when nothing is new); EXPERIENCE.md (`Marked through your AI`, never covers the grid); the
mock-up view "Marked through your AI" (the row sentence and the empty sentence); Stories 2.7 and 2.8 (service side, on
main: the day read's header carries `marked_through_ai`, `mark_ai_list_seen` moves the cursor).

The service side is used as it is. Nothing new is asked of it:
  GET  /api/day  -> header.marked_through_ai = [{event_id, node_id, connection_name, at}], the person's Dones reported
                   through an AI whose seq is past the cursor and that are not reversed
  POST /api/ops/mark_ai_list_seen {through_seq, idempotency_key}
  POST /api/ops/reverse_event     {event_id, idempotency_key}; its answer's patch.header carries the list again

DOM contract the builder implements (the tests rely on exactly these):
  * On load, while the header lists at least one event, the page holds ONE `[data-list="marked-through-ai"]` element with
    role="region" and the accessible name `Marked through your AI` (aria-label or aria-labelledby). It is part of the
    page flow before `.board` (not a sheet, not a dialog, no entry button): its box ends above the board's top, no square
    overlaps it, and the board's squares are only shifted down by it (same x, never higher than without the list). When
    nothing is listed the element does not exist.
  * Each event is one `[data-ai-event="<event id>"]` row inside the region. Its text starts
    `Marked through Claude Code: <square title>, ` and ends with the clock time of the event in the person's time zone
    (`09:05`). Each row holds one `button[data-action="undo-ai-event"]`, text `Undo`, at least 44 px tall, whose
    accessible name names the square (`Undo: <square title>`).
  * The region holds one `button[data-action="close"]` reading `Close`, at least 44 px tall. One tap on it removes the
    region and sends ONE `mark_ai_list_seen` whose `through_seq` is exactly the seq of the newest listed event. Nothing
    is sent on load, on Undo or while the list is only shown.
  * Undo sends ONE `reverse_event` with that row's event id and nothing else; the row leaves the region and the answer's
    patch repaints the square (the `.board` is never replaced). When the last row is undone the region reads
    `Nothing is marked through your AI.`; Close still sends the cursor.
  * Never listed: a Done the person made in the app, a Done made through an AI that was then reversed; nothing is listed
    on a page opened after the list was closed.
"""

import contextlib
import json
import os
import re
import socket
import tempfile
import threading
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_polling import let_the_page_idle, poll_until
from support_writes import persons_writes

from conftest import mod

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
AI = "ai:Claude Code"
STEP, STEP_TITLE, STEP_TIME = "s-clean-out", "Clear out the shelf of expired jars", "09:05"
HABIT, HABIT_TITLE, HABIT_TIME = "h-cook-supper", "Cook supper", "09:40"
OWN = "s-buy-knife"  # a Done the person made in the app: never listed
TITLE = "Marked through your AI"
EMPTY = "Nothing is marked through your AI."
LIST = '[data-list="marked-through-ai"]'
ROW = f"{LIST} [data-ai-event]"
CLOSE = f'{LIST} button[data-action="close"]'
PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1280, "height": 800}

SNAP = """(id) => {
  const e = document.querySelector(`.board [data-node="${id}"]`);
  return { style: e.getAttribute('style'), label: e.getAttribute('aria-label') };
}"""
OBSERVE = "(() => { const b = document.querySelector('.board'); b.__same = true; window.__board = b; })();"


def _event_seq(store, event_id):
    return store.query("MATCH (e:Event {id:$id}) RETURN e.seq AS seq", {"id": event_id})[0]["seq"]


@contextlib.contextmanager
def service(seed=True):
    """The demo grid under uvicorn. With `seed`, two Dones are reported through an AI and one is made in the app; the
    yielded dict names the two AI events (id and seq) and the number of the last event there is."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(os.path.join(tempfile.mkdtemp(), "store"))
    with open(os.path.join(os.path.dirname(__file__), "..", "fixtures", "demo-grid.json")) as f:
        mod("loader").load_grid(store, json.load(f), now=LOADED_AT)
    info = {"events": {}, "last_seq": None}
    record = mod("ops.record").record_event
    # one Done on the day before: two quiet days would make the page offer a low-capacity day (15e), a write these tests do not mean to see
    ender = record(
        store, {"kind": "done", "node_id": "h-plan-week", "idempotency_key": "quiet-run-ender"},
        actor="person", via="web", now=datetime(2026, 12, 6, 10, 0, tzinfo=TZ),
    )  # fmt: skip
    assert ender["ok"], ender
    if seed:
        at = {STEP: datetime(2026, 12, 7, 9, 5, tzinfo=TZ), HABIT: datetime(2026, 12, 7, 9, 40, tzinfo=TZ)}
        for n, node in enumerate((STEP, HABIT), 1):
            out = record(
                store, {"kind": "done", "node_id": node, "idempotency_key": f"ai-9b-{n}"},
                actor="person", via=AI, now=at[node],
            )  # fmt: skip
            assert out["ok"], out
            eid = out["result"]["event_id"]
            info["events"][node] = {"id": eid, "seq": _event_seq(store, eid)}
        own = record(
            store, {"kind": "done", "node_id": OWN, "idempotency_key": "own-9b-1"},
            actor="person", via="web", now=datetime(2026, 12, 7, 9, 50, tzinfo=TZ),
        )  # fmt: skip
        assert own["ok"], own
        info["last_seq"] = _event_seq(store, own["result"]["event_id"])
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    info["url"] = url
    try:
        yield info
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
    def __init__(self, browser, url, viewport=PHONE):
        self.url = url
        self.phone = viewport is PHONE
        self.context = browser.new_context(
            viewport=viewport, has_touch=self.phone, is_mobile=self.phone, timezone_id="Europe/Lisbon"
        )
        self.page = self.context.new_page()
        self.page.set_default_timeout(10000)
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.requests = []
        self.page.on("request", lambda r: self.requests.append(r))
        self.load()

    def load(self):
        self.page.goto(self.url + "/app", wait_until="load")
        self.page.wait_for_selector('[role="gridcell"][data-node]')
        self.page.evaluate(OBSERVE)

    def close(self):
        self.context.close()

    def hit(self, selector):
        loc = self.page.locator(selector).first
        loc.tap() if self.phone else loc.click()

    def poll(self, fn, seconds=3.0):
        """Wait for `fn`, making a Playwright call every round: sync Playwright delivers request events only then."""
        return poll_until(lambda: (self.page.evaluate("true"), fn())[1], seconds)

    def posts(self, op):
        return [r for r in self.requests if r.method == "POST" and r.url.endswith(f"/api/ops/{op}")]

    def writes(self):
        # The morning strip's own note that it was painted (note_shown) is not a write of the person's.
        return persons_writes(self.requests)

    def rows(self):
        return self.page.locator(ROW)

    def row_ids(self):
        return self.page.eval_on_selector_all(ROW, "els => els.map(e => e.dataset.aiEvent)")

    def box(self, selector):
        return self.page.locator(selector).first.bounding_box()

    def snap(self, node_id):
        return self.page.evaluate(SNAP, node_id)

    def no_sideways_scroll(self):
        return self.page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")

    def listed(self):
        return self.page.locator(LIST).count()

    def close_list(self):
        self.hit(CLOSE)
        self.poll(lambda: bool(self.posts("mark_ai_list_seen")), 3.0)


def day_of(url):
    with urllib.request.urlopen(url + "/api/day") as r:
        return json.loads(r.read())


def node_state(day, node_id):
    return next(n for n in day["nodes"] if n["node_id"] == node_id)


# ------------------------------------------------------------------------------------- when the list shows


def test_with_nothing_marked_through_an_ai_there_is_no_list_and_nothing_is_sent(browser):
    with service(seed=False) as info:
        p = Page(browser, info["url"])
        try:
            assert p.listed() == 0
            let_the_page_idle(p.page)
            assert p.writes() == []
            assert p.errors == []
        finally:
            p.close()


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_with_events_marked_through_an_ai_the_list_shows_on_opening_with_a_row_and_an_undo_per_event(browser, viewport):
    with service() as info:
        p = Page(browser, info["url"], viewport)
        try:
            assert p.listed() == 1, "no single list shows when the app opens"
            region = p.page.locator(LIST)
            assert region.get_attribute("role") == "region"
            name = p.page.evaluate(
                """() => { const d = document.querySelector('[data-list="marked-through-ai"]');
                  const ids = (d.getAttribute('aria-labelledby') || '').split(' ').filter(Boolean);
                  return d.getAttribute('aria-label') || ids.map(i => (document.getElementById(i) || {}).textContent).join(' '); }"""
            )
            assert TITLE in (name or ""), f"the list is not named {TITLE!r}: {name!r}"
            assert (
                p.page.locator('[role="dialog"]').count() == 0
                or not p.page.locator('[role="dialog"]').first.is_visible()
            )
            want = {
                info["events"][STEP]["id"]: (STEP_TITLE, STEP_TIME),
                info["events"][HABIT]["id"]: (HABIT_TITLE, HABIT_TIME),
            }
            assert sorted(p.row_ids()) == sorted(want), f"rows {p.row_ids()}, wanted {sorted(want)}"
            for eid, (title, clock) in want.items():
                row = p.page.locator(f'{ROW}[data-ai-event="{eid}"]')
                text = " ".join(row.inner_text().split())
                assert text.startswith(f"Marked through Claude Code: {title}, "), text
                assert re.search(rf"\b0?{clock.lstrip('0')}\b", text), f"no {clock} in {text!r}"
                undo = row.locator('button[data-action="undo-ai-event"]')
                assert undo.count() == 1
                assert undo.inner_text().strip() == "Undo"
                assert re.match(rf"Undo:? {re.escape(title)}", undo.get_attribute("aria-label") or ""), (
                    undo.get_attribute("aria-label")
                )
                ub = undo.bounding_box()
                assert ub["height"] >= 44 - 0.5 and ub["width"] >= 44 - 0.5, ub
            assert OWN not in region.inner_html(), "the person's own Done is listed"
            close = p.page.locator(CLOSE)
            assert close.count() == 1 and close.inner_text().strip() == "Close"
            assert close.bounding_box()["height"] >= 44 - 0.5
            assert p.no_sideways_scroll()
            let_the_page_idle(p.page)
            assert p.writes() == [], "something was written before the person did anything"
            assert p.errors == []
        finally:
            p.close()


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_the_list_sits_above_the_board_and_covers_no_square(browser, viewport):
    with service(seed=False) as bare:
        q = Page(browser, bare["url"], viewport)
        try:
            squares = q.page.eval_on_selector_all(
                ".board [data-node]",
                "els => els.map(e => [e.dataset.node, e.closest('[data-cell]').dataset.cell])",
            )
            board_without = q.box(".board")
        finally:
            q.close()
    without = [
        tuple(x) for x in squares
    ]  # a related Goal shows twice (its block's centre and the ring), so keep the list
    with service() as info:
        p = Page(browser, info["url"], viewport)
        try:
            lb, bb = p.box(LIST), p.box(".board")
            assert lb["y"] + lb["height"] <= bb["y"] + 1, (
                f"the list ends at {lb['y'] + lb['height']}, the board starts at {bb['y']}"
            )
            # The board is sized so the day's raised key stays on the first screen, so a list above it makes it a little smaller: its middle stays where it was
            assert bb["x"] + bb["width"] / 2 == pytest.approx(board_without["x"] + board_without["width"] / 2, abs=1)
            assert bb["y"] >= board_without["y"] - 1, "the list pushed the board up"
            assert p.page.evaluate(
                """() => { const l = document.querySelector('[data-list="marked-through-ai"]');
                  const b = document.querySelector('.board');
                  return !!(l.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING); }"""
            ), "the list does not come before the board in the page"
            moved = p.page.eval_on_selector_all(
                ".board [data-node]",
                """(els, list) => {
                  const L = document.querySelector(list).getBoundingClientRect();
                  return els.map((e) => { const r = e.getBoundingClientRect();
                    const over = r.x < L.right && r.right > L.x && r.y < L.bottom && r.bottom > L.y;
                    return [e.dataset.node, e.closest('[data-cell]').dataset.cell, over]; });
                }""",
                LIST,
            )
            # The board keeps its x and only moves down (above); each square keeps its cell. Drawn boxes are not compared:
            # a Done square is drawn raised (translated and scaled), so its box differs from the bare grid's by itself.
            for node, _cell, over in moved:
                assert not over, f"{node} sits under the list"
            assert [(n, c) for n, c, _ in moved] == without, "a square changed cell"
            assert p.no_sideways_scroll()
        finally:
            p.close()


# ------------------------------------------------------------------------------------- closing moves the cursor


def test_one_tap_on_close_sends_one_mark_ai_list_seen_at_the_newest_listed_seq_and_removes_the_list(browser):
    with service() as info:
        p = Page(browser, info["url"])
        try:
            newest = max(e["seq"] for e in info["events"].values())
            assert newest < info["last_seq"], "the seed must put an event past the newest listed one"
            p.close_list()
            let_the_page_idle(p.page)
            calls = p.posts("mark_ai_list_seen")
            assert len(calls) == 1, f"mark_ai_list_seen was called {len(calls)} times"
            body = json.loads(calls[0].post_data)
            assert body["through_seq"] == newest and isinstance(body["through_seq"], int)
            assert body.get("idempotency_key")
            assert len(p.writes()) == 1, [r.url for r in p.writes()]
            assert p.poll(lambda: p.listed() == 0), "the list stays after Close"
        finally:
            p.close()


def test_the_list_is_not_shown_again_after_it_was_closed_not_on_a_reload_not_on_another_device(browser):
    with service() as info:
        p = Page(browser, info["url"])
        try:
            p.close_list()
            p.load()
            assert p.listed() == 0, "the list came back after it was closed"
            assert day_of(info["url"])["header"]["marked_through_ai"] == []
            other = Page(browser, info["url"], DESKTOP)  # the Mac opens the app
            try:
                assert other.listed() == 0
            finally:
                other.close()
        finally:
            p.close()


def test_a_page_that_was_never_closed_shows_the_list_again_after_a_reload(browser):
    with service() as info:
        p = Page(browser, info["url"])
        try:
            p.load()
            assert p.listed() == 1 and len(p.row_ids()) == 2
            assert p.posts("mark_ai_list_seen") == []
        finally:
            p.close()


# ------------------------------------------------------------------------------------- Undo reverses only that event


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_undo_on_a_row_reverses_only_that_event_and_repaints_its_square_without_a_reload(browser, viewport):
    with service() as info:
        p = Page(browser, info["url"], viewport)
        try:
            other_before = p.snap(HABIT)
            before = p.snap(STEP)
            assert "1 of 1 today" in before["label"], f"the seeded Done does not show on its square: {before['label']}"
            target = info["events"][STEP]["id"]
            p.hit(f'{ROW}[data-ai-event="{target}"] button[data-action="undo-ai-event"]')
            assert p.poll(lambda: len(p.posts("reverse_event")) >= 1), "Undo sent no reverse_event"
            let_the_page_idle(p.page)
            reversals = p.posts("reverse_event")
            assert len(reversals) == 1
            assert json.loads(reversals[0].post_data)["event_id"] == target
            assert len(p.writes()) == 1, "Undo wrote something besides the reversal (the cursor moves on Close only)"
            assert p.poll(lambda: p.row_ids() == [info["events"][HABIT]["id"]]), p.row_ids()
            assert p.poll(lambda: p.snap(STEP) != before)
            assert "0 of 1 today" in p.snap(STEP)["label"], p.snap(STEP)["label"]
            assert p.page.evaluate("window.__board === document.querySelector('.board') && window.__board.__same")
            assert p.snap(HABIT) == other_before
            day = day_of(info["url"])
            assert node_state(day, STEP)["done_today"] == 0
            assert node_state(day, HABIT)["done_today"] >= 1
            assert [e["event_id"] for e in day["header"]["marked_through_ai"]] == [info["events"][HABIT]["id"]]
            assert p.errors == []
        finally:
            p.close()


def test_undoing_both_leaves_the_empty_words_and_close_still_sends_the_cursor(browser):
    with service() as info:
        p = Page(browser, info["url"])
        try:
            for node in (STEP, HABIT):
                eid = info["events"][node]["id"]
                p.hit(f'{ROW}[data-ai-event="{eid}"] button[data-action="undo-ai-event"]')
                assert p.poll(lambda eid=eid: eid not in p.row_ids()), f"{eid} is still listed"
            assert len(p.posts("reverse_event")) == 2
            assert p.rows().count() == 0
            assert EMPTY in " ".join(p.page.locator(LIST).inner_text().split())
            assert p.posts("mark_ai_list_seen") == []
            assert "0 of" in p.snap(STEP)["label"] and "0 of" in p.snap(HABIT)["label"]
            p.close_list()
            calls = p.posts("mark_ai_list_seen")
            assert len(calls) == 1, "Close sent no cursor after the last Undo"
            assert json.loads(calls[0].post_data)["through_seq"] >= 1
            assert p.poll(lambda: p.listed() == 0)
        finally:
            p.close()


# ------------------------------------------------------------------------------------- phone fit


def test_at_390_wide_the_list_adds_no_sideways_scroll_and_every_key_is_44_px_tall(browser):
    with service() as info:
        p = Page(browser, info["url"], PHONE)
        try:
            assert p.no_sideways_scroll()
            keys = p.page.locator(f"{LIST} button")
            assert keys.count() == 3, "expected two Undo keys and Close"
            for i in range(keys.count()):
                b = keys.nth(i).bounding_box()
                assert b["height"] >= 44 - 0.5, f"key {i} is {b['height']} px tall"
                assert b["x"] >= -0.5 and b["x"] + b["width"] <= PHONE["width"] + 0.5
            region = p.box(LIST)
            assert region["x"] >= -0.5 and region["x"] + region["width"] <= PHONE["width"] + 0.5
        finally:
            p.close()
