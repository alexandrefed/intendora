"""The page shows the rhythm the service now knows: the day's order, what fits the person's minutes, a step's size, a square that waits, a weekly
count, a Habit that rests today, an evening Habit and the days of steps ready under a pillar. BROWSER TEST MACHINE ONLY. Marked `browser`,
skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_rhythm_on_the_page.py

Fixture: the demo grid served by the real service on a fixed clock (Monday 2026-12-07, 10:00). The page's day is the service's own, changed in
flight by `mutate(day)` (the keys the service sends only when they apply are added to the squares of that day), both in the HTML's inline day and in
any later read of `/api/day`. Counted squares of that day: h-cook-supper (Habit, day order 1), q-knife (Quest, 2), s-clean-out (Step, 3), h-prep
(Habit, 4, two a day). h-market is a resting Habit. Screens: 390x844 with touch and 1280x800.

What is pinned (the numbers are the items of the brief):
  1. Today's keys follow `day_order`, lowest first; a square with no `day_order` comes after them. The raised key (the one with Done) is the first
     key that is open and does not wait.
  2. With `fits: false` on some open squares: the keys that fit first, then one quiet line "Also possible today", the others under it; on a phone they
     are folded behind that line until it is tapped. Nothing says too much, over or left.
  3. A key and a square's sheet show `minutes` as "5 min", "15 min", "30 min", "1 h" in a `data-size` element; none when the key is absent.
  4. A square with `waits_behind` says "After: <title>" on its key and its sheet; its key offers no Done, its sheet still does.
  5. A Habit with `week` says "<done> of <count> this week" in place of the day's count, on the key and in the sheet.
  6. A Habit off its day: its sheet says it rests today and the days it comes back, and has no Done, no Plan for today, no Do it anyway.
  7. An evening Habit: "This evening" on its key, last; in the morning strip, at the top and unfolded, its row says "Last night: <title>" and Done records it for yesterday; the row then leaves.
  8. `pillars_ready`: in a pillar's opened 3x3 one line "<n> days of steps ready" ("1 day of steps ready"); nothing for zero; nothing in the 9x9.
"""

import contextlib
import json
import os
import re
import socket
import tempfile
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_polling import poll_until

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
MONDAY = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
SUPPER, KNIFE, CLEAN, PREP, MARKET = "h-cook-supper", "q-knife", "s-clean-out", "h-prep", "h-market"
SCREENS = {"phone": (390, 844), "desktop": (1280, 800)}
DAY_TAG = re.compile(r'(<script type="application/json" id="day">)(.*?)(</script>)', re.S)
BAD_WORDS = re.compile(r"too much|over\b|\bleft\b|overdue|late|missed|behind schedule", re.I)


@contextlib.contextmanager
def service():
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(os.path.join(tempfile.mkdtemp(), "store"))
    with open(os.path.join(os.path.dirname(__file__), "..", "fixtures", "demo-grid.json")) as f:
        grid = json.load(f)
    mod("loader").load_grid(store, grid, now=LOADED_AT)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: MONDAY)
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
def url():
    with service() as u:
        yield u


@pytest.fixture()
def fresh_url():
    """A service of its own: the morning strip is shown once a day, so a test that needs it must not follow one that opened the page."""
    with service() as u:
        yield u


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def unchanged(day):
    """The day as the service sent it."""


def node_of(day, node_id):
    return next(n for n in day["nodes"] if n["node_id"] == node_id)


