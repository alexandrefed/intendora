# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""Today lists only today, on a phone. BROWSER TEST MACHINE ONLY. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_today_only_today.py

Fixture: the demo grid served on a fixed clock (Monday 2026-12-07), its day changed in flight the way test_rhythm_on_the_page.py does; 390x844 with touch.

What is pinned:
  1. A Step that says `later` is not a key of Today: it waits under one closed line "Coming up" (a tap unfolds it), with its day ("Saturday" within
     the week, else "Wed 16"); nothing there carries a Done. An undated Step the day says `held` is nowhere on Today.
  2. With nothing counted today and every pillar without an open Step, Today says "Nothing ready under <pillar>. Your AI can find the next step with
     you."; with a Step still open somewhere, "Nothing more for today" (the words "Nothing scheduled today" only when no Step and no pillar line applies).
  2b. Every held Step (passed or undated, none suggested) waits under one closed line "Waiting, no day yet": each row names its pillar, nothing carries
     a Done, a tap on a row opens the square's sheet.
  3. The Why line says whose reason it shows: a Step with no reason of its own shows its pillar's, as "For <pillar>: <reason>"; with no square
     next, the Why column and line show no reason.
  4. The legend lists only the kinds of squares that are on the grid (plus the main goal and a pillar).
  5. A Milestone's date: at the top of its sheet and as small text on its tile in an opened 3x3.
  6. A Step open on a second day (`aged`) says no word about time passed and offers no "Another day" (the key that puts a square off is "Not today": test_h4_today_keys.py).
     "Smaller?" is left out: the page has no question box for a square to prefill.
