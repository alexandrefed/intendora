"""A pause after a reached Goal or Milestone: the page half (excellence brief 4). BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q -p no:cacheprovider tests/browser/test_pause_after_reached_page.py

Source: the excellence method briefs of 29 Nov, Brief 4; the server half is `save_pause` (tests/service/test_pause_after_reached.py).
The grid and the helpers are the confirmation sheet's (`tests/support_confirm_sheet.py`, `tests/browser/test_confirm_sheet.py`); the day is
Monday 2026-12-07. The WORDS block below holds every draft word of the brief: the owner may veto them, and a changed word is changed in this
one block and in the page.

HOW THE PAUSE FITS WITH WHAT THE SHEET DOES TODAY (read from `features/50-confirm.js`, not guessed)
  * There is no `Recorded. Undo` notice for a confirmation. After `Yes, achieved` the sheet's own body is replaced by the receipt
    `[data-part="receipt"]` (the word `Achieved`, the date, `In its place: <successor>`, the keys `History` and `Undo`), and `Undo` stays live for
    10 seconds. The receipt is the place of the pause: it is added INSIDE the receipt's sheet, below the receipt, so the person sees what was
    recorded and then the minute with it. The successor takes its place on the grid when the answer arrives, as today (the grid is patched
    before the receipt shows); "when the sheet closes" in the brief means the pause does not delay it: the pause is shown with the successor
    already in place. Nothing in the pause changes `Undo`: it stays beside the pause, live for its window, and sends the same one `reopen`.
  * Focus returns, when the sheet closes, to the grid cell that opened the panel (pinned today by `test_esc_closes_the_sheet...`). The pause
    keeps that: `Done` and Escape return focus to that same cell.
  * `History` on the receipt closes the sheet and opens the node's History (`open-history`). That is the person leaving; it is not pinned here
    whether lines typed and not yet kept are saved by it (an open question put to the orchestrator).

THE DOM CONTRACT (derived; the tests rely on exactly these)
  * After `Yes, achieved` on a Milestone or on a Goal that is not the centre goal, the sheet `[role="dialog"][data-sheet="confirm"]` holds, besides
    the receipt, `[data-part="pause"]`: the line `Take a minute with it.`, two optional text fields named (accessible label) `What went well?` and
    `What would you do differently next time?` (textarea or input; `data-field="went_well"` and `data-field="differently"`), and one key named
    `Done`, at least 44 px tall and wide. No key named `Skip` and no `data-key="primary"` other than what the receipt already had.
  * Nothing of the pause is on the sheet before `Yes, achieved` is answered, nor on a refused confirmation.
  * `Done` with both fields empty (or only spaces) sends NO request at all (the chosen answer to the brief's "no write, or one answering
    saved:false": no write), records no event, closes the sheet. `Done` or Escape with at least one line written sends exactly one
    `POST /api/ops/save_pause` with `{node_id: <the reached node>, went_well, differently, idempotency_key}` (a line left empty is "" or
    absent) and closes the sheet. Escape closes like `Done`: a written line is kept, an empty pause writes nothing.
  * History then lists `You wrote a pause after reaching <title>.` as one row of that node, dated the day of the sheet (2026-12-07).
  * The grid's painted squares, the day's counts and the reflections the weekly review reads are the same with and without a written pause.
  * Centre goal (`g-kitchen`): after `Yes, achieved` the page does NOT show the pause sheet's minute as a gate and does not open Session 1. It shows
    the goal's whole path, `[data-view="history"]` for that node with every row of `GET /api/history?node_id=g-kitchen`, and a key named
    `Start the next goal when you are ready` inside that view. Pressing it shows Session 1: `#setup` with the first question of the part `centre`
    (`[data-question="<id>"]`, id read from the served script). Closing the view (its `Close` key or Escape) leaves no setup on the page.
    (Whether the pause is shown to the centre goal before the path page is the builder's choice: `reach_the_path` handles the pause sheet if it
    shows, and the tests never require it for the centre goal.)
"""

import json
import os
import re

import pytest
from support_polling import poll_until, poll_value
from test_confirm_sheet import RECEIPT, SHEET
from test_confirm_sheet import Page as ConfirmPage

from conftest import mod  # noqa: F401  (keeps the rootdir on the path the same way the other browser tests do)
from support_confirm_sheet import TODAY, get_json, serve_9d

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

# ---------------------------------------------------------------- the draft words: the owner may veto them; change them here only
WORDS = {
    "minute": "Take a minute with it.",
    "went_well": "What went well?",
    "differently": "What would you do differently next time?",
    "done": "Done",
    "skip": "Skip",
    "next_goal": "Start the next goal when you are ready",
    "history_line": "You wrote a pause after reaching {title}.",
}
WENT_WELL = "I cooked for people I like and nobody went home hungry."
DIFFERENTLY = "I would start the sauce an hour earlier."

