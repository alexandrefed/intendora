"""Step 15e: after two quiet days a low-capacity day is offered, and he can choose one any day (Story 10.5; experience/04-daily-use.md "After two quiet days"; EXPERIENCE.md Flow C and the menu
row `Low-capacity day`). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_low_capacity.py

Spec wording tested (Story 10.5): "yesterday and the day before each had a summed target above 0 and no effective `done` ... and the worst-day list is not empty, when the app opens, then an unobtrusive banner
reads `Two quiet days. Would a low-capacity day suit today?` with the obstacle plans under it as `You planned: When ___, I will ___.`, and the page calls `note_shown(low_capacity_suggestion)` so it is offered
once that day"; "the suggestion accepted ... one `low_capacity` event is recorded, only the live worst-day Habits scheduled today are active, each with a target of 1 at its minimum, everything else rests flush
with no mark, the banner shows `worst_day_note` in the person's words, and `Restore full day` is shown"; "`Restore full day` ... an `undone` event restores the full day"; "an empty worst-day list, when
`Low-capacity day` is chosen from the menu, then it is accepted and the banner says `Your worst-day list is empty. Add Habits to it in Settings.`; and no suggestion is ever made while the list is empty";
"the suggestion declined ... nothing changes and nothing is marked". The story's last line (one quiet day instead of two if built before 10 Dec) is left open: the tests pin the question sentence, not the
word `Two`, and refuse a suggestion only where no quiet day precedes today.

The service side is used as it is: POST /api/ops/set_low_capacity {on, idempotency_key}; POST /api/ops/note_shown {what: "low_capacity_suggestion", idempotency_key}; POST /api/ops/reverse_event;
the day's header (`low_capacity_suggested`, `low_capacity`, `obstacle_plans`) and each square's `target`.

DOM contract the builder implements (derived; the spec names the words, not the hooks):
  * The suggestion is `[data-banner="low-capacity-suggestion"]` (role region, named `Low-capacity day`), in the page flow BEFORE `.board` (it covers no square; the squares keep their cells), holding the
    sentence `...Would a low-capacity day suit today?`, then each obstacle plan as its own line `You planned: When <when>, I will <i_will>.` after the sentence, and two keys at least 44 px high:
    `button[data-action="accept-low-capacity"]` and `button[data-action="decline-low-capacity"]`.
  * When it is painted the page sends ONE `note_shown` with exactly `{what: "low_capacity_suggestion", idempotency_key}`; no other request is a write on load. On a second opening that day (another device)
    there is no banner and no write.
  * Accept sends ONE `set_low_capacity` with `{on: true, idempotency_key}`. The banner becomes `[data-banner="low-capacity-day"]`: the person's `worst_day_note` (or, with an empty list, `Your worst-day
    list is empty. Add Habits to it in Settings.`) and `button[data-action="restore-full-day"]` reading `Restore full day`. Squares that rest carry no `[data-mark]`.
  * Restore sends ONE `reverse_event` for the `low_capacity` event; the banner goes and the squares are as before.
  * Decline sends nothing, closes the banner and changes nothing; it does not come back that day.
  * The menu has `[data-item="low-capacity"]` (`Low-capacity day`); choosing it on any day sends the same ONE `set_low_capacity` (no suggestion needed).
  * No sideways scroll; the banner never covers a square.
"""

from datetime import datetime

import pytest
from support_page_steps import (
    BROWSER,
    OBSTACLES,
    PHONE,
    TZ,
    VIEWPORTS,
    Page,
    node_state,
    record,
    service,
    tall_enough,
)

pytestmark = [pytest.mark.browser, BROWSER]

SUGGEST = '[data-banner="low-capacity-suggestion"]'
ACTIVE = '[data-banner="low-capacity-day"]'
QUESTION = "Would a low-capacity day suit today?"
NOTE = "Toast and fruit still count as supper."
EMPTY = "Your worst-day list is empty. Add Habits to it in Settings."
WORST, OTHER = "h-cook-supper", "h-prep"


def empty_list(store):
    store.query("MATCH (s:Settings {key:'settings'}) SET s.worst_day = [] RETURN s.key AS k")


def done_yesterday(store):
    record(store, "h-cook-supper", now=datetime(2026, 12, 6, 10, 0, tzinfo=TZ), key="yesterday-1")


def suggestion_notes(p):
    """The note the suggestion's own painting sends (`what: low_capacity_suggestion`); the morning strip notes itself too (15a), so a bare count of `note_shown` is two."""
    return [r for r in p.posts("note_shown") if p.body_of(r).get("what") == "low_capacity_suggestion"]


def low_events(store):
    return store.query(
        "MATCH (e:Event {kind:'low_capacity'}) RETURN e.id AS id, e.actor AS actor, e.via AS via ORDER BY e.seq"
    )


