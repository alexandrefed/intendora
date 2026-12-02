# ruff: noqa: F811  (the fixture `browser` comes from support_page_steps and is used by name)
"""Step 15c: the monthly revision rereads his why and offers again what he left Not yet known (Story 10.3; A-5; AD-21; views-2026-11-24/lists-and-states.html, view "5. Monthly revision"). BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_monthly_revision_page.py

Spec wording tested (Story 10.3): "`Monthly revision` is opened, then it shows the goal, its test of done, the goal's floor and the stretch, and the four answers about why to reread; and a date left `Not yet known` is asked again here";
"the Session 3 questions left `Not yet known` are offered once, then cleared from the list"; Data: "Settings `revisit_at_first_monthly` ... `note_shown(revisit_question)` removes each question offered from the list". The node's check: "the first monthly
revision offers each question in revisit_at_first_monthly once and note_shown removes it". The first Monday of the month is the clock (MONDAY, 7 Dec 2026). The server read the screen needs (the header's `revisit`) is pinned in
tests/service/test_monthly_revisit.py.

DOM contract (derived; the story names the words, not the hooks; it follows 15b2's weekly review):
  * Menu row `[data-item="monthly-revision"]` (`Monthly revision`). Choosing it opens `[data-view="monthly-revision"]` (role region, named `Monthly revision`), ONE `[data-step]` at a time, `button[data-action="next"]`
    and `button[data-action="close"]` on every step (44 px), `button[data-action="finish-review"]` on the last. The first step (`data-step="why"`) holds the centre goal's title, its test of done, its floor and its stretch, and the
    four answers about why in the person's own words (the purposes for me and for others, counted and not).
  * A question left in `revisit_at_first_monthly` is offered as `[data-revisit="<question id>"]` holding the question's own words, `button[data-action="answer"]` (`Answer`) and `button[data-action="not-now"]` (`Not now`), on whichever step
    carries it. When the offer is painted the page sends `note_shown` `{what: "revisit_question", targets: [the ids offered], idempotency_key}`, so the list in Settings empties and a second opening offers nothing.
    `Not now` takes that question off the screen and sends nothing more. With nothing left no `[data-revisit]` shows and no note is sent.
  * Closing writes nothing but that note. No sideways scroll at 390 px.
"""

import json
import pathlib

import pytest
from support_page_steps import (  # noqa: F401
    BROWSER,
    MONDAY,
    PHONE,
    VIEWPORTS,
    Page,
    browser,
    service,
    tall_enough,
)

from conftest import mod  # noqa: F401

pytestmark = [pytest.mark.browser, BROWSER]

SCRIPT = json.loads(
    (pathlib.Path(__file__).resolve().parents[2] / "src" / "intendora" / "content" / "sessions-v2.json").read_text(
        encoding="utf-8"
    )
)
QUESTION = {q["id"]: q for part in SCRIPT["sessions"] for q in part["questions"]}  # the script's own words
VIEW = '[data-view="monthly-revision"]'
STEP = f"{VIEW} [data-step]"
OFFERED = ["1.2", "2.7b"]
CENTRE_WHY = [  # the demo centre's four answers about why, word for word
    "I eat better and spend less.",
    "The quiet of an evening spent cooking.",
    "Guests are fed well.",
    "A table people like to sit at.",
]


def monthly_due(store):
    """The demo's one review Habit becomes the monthly revision (first Monday, 7 December): the server then says a monthly review is due, and the menu lists the row."""
    store.query(
        "MATCH (n:Habit {id:'h-review'}) SET n.role = 'monthly_revision', n.schedule_kind = 'monthly', n.schedule_nth = 1, "
        "n.schedule_weekday = 'monday', n.schedule_weekdays = [] RETURN n.id AS id"
    )


def seeded(store):
    monthly_due(store)
    store.query(
        "MATCH (s:Settings {key: 'settings'}) SET s.revisit_at_first_monthly = $l RETURN s.key AS k", {"l": OFFERED}
    )


def left(store):
    rows = store.query("MATCH (s:Settings {key: 'settings'}) RETURN s.revisit_at_first_monthly AS l")
    return list(rows[0]["l"] or [])


def open_revision(p):
    p.choose("monthly-revision")
    p.need(STEP)


def steps_through(p, limit=10):
    """Press `Next` to the last step, returning the text of every step on the way (the first included)."""
    seen = []
    for _ in range(limit):
        seen.append(p.visible_text(STEP))
        nxt = p.page.locator(f'{VIEW} button[data-action="next"]')
        if nxt.count() == 0:
            return seen
        before = p.page.eval_on_selector(STEP, "e => e.dataset.step")
        p.hit(nxt)
        assert p.poll(lambda b=before: p.page.eval_on_selector(STEP, "e => e.dataset.step") != b), (
            "Next did not move on"
        )
    raise AssertionError("the revision never ended")