class Opened:
    def __init__(self, browser, url, screen, mutate):
        w, h = SCREENS[screen]
        self.phone = screen == "phone"
        kw = {"has_touch": True, "is_mobile": True} if self.phone else {}
        self.context = browser.new_context(viewport={"width": w, "height": h}, service_workers="block", **kw)
        self.page = self.context.new_page()
        self.page.set_default_timeout(10000)
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.posts = []
        self.page.on("request", lambda r: self.posts.append(r) if r.method == "POST" else None)

        def html(route):
            resp = route.fetch()
            body = resp.text()
            m = DAY_TAG.search(body)
            day = json.loads(m.group(2))
            mutate(day)
            text = json.dumps(day).replace("<", "\\u003c")
            route.fulfill(response=resp, body=body[: m.start(2)] + text + body[m.end(2) :])

        def read(route):
            resp = route.fetch()
            day = resp.json()
            mutate(day)
            route.fulfill(response=resp, json=day)

        self.context.route(re.compile(r"/app(\?.*)?$"), html)
        self.context.route(re.compile(r"/api/day(\?.*)?$"), read)
        self.page.goto(url + "/app")
        self.page.wait_for_selector("[data-tray] [data-tray-node]")

    def close(self):
        self.context.close()

    def tap(self, locator):
        locator.tap() if self.phone else locator.click()

    def keys(self):
        return self.page.evaluate(
            "() => [...document.querySelectorAll('[data-tray] [data-tray-node]')].map((li) => li.dataset.trayNode)"
        )

    def next_key(self):
        return self.page.evaluate("() => document.querySelector('[data-tray] .is-next')?.dataset.trayNode || null")

    def key(self, node_id):
        return self.page.locator(f'[data-tray] [data-tray-node="{node_id}"]')

    def sheet_of(self, node_id):
        self.tap(self.key(node_id).locator("[data-tray-key]"))
        self.page.wait_for_selector(".sheet .panel, .panel")
        return self.page.locator(".panel").first

    def shot(self, name):
        folder = os.environ.get("INTENDORA_SHOTS")
        if folder:
            self.page.wait_for_timeout(900)  # the keys drop in and a block travels: the picture is taken once they rest
            self.page.screenshot(path=os.path.join(folder, f"{name}-{'phone' if self.phone else 'desktop'}.png"))


@contextlib.contextmanager
def opened(browser, url, screen, mutate):
    o = Opened(browser, url, screen, mutate)
    try:
        yield o
        assert not o.errors, o.errors
    finally:
        o.close()


# ------------------------------------------------------------------------------------------------ 1. the day's order


def reorder(day):
    node_of(day, CLEAN).update(day_order=1, suggested_next=True)
    node_of(day, SUPPER).update(day_order=3, suggested_next=False)
    node_of(day, KNIFE)["day_order"] = 2
    node_of(day, PREP).pop("day_order", None)


@pytest.mark.parametrize("screen", SCREENS)
def test_keys_follow_the_day_order_and_the_raised_one_is_the_first_open_one(browser, url, screen):
    with opened(browser, url, screen, reorder) as o:
        assert o.keys() == [CLEAN, KNIFE, SUPPER, PREP]
        assert o.next_key() == CLEAN
        assert o.key(CLEAN).locator(".done").count() == 1
        assert o.key(KNIFE).locator(".done").count() == 1  # every open key has its own small Done


def reorder_with_the_first_waiting(day):
    reorder(day)
    node_of(day, CLEAN)["waits_behind"] = SUPPER
    node_of(day, CLEAN)["suggested_next"] = False
    node_of(day, KNIFE)["suggested_next"] = True


@pytest.mark.parametrize("screen", SCREENS)
def test_the_raised_key_is_the_first_one_that_does_not_wait(browser, url, screen):
    with opened(browser, url, screen, reorder_with_the_first_waiting) as o:
        assert o.keys()[0] == CLEAN
        assert o.next_key() == KNIFE
        assert o.key(KNIFE).locator(".done").count() == 1


# ------------------------------------------------------------------------------------------------ 2. what fits


def with_minutes(day):
    day["header"]["day_minutes"] = 20
    for node_id, fits in ((SUPPER, True), (CLEAN, True), (KNIFE, False), (PREP, False)):
        node_of(day, node_id)["fits"] = fits


def tray_text(o):
    return o.page.evaluate("() => document.querySelector('[data-tray]').innerText")


@pytest.mark.parametrize("screen", SCREENS)
def test_what_does_not_fit_comes_after_one_quiet_line_and_is_folded_on_a_phone(browser, url, screen):
    with opened(browser, url, screen, with_minutes) as o:
        assert o.keys() == [SUPPER, CLEAN, KNIFE, PREP]
        line = o.page.locator("[data-tray-also]")
        assert line.count() == 1
        assert line.inner_text().strip() == "Also possible today"
        box = line.bounding_box()
        assert box["height"] >= 44
        order = o.page.evaluate(
            "() => [...document.querySelectorAll('[data-tray] [data-tray-node], [data-tray] [data-tray-also]')].map((e) => e.dataset.trayNode || 'line')"
        )
        assert order == [SUPPER, CLEAN, "line", KNIFE, PREP]
        assert not BAD_WORDS.search(tray_text(o))
        if o.phone:
            assert not o.key(KNIFE).is_visible()
            assert not o.key(PREP).is_visible()
            assert line.get_attribute("aria-expanded") == "false"
            o.shot("2-also-folded")
            o.tap(line)
            assert o.key(KNIFE).is_visible()
            assert line.get_attribute("aria-expanded") == "true"
            o.shot("2-also-open")
        else:
            assert o.key(KNIFE).is_visible()
            o.shot("2-also-open")