PAUSE = SHEET + ' [data-part="pause"]'
HISTORY = '[data-view="history"]'
HISTORY_ROWS = HISTORY + " [data-history-event]"
MILESTONE, MILESTONE_TITLE, MILESTONE_NEXT = "m-dinner-party", "First dinner for four", "m-dinner-party-2"
GOAL, GOAL_TITLE, GOAL_NEXT = "g-sauce", "Mother sauces", "g-sauce-next"
CENTRE = "g-kitchen"
MORNING_DAYS = ("2026-12-01", "2026-12-07")
STRIP_KEYS = {"seq", "undo_event_id", "ack_event_id", "generated_at"}  # ids and clocks that differ between two stores

LABELS = """() => [...document.querySelectorAll('[data-part="pause"] textarea, [data-part="pause"] input')]
  .map((e) => ({field: e.dataset.field || '', label: (e.labels && e.labels[0] ? e.labels[0].textContent : e.getAttribute('aria-label') || '').trim()}))"""
PAINTED = """() => [...document.querySelectorAll('[role="grid"] [role="gridcell"]')].map((e) => ({
  cell: e.dataset.cell || '', node: e.dataset.node || '', state: e.dataset.state || '', type: e.dataset.type || '',
  label: e.getAttribute('aria-label') || '', bg: getComputedStyle(e).backgroundColor, text: e.textContent.replace(/\\s+/g, ' ').trim() }))"""
BOX = """(sel) => { const e = document.querySelector(sel); if (!e) return null; const r = e.getBoundingClientRect(); return {w: r.width, h: r.height}; }"""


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


class Pause(ConfirmPage):
    """The confirmation page of the 9d tests, which also keeps every request the page makes."""

    def __init__(self, browser, url, viewport):
        self.phone = viewport == "phone"
        self.url = url
        self.requests = []
        self.context = browser.new_context(
            viewport={"width": 390, "height": 844} if self.phone else {"width": 1280, "height": 800},
            has_touch=self.phone,
            is_mobile=self.phone,
        )
        self.page = self.context.new_page()
        self.page.set_default_timeout(3000)
        self.page.on("request", lambda r: self.requests.append(r))
        self.page.goto(url + "/app", wait_until="load")
        self.page.wait_for_selector('[role="gridcell"][data-node]')
        self.page.evaluate("window.__same_page = true")

    def posts(self, op):
        return [r for r in self.requests if r.method == "POST" and r.url.endswith(f"/api/ops/{op}")]

    def confirm(self, node_id):
        """Open the sheet for the node and answer `Yes, achieved`; returns the cell that opened it."""
        cell = self.open_confirm(node_id)
        self.press(self.key("Yes, achieved"))
        self.page.wait_for_selector(RECEIPT, state="visible")
        return cell

    def pause(self):
        return self.page.locator(PAUSE)

    def field(self, name):
        return self.pause().get_by_label(WORDS[name], exact=True)

    def done(self):
        return self.pause().get_by_role("button", name=WORDS["done"], exact=True)

    def closed(self):
        return self.wait(lambda: self.dialogs() == 0)

    def focused_cell(self):
        return self.page.evaluate("document.activeElement && document.activeElement.dataset.cell")

    def painted(self):
        return self.page.evaluate(PAINTED)


@pytest.fixture(params=["phone", "desktop"])
def both(request, browser, url):
    p = Pause(browser, url, request.param)
    yield p
    p.context.close()


def history_of(url, node_id):
    return get_json(url, f"/api/history?node_id={node_id}")["events"]


def pause_rows(url, node_id, title):
    return [e for e in history_of(url, node_id) if e["wording"] == WORDS["history_line"].format(title=title)]


def written(post):
    return post.post_data_json