def marks_of(p, node_id):
    return p.page.locator(f'.board [data-node="{node_id}"] [data-mark]').count()


# ---------------------------------------------------------------- the suggestion
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_after_two_quiet_days_a_banner_asks_once_with_the_obstacle_plans_under_it_and_covers_no_square(
    browser, viewport
):
    with service() as svc:
        p = Page(browser, svc.url, viewport)
        try:
            assert p.poll(lambda: p.page.locator(SUGGEST).count() == 1), "no suggestion after two quiet days"
            banner = p.page.locator(SUGGEST)
            assert banner.get_attribute("role") == "region"
            text = p.visible_text(SUGGEST)
            assert QUESTION in text, text
            order = [text.index(plan) for plan in OBSTACLES]
            assert all(i > text.index(QUESTION) for i in order), "the obstacle plans come under the question"
            assert order == sorted(order)
            for key in ("accept-low-capacity", "decline-low-capacity"):
                button = banner.locator(f'button[data-action="{key}"]')
                assert button.count() == 1 and tall_enough(button.bounding_box()), key
            lb, bb = p.box(SUGGEST), p.box(".board")
            assert lb["y"] + lb["height"] <= bb["y"] + 1, "the banner is not above the board"
            assert p.page.evaluate(
                "() => !!(document.querySelector('[data-banner=\"low-capacity-suggestion\"]').compareDocumentPosition(document.querySelector('.board')) & Node.DOCUMENT_POSITION_FOLLOWING)"
            )
            assert p.poll(lambda: len(suggestion_notes(p)) == 1)
            p.settle()
            assert p.writes() == [], "something besides the notes was sent on load"
            sent = p.body_of(suggestion_notes(p)[0])
            assert set(sent) == {"what", "idempotency_key"} and sent["what"] == "low_capacity_suggestion", sent
            assert p.no_sideways_scroll() and p.errors == []
            assert (
                p.page.locator('[role="dialog"]').count() == 0
                or not p.page.locator('[role="dialog"]').first.is_visible()
            )
        finally:
            p.close()


def test_a_second_opening_the_same_day_makes_no_suggestion_and_sends_nothing(browser):
    with service() as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            assert p.poll(lambda: len(suggestion_notes(p)) == 1)
            p.reload()
            p.settle()
            assert p.page.locator(SUGGEST).count() == 0, "the suggestion came back the same day"
            assert p.writes() == []
        finally:
            p.close()


def test_a_day_with_a_done_yesterday_makes_no_suggestion_beside_the_quiet_one_that_does(browser):
    with service(seed=done_yesterday) as busy:
        p = Page(browser, busy.url, PHONE)
        try:
            p.settle()
            assert p.page.locator(SUGGEST).count() == 0 and p.writes() == []
        finally:
            p.close()
    with service() as quiet:
        q = Page(browser, quiet.url, PHONE)
        try:
            assert q.poll(lambda: q.page.locator(SUGGEST).count() == 1)
        finally:
            q.close()


def test_with_an_empty_worst_day_list_no_suggestion_is_ever_made(browser):
    with service(seed=empty_list) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            p.settle()
            assert p.page.locator(SUGGEST).count() == 0 and p.writes() == []
        finally:
            p.close()


def test_declining_changes_nothing_marks_nothing_and_does_not_come_back(browser):
    with service() as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            p.need(SUGGEST)
            p.hit(f'{SUGGEST} button[data-action="decline-low-capacity"]')
            assert p.poll(lambda: p.page.locator(SUGGEST).count() == 0)
            p.settle()
            assert p.writes() == [] and len(suggestion_notes(p)) == 1, "declining sent something"
            assert low_events(svc.store) == []
            assert node_state(p.day(), OTHER)["target"] == 2, "the day changed"
            p.reload()
            assert p.page.locator(SUGGEST).count() == 0
        finally:
            p.close()