def test_no_line_when_everything_fits(browser, url):
    def all_fit(day):
        day["header"]["day_minutes"] = 90
        for node_id in (SUPPER, CLEAN, KNIFE, PREP):
            node_of(day, node_id)["fits"] = True

    with opened(browser, url, "phone", all_fit) as o:
        assert o.page.locator("[data-tray-also]").count() == 0


# ------------------------------------------------------------------------------------------------ 3. a step's size


def with_sizes(day):
    node_of(day, CLEAN)["minutes"] = 5
    node_of(day, KNIFE)["minutes"] = 60
    node_of(day, PREP)["minutes"] = 30
    node_of(day, SUPPER)["minutes"] = 15


@pytest.mark.parametrize("screen", SCREENS)
def test_a_key_and_its_sheet_show_the_size(browser, url, screen):
    with opened(browser, url, screen, with_sizes) as o:
        for node_id, words in ((CLEAN, "5 min"), (KNIFE, "1 h"), (PREP, "30 min"), (SUPPER, "15 min")):
            assert o.key(node_id).locator("[data-tray-size]").inner_text().strip() == words
        o.shot("3-sizes")
        panel = o.sheet_of(CLEAN)
        assert panel.locator("span[data-size]").inner_text().strip() == "5 min"
        assert not re.search(r"total|in all|altogether", tray_text(o), re.I)


@pytest.mark.parametrize("screen", SCREENS)
def test_no_size_when_the_service_sends_none(browser, url, screen):
    with opened(browser, url, screen, unchanged) as o:
        assert o.page.locator("[data-tray-size]:not([hidden])").count() == 0


# ------------------------------------------------------------------------------------------------ 4. a square that waits


def waits(day):
    node_of(day, KNIFE)["waits_behind"] = SUPPER


@pytest.mark.parametrize("screen", SCREENS)
def test_a_waiting_square_says_after_and_offers_no_done_on_its_key_but_does_in_its_sheet(browser, url, screen):
    with opened(browser, url, screen, waits) as o:
        title = node_of_title(o, SUPPER)
        assert o.key(KNIFE).locator("[data-tray-after]").inner_text().strip() == f"After: {title}"
        assert o.key(KNIFE).locator(".done").count() == 0
        o.shot("4-after")
        panel = o.sheet_of(KNIFE)
        assert panel.locator("[data-after]").inner_text().strip() == f"After: {title}"
        assert panel.locator('button[data-action="done"]').count() == 1


def node_of_title(o, node_id):
    return o.page.evaluate(
        "(id) => JSON.parse(document.getElementById('day').textContent).nodes.find((n) => n.node_id === id).title",
        node_id,
    )


# ------------------------------------------------------------------------------------------------ 5. a weekly count


def weekly(day):
    node_of(day, SUPPER)["week"] = {"done": 1, "count": 3}


@pytest.mark.parametrize("screen", SCREENS)
def test_a_weekly_habit_says_its_week_in_place_of_the_day(browser, url, screen):
    with opened(browser, url, screen, weekly) as o:
        assert o.key(SUPPER).locator("[data-tray-count]").inner_text().strip() == "1 of 3 this week"
        o.shot("5-week")
        panel = o.sheet_of(SUPPER)
        status = panel.locator("[data-status]").inner_text()
        assert "1 of 3 this week" in status
        assert "today" not in status.lower()


# ------------------------------------------------------------------------------------------------ 6. a Habit off its day


def resting(day):
    n = node_of(day, MARKET)
    n.update(state="resting", target=0, rest_days="Tuesday and Friday")
    n["actions"] = [a for a in n["actions"] if a not in ("done", "plan_for_today", "do_it_anyway")]


@pytest.mark.parametrize("screen", SCREENS)
def test_a_habit_off_its_day_says_when_it_comes_back_and_has_no_done(browser, url, screen):
    with opened(browser, url, screen, resting) as o:
        square = o.page.locator(f'.board [role="gridcell"][data-node="{MARKET}"]').first
        o.tap(square)
        o.page.wait_for_selector(".panel")
        panel = o.page.locator(".panel").first
        status = panel.locator("[data-status]").inner_text()
        assert "Resting today" in status
        assert "Tuesday and Friday" in status
        for action in ("done", "plan_for_today", "do_it_anyway"):
            assert panel.locator(f'button[data-action="{action}"]').count() == 0
        o.shot("6-rests")


# ------------------------------------------------------------------------------------------------ 7. an evening Habit