# ================================================================ 1. the pause shows after Yes, achieved, and only then
@pytest.mark.parametrize("node_id", [MILESTONE, GOAL])
def test_after_yes_achieved_the_sheet_offers_a_minute_two_optional_lines_and_done_and_no_skip(both, node_id):
    """must-allow: a Milestone and a Goal that is not the centre goal. Its must-refuse twin is the first check: before the answer there is no pause."""
    both.open_confirm(node_id)
    assert both.pause().count() == 0, "the pause showed before the person said yes"
    assert WORDS["minute"] not in both.sheet_text()
    both.press(both.key("Yes, achieved"))
    both.page.wait_for_selector(PAUSE, state="visible")
    assert both.pause().count() == 1
    text = both.pause().inner_text()
    assert WORDS["minute"] in text, text
    labels = both.page.evaluate(LABELS)
    assert {(x["field"], x["label"]) for x in labels} == {
        ("went_well", WORDS["went_well"]),
        ("differently", WORDS["differently"]),
    }, labels
    assert both.done().count() == 1
    assert both.sheet.get_by_role("button", name=re.compile(WORDS["skip"], re.I)).count() == 0, "a Skip key is offered"
    assert both.field("went_well").input_value() == "" and both.field("differently").input_value() == ""
    # what the sheet had before stays: the receipt, History and the live Undo
    assert both.sheet.locator('[data-part="receipt"]').count() == 1
    assert both.sheet.get_by_role("button", name="Undo", exact=True).is_enabled()
    assert both.sheet.get_by_role("button", name="History", exact=True).count() >= 1
    assert both.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "the page scrolls sideways"


def test_a_refused_confirmation_shows_no_pause(both):
    """must-refuse beside the allowed twin above: a node confirmed elsewhere first is refused, and a refusal is not a reached node."""
    from support_confirm_sheet import post_op

    both.open_confirm("m-solo")
    assert post_op(both.url, "confirm_achieved", {"node_id": "m-solo", "outcome": "yes"})["ok"] is True
    both.press(both.key("Yes, achieved"))
    assert both.wait(lambda: both.sheet.locator('[role="alert"], [data-part="refusal"]').count() >= 1)
    assert both.pause().count() == 0 and WORDS["minute"] not in both.sheet_text()


def test_not_yet_and_reached_another_way_with_choices_show_no_pause(both):
    """must-refuse: only a confirmation records a reached node. `Not yet` closes the sheet; `Reached another way` asks about open work first."""
    both.open_confirm("m-keep")
    both.press(both.key("Reached another way"))
    both.page.wait_for_selector(SHEET + ' [data-choice="keep"]', state="visible")
    assert both.pause().count() == 0
    both.press(both.sheet.get_by_role("button", name="Back", exact=True))
    both.press(both.key("Not yet"))
    assert both.closed()
    assert both.pause().count() == 0
    assert both.posts("save_pause") == []


@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_every_key_of_the_pause_is_at_least_44_px(browser, url, viewport):
    p = Pause(browser, url, viewport)
    try:
        p.confirm(MILESTONE)
        p.page.wait_for_selector(PAUSE, state="visible")
        box = p.done().bounding_box()
        assert box["height"] >= 44 and box["width"] >= 44, box
        for name in ("Undo", "History"):
            key = p.sheet.get_by_role("button", name=name, exact=True).first.bounding_box()
            assert key["height"] >= 44, (name, key)  # the receipt's own keys keep their size beside the pause
        for field in p.page.locator(PAUSE + " textarea, " + PAUSE + " input").all():
            assert float(field.evaluate("e => parseFloat(getComputedStyle(e).fontSize)")) >= 16, "a phone would zoom"
    finally:
        p.context.close()


# ================================================================ 2. an empty pause records nothing; a written one records one reflection
def test_done_with_both_lines_empty_sends_no_write_records_no_event_and_the_successor_is_in_place(both):
    """must-refuse: nothing is written unless the person writes. Its must-allow twin is the next test."""
    cell = both.confirm(MILESTONE)
    before = len(both.requests)
    both.press(both.done())
    assert both.closed(), "Done did not close the sheet"
    assert both.posts("save_pause") == [], "an empty pause was sent"
    assert pause_rows(both.url, MILESTONE, MILESTONE_TITLE) == []
    assert [r for r in both.requests[before:] if r.method == "POST"] == [], "Done sent a write with nothing written"
    assert both.node_at(cell) == MILESTONE_NEXT, "the successor is not in the place of the reached Milestone"
    assert both.wait(lambda: both.focused_cell() == cell, seconds=6), (
        "focus did not return to the square that opened the sheet"
    )


def test_done_with_only_spaces_is_an_empty_pause(both):
    both.confirm(MILESTONE)
    both.field("went_well").fill("   ")
    both.field("differently").fill("\t  ")
    both.press(both.done())
    assert both.closed()
    assert both.posts("save_pause") == []
    assert pause_rows(both.url, MILESTONE, MILESTONE_TITLE) == []


