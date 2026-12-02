# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Slice 13c2: Sitting C, part 2, in the `/app` shell: each Habit as a card that fills, the review weekday as seven tiles, the worst-day list.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_sitting_c2_app.py

Story 7.8. Session 6 is three parts of the script, all opened by `Menu` > `Setup questions` > `Do this now` (the `open_part` of 12e):

    `routine`     (one per live goal, the row carries `data-scope`)   6.1, 6.3, 6.4, 6.5a, 6.5b, 6.9
    `quiet-day`   (6.8, the worst-day list)
Questions 6.2, 6.6, 6.7a and 6.7b belong to `routine-after-a-week`; the branch 6.n1 to 6.n3 is the placing of a new Habit. Neither is in the check of
this slice and neither is pinned here (said in the report). Every question text is read from the service, never typed; the Habit titles are the
invented person's Session 5 items (`block_items`, read from the fixture).

The hooks are `support_setup_app.py`'s (one visible `[data-question]` in `#setup`, tiles are buttons with aria-pressed, `Next`, `Not yet known`,
`#keep` with `Keep these answers`). The tester adds, derived because no source gives them:

    a Habit card       `#setup [data-habit-card]`, one per Habit chosen at 6.1, in 6.1's order, holding the Habit's title; the Habit the screen is asking
                       about carries `aria-current="true"`, the others do not. A card fills as its questions are answered: a child `[data-field="minimum"]`
                       (6.3), `[data-field="when_where"]` (6.4), `[data-field="target"]` (6.5a: the time slots in the person's words) and
                       `[data-field="days"]` (6.5b: the weekdays by their English names). A field not answered yet is absent or has no text.
    6.1                every Session 5 item typed repeated is a tile (button, aria-pressed) named by its title; tapping the tiles one after the other puts them in
                       that order (the rank); a field on the screen names a Habit for the first time (saved as `{"title": text}`).
    6.9                seven tiles `Monday` to `Sunday`, one pressed at most; the draft is the choice verbatim (`Sunday`), Keep stores it in lowercase.
    6.8                every Habit is a tile named by its title (aria-pressed, a tap ticks and a second tap unticks), a tile `None`, `Not yet known`, and a
                       field for the line of free text. The draft is `{"ticked": [habit handle, ...], "note": text or null}` (the served answer shape).
    Keep               `#keep` after the last question; a preview (`keep_session` with `dry_run`) is sent before any real Keep; the review Habits' reason
                       `Keeps the plan true to what is happening` is shown there (the part's screen notes).

Must-refuse beside must-allow: `Not yet known` is offered at 6.1 and 6.5b and never at 6.3, 6.4 or 6.5a; an empty 6.3 or 6.4 does not go on beside a typed one
that does; no `#keep` while a question is unanswered beside `#keep` after the last; no real Keep before the person taps it.
"""

import re

import pytest
from support_keepv2 import (  # noqa: E402,I001  (the path is put on sys.path by support_setup_app)
    HULL_SCOPE,
    block_items,
    goal_by,
)
from support_polling import poll_value
from support_setup_app import (
    BROWSER,
    KEEP_BUTTON,
    NEXT,
    NOT_YET,
    REFUSED,
    Sitting,
    all_drafts,
    clean,
    draft,
    entries,
    eventually,
    mod,
    pages,  # noqa: F401
    question_text,
    save_entries,
    service,  # noqa: F401
    settings_of,
    squash,
)

pytestmark = [pytest.mark.browser, BROWSER]

HULL_HANDLE = "new:4.1.1"
ITEMS = block_items(HULL_SCOPE)
SHED, SUNDAYS = ITEMS["3"], ITEMS["4"]  # the two repeated items the person keeps as Habits, in 6.1's order
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
REASON = "Keeps the plan true to what is happening"
NEW_HABIT = "Knot practice at bedtime"
NOTE = "On a really bad day, just open the shed door and say hello to her."


def role_named(p, name):
    page = p.page
    return (
        page.get_by_role("button", name=name, exact=True)
        .or_(page.get_by_role("link", name=name, exact=True))
        .or_(page.get_by_role("menuitem", name=name, exact=True))
    )


def open_part(p, part):
    """Menu, `Setup questions`, then `Do this now` on the part (the row of a part repeated per goal is the first one)."""
    p.tap(p.button("Menu"))
    p.tap(role_named(p, "Setup questions"))
    row = p.page.locator(f'[data-part="{part}"]').first
    p.expect(row).to_be_visible()
    p.tap(p.button("Do this now", row))
    p.expect(p.shown.first).to_be_visible()


def walk_past_6_8(p):
    """The routine asks 6.8 (the worst-day list) after 6.5b and before 6.9; it need not be answered, so the walk takes `None` and goes on."""
    p.expect(p.q("6.8")).to_be_visible()
    p.tap(p.button("None", p.q("6.8")))
    p.tap(p.button(NEXT))


# ---------------------------------------------------------------- stores
def routine_waiting(upto=None, number=None):
    """`build(path)`: the first sitting kept for real up to the hull's block, then the routine's answers saved (as the AI would) up to, not including,
    question `upto` (of Habit `number`, the 5.1 number, when given); `upto=None` saves none. Returns `(store, sitting)`."""

    def build(path):
        sitting = Sitting(path)
        sitting.through(f"block:{HULL_HANDLE}")
        ents = entries("routine", scope=HULL_HANDLE)
        cut = 0
        if upto is not None:
            cut = next(
                i
                for i, e in enumerate(ents)
                if e["id"] == upto and (number is None or str(e["draft_item"]).endswith(f"|5.1|{number}"))
            )
        save_entries(sitting.store, ents[:cut], sitting.ids, sitting.who)
        return sitting.store, sitting

    return build


def routine_kept(path):
    """The hull's routine kept for real: the next part to open is `quiet-day`."""
    sitting = Sitting(path)
    sitting.through(f"routine:{HULL_HANDLE}")
    return sitting.store, sitting


S61 = routine_waiting()
S63 = routine_waiting("6.3", "3")
S64 = routine_waiting("6.4", "3")
S65A = routine_waiting("6.5a", "3")
S65B = routine_waiting("6.5b", "3")
S69 = routine_waiting("6.9")


# ---------------------------------------------------------------- the screen
def card(p, title):
    return p.page.locator("#setup [data-habit-card]").filter(has_text=title)


def field_of(p, title, name):
    return card(p, title).locator(f'[data-field="{name}"]')


def shown_in(p, title, name):
    loc = field_of(p, title, name)
    return squash(loc.first.inner_text()) if loc.count() else ""


def tile(p, qid, name):
    return p.q(qid).get_by_role("button", name=re.compile(re.escape(name)))


def type_into(p, qid, text):
    box = p.field(p.q(qid)).first
    p.saving(lambda: box.fill(text))


def no_console_errors(p):
    other = [e for e in p.console_errors if not REFUSED.match(e)]
    assert other == [], p.console_errors


def real_keeps(p):
    return [w for w in p.writes("keep_session") if not w.get("dry_run")]


def previews(p):
    return [w for w in p.writes("keep_session") if w.get("dry_run")]


def wait_for(p, fn, rounds=50):
    """Poll a list the page's request recorder fills; each round makes a Playwright call so the recorder can run."""
    return poll_value(lambda: (p.page.evaluate("true"), fn())[1], rounds * 0.1, 0.1)


def ranked(value):
    """6.1's saved list as the Habits' titles in order: an item by its 5.1 number, its `draft:` key or its title, or a new title."""
    out = []
    for entry in value:
        if "title" in entry:
            out.append(entry["title"])
            continue
        item = entry["item"]
        if isinstance(item, int) or (isinstance(item, str) and item.isdigit()):
            out.append(ITEMS[str(item)])
        elif isinstance(item, str) and item.startswith("draft:"):
            out.append(ITEMS[item.rsplit("|", 1)[1]])
        else:
            out.append(item)
    return out


# ================================================================ 6.1: the Habits, most important first
def test_6_1_reads_verbatim_and_each_session_5_item_is_a_tile_that_ranks_in_the_order_tapped(service, pages):
    url, store, (_, sitting) = service(S61)
    hull = sitting.ids[HULL_HANDLE]
    p = pages(url)
    open_part(p, "routine")
    text = question_text(url, "routine", "6.1", scope=hull)
    p.expect(p.q("6.1")).to_be_visible()
    assert p.shown.count() == 1
    assert text in squash(p.q("6.1").inner_text()), "the question reads word for word"
    for title in (SHED, SUNDAYS):
        p.expect(tile(p, "6.1", title)).to_have_attribute("aria-pressed", "false")
    p.tap(tile(p, "6.1", SUNDAYS))
    p.tap(tile(p, "6.1", SHED))
    p.expect(tile(p, "6.1", SUNDAYS)).to_have_attribute("aria-pressed", "true")
    p.expect(tile(p, "6.1", SHED)).to_have_attribute("aria-pressed", "true")
    held = eventually(lambda: (d := draft(store, f"{hull}|6.1|0")) and len(d["value"]) == 2 and d)
    assert held and ranked(held["value"]) == [SUNDAYS, SHED], (
        held
    )  # the place in the list is the rank, most important first
    assert p.button(NOT_YET, p.q("6.1")).count() == 1, (
        "6.1 accepts `Not yet known`: the must-allow beside 6.3, 6.4 and 6.5a"
    )
    clean(p)


def test_6_1_a_habit_named_here_for_the_first_time_is_saved_with_that_title_after_the_ranked_ones(service, pages):
    url, store, (_, sitting) = service(S61)
    hull = sitting.ids[HULL_HANDLE]
    p = pages(url)
    open_part(p, "routine")
    p.tap(tile(p, "6.1", SHED))
    type_into(p, "6.1", NEW_HABIT)
    held = eventually(lambda: (d := draft(store, f"{hull}|6.1|0")) and len(d["value"]) == 2 and d)
    assert held and ranked(held["value"]) == [SHED, NEW_HABIT], held
    clean(p)


# ================================================================ each Habit is one card that fills
def test_each_chosen_habit_is_one_card_naming_it_in_the_order_of_6_1_and_the_one_asked_about_is_current(service, pages):
    url, store, (_, sitting) = service(S63)
    p = pages(url)
    open_part(p, "routine")
    p.expect(p.q("6.3")).to_be_visible()
    cards = p.page.locator("#setup [data-habit-card]")
    assert cards.count() == 2, "one card per Habit chosen, not one per question"
    assert SHED in squash(cards.nth(0).inner_text()) and SUNDAYS in squash(cards.nth(1).inner_text())
    p.expect(cards.nth(0)).to_have_attribute("aria-current", "true")
    assert cards.nth(1).get_attribute("aria-current") in (None, "false")
    for title in (SHED, SUNDAYS):
        assert shown_in(p, title, "minimum") == "", "nothing is answered yet: the card is empty"
    clean(p)


def test_answering_6_3_fills_that_habits_card_with_the_minimum_and_no_other_card(service, pages):
    url, store, (_, sitting) = service(S63)
    hull = sitting.ids[HULL_HANDLE]
    p = pages(url)
    open_part(p, "routine")
    p.expect(card(p, SHED)).to_have_attribute("aria-current", "true")
    mine = "Open the shed and do five minutes."
    type_into(p, "6.3", mine)
    got = eventually(
        lambda: [d for k, d in all_drafts(store).items() if k.startswith(f"{hull}|6.3|") and d["value"] == mine]
    )
    assert got, "the minimum is saved as the 6.3 draft of that Habit"
    p.tap(p.button(NEXT))
    p.expect(card(p, SHED).locator('[data-field="minimum"]')).to_have_text(mine)
    assert mine not in shown_in(p, SUNDAYS, "minimum"), "the other Habit's card did not take the words"
    clean(p)


def _fixture_answers():
    ents = {
        (e["id"], str(e["draft_item"])[-1]): e["value"]
        for e in entries("routine", scope=HULL_HANDLE)
        if e["id"] != "6.1"
    }
    return {
        "mins": {SHED: ents[("6.3", "3")], SUNDAYS: ents[("6.3", "4")]},
        "where": {SHED: ents[("6.4", "3")], SUNDAYS: ents[("6.4", "4")]},
        "slots": {SHED: ents[("6.5a", "3")]["time_slots"], SUNDAYS: ents[("6.5a", "4")]["time_slots"]},
    }


@pytest.mark.parametrize(("state", "qid"), [(S64, "6.4"), (S65A, "6.5a"), (S65B, "6.5b"), (S69, "6.9")])
def test_the_cards_hold_what_was_answered_before_the_question_on_screen(service, pages, state, qid):
    """One moment each: after 6.3, 6.4, 6.5a and 6.5b (the answers are the fixture's, read back from the cards)."""
    fx = _fixture_answers()
    url, _s, _ = service(state)
    p = pages(url)
    open_part(p, "routine")
    if qid == "6.9":
        walk_past_6_8(p)
    p.expect(p.q(qid)).to_be_visible()
    for title in (SHED, SUNDAYS):
        assert shown_in(p, title, "minimum") == squash(fx["mins"][title])
        assert (shown_in(p, title, "when_where") == squash(fx["where"][title])) == (qid != "6.4")
        assert (shown_in(p, title, "target") != "") == (qid in ("6.5b", "6.9"))
        assert (shown_in(p, title, "days") != "") == (qid == "6.9")
    if qid == "6.5b":
        for title in (SHED, SUNDAYS):
            for slot in fx["slots"][title]:
                assert slot in shown_in(p, title, "target"), (title, slot)
    if qid == "6.9":  # the days by name: the five weekdays on the first, Sunday alone on the second
        days = shown_in(p, SHED, "days").lower()
        assert all(d.lower() in days for d in WEEKDAYS[:5]) and "sunday" not in days, days
        only = shown_in(p, SUNDAYS, "days").lower()
        assert "sunday" in only and "monday" not in only, only
    clean(p)


# ================================================================ 6.3, 6.4 and 6.5a are never `Not yet known`
@pytest.mark.parametrize(
    ("state", "qid", "offered"),
    [
        (S63, "6.3", False),
        (S64, "6.4", False),
        (S65A, "6.5a", False),
        (S65B, "6.5b", True),  # the must-allow beside the three refusals
    ],
)
def test_not_yet_known_is_never_offered_at_6_3_6_4_and_6_5a_and_is_at_6_5b(service, pages, state, qid, offered):
    url, _s, _ = service(state)
    p = pages(url)
    open_part(p, "routine")
    p.expect(p.q(qid)).to_be_visible()
    key = p.button(NOT_YET, p.q(qid))
    assert key.count() == (1 if offered else 0), qid
    if offered:
        p.expect(key).to_have_attribute("aria-pressed", "false")
    clean(p)


@pytest.mark.parametrize(("state", "qid"), [(S63, "6.3"), (S64, "6.4")])
def test_an_empty_6_3_or_6_4_does_not_go_on_and_a_typed_one_does(service, pages, state, qid):
    url, store, (_, sitting) = service(state)
    hull = sitting.ids[HULL_HANDLE]
    p = pages(url)
    open_part(p, "routine")
    p.expect(p.q(qid)).to_be_visible()
    p.tap(p.button(NEXT))
    p.expect(p.q(qid)).to_be_visible()  # refused: the same question
    assert not [k for k in all_drafts(store) if k.startswith(f"{hull}|{qid}|")], (
        "the refused empty answer saved nothing"
    )
    type_into(p, qid, "Something small.")
    p.tap(p.button(NEXT))
    name = {"6.3": "minimum", "6.4": "when_where"}[qid]
    p.expect(field_of(p, SHED, name)).to_have_text(
        "Something small."
    )  # the typed one went on and filled the first Habit's card
    clean(p)


# ================================================================ 6.9: the review weekday as seven tiles
def test_6_9_shows_seven_weekday_tiles_one_chosen_and_stores_the_choice_verbatim(service, pages):
    url, store, (_, sitting) = service(S69)
    hull = sitting.ids[HULL_HANDLE]
    p = pages(url)
    open_part(p, "routine")
    walk_past_6_8(p)
    p.expect(p.q("6.9")).to_be_visible()
    assert p.shown.count() == 1
    assert question_text(url, "routine", "6.9", scope=hull) in squash(p.q("6.9").inner_text())
    tiles = {d: p.q("6.9").get_by_role("button", name=d, exact=True) for d in WEEKDAYS}
    for d, t in tiles.items():
        p.expect(t).to_have_count(1)
        p.expect(t).to_have_attribute("aria-pressed", "false")
        assert t.bounding_box()["height"] >= 44, d
    assert p.field(p.q("6.9")).count() == 0, "a weekday is chosen, not typed"
    p.tap(tiles["Sunday"])
    p.expect(tiles["Sunday"]).to_have_attribute("aria-pressed", "true")
    p.tap(tiles["Tuesday"])
    p.expect(tiles["Tuesday"]).to_have_attribute("aria-pressed", "true")
    p.expect(tiles["Sunday"]).to_have_attribute("aria-pressed", "false")  # one chosen, never two
    pressed = p.page.locator('#setup [data-question="6.9"] [aria-pressed="true"]')
    assert pressed.count() == 1
    held = eventually(lambda: (d := draft(store, f"{hull}|6.9|0")) and d["value"] == "Tuesday" and d)
    assert held, "the draft is the choice verbatim: `Tuesday`"
    assert p.button(NOT_YET, p.q("6.9")).count() == 1, "6.9 accepts `Not yet known`"
    clean(p)


# ================================================================ the part ends on Keep
def test_the_part_ends_on_keep_after_a_preview_and_keeps_nothing_until_the_person_taps(service, pages):
    url, store, (_, sitting) = service(S69)
    hull = sitting.ids[HULL_HANDLE]
    p = pages(url)
    open_part(p, "routine")
    walk_past_6_8(p)
    p.expect(p.q("6.9")).to_be_visible()
    assert p.page.locator("#keep:visible").count() == 0, "a question is waiting: no Keep screen yet"
    p.tap(p.q("6.9").get_by_role("button", name="Sunday", exact=True))
    p.expect(p.q("6.9").get_by_role("button", name="Sunday", exact=True)).to_have_attribute("aria-pressed", "true")
    p.tap(p.button(NEXT))
    p.expect(p.page.locator("#keep")).to_be_visible()
    p.expect(p.button(KEEP_BUTTON)).to_be_visible()
    shown = squash(p.page.locator("#keep").inner_text())
    assert shown.count(REASON) >= 2, (
        "the reason of each of the two review Habits is shown for the person to keep or rewrite"
    )
    assert wait_for(p, lambda: previews(p)), "Keep is previewed with a dry run first"
    assert real_keeps(p) == []
    assert f"routine:{hull}" not in [str(k) for k in settings_of(store)["setup_kept"]]
    p.tap(p.button(KEEP_BUTTON))
    got = wait_for(p, lambda: real_keeps(p))
    assert got and got[0]["session"] == "routine" and got[0].get("scope") == hull, got
    assert eventually(lambda: f"routine:{hull}" in [str(k) for k in settings_of(store)["setup_kept"]])
    weekly = goal_by(store, "Weekly review", "Habit")
    assert "sunday" in [str(d) for d in weekly["schedule_weekdays"]], "the weekday is stored in lowercase"
    p.expect(p.page.get_by_text("Kept.", exact=True)).to_be_visible()
    clean(p)


# ================================================================ 6.8: the worst-day list
def test_6_8_shows_the_habits_as_tiles_to_tick_and_a_free_line_and_stores_both(service, pages):
    url, store, (_, sitting) = service(routine_kept)
    p = pages(url)
    open_part(p, "quiet-day")
    p.expect(p.q("6.8")).to_be_visible()
    assert p.shown.count() == 1
    assert question_text(url, "quiet-day", "6.8") in squash(p.q("6.8").inner_text())
    shed, sundays = tile(p, "6.8", SHED), tile(p, "6.8", SUNDAYS)
    for t in (shed, sundays):
        p.expect(t).to_have_count(1)
        p.expect(t).to_have_attribute("aria-pressed", "false")
        assert t.bounding_box()["height"] >= 44
    p.tap(shed)
    p.expect(shed).to_have_attribute("aria-pressed", "true")
    p.tap(shed)
    p.expect(shed).to_have_attribute("aria-pressed", "false")  # a second tap unticks
    p.tap(shed)
    p.expect(shed).to_have_attribute("aria-pressed", "true")
    p.expect(sundays).to_have_attribute("aria-pressed", "false")
    assert p.field(p.q("6.8")).count() == 1, "one line of free text"
    type_into(p, "6.8", NOTE)
    habit = goal_by(store, SHED, "Habit")["id"]
    handles = {habit, f"draft:{sitting.ids[HULL_HANDLE]}|5.1|3", f"{sitting.ids[HULL_HANDLE]}|5.1|3"}
    held = eventually(lambda: (d := draft(store, "centre|6.8|0")) and d["value"].get("note") == NOTE and d)
    assert held and len(held["value"]["ticked"]) == 1 and held["value"]["ticked"][0] in handles, held
    p.tap(p.button(NEXT))
    p.expect(p.page.locator("#keep")).to_be_visible()
    p.tap(p.button(KEEP_BUTTON))
    s = eventually(lambda: (x := settings_of(store)).get("worst_day") and x)
    assert s and list(s["worst_day"]) == [habit] and s["worst_day_note"] == NOTE, s
    no_console_errors(p)


def test_6_8_accepts_none(service, pages):
    url, store, (_, _sitting) = service(routine_kept)
    p = pages(url)
    open_part(p, "quiet-day")
    p.expect(p.q("6.8")).to_be_visible()
    shed = tile(p, "6.8", SHED)
    p.tap(shed)
    p.expect(shed).to_have_attribute("aria-pressed", "true")
    none = p.button("None", p.q("6.8"))
    assert none.count() == 1 and p.button(NOT_YET, p.q("6.8")).count() == 1
    p.tap(none)
    p.expect(shed).to_have_attribute("aria-pressed", "false")  # `None` clears the ticks
    held = eventually(lambda: (d := draft(store, "centre|6.8|0")) and d["value"].get("ticked") == [] and d)
    assert held, "an empty list is `None`"
    p.tap(p.button("Next"))
    p.expect(p.page.locator("#keep")).to_be_visible()  # accepted: the part goes on to Keep
    no_console_errors(p)


def test_6_8_accepts_not_yet_known(service, pages):
    url, store, (_, _sitting) = service(routine_kept)
    p = pages(url)
    open_part(p, "quiet-day")
    p.expect(p.q("6.8")).to_be_visible()
    p.tap(p.button(NOT_YET, p.q("6.8")))
    p.expect(p.button(NOT_YET, p.q("6.8"))).to_have_attribute("aria-pressed", "true")
    p.tap(p.button(NEXT))
    p.expect(p.page.locator("#keep")).to_be_visible()
    assert eventually(lambda: (d := draft(store, "centre|6.8|0")) and d["value"] == {"not_yet_known": True})
    no_console_errors(p)


# ================================================================ 6.5a and 6.5b answered through the page
# The shapes are the served ones (`answer_shape`, checked by `content/shapes.py`): 6.5a `{daily_target, mode: count | time_slots, time_slots}` and 6.5b
# `{kind: daily}` or `{kind: weekdays, weekdays: [lowercase names]}`. The controls are derived from the question text (`At set times such as morning or
# evening, or any time?`, `Every day, or on which days?`) and EXPERIENCE (count mode and time-slot mode; a time slot has a name and an order, never a
# clock time; in time-slot mode the daily target is the number of slots):
#   6.5a   a number field named `Times a day`; two tiles `Any time` (count) and `At set times` (time slots), aria-pressed; in time-slot mode one text field per
#          slot, `[data-slot]`, in the person's words, and a key `Add a time`; in count mode no slot field.
#   6.5b   two tiles `Every day` and `Certain days`, aria-pressed; after `Certain days` seven weekday tiles `Monday` to `Sunday` (aria-pressed, several allowed).
MORNING, EVENING = "In the morning", "In the evening"


def first_habit_value(store, hull, qid):
    """The decoded draft of `qid` for the first Habit (5.1 number 3) as the store holds it, or None."""
    rows = [d for k, d in all_drafts(store).items() if k.startswith(f"{hull}|{qid}|") and k.endswith("|5.1|3")]
    assert len(rows) <= 1, rows
    return rows[0]["value"] if rows else None


def the_shape_is_accepted(check, value):
    """What the server accepts: `content/shapes.py`'s own check raises on a wrong shape."""
    check(None, value)


def test_6_5a_offers_mode_tiles_a_number_and_a_field_per_time_slot_and_saves_the_accepted_shape(service, pages):
    url, store, (_, sitting) = service(S65A)
    hull = sitting.ids[HULL_HANDLE]
    check = mod("content.shapes").check_habit_target
    p = pages(url)
    open_part(p, "routine")
    q = p.q("6.5a")
    p.expect(q).to_be_visible()
    any_time, set_times = (
        q.get_by_role("button", name="Any time", exact=True),
        q.get_by_role("button", name="At set times", exact=True),
    )
    for t in (any_time, set_times):
        p.expect(t).to_have_attribute("aria-pressed", "false")
        assert t.bounding_box()["height"] >= 44
    assert q.locator("[data-slot]").count() == 0, "no time slot until the person says at set times"
    target = q.get_by_label("Times a day")
    p.expect(target.first).to_be_visible()
    # the must-refuse: nothing chosen does not go on, and 6.5a is never `Not yet known`
    p.tap(p.button(NEXT))
    p.expect(q).to_be_visible()
    assert first_habit_value(store, hull, "6.5a") is None
    # count mode: any time, a number
    p.tap(any_time)
    p.expect(any_time).to_have_attribute("aria-pressed", "true")
    p.expect(set_times).to_have_attribute("aria-pressed", "false")
    p.saving(lambda: target.first.fill("3"))
    got = eventually(lambda: first_habit_value(store, hull, "6.5a"))
    assert got == {"daily_target": 3, "mode": "count", "time_slots": []}, got
    the_shape_is_accepted(check, got)
    assert q.locator("[data-slot]").count() == 0
    # time-slot mode: one field per slot, in the person's words; the target is the number of slots
    p.tap(set_times)
    p.expect(set_times).to_have_attribute("aria-pressed", "true")
    p.expect(q.locator("[data-slot]").first).to_be_visible()
    p.saving(lambda: q.locator("[data-slot]").nth(0).fill(MORNING))
    p.tap(p.button("Add a time", q))
    p.expect(q.locator("[data-slot]")).to_have_count(2)
    p.saving(lambda: q.locator("[data-slot]").nth(1).fill(EVENING))
    got = eventually(
        lambda: (v := first_habit_value(store, hull, "6.5a")) and v["time_slots"] == [MORNING, EVENING] and v
    )
    assert got == {"daily_target": 2, "mode": "time_slots", "time_slots": [MORNING, EVENING]}, got
    the_shape_is_accepted(check, got)
    clean(p)


def test_6_5a_in_time_slot_mode_with_no_slot_named_does_not_go_on(service, pages):
    url, store, (_, sitting) = service(S65A)
    p = pages(url)
    open_part(p, "routine")
    q = p.q("6.5a")
    p.tap(q.get_by_role("button", name="At set times", exact=True))
    p.expect(q.locator("[data-slot]").first).to_be_visible()
    p.tap(p.button(NEXT))
    p.expect(q).to_be_visible()  # the server needs at least one slot in time-slot mode
    assert first_habit_value(store, sitting.ids[HULL_HANDLE], "6.5a") is None
    clean(p)


def test_6_5b_offers_every_day_or_certain_days_as_tiles_and_saves_the_accepted_shape(service, pages):
    url, store, (_, sitting) = service(S65B)
    hull = sitting.ids[HULL_HANDLE]
    check = mod("content.shapes").check_schedule
    p = pages(url)
    open_part(p, "routine")
    q = p.q("6.5b")
    p.expect(q).to_be_visible()
    every, certain = (
        q.get_by_role("button", name="Every day", exact=True),
        q.get_by_role("button", name="Certain days", exact=True),
    )
    for t in (every, certain):
        p.expect(t).to_have_attribute("aria-pressed", "false")
        assert t.bounding_box()["height"] >= 44
    assert p.button(NOT_YET, q).count() == 1, "6.5b accepts `Not yet known`: the must-allow beside 6.5a"
    for d in WEEKDAYS:
        assert q.get_by_role("button", name=d, exact=True).count() == 0, "no weekday tile until `Certain days`"
    p.tap(every)
    p.expect(every).to_have_attribute("aria-pressed", "true")
    got = eventually(lambda: first_habit_value(store, hull, "6.5b"))
    assert got == {"kind": "daily"}, got
    the_shape_is_accepted(check, got)
    p.tap(certain)
    p.expect(certain).to_have_attribute("aria-pressed", "true")
    p.expect(every).to_have_attribute("aria-pressed", "false")
    days = {d: q.get_by_role("button", name=d, exact=True) for d in WEEKDAYS}
    for d, t in days.items():
        p.expect(t).to_have_attribute("aria-pressed", "false")
        assert t.bounding_box()["height"] >= 44, d
    p.tap(p.button(NEXT))
    p.expect(q).to_be_visible()  # certain days with no day chosen does not go on
    p.tap(days["Saturday"])
    p.tap(days["Sunday"])
    p.expect(days["Sunday"]).to_have_attribute("aria-pressed", "true")
    p.expect(days["Saturday"]).to_have_attribute("aria-pressed", "true")  # several days at once
    got = eventually(
        lambda: (
            (v := first_habit_value(store, hull, "6.5b"))
            and v.get("kind") == "weekdays"
            and len(v["weekdays"]) == 2
            and v
        )
    )
    assert got and sorted(got["weekdays"]) == ["saturday", "sunday"], got  # lowercase English names
    the_shape_is_accepted(check, got)
    clean(p)


def state_of(p):
    """(question id, the Habit asked about) of the screen on show, or None while a screen is drawn."""
    # One read of the page: between two separate reads the screen can move on, and a locator seen a moment ago is gone.
    seen = p.page.evaluate(
        """() => {
          const shown = [...document.querySelectorAll('#setup [data-question]:not([aria-busy="true"])')].filter((e) => e.offsetParent !== null);
          const card = document.querySelector('#setup [data-habit-card][aria-current=true]');
          return shown.length === 1 ? { q: shown[0].dataset.question, card: card ? card.innerText : null } : null;
        }"""
    )
    if seen is None:
        return None
    title = next((t for t in (SHED, SUNDAYS) if seen["card"] and t in squash(seen["card"])), None)
    return seen["q"], title


def settled(p, before):
    def moved():
        now = state_of(p)
        if now is not None and now != before:
            return now
        if p.page.locator("#keep:visible").count():
            return ("keep", None)
        return None

    got = poll_value(moved, 5, 0.1)
    if got:
        return got
    raise AssertionError(("the screen did not change from", before))


def test_answering_6_5a_and_6_5b_through_the_page_then_keep_stores_them_on_each_habit(service, pages):
    url, store, (_, sitting) = service(S65A)
    hull = sitting.ids[HULL_HANDLE]
    p = pages(url)
    open_part(p, "routine")
    for _ in range(12):
        here = state_of(p)
        if p.page.locator("#keep:visible").count():
            break
        qid, who = here
        q = p.q(qid)
        if qid == "6.5a" and who == SHED:
            p.tap(q.get_by_role("button", name="Any time", exact=True))
            p.saving(lambda: q.get_by_label("Times a day").first.fill("2"))  # noqa: B023
        elif qid == "6.5a":
            p.tap(q.get_by_role("button", name="At set times", exact=True))
            p.saving(lambda: q.locator("[data-slot]").nth(0).fill(MORNING))  # noqa: B023
            p.tap(p.button("Add a time", q))
            p.saving(lambda: q.locator("[data-slot]").nth(1).fill(EVENING))  # noqa: B023
        elif qid == "6.5b" and who == SHED:
            p.tap(q.get_by_role("button", name="Every day", exact=True))
        elif qid == "6.5b":
            p.tap(q.get_by_role("button", name="Certain days", exact=True))
            for d in ("Saturday", "Sunday"):
                p.tap(q.get_by_role("button", name=d, exact=True))
        elif qid == "6.8":
            p.tap(p.button("None", q))
        elif qid == "6.9":
            p.tap(q.get_by_role("button", name="Sunday", exact=True))
        else:
            raise AssertionError(here)
        p.tap(p.button(NEXT))
        settled(p, here)
    p.expect(p.page.locator("#keep")).to_be_visible()
    p.tap(p.button(KEEP_BUTTON))
    assert eventually(lambda: f"routine:{hull}" in [str(k) for k in settings_of(store)["setup_kept"]])
    fx = _fixture_answers()
    shed, sundays = goal_by(store, SHED, "Habit"), goal_by(store, SUNDAYS, "Habit")
    assert (shed["minimum"], shed["daily_target"], shed["mode"], list(shed["time_slots"])) == (
        fx["mins"][SHED],
        2,
        "count",
        [],
    )
    assert shed["schedule_kind"] == "daily"
    assert (sundays["minimum"], sundays["daily_target"], sundays["mode"]) == (fx["mins"][SUNDAYS], 2, "time_slots")
    assert list(sundays["time_slots"]) == [MORNING, EVENING]
    assert sundays["schedule_kind"] == "weekdays" and sorted(sundays["schedule_weekdays"]) == ["saturday", "sunday"]
    clean(p)


# ================================================================ where things land
@pytest.mark.parametrize(
    ("state", "part", "qid"),
    [(S61, "routine", "6.1"), (S63, "routine", "6.3"), (S69, "routine", "6.9"), (routine_kept, "quiet-day", "6.8")],
)
def test_one_question_per_screen_keys_44_high_one_primary_56_and_no_sideways_scroll_at_390(
    service, pages, state, part, qid
):
    url, _s, _ = service(state)
    p = pages(url)
    open_part(p, part)
    if (part, qid) == ("routine", "6.9"):
        walk_past_6_8(p)
    p.expect(p.q(qid)).to_be_visible()
    assert p.shown.count() == 1, "one question per screen"
    green = p.page.evaluate(
        "() => { const e = document.createElement('i'); e.style.background = 'var(--ember-end)'; document.body.append(e); const c = getComputedStyle(e).backgroundColor; e.remove(); return c; }"
    )
    keys = p.page.locator("#setup button:visible").evaluate_all(
        "(els) => els.map(e => ({name: e.innerText.trim(), h: e.getBoundingClientRect().height, bg: getComputedStyle(e).backgroundColor}))"
    )
    primaries = [k for k in keys if k["bg"] == green]
    assert len(primaries) == 1 and primaries[0]["h"] >= 56, keys
    assert all(k["h"] >= 44 for k in keys), keys
    assert p.page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    cards = p.page.locator("#setup [data-habit-card]")
    for i in range(cards.count()):
        box = cards.nth(i).bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= 391, box
    no_console_errors(p)