def offered_ids(p):
    return p.page.eval_on_selector_all(f"{VIEW} [data-revisit]", "els => els.map(e => e.dataset.revisit)")


def revisit_notes(p):
    return [p.body_of(r) for r in p.posts("note_shown") if p.body_of(r).get("what") == "revisit_question"]


def reach_the_offer(p):
    """Open the revision and press on until the questions left are on the screen (or it ends)."""
    open_revision(p)
    for _ in range(10):
        if offered_ids(p) or p.page.locator(f'{VIEW} button[data-action="next"]').count() == 0:
            return
        p.hit(p.page.locator(f'{VIEW} button[data-action="next"]'))
        p.poll(lambda: p.page.locator(STEP).count() == 1)


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_menu_opens_the_revision_on_the_goal_and_its_why_in_his_own_words(browser, viewport):
    with service(clock=MONDAY, seed=seeded) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            p.open_menu()
            row = p.page.locator('#main-menu [data-item="monthly-revision"]')
            assert row.count() == 1 and "Monthly revision" in row.inner_text()
            p.page.keyboard.press("Escape")
            open_revision(p)
            assert p.page.locator(VIEW).get_attribute("role") == "region"
            assert p.page.locator(STEP).count() == 1 and p.page.eval_on_selector(STEP, "e => e.dataset.step") == "why"
            text = p.visible_text(f'{VIEW} [data-step="why"]')
            for words in (
                "A kitchen I cook in every day",
                "I cooked supper at home on five evenings in the last week of March, and nobody had to remind me.",
                "Three home-cooked suppers a week.",
                "A supper for six friends, cooked start to finish.",
                *CENTRE_WHY,
            ):
                assert words in text, words
            assert tall_enough(p.box(f'{VIEW} button[data-action="next"]')) and tall_enough(
                p.box(f'{VIEW} button[data-action="close"]')
            )
            if p.phone:
                assert p.no_sideways_scroll()
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_each_question_left_is_offered_once_in_its_own_words_and_the_note_empties_the_list(browser, viewport):
    with service(clock=MONDAY, seed=seeded) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            reach_the_offer(p)
            assert sorted(offered_ids(p)) == sorted(OFFERED), offered_ids(p)
            for qid in OFFERED:
                box = p.page.locator(f'{VIEW} [data-revisit="{qid}"]')
                assert QUESTION[qid]["text"] in box.inner_text(), qid
                assert box.locator('button[data-action="answer"]').count() == 1
                assert box.locator('button[data-action="not-now"]').count() == 1
                assert tall_enough(p.box(f'{VIEW} [data-revisit="{qid}"] button[data-action="not-now"]'))
            assert p.poll(lambda: len(revisit_notes(p)) >= 1), "the offer was not noted when it was painted"
            noted = [t for body in revisit_notes(p) for t in body["targets"]]
            assert sorted(noted) == sorted(OFFERED), noted  # each question is noted once
            assert p.poll(lambda: left(svc.store) == []), left(svc.store)
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_not_now_takes_the_question_off_the_screen_sends_nothing_more_and_a_second_opening_offers_nothing(
    browser, viewport
):
    with service(clock=MONDAY, seed=seeded) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            reach_the_offer(p)
            assert sorted(offered_ids(p)) == sorted(OFFERED)
            assert p.poll(lambda: left(svc.store) == [])
            writes_before = len(p.writes()) + len(p.posts("note_shown"))
            p.hit(p.page.locator(f'{VIEW} [data-revisit="1.2"] button[data-action="not-now"]'))
            assert p.poll(lambda: offered_ids(p) == ["2.7b"]), offered_ids(p)
            assert len(p.writes()) + len(p.posts("note_shown")) == writes_before, "Not now sent another write"
            p.hit(p.page.locator(f'{VIEW} button[data-action="close"]'))
            assert p.poll(lambda: p.page.locator(VIEW).count() == 0 or not p.page.locator(VIEW).first.is_visible())
            open_revision(p)  # the second opening: nothing is offered again, and no new note is sent
            for text in steps_through(p):
                assert QUESTION["1.2"]["text"] not in text and QUESTION["2.7b"]["text"] not in text, text
            assert offered_ids(p) == [] and len(revisit_notes(p)) == 1
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_with_nothing_left_not_yet_known_the_revision_offers_nothing_extra_and_sends_no_note(browser, viewport):
    with service(clock=MONDAY, seed=monthly_due) as svc:  # the twin: no list in the Settings
        p = Page(browser, svc.url, viewport)
        try:
            open_revision(p)
            texts = steps_through(p)
            assert offered_ids(p) == [] and not any("Not now" in t for t in texts), texts
            assert revisit_notes(p) == []
            assert left(svc.store) == []
        finally:
            p.close()