@pytest.mark.parametrize(
    ("went_well", "differently"),
    [(WENT_WELL, DIFFERENTLY), (WENT_WELL, ""), ("", DIFFERENTLY)],
    ids=["both lines", "only what went well", "only what differently"],
)
def test_done_with_a_written_line_sends_one_save_pause_and_history_shows_it_dated_today(both, went_well, differently):
    """must-allow beside the empty pause: a page that never saves cannot pass."""
    cell = both.confirm(MILESTONE)
    if went_well:
        both.field("went_well").fill(went_well)
    if differently:
        both.field("differently").fill(differently)
    assert both.posts("save_pause") == [], "a pause was sent before Done"
    both.press(both.done())
    assert both.wait(lambda: len(both.posts("save_pause")) == 1), "Done sent no save_pause"
    assert both.closed()
    body = written(both.posts("save_pause")[0])
    assert body["node_id"] == MILESTONE and body.get("idempotency_key"), body
    assert (body.get("went_well") or "") == went_well and (body.get("differently") or "") == differently, body
    assert set(body) <= {"node_id", "went_well", "differently", "idempotency_key"}, body
    rows = poll_value(lambda: pause_rows(both.url, MILESTONE, MILESTONE_TITLE))
    assert len(rows) == 1, rows
    assert rows[0]["day"] == TODAY and rows[0]["node_id"] == MILESTONE, rows[0]
    assert both.node_at(cell) == MILESTONE_NEXT, "the successor is not in place"
    assert both.wait(lambda: both.focused_cell() == cell, seconds=6), (
        "focus did not return to the square that opened the sheet"
    )
    assert len(both.posts("save_pause")) == 1, "more than one pause was sent"
    # the History the person opens shows the line (the receipt's own History key is the same view)
    both.page.evaluate(
        "(id) => document.dispatchEvent(new CustomEvent('open-history', {bubbles: true, detail: {node_id: id}}))",
        MILESTONE,
    )
    both.page.wait_for_selector(HISTORY, state="visible")
    assert both.wait(
        lambda: WORDS["history_line"].format(title=MILESTONE_TITLE) in both.page.locator(HISTORY).inner_text()
    )


def test_a_goal_that_is_not_the_centre_keeps_its_pause_in_the_same_way(both):
    both.confirm(GOAL)
    both.field("differently").fill(DIFFERENTLY)
    both.press(both.done())
    assert both.wait(lambda: len(both.posts("save_pause")) == 1)
    assert written(both.posts("save_pause")[0])["node_id"] == GOAL
    assert len(poll_value(lambda: pause_rows(both.url, GOAL, GOAL_TITLE))) == 1


def test_escape_closes_like_done_a_written_line_is_kept_and_an_empty_pause_writes_nothing(both):
    """must-refuse (empty) beside must-allow (written), on two reached Milestones of the same store."""
    cell = both.confirm("m-solo")
    both.page.keyboard.press("Escape")
    assert both.closed()
    assert both.posts("save_pause") == [], "an empty pause was written by Escape"
    assert both.wait(lambda: both.focused_cell() == cell, seconds=6)
    both.confirm(MILESTONE)
    both.field("went_well").fill(WENT_WELL)
    both.page.keyboard.press("Escape")
    assert both.closed()
    assert both.wait(lambda: len(both.posts("save_pause")) == 1), "Escape lost the written line"
    assert written(both.posts("save_pause")[0])["node_id"] == MILESTONE
    assert len(poll_value(lambda: pause_rows(both.url, MILESTONE, MILESTONE_TITLE))) == 1


def test_undo_stays_live_beside_the_pause_and_a_pause_nobody_wrote_never_follows_it(both):
    """The pause does not take Undo's place or its window: one `reopen`, the Milestone back on its square, no save_pause."""
    cell = both.confirm(MILESTONE)
    assert both.sheet.get_by_role("button", name="Undo", exact=True).is_enabled()
    both.press(both.sheet.get_by_role("button", name="Undo", exact=True))
    assert both.wait(lambda: len(both.posts("reopen")) == 1), "Undo sent no reopen"
    assert both.wait(lambda: both.node_at(cell) == MILESTONE), "the Milestone is not back"
    assert both.posts("save_pause") == []
    assert pause_rows(both.url, MILESTONE, MILESTONE_TITLE) == []


# ================================================================ 3. no square, count or review reads the pause
def day_view(url):
    day = get_json(url, "/api/day")

    def clean(value):
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items() if k not in STRIP_KEYS}
        if isinstance(value, list):
            return [clean(v) for v in value]
        return value

    reflections = [get_json(url, f"/api/reflections?from={MORNING_DAYS[0]}&to={MORNING_DAYS[1]}")]
    return {
        "nodes": clean(day["nodes"]),
        "cells": clean(day["cells"]),
        "header": clean(day["header"]),
        "morning": reflections,
    }


