"""Excellence brief 1, the page half of Part A: question 6.8, the worst-day list, is asked inside the routine (after 6.5b, before 6.9) as tiles of THIS goal's Habits from 6.1.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q -o "pythonpath=tests/service tests/browser tests" tests/browser/test_worst_day_in_routine_page.py

DOM contract the builder implements (derived; the served sessions name the question, not the hooks):
  * In the part `routine`, after 6.5b of the last Habit and before 6.9, the screen `#setup [data-question="6.8"]` shows ONE tile per Habit this goal chose at 6.1, named by its
    title (a button, `aria-pressed` false until ticked, a second tap unticks, at least 44 px high), then the tile `None`, the key `Not yet known` and one free line (an input).
    A Habit that 6.1 did not choose, and a Habit of another goal, is not a tile. The Habits do not exist yet at that point: the tiles come from the 6.1 answer.
  * A tick saves, as the other routine answers do, the draft `<goal id>|6.8|0` with the value `{ticked: [handle...], note}`: a 6.1 entry that was a numbered item has the handle
    `draft:<goal id>|5.1|<n>` (the one 6.3 uses); a 6.1 entry that was a typed title at place p has `new:6.1.<p>`. `None` saves `{ticked: [], note: null}`.
  * Keep adds the ticked Habits to `settings.worst_day` (by their new Habit ids) and keeps the last note in `settings.worst_day_note`.
"""

import pytest
from support_keepv2 import goal_by
from support_setup_app import (
    BROWSER,
    KEEP_BUTTON,
    NEXT,
    NOT_YET,
    draft,
    eventually,
    question_text,
    settings_of,
    squash,
)
from support_setup_app import (
    pages as pages,
)
from support_setup_app import (
    service as service,
)
from test_setup_sitting_c2_app import (
    HULL_HANDLE,
    NOTE,
    S69,
    SHED,
    SUNDAYS,
    no_console_errors,
    open_part,
    tile,
    type_into,
)

pytest_plugins = ["support_setup_app"]  # the fixtures `service` and `pages`
pytestmark = [pytest.mark.browser, BROWSER]


def tiles_of(p):
    """Every key of the 6.8 tile group, by its text."""
    group = p.q("6.8").locator('[role="group"] button')
    return [squash(group.nth(i).inner_text()) for i in range(group.count())]


def at_6_8(service, pages):
    url, store, (_, sitting) = service(S69)
    hull = sitting.ids[HULL_HANDLE]
    p = pages(url)
    open_part(p, "routine")
    p.expect(p.q("6.8")).to_be_visible()
    return url, store, hull, p


def keep_the_part(p, store, hull):
    """From 6.8 on: Next to 6.9, Sunday, Next to the Keep screen, Keep."""
    p.tap(p.button(NEXT))
    p.expect(p.q("6.9")).to_be_visible()
    p.tap(p.q("6.9").get_by_role("button", name="Sunday", exact=True))
    p.tap(p.button(NEXT))
    p.expect(p.page.locator("#keep")).to_be_visible()
    p.tap(p.button(KEEP_BUTTON))
    assert eventually(lambda: f"routine:{hull}" in [str(k) for k in settings_of(store)["setup_kept"]])


# ---------------------------------------------------------------- the screen
def test_the_routine_asks_6_8_after_6_5b_as_one_tile_per_habit_this_goal_chose_and_no_other(service, pages):
    url, _store, hull, p = at_6_8(service, pages)
    assert p.shown.count() == 1, "one question per screen"
    assert question_text(url, "routine", "6.8", scope=hull) in squash(p.q("6.8").inner_text())
    for habit in (SHED, SUNDAYS):  # the must-allow: both chosen Habits are tiles, named by title, unticked, big enough
        t = tile(p, "6.8", habit)
        p.expect(t).to_have_count(1)
        p.expect(t).to_have_attribute("aria-pressed", "false")
        assert t.bounding_box()["height"] >= 44, habit
    # the must-refuse: nothing else is a tile (not an item 6.1 left out, not the Weekly review Habit that 6.9 makes, not another goal's Habit)
    assert len(tiles_of(p)) == 3, tiles_of(p)
    assert tiles_of(p)[-1] == "None", tiles_of(p)
    assert p.button("None", p.q("6.8")).count() == 1 and p.button(NOT_YET, p.q("6.8")).count() == 1
    assert p.field(p.q("6.8")).count() == 1, "one line of free text"
    assert p.page.locator('#setup [data-question="6.9"]:visible').count() == 0, "6.9 comes after 6.8, not before"
    no_console_errors(p)


