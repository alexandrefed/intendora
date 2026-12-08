"""The glance view: a compact view that keeps the next square in front of the person on a small screen.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_glance.py

Sources: Story 11.4 of the epics; EXPERIENCE.md (the main menu row `Glance view`, Flow D); the mock-up view "10. Glance view"
of lists-and-states.html (its words are product copy, word for word); the design skill; the write contract of the grid's
Done (`Recorded.` and its Undo in `#notice` (7e may add a line), 10 seconds, the offline wording, the patch applied from the answer, no polling).

Reused as they are, never redefined: `GET /api/day` and its `suggested_next`; `POST /api/ops/record_event` and
`reverse_event`; the answer's `patch`; `#notice`; the grid's panel (`[role="dialog"]`).

DOM contract the builder implements (hooks marked "derived" are the tester's, because the story gives none):
  * Entry: the `Menu` button (a button whose name starts with `Menu`) opens the main menu; its row `Glance view` (role menuitem)
    opens the glance view. The view is `#glance` (derived), visible, with the heading text `Glance view` and a key or link named
    `Overview` that leaves it for the grid (the mock-up's top bar).
  * Next block `[data-glance="next"]` (derived): the title of `suggested_next` verbatim, one svg (the square's type icon), and
    the line `<Type> · <done> of <target> today` (`Habit · 0 of 1 today`; the type name as the grid says it: Habit, Step, Quest).
    When the next square is a Step, or a Habit (its current time slot), it holds `button[data-action="done"]` reading `Done`,
    at least 44 px tall and wide; for anything else (a Quest, a Milestone...) it holds no Done key and a tap on the block opens
    the square's panel (`[role="dialog"]`), writing nothing.
  * Rest list `[data-glance="rest"]` (derived): one `[data-node="<id>"]` row per other square left today (a target, not reached),
    each with the title, an svg and its own count `<done> of <target> today`; when none is left the words `Nothing else today.`
  * Nothing left: the heading `Nothing scheduled` and `Everything for today is done or resting.`, no Done key.
  * No total, chart or scoreboard: no `total`, `score`, `streak`, percentage, progress bar, meter or canvas; the only numbers are
    each square's own `<done> of <target> today`.
  * A Done there posts ONE record_event `{kind: "done", node_id, idempotency_key}`; the answer's patch is applied: the view then
    shows the next suggested square with no reload and no request of its own; `#notice` starts `Recorded.` with its Undo key (a first Done that matters adds 7e's line) and Undo posts
    reverse_event with the event the write returned. Offline: the grid's words `Server unavailable. Showing your last saved view.
    Changes are unavailable.`, nothing called saved, the view unchanged.
  * The view reads the page's current state (the same patched state the grid shows), never the day as first loaded.
  * No new route: the view needs none, so the routes the phone may reach are unchanged.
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
from support_polling import poll_until, poll_value, watch_for
from support_writes import is_persons_write, persons_writes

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
BUSY_DAY = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
OFFLINE = "Intendora is not answering. It runs on your computer: wake it, or run intendora there again. Showing your last saved view; changes wait until then."
PHONE, SMALL, DESKTOP = (390, 844), (320, 568), (1280, 800)
# the day's order of suggestion on the demo grid: a Habit, a Quest, a Step, a Habit with two slots
SUPPER, KNIFE, CLEAN, PREP = "h-cook-supper", "q-knife", "s-clean-out", "h-prep"
TITLES = {
    SUPPER: "Cook supper",
    KNIFE: "Learn the basic knife cuts",
    CLEAN: "Clear out the shelf of expired jars",
    PREP: "Prepare the next day's food",
}
RESTING_TITLES = ["Hosting friends", "Eating well, for good", "Pantry in order", "Three suppers cooked in a week"]

NEXT = '#glance [data-glance="next"]'
REST = '#glance [data-glance="rest"]'
DONE_KEY = NEXT + ' button[data-action="done"]'


@contextlib.contextmanager
def service(clock=BUSY_DAY):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(os.path.join(tempfile.mkdtemp(), "store"))
    with open(os.path.join(os.path.dirname(__file__), "..", "fixtures", "demo-grid.json")) as f:
        mod("loader").load_grid(store, json.load(f), now=LOADED_AT)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: clock)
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


def api_get(url, path):
    with urllib.request.urlopen(url + path) as r:
        return json.load(r)


def api_post(url, op, body):
    req = urllib.request.Request(
        url + "/api/ops/" + op,
        data=json.dumps(body).encode(),
        headers={"content-type": "application/json", "origin": url},
    )
    with urllib.request.urlopen(req) as r:
        return json.load(r)


_keys = iter(range(10_000))


def seed_done(url, *node_ids):
    """Record a Done for each node through the API before the page loads (the day the person comes back to)."""
    for node_id in node_ids:
        out = api_post(
            url, "record_event", {"kind": "done", "node_id": node_id, "idempotency_key": f"seed-{next(_keys)}"}
        )
        assert out["ok"] is True, out


def badge(url, node_id):
    return next(n["badge"] for n in api_get(url, "/api/day")["nodes"] if n["node_id"] == node_id)


class Page:
    def __init__(self, browser, url, size=PHONE):
        self.url = url
        self.context = browser.new_context(
            viewport={"width": size[0], "height": size[1]},
            has_touch=True,
            is_mobile=size[0] < 600,
        )
        self.page = self.context.new_page()
        self.size = size
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.requests = []
        self.page.on("request", lambda r: self.requests.append(r))
        self.page.goto(url + "/app", wait_until="load")
        self.page.wait_for_selector('[role="gridcell"][data-node]')
        self.page.evaluate("window.__same_document = true")

    def close(self):
        self.context.close()

    def open_glance(self):
        menu = self.page.get_by_role("button", name=re.compile(r"^Menu"))
        assert menu.count() == 1, "the page has no single `Menu` button"
        menu.tap()
        row = self.page.get_by_role("menuitem", name="Glance view")
        assert row.count() == 1, "the main menu has no `Glance view` row"
        row.tap()
        self.page.wait_for_selector("#glance", state="visible", timeout=4000)

    def text(self, selector):
        return " ".join(self.page.locator(selector).first.inner_text().split())

    def glance_text(self):
        return " ".join(self.page.locator("#glance").inner_text().split())

    def next_text(self):
        return self.text(NEXT)

    def writes(self):
        return persons_writes(self.requests)

    def tap_done(self):
        key = self.page.locator(DONE_KEY)
        assert key.count() == 1, "the next block has no single `Done` key"
        with self.page.expect_response(
            lambda r: "/api/ops/record_event" in r.url and r.request.method == "POST", timeout=4000
        ) as info:
            key.tap()
        return info.value.json()

    def wait_next(self, title, seconds=3.0):
        return poll_until(lambda: self.page.locator(NEXT).count() and title in self.next_text(), seconds)

    def quiet(self, seconds=2.5):
        """Nothing is sent for `seconds`; a Playwright call each round so the captured list is current."""
        seen = len(self.requests)

        # the page's own note (AD-21) is not a request of the view's to poll with; any other request, a repeated GET included, still fails
        def sent():
            return [
                r
                for r in self.requests[seen:]
                if not (r.method == "POST" and "/api/ops/" in r.url and not is_persons_write(r.method, r.url))
            ]

        watch_for(self.page, sent, seconds, 0.1)
        return sent()

    def overflow(self):
        return self.page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")

    def grid_done(self, node_id):
        self.page.locator(f'.board [data-node="{node_id}"]').first.tap()
        self.page.wait_for_selector('[role="dialog"]', state="visible")
        with self.page.expect_response(
            lambda r: "/api/ops/record_event" in r.url and r.request.method == "POST", timeout=4000
        ) as info:
            self.page.locator('[role="dialog"] button[data-action="done"]').tap()
        return info.value.json()


# ------------------------------------------------------------------------------------------------ entry and content


def test_the_menu_row_opens_the_view_with_the_next_square_and_the_squares_left(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_glance()
            assert "Glance view" in p.glance_text()
            nxt = p.next_text()
            assert TITLES[SUPPER] in nxt, nxt
            assert "Habit · 0 of 1 today" in nxt, nxt
            assert p.page.locator(NEXT + " svg").count() >= 1, "the next square shows no type icon"
            rows = p.page.locator(REST + " [data-node]")
            ids = sorted(rows.evaluate_all("els => els.map(e => e.dataset.node)"))
            assert ids == sorted([KNIFE, CLEAN, PREP]), f"the squares left today are {ids}"
            for node_id, own in ((KNIFE, "0 of 1 today"), (CLEAN, "0 of 1 today"), (PREP, "0 of 2 today")):
                row = p.page.locator(f'{REST} [data-node="{node_id}"]')
                txt = " ".join(row.inner_text().split())
                assert TITLES[node_id] in txt and own in txt, txt
                assert row.locator("svg").count() >= 1, f"{node_id} shows no type icon"
            body = p.glance_text()
            for resting in RESTING_TITLES:
                assert resting not in body, f"{resting!r} is not left today but the view lists it"
            assert p.errors == []
        finally:
            p.close()


def test_no_total_chart_or_scoreboard_only_each_squares_own_count(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_glance()
            body = p.glance_text()
            assert not re.search(r"total|score|streak|%|remaining|\b\d+\s+left\b|\bleft\b.*\d", body, re.I), body
            assert (
                p.page.locator("#glance progress, #glance meter, #glance canvas, #glance [role='progressbar']").count()
                == 0
            )
            counts = re.findall(r"\d+ of \d+(?: today)?", body)
            assert counts and all(c.endswith(" today") for c in counts), counts
            assert len(counts) == 4, f"one own count per square (next and three left): {counts}"
        finally:
            p.close()


def test_overview_leaves_the_view_and_the_grid_is_back(browser):
    """The grid stays what it was: opening the view and coming back through `Overview` shows the board again."""
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_glance()
            overview = p.page.locator("#glance").get_by_role("button", name="Overview")
            if overview.count() == 0:
                overview = p.page.locator("#glance").get_by_role("link", name="Overview")
            assert overview.count() == 1, "the view has no `Overview` key"
            overview.tap()
            p.page.wait_for_selector("#glance", state="hidden", timeout=4000)
            assert p.page.locator('.board [role="gridcell"][data-node]').first.is_visible()
        finally:
            p.close()


# ------------------------------------------------------------------------------------------------ Done


def test_done_on_a_habit_posts_once_records_the_event_and_shows_the_next_square_without_reload(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_glance()
            assert p.page.locator(DONE_KEY).count() == 1, "a Habit is next and has no Done key"
            out = p.tap_done()
            assert out["ok"] is True
            writes = p.writes()
            assert len(writes) == 1, f"{len(writes)} writes were sent, one was wanted"
            body = json.loads(writes[0].post_data)
            assert body["kind"] == "done" and body["node_id"] == SUPPER and body["idempotency_key"], body
            assert badge(url, SUPPER) == "1/1", "the event was not recorded"
            assert p.wait_next(TITLES[KNIFE]), p.next_text()
            assert "Quest" in p.next_text() and "0 of 1 today" in p.next_text()
            # the next square is a Quest: no one-touch Done there (must-refuse beside the Habit's must-allow above)
            assert p.page.locator(DONE_KEY).count() == 0, "a Quest got a one-touch Done"
            rest_ids = p.page.locator(REST + " [data-node]").evaluate_all("els => els.map(e => e.dataset.node)")
            assert SUPPER not in rest_ids and KNIFE not in rest_ids, rest_ids
            assert p.page.evaluate("window.__same_document === true"), "the page reloaded"
            # a first Done that matters (7e) adds a reward line: the notice starts `Recorded.` and holds its Undo key; the extra words are not pinned here
            assert (
                p.text("#notice").startswith("Recorded.")
                and p.page.locator('#notice button[data-action="undo"]').count() == 1
            )
            assert p.errors == []
        finally:
            p.close()


def test_done_on_a_step_records_it_and_hands_over_to_the_next_square(browser):
    with service() as url:
        seed_done(url, SUPPER, KNIFE)
        p = Page(browser, url)
        try:
            p.open_glance()
            assert TITLES[CLEAN] in p.next_text() and "Step · 0 of 1 today" in p.next_text(), p.next_text()
            out = p.tap_done()
            assert out["ok"] is True
            assert badge(url, CLEAN) == "1/1"
            assert p.wait_next(TITLES[PREP]), p.next_text()
            assert "Habit · 0 of 2 today" in p.next_text()
            assert p.page.evaluate("window.__same_document === true")
        finally:
            p.close()


def test_a_habit_with_slots_stays_next_until_its_target_then_the_day_is_empty(browser):
    with service() as url:
        seed_done(url, SUPPER, KNIFE, CLEAN)
        p = Page(browser, url)
        try:
            p.open_glance()
            assert TITLES[PREP] in p.next_text() and "Habit · 0 of 2 today" in p.next_text()
            assert "Nothing else today." in p.glance_text()
            p.tap_done()
            assert badge(url, PREP) == "1/2"
            assert p.wait_next("1 of 2 today"), p.next_text()
            assert TITLES[PREP] in p.next_text()
            p.tap_done()
            assert badge(url, PREP) == "2/2"
            poll_until(lambda: "Nothing scheduled" in p.glance_text(), 3)
            body = p.glance_text()
            assert "Nothing scheduled" in body and "Everything for today is done or resting." in body, body
            assert (
                p.page.locator(DONE_KEY).count() == 0
                and p.page.locator('#glance button[data-action="done"]').count() == 0
            )
            assert p.page.evaluate("window.__same_document === true")
        finally:
            p.close()


def test_a_day_with_nothing_scheduled_shows_the_words_and_no_done_key(browser):
    with service() as url:
        seed_done(url, SUPPER, KNIFE, CLEAN, PREP, PREP)
        p = Page(browser, url)
        try:
            p.open_glance()
            body = p.glance_text()
            assert "Nothing scheduled" in body and "Everything for today is done or resting." in body, body
            assert p.page.locator('#glance button[data-action="done"]').count() == 0
            assert p.page.locator(NEXT).count() == 0
        finally:
            p.close()


def test_a_next_square_that_is_not_a_step_or_a_habit_opens_its_panel_and_writes_nothing(browser):
    with service() as url:
        seed_done(url, SUPPER)
        p = Page(browser, url)
        try:
            p.open_glance()
            assert TITLES[KNIFE] in p.next_text() and "Quest" in p.next_text(), p.next_text()
            assert p.page.locator(DONE_KEY).count() == 0
            p.page.locator(NEXT).tap()
            p.page.wait_for_selector('[role="dialog"]', state="visible", timeout=4000)
            assert TITLES[KNIFE] in " ".join(p.page.locator('[role="dialog"]').inner_text().split())
            assert p.writes() == [], "opening a panel sent a write"
        finally:
            p.close()


# ------------------------------------------------------------------------------------------------ Undo, elsewhere, offline


def test_undo_in_the_notice_reverses_the_event_and_the_view_returns_to_it(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_glance()
            out = p.tap_done()
            event_id = out["undo"]["event_id"]
            assert p.wait_next(TITLES[KNIFE])
            undo = p.page.locator('#notice button[data-action="undo"]')
            assert undo.count() == 1, "there is no Undo in the notice"
            with p.page.expect_response(
                lambda r: "/api/ops/reverse_event" in r.url and r.request.method == "POST", timeout=4000
            ) as info:
                undo.tap()
            assert info.value.json()["ok"] is True
            sent = [json.loads(r.post_data) for r in p.writes() if r.url.endswith("/reverse_event")]
            assert len(sent) == 1 and sent[0]["event_id"] == event_id and sent[0]["idempotency_key"]
            assert badge(url, SUPPER) == "0/1"
            assert p.wait_next(TITLES[SUPPER]), p.next_text()
            assert p.page.locator(DONE_KEY).count() == 1
            assert p.page.evaluate("window.__same_document === true")
        finally:
            p.close()


def test_a_done_recorded_in_the_grid_shows_in_the_view_without_a_reload(browser):
    """The view reads the page's current state, not the day as first loaded."""
    with service() as url:
        p = Page(browser, url)
        try:
            out = p.grid_done(SUPPER)
            assert out["ok"] is True
            p.open_glance()
            assert p.wait_next(TITLES[KNIFE]), f"the view shows a stale day: {p.next_text()}"
            rest_ids = p.page.locator(REST + " [data-node]").evaluate_all("els => els.map(e => e.dataset.node)")
            assert SUPPER not in rest_ids
            overview = p.page.locator("#glance").get_by_role("button", name="Overview")
            if overview.count() == 0:
                overview = p.page.locator("#glance").get_by_role("link", name="Overview")
            overview.tap()
            p.page.wait_for_selector("#glance", state="hidden", timeout=4000)
            p.page.evaluate("document.getElementById('notice') && (document.getElementById('notice').textContent = '')")
            p.grid_done(KNIFE)
            p.open_glance()
            assert p.wait_next(TITLES[CLEAN]), p.next_text()
            documents = [r for r in p.requests if r.resource_type == "document"]
            assert len(documents) == 1, "the page was loaded again"
            assert p.page.evaluate("window.__same_document === true")
        finally:
            p.close()