def confirmed_with(browser, served, lines):
    """Confirm the Milestone in a page on `served`, write `lines` into the pause (or none), press Done; what the page painted and the day read."""
    p = Pause(browser, served, "phone")
    try:
        p.confirm(MILESTONE)
        if lines[0]:
            p.field("went_well").fill(lines[0])
            p.field("differently").fill(lines[1])
        p.press(p.done())
        assert p.closed()
        if lines[0]:
            assert p.wait(lambda: len(p.posts("save_pause")) == 1)
            assert poll_value(lambda: pause_rows(served, MILESTONE, MILESTONE_TITLE)), "the written pause was not kept"
        else:
            assert p.posts("save_pause") == []
        return {"painted": p.painted(), "day": day_view(served)}
    finally:
        p.context.close()


def test_squares_counts_and_the_review_read_the_same_with_and_without_a_written_pause(browser, tmp_path):
    """Two stores, the same confirmation; only one of them has a written pause. The painted cells, the day's counts and what the weekly review reads are equal."""
    results = {}
    for name, lines in (("empty", ("", "")), ("written", (WENT_WELL, DIFFERENTLY))):
        with serve_9d(tmp_path / name) as served:
            results[name] = confirmed_with(browser, served, lines)
    assert results["empty"]["painted"] == results["written"]["painted"], "a written pause changed a painted square"
    assert results["empty"]["day"] == results["written"]["day"], (
        json.dumps(results["empty"]["day"])[:300],
        json.dumps(results["written"]["day"])[:300],
    )


# ================================================================ 4. the centre goal: the whole path, and Session 1 only on the key
def first_question_of_centre(url):
    return get_json(url, "/api/setup/script?session=centre")["questions"][0]["id"]


def reach_the_path(p):
    """After confirming the centre goal: wait for the goal's whole path (its History view). If the pause sheet shows first, `Done` is pressed."""
    end = 8.0
    ok = poll_until(lambda: (p.page.evaluate("true"), p.page.locator(HISTORY).count() or p.pause().count())[1], end)
    assert ok, "neither the goal's path nor a pause appeared after confirming the centre goal"
    if not p.page.locator(HISTORY).count():
        p.press(p.done())
    p.page.wait_for_selector(HISTORY, state="visible")
    return p.page.locator(HISTORY)


def setup_shown(p, question):
    return p.page.locator(f'#setup [data-question="{question}"]:visible').count() > 0


def test_confirming_the_centre_goal_shows_its_whole_path_and_the_key_and_does_not_open_session_1(both):
    question = first_question_of_centre(both.url)
    both.open_confirm(CENTRE)
    both.press(both.key("Yes, achieved"))
    view = reach_the_path(both)
    key = view.get_by_role("button", name=WORDS["next_goal"], exact=True)
    assert key.count() == 1, "the key to start the next goal is not on the path page"
    box = key.bounding_box()
    assert box["height"] >= 44, box
    shown = {e["id"] for e in history_of(both.url, CENTRE)}
    rows = both.page.eval_on_selector_all(HISTORY_ROWS, "els => els.map(e => e.dataset.historyEvent)")
    assert shown and set(rows) == shown, "the page does not list the goal's whole history"
    assert both.page.locator("#setup").count() == 0 or not setup_shown(both, question), (
        "Session 1 opened on the confirmation alone"
    )
    assert both.posts("keep_session") == []
    # the key opens Session 1
    both.press(key)
    both.page.wait_for_selector(f'#setup [data-question="{question}"]', state="visible")
    assert setup_shown(both, question)


def test_leaving_the_path_page_without_the_key_opens_nothing(both):
    """must-refuse: Close and Escape open no setup. Its must-allow twin is the key in the test above."""
    question = first_question_of_centre(both.url)
    both.open_confirm(CENTRE)
    both.press(both.key("Yes, achieved"))
    view = reach_the_path(both)
    both.press(view.get_by_role("button", name="Close", exact=True))
    assert both.wait(lambda: both.page.locator(HISTORY).count() == 0)
    assert not setup_shown(both, question)
    assert both.page.locator("#setup [data-question]:visible").count() == 0
    assert both.dialogs() == 0


def test_a_goal_that_is_not_the_centre_has_no_next_goal_key_and_its_history_does_not_open_by_itself(both):
    """must-refuse beside the centre goal's must-allow: no path page, no key, no setup after a related goal or a Milestone."""
    both.confirm(GOAL)
    both.page.wait_for_selector(PAUSE, state="visible")
    assert both.page.locator(HISTORY).count() == 0
    assert both.page.get_by_role("button", name=WORDS["next_goal"], exact=True).count() == 0
    assert both.page.locator("#setup [data-question]:visible").count() == 0