"""

import contextlib
import json
import re

from test_rhythm_on_the_page import (  # noqa: F401  (fixtures and helpers by their exact names)
    CLEAN,
    DAY_TAG,
    KNIFE,
    PREP,
    SCREENS,
    SUPPER,
    Opened,
    browser,
    fresh_url,
    node_of,
    opened,
    unchanged,
    url,
)


def later_step(day):
    node_of(day, CLEAN).update(later=True, due_date="2026-12-12", suggested_next=False)


def two_later(day):
    node_of(day, CLEAN).update(later=True, due_date="2026-12-12", suggested_next=False)
    node_of(day, KNIFE).update(type="step", later=True, due_date="2026-12-16", suggested_next=False)


# ---------------------------------------------------------------- 1. Coming up
def test_a_later_step_waits_under_a_closed_coming_up_line_with_its_day(browser, url):
    with opened(browser, url, "phone", two_later) as o:
        shown = o.keys()
        assert CLEAN not in shown and KNIFE not in shown
        coming = o.page.locator("[data-tray-coming]")
        key = coming.locator("button", has_text="Coming up")
        assert key.get_attribute("aria-expanded") == "false"
        assert not o.page.locator("[data-tray-coming] ul").is_visible()
        o.tap(key)
        assert key.get_attribute("aria-expanded") == "true"
        rows = {r.get_attribute("data-coming-node"): r.inner_text() for r in coming.locator("[data-coming-node]").all()}
        assert set(rows) == {CLEAN, KNIFE}
        assert "Saturday" in rows[CLEAN]
        assert "Wed 16" in rows[KNIFE]
        assert coming.locator("button", has_text="Done").count() == 0
        assert coming.locator(".done").count() == 0
        assert key.bounding_box()["height"] >= 44
        o.shot("today-only-today")  # a picture when INTENDORA_SHOTS names a folder


def test_a_held_step_is_nowhere_on_todays_keys(browser, url):
    def held(day):
        node_of(day, CLEAN).update(held=True, suggested_next=False)

    with opened(browser, url, "phone", held) as o:
        shown = o.keys()
        assert CLEAN not in shown
        assert o.page.locator("[data-tray-coming]").is_hidden()


def test_with_no_later_step_there_is_no_coming_up_line(browser, url):
    with opened(browser, url, "phone", unchanged) as o:
        assert o.page.locator("[data-tray-coming]").is_hidden()


# ---------------------------------------------------------------- 2. never an empty morning
def nothing_counted(day):
    for n in day["nodes"]:
        if n["type"] in ("habit", "step", "quest", "milestone"):
            n.update(target=0, state="resting", suggested_next=False)


def nothing_ready(day):
    nothing_counted(day)
    day["pillars_ready"] = [
        {"node_id": "g-meals", "title": "Cooking suppers", "steps": 0, "minutes": 0, "days": 0},
        {"node_id": "g-pantry", "title": "Pantry in order", "steps": 0, "minutes": 0, "days": 0},
    ]


def something_open(day):
    nothing_counted(day)
    day["pillars_ready"] = [{"node_id": "g-meals", "title": "Cooking suppers", "steps": 2, "minutes": 30, "days": 1}]


def test_with_no_open_step_at_all_today_names_the_pillar_and_says_the_ai_can_help(browser, url):
    with opened_empty(browser, url, nothing_ready) as o:
        line = o.page.locator(".tray-empty")
        assert (
            line.inner_text().strip() == "Nothing ready under Cooking suppers. Your AI can find the next step with you."
        )
        assert "Nothing scheduled today" not in o.page.inner_text("body")


def test_with_a_step_open_somewhere_the_page_never_says_nothing_scheduled(browser, url):
    with opened_empty(browser, url, something_open) as o:
        assert "Nothing scheduled today" not in o.page.inner_text("body")
        assert o.page.locator(".tray-empty").inner_text().strip() == "Nothing more for today"


def test_with_no_step_and_no_pillar_the_plain_line_stays(browser, url):
    def nothing_at_all(day):
        nothing_counted(day)
        day["pillars_ready"] = []

    with opened_empty(browser, url, nothing_at_all) as o:
        assert o.page.locator(".tray-empty").inner_text().strip() == "Nothing scheduled today"


# ---------------------------------------------------------------- 2b. Waiting, no day yet
def two_waiting(day):
    node_of(day, CLEAN).update(held=True, suggested_next=False, pillar="Cooking suppers")
    node_of(day, KNIFE).update(type="step", held=True, suggested_next=False, pillar="Pantry in order")


def test_waiting_steps_sit_under_one_closed_line_that_names_their_pillar_and_carries_no_done(browser, url):
    with opened(browser, url, "phone", two_waiting) as o:
        shown = o.keys()
        assert CLEAN not in shown and KNIFE not in shown
        waiting = o.page.locator("[data-tray-waiting]")
        key = waiting.locator("button", has_text="Waiting, no day yet")
        assert key.get_attribute("aria-expanded") == "false"
        assert not waiting.locator("ul").is_visible()
        o.tap(key)
        assert key.get_attribute("aria-expanded") == "true"
        rows = {
            r.get_attribute("data-waiting-node"): r.inner_text() for r in waiting.locator("[data-waiting-node]").all()
        }
        assert set(rows) == {CLEAN, KNIFE}
        assert "Cooking suppers" in rows[CLEAN] and "Pantry in order" in rows[KNIFE]
        assert waiting.locator(".done").count() == 0 and waiting.locator("button", has_text="Done").count() == 0
        assert key.bounding_box()["height"] >= 44
        assert o.page.locator("[data-tray-coming]").is_hidden()


def test_a_tap_on_a_waiting_row_opens_that_squares_sheet(browser, url):
    with opened(browser, url, "phone", two_waiting) as o:
        o.tap(o.page.locator("[data-tray-waiting] button", has_text="Waiting, no day yet"))
        o.tap(o.page.locator(f'[data-waiting-node="{CLEAN}"] button'))
        o.page.wait_for_selector(".panel")
        assert o.page.locator(".panel").first.is_visible()


def test_with_nothing_held_there_is_no_waiting_line(browser, url):
    with opened(browser, url, "phone", unchanged) as o:
        assert o.page.locator("[data-tray-waiting]").is_hidden()


@contextlib.contextmanager
def opened_empty(browser, url, mutate):
    """Like `opened`, for a day with no key in the tray to wait for."""

    class Bare(Opened):
        def __init__(self):
            w, h = SCREENS["phone"]
            self.phone = True
            self.context = browser.new_context(
                viewport={"width": w, "height": h}, service_workers="block", has_touch=True, is_mobile=True
            )
            self.page = self.context.new_page()
            self.page.set_default_timeout(10000)
            self.errors = []
            self.page.on("pageerror", lambda e: self.errors.append(str(e)))
            self.posts = []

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
            self.page.wait_for_selector("[data-tray]")

    o = Bare()
    try:
        yield o
        assert not o.errors, o.errors
    finally:
        o.close()


# ---------------------------------------------------------------- 3. the Why line
def test_a_reason_the_square_does_not_own_is_said_as_its_pillars(browser, url):
    with opened(browser, url, "phone", unchanged) as o:
        said = o.page.evaluate(
            """async () => {
              const m = await import("/static/js/why_column.js");
              const path = [{ to: "p", title: "Health", reason: "" }, { to: "c", title: "Main", reason: "So I can run with my kids" }];
              return [m.reasonWords({}, path), m.reasonWords({}, [{ to: "p", title: "Health", reason: "Own words" }]), m.reasonWords({}, [{ to: "p", reason: "" }])];
            }"""
        )
        assert said == ["For Health: So I can run with my kids", "Own words", "No reason written yet."]


def test_with_no_square_next_no_reason_shows(browser, url):
    with opened_empty(browser, url, nothing_ready) as o:
        assert o.page.locator("[data-why-column]").count() == 0
        assert (
            o.page.locator("[data-why-line]").is_hidden()
            or o.page.locator("[data-why-line]").inner_text().strip() == ""
        )
        assert "No reason written yet" not in o.page.inner_text("body")


# ---------------------------------------------------------------- 4. the legend
def only_goals_and_steps(day):
    gone = {n["node_id"] for n in day["nodes"] if n["type"] in ("habit", "quest", "milestone")}
    for c in day["cells"]:
        if c["node_id"] in gone:
            c["node_id"] = None
    day["nodes"] = [n for n in day["nodes"] if n["node_id"] not in gone]


def test_the_legend_lists_only_the_kinds_on_the_grid_and_the_rest_arrive_later(browser, url):
    with opened_empty(browser, url, only_goals_and_steps) as o:
        words = o.page.locator("[data-legend]").inner_text()
        assert "Your main goal" in words and "A pillar" in words and "Once, a few minutes" in words
        for gone in ("Repeats", "Steps to one result", "A finish line with a date", "Rests today"):
            assert gone not in words
    with opened(browser, url, "phone", unchanged) as o:
        words = o.page.locator("[data-legend]").inner_text()
        for here in ("Repeats", "Steps to one result", "A finish line with a date", "Once, a few minutes"):
            assert here in words


# ---------------------------------------------------------------- 5. a Milestone's date
def test_a_milestones_date_is_at_the_top_of_its_sheet_and_on_its_tile(browser, url):
    with opened(browser, url, "phone", unchanged) as o:
        found = None
        for pillar in ("g-meals", "g-pantry", "g-health", "g-guests", "g-kitchen"):
            cell = o.page.locator(f'.board [role="gridcell"][data-node="{pillar}"]').first
            o.tap(cell)
            o.page.wait_for_selector('[data-view="block"]')
            tile = o.page.locator('[data-view="block"] .tile[data-node="m-cook-three"]')
            if tile.count():
                found = tile
                break
            o.tap(o.page.locator('[data-action="overview"]'))
            o.page.wait_for_selector('.board[data-view="overview"]:not([hidden])')
        assert found is not None, "no pillar's 3x3 holds the milestone"
        assert re.fullmatch(
            r"By 20 Dec( 2026)?", found.locator(".by").inner_text().strip()
        )  # the tile's date is short and on a line of its own; the sheet below says it in full
        o.tap(o.page.locator('[data-action="overview"]'))
        o.page.wait_for_selector('.board[data-view="overview"]:not([hidden])')
        o.tap(o.page.locator('.board [role="gridcell"][data-node="m-cook-three"]').first)
        o.page.wait_for_selector(".panel")
        assert o.page.locator(".panel [data-by]").inner_text().strip() == "By Dec 20, 2026"


# ---------------------------------------------------------------- 6. a Step open on a second day
def aged_step(day):
    node_of(day, CLEAN).update(aged=True, due_date="2026-12-03", suggested_next=True)
    node_of(day, SUPPER)["suggested_next"] = False
    node_of(day, PREP)["suggested_next"] = False


def test_an_aged_step_says_nothing_of_time_and_offers_no_another_day(browser, url):
    with opened(browser, url, "phone", aged_step) as o:
        text = o.page.inner_text("[data-tray]")
        assert "Another day" not in text and "Smaller" not in text
        assert not any(w in text.lower() for w in ("late", "missed", "overdue", "days ago"))
        assert o.page.locator("[data-tray-aged]").count() == 0


def test_a_step_that_is_not_aged_has_no_choices_under_it(browser, url):
    with opened(browser, url, "phone", unchanged) as o:
        assert o.page.locator("[data-tray-aged]").count() == 0