# ---------------------------------------------------------------- accepting, and restoring the full day
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_accepting_records_one_event_keeps_only_the_worst_day_habit_active_and_shows_the_note_and_restore(
    browser, viewport
):
    with service() as svc:
        p = Page(browser, svc.url, viewport)
        try:
            p.need(SUGGEST)
            assert marks_of(p, OTHER) > 0, "the resting square must carry its marks before, or `no mark` proves nothing"
            before = node_state(p.day(), OTHER)
            assert before["target"] == 2
            answer = p.hit_and_wait_for(f'{SUGGEST} button[data-action="accept-low-capacity"]', "set_low_capacity")
            assert answer["ok"] is True, answer
            p.settle()
            sent = p.body_of(p.posts("set_low_capacity")[0])
            assert set(sent) == {"on", "idempotency_key"} and sent["on"] is True and sent["idempotency_key"], sent
            assert len(p.posts("set_low_capacity")) == 1
            events = low_events(svc.store)
            assert [(e["actor"], e["via"]) for e in events] == [("person", "web")]
            day = p.day()
            assert node_state(day, WORST)["target"] == 1 and node_state(day, WORST)["state"] == "active"
            assert node_state(day, OTHER)["target"] == 0 and node_state(day, OTHER)["state"] == "resting"
            assert marks_of(p, OTHER) == 0, "a resting square keeps no mark"
            assert p.page.locator(SUGGEST).count() == 0
            banner = p.page.locator(ACTIVE)
            assert banner.count() == 1 and NOTE in p.visible_text(ACTIVE)
            restore = banner.locator('button[data-action="restore-full-day"]')
            assert (
                restore.count() == 1
                and restore.inner_text().strip() == "Restore full day"
                and tall_enough(restore.bounding_box())
            )
            assert p.board_same() and p.errors == []
            if p.phone:
                assert p.no_sideways_scroll()
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_restore_full_day_undoes_the_event_and_the_squares_come_back(browser, viewport):
    with service() as svc:
        p = Page(browser, svc.url, viewport)
        try:
            p.need(SUGGEST)
            p.hit_and_wait_for(f'{SUGGEST} button[data-action="accept-low-capacity"]', "set_low_capacity")
            p.need(ACTIVE)
            (event,) = low_events(svc.store)
            answer = p.hit_and_wait_for(f'{ACTIVE} button[data-action="restore-full-day"]', "reverse_event")
            assert answer["ok"] is True, answer
            p.settle()
            assert p.body_of(p.posts("reverse_event")[0])["event_id"] == event["id"]
            assert p.poll(lambda: p.page.locator(ACTIVE).count() == 0)
            assert (
                svc.store.query(
                    "MATCH (u:Event {kind:'undone'})-[:REVERSES]->(e:Event {id:$id}) RETURN count(u) AS n",
                    {"id": event["id"]},
                )[0]["n"]
                == 1
            )
            day = p.day()
            assert node_state(day, OTHER)["target"] == 2 and node_state(day, OTHER)["state"] == "active"
            assert marks_of(p, OTHER) > 0
            assert p.page.locator(SUGGEST).count() == 0, "the suggestion came back after the restore"
            assert p.board_same() and p.errors == []
        finally:
            p.close()


# ---------------------------------------------------------------- from the menu, any day
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_menu_row_sets_a_low_capacity_day_with_no_suggestion_needed(browser, viewport):
    with service(seed=done_yesterday) as svc:  # no quiet days: nothing is suggested, the row is still there
        p = Page(browser, svc.url, viewport)
        try:
            p.settle()
            assert p.page.locator(SUGGEST).count() == 0
            p.open_menu()
            row = p.page.locator('#main-menu [data-item="low-capacity"]')
            assert row.count() == 1 and "Low-capacity day" in row.inner_text()
            p.page.keyboard.press("Escape")
            p.choose("low-capacity")
            assert p.poll(lambda: bool(p.posts("set_low_capacity"))), "choosing the row sent nothing"
            assert len(p.posts("set_low_capacity")) == 1 and p.body_of(p.posts("set_low_capacity")[0])["on"] is True
            assert p.poll(lambda: p.page.locator(ACTIVE).count() == 1)
            assert len(low_events(svc.store)) == 1
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_menu_row_says_it_is_on_while_the_day_is_on_and_not_after_restore(browser, viewport):
    with service(seed=done_yesterday) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            p.settle()
            row = p.page.locator('#main-menu [data-item="low-capacity"]')
            p.open_menu()
            assert "On" not in row.inner_text().split(), row.inner_text()
            p.page.keyboard.press("Escape")
            p.choose("low-capacity")
            assert p.poll(lambda: p.page.locator(ACTIVE).count() == 1)
            p.open_menu()
            assert "On" in row.inner_text().split(), row.inner_text()
            p.page.keyboard.press("Escape")
            p.page.locator(f'{ACTIVE} button[data-action="restore-full-day"]').click()
            assert p.poll(lambda: p.page.locator(ACTIVE).count() == 0)
            p.open_menu()
            assert "On" not in row.inner_text().split(), row.inner_text()
        finally:
            p.close()


def test_with_an_empty_worst_day_list_the_menu_row_is_accepted_and_the_banner_says_the_list_is_empty(browser):
    with service(seed=empty_list) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            p.choose("low-capacity")
            assert p.poll(lambda: p.page.locator(ACTIVE).count() == 1)
            assert EMPTY in p.visible_text(ACTIVE)
            assert len(low_events(svc.store)) == 1, "the day is still marked"
            assert p.page.locator(f'{ACTIVE} button[data-action="restore-full-day"]').count() == 1
        finally:
            p.close()