def test_a_tap_ticks_and_a_second_tap_unticks_and_the_draft_holds_the_handle_6_3_uses(service, pages):
    _url, store, hull, p = at_6_8(service, pages)
    shed, sundays = tile(p, "6.8", SHED), tile(p, "6.8", SUNDAYS)
    p.tap(shed)
    p.expect(shed).to_have_attribute("aria-pressed", "true")
    p.expect(sundays).to_have_attribute("aria-pressed", "false")  # the refusal beside it: one tap ticks one tile
    held = eventually(lambda: (d := draft(store, f"{hull}|6.8|0")) and d["value"].get("ticked") and d)
    assert held and held["value"]["ticked"] == [f"draft:{hull}|5.1|3"], held
    p.tap(shed)
    p.expect(shed).to_have_attribute("aria-pressed", "false")
    assert eventually(lambda: (d := draft(store, f"{hull}|6.8|0")) and d["value"].get("ticked") == [] and d)
    p.tap(shed)
    p.tap(sundays)
    held = eventually(lambda: (d := draft(store, f"{hull}|6.8|0")) and len(d["value"].get("ticked") or []) == 2 and d)
    assert held and held["value"]["ticked"] == [f"draft:{hull}|5.1|3", f"draft:{hull}|5.1|4"], held
    no_console_errors(p)


def test_none_clears_the_ticks_and_saves_an_empty_list_and_the_note_is_saved_as_typed(service, pages):
    _url, store, hull, p = at_6_8(service, pages)
    shed = tile(p, "6.8", SHED)
    p.tap(shed)
    p.expect(shed).to_have_attribute("aria-pressed", "true")
    p.tap(p.button("None", p.q("6.8")))
    p.expect(shed).to_have_attribute("aria-pressed", "false")
    assert eventually(lambda: (d := draft(store, f"{hull}|6.8|0")) and d["value"].get("ticked") == [] and d)
    p.tap(shed)
    type_into(p, "6.8", NOTE)
    held = eventually(lambda: (d := draft(store, f"{hull}|6.8|0")) and d["value"].get("note") == NOTE and d)
    assert held and held["value"]["ticked"] == [f"draft:{hull}|5.1|3"], held
    no_console_errors(p)


def test_not_yet_known_is_accepted_and_the_part_goes_on_to_6_9(service, pages):
    _url, store, hull, p = at_6_8(service, pages)
    p.tap(p.button(NOT_YET, p.q("6.8")))
    p.expect(p.button(NOT_YET, p.q("6.8"))).to_have_attribute("aria-pressed", "true")
    p.tap(p.button(NEXT))
    p.expect(p.q("6.9")).to_be_visible()  # the must-allow beside the next test, where nothing is answered
    assert eventually(lambda: (d := draft(store, f"{hull}|6.8|0")) and d["value"] == {"not_yet_known": True})
    no_console_errors(p)


def test_nothing_answered_does_not_go_on_beside_a_tick_that_does(service, pages):
    _url, store, hull, p = at_6_8(service, pages)
    p.tap(p.button(NEXT))
    p.expect(p.q("6.8")).to_be_visible()  # refused: the same question
    assert not draft(store, f"{hull}|6.8|0"), "the refused empty answer saved nothing"
    p.tap(tile(p, "6.8", SHED))
    p.tap(p.button(NEXT))
    p.expect(p.q("6.9")).to_be_visible()
    no_console_errors(p)


def test_one_question_per_screen_keys_44_high_and_no_sideways_scroll_at_390(service, pages):
    _url, _store, _hull, p = at_6_8(service, pages)
    keys = p.page.locator("#setup button:visible").evaluate_all(
        "(els) => els.map(e => ({name: e.innerText.trim(), h: e.getBoundingClientRect().height}))"
    )
    assert keys and all(k["h"] >= 44 for k in keys), keys
    assert p.page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    no_console_errors(p)


# ---------------------------------------------------------------- Keep
def test_keep_adds_the_ticked_habit_to_the_worst_day_list_and_keeps_the_note_and_not_the_unticked_one(service, pages):
    _url, store, hull, p = at_6_8(service, pages)
    p.tap(tile(p, "6.8", SHED))
    type_into(p, "6.8", NOTE)
    assert eventually(lambda: (d := draft(store, f"{hull}|6.8|0")) and d["value"].get("note") == NOTE and d)
    keep_the_part(p, store, hull)
    shed = goal_by(store, SHED, "Habit")["id"]
    sundays = goal_by(store, SUNDAYS, "Habit")["id"]
    got = settings_of(store)
    assert list(got["worst_day"]) == [shed], got
    assert sundays not in list(got["worst_day"])
    assert got["worst_day_note"] == NOTE, got
    no_console_errors(p)


def test_keep_with_none_adds_nothing_beside_the_tick_that_adds_one(service, pages):
    _url, store, hull, p = at_6_8(service, pages)
    p.tap(p.button("None", p.q("6.8")))
    assert eventually(lambda: (d := draft(store, f"{hull}|6.8|0")) and d["value"].get("ticked") == [] and d)
    keep_the_part(p, store, hull)
    shed = goal_by(store, SHED, "Habit")["id"]
    assert shed not in list(settings_of(store).get("worst_day") or [])
    no_console_errors(p)