def evening(day):
    n = node_of(day, SUPPER)
    n["evening"] = True
    n.pop("day_order", None)
    n["suggested_next"] = False
    node_of(day, KNIFE).update(day_order=1, suggested_next=True)
    node_of(day, CLEAN)["day_order"] = 2
    for item in (day["header"].get("morning_strip") or {}).get("yesterday_open", []):
        if item["node_id"] == SUPPER:
            item["evening"] = True


@pytest.mark.parametrize("screen", SCREENS)
def test_an_evening_habit_says_this_evening_and_sits_last_among_the_open_keys(browser, fresh_url, screen):
    with opened(browser, fresh_url, screen, evening) as o:
        keys = o.keys()
        assert keys.index(SUPPER) > keys.index(KNIFE)
        assert keys.index(SUPPER) > keys.index(CLEAN)
        assert o.key(SUPPER).locator("[data-tray-count]").inner_text().strip() == "This evening"
        assert o.next_key() == KNIFE
        o.shot("7-evening")


@pytest.mark.parametrize("screen", SCREENS)
def test_the_next_morning_shows_last_night_at_the_top_and_done_records_it_for_yesterday(browser, fresh_url, screen):
    with opened(browser, fresh_url, screen, evening) as o:
        o.page.wait_for_selector("section#strip")
        title = node_of_title(o, SUPPER)
        row = o.page.locator("#strip-last-night li", has_text=title).first
        assert row.is_visible(), "last night's Habit is folded away: it should show without opening anything"
        assert row.locator("[data-strip-ask]").inner_text().strip() == f"Last night: {title}"
        top = o.page.evaluate("() => document.querySelector('#strip').firstElementChild.id")
        assert top == "strip-last-night", top
        done = row.locator('button[data-action="done_yesterday"]')
        assert done.inner_text().strip() == "Done"
        assert done.bounding_box()["height"] >= 44
        assert row.locator('button[data-action="not_last_night"]').count() == 0
        o.shot("7-last-night")
        before = len(o.posts)
        o.tap(done)
        poll_until(lambda: any(r.url.endswith("/api/ops/record_event") for r in o.posts[before:]), 5, page=o.page)
        sent = [r for r in o.posts[before:] if r.url.endswith("/api/ops/record_event")]
        assert sent, "no record_event was sent"
        body = json.loads(sent[0].post_data)
        assert body["kind"] == "done"
        assert body["node_id"] == SUPPER
        assert body["done_yesterday"] is True
        assert poll_until(lambda: o.page.locator("#strip-last-night").count() == 0, 5, page=o.page), (
            "the row did not leave"
        )


def test_a_row_that_is_not_an_evening_one_keeps_its_old_words(browser, fresh_url):
    with opened(browser, fresh_url, "phone", unchanged) as o:
        o.page.wait_for_selector("section#strip")
        o.tap(o.page.locator('button[data-action="strip_lines"]'))
        assert o.page.locator("[data-strip-ask]").count() == 0
        assert (
            o.page.locator('#strip-yesterday button[data-action="done_yesterday"]').first.inner_text().strip()
            == "Done yesterday"
        )


# ------------------------------------------------------------------------------------------------ 8. days of steps ready


def ready(day):
    day["pillars_ready"] = [
        {"node_id": "g-meals", "title": "Cooking suppers", "steps": 6, "minutes": 90, "days": 3},
        {"node_id": "g-pantry", "title": "Pantry in order", "steps": 2, "minutes": 30, "days": 1},
        {"node_id": "g-health", "title": "Eating well, for good", "steps": 0, "minutes": 0, "days": 0},
    ]


@pytest.mark.parametrize("screen", SCREENS)
def test_an_opened_pillar_says_how_many_days_of_steps_are_ready_and_the_overview_does_not(browser, url, screen):
    with opened(browser, url, screen, ready) as o:
        assert o.page.locator("[data-pillar-ready]").count() == 0
        assert not re.search(r"days? of steps ready", o.page.inner_text(".board"))
        for node_id, words in (
            ("g-pantry", "1 day of steps ready"),
            ("g-meals", "3 days of steps ready"),
            ("g-health", None),
        ):
            o.tap(o.page.locator(f'.board [role="gridcell"][data-node="{node_id}"]').first)
            o.page.wait_for_selector('[data-view="block"]')
            if words:
                line = o.page.locator("[data-pillar-ready]")
                assert line.inner_text().strip() == words
                o.shot(f"8-ready-{node_id}")
            else:
                assert o.page.locator("[data-pillar-ready]").count() == 0
            o.tap(o.page.locator('[data-action="overview"]'))
            o.page.wait_for_selector('.board[data-view="overview"]:not([hidden])')