def test_offline_a_done_is_never_called_saved_and_the_view_stays_as_it_was(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_glance()
            p.page.route("**/api/ops/**", lambda route: route.abort())
            p.page.locator(DONE_KEY).tap()
            poll_until(lambda: OFFLINE in p.page.evaluate("document.body.innerText"), 6)
            text = p.page.evaluate("document.body.innerText")
            assert OFFLINE in text, text
            assert "Recorded" not in text
            assert TITLES[SUPPER] in p.next_text() and "0 of 1 today" in p.next_text()
            assert badge(url, SUPPER) == "0/1"
        finally:
            p.close()


# ------------------------------------------------------------------------------------------------ where things land


@pytest.mark.parametrize("size", [PHONE, SMALL, DESKTOP], ids=["390x844", "320x568", "1280x800"])
def test_the_next_square_fills_the_view_and_the_done_key_is_a_touch_target_without_overflow(browser, size):
    with service() as url:
        p = Page(browser, url, size=size)
        try:
            p.open_glance()
            p.page.wait_for_selector(NEXT, state="visible")  # the next block is drawn after the day is read
            assert p.overflow() <= 0, f"the page scrolls sideways by {p.overflow()} px"
            # both boxes in one look: the block can be redrawn between two separate reads
            boxes = poll_value(
                lambda: (lambda b, k: (b, k) if b and k else None)(
                    p.page.locator(NEXT).bounding_box(), p.page.locator(DONE_KEY).bounding_box()
                ),
                5,
            )
            assert boxes, "the next block or its Done key has no box"
            box, key = boxes
            assert key["height"] >= 44 and key["width"] >= 44, key
            assert key["x"] >= 0 and key["x"] + key["width"] <= size[0] + 0.5, key
            if size[0] < 600:
                assert box["width"] >= size[0] - 40, (
                    f"the next block is {box['width']} px wide on a {size[0]} px screen"
                )
                assert box["x"] >= 0 and box["x"] + box["width"] <= size[0] + 0.5
                # the next thing and its key are in front of him with no scrolling
                assert box["y"] >= 0 and key["y"] + key["height"] <= size[1], (box, key)
                assert p.page.locator(NEXT).get_by_text(TITLES[SUPPER]).is_visible()
            else:
                assert p.page.locator(DONE_KEY).is_visible()
        finally:
            p.close()


def test_opening_the_view_and_using_it_causes_no_polling(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_glance()
            assert p.quiet(2.5) == [], "the view sent requests of its own while at rest"
            p.tap_done()
            p.wait_next(TITLES[KNIFE])
            after = p.quiet(2.5)
            assert after == [], [(r.method, r.url) for r in after]
            assert len(p.writes()) == 1
        finally:
            p.close()
