# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""The `Keep these answers` screen shows what the person said, in her words. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_keep_screen_faithful.py

The faults (rehearsal of 30 Nov, part 2b, days 7 and 36). Each one is on the Keep screen only (the draft in the store is right):

1. Ring check, 4.10 `Add one`: the person said "Bottom middle", the screen shows `Position: 6`.
   CAUSE: the page. keep.js `flat()` writes every key of an object answer as `label(key): value`, so `position: 6` becomes `Position: 6`. The setup's own placing screens name the eight
   places in words (sitting_b.js `NAMES`: Top left, Top, Top right, Right, Bottom right, Bottom, Bottom left, Left). The service sends the number, which is its right value.
2. Weekly review part 6 (`what-waits`, 4.8, one answer per parked goal, item = the goal's id): the question shows a literal `[goal]`, the answers come in reverse order and none names its goal.
   CAUSE, three parts. (a) the literal: keep.js `filled()` fills `[goal]` from `placeholders.goal`, which the service sets to the goal the person is ON NOW (`position.item`); once every goal is
   answered that is empty, so `[goal]` stays; while one is still open it holds THAT goal's name and would be put on every answer (a wrong name, worse than none). The page has each answer's
   goal id (`item`) and the served `titles` map from goal id to title, so this half is the page's. (b) the missing name follows from (a). (c) the order: the served drafts are `ORDER BY d.key`
   (queries/__init__.py ALL_DRAFTS), the key holds the goal's id, so the screen lists the goals in the order of their ids, not the order they were asked. The page is given no ask order, so this half is
   the SERVER's to serve (no ask order reaches the page); the page test below holds whichever side supplies it.
3. Month choice, 4.9: the AI's `No change` is missing. CAUSE: the page. `No change` is stored as {moved_most: <goal or null>, make_live: null, park: null, reason: null}; `flat()` drops every null,
   so the answer shows only `Moved most: <goal>` (or nothing at all when that is null too) and never says no swap was made. The service sends the whole shape.

What these tests ask (derived from the spec: experience/00-setup-overview.md rule 8, `One screen in the app shows everything the part recorded, word for word, each line editable`):
    place words      the answer block of 4.10 names the place with the word the placing screen uses and never `Position` nor the bare number; no place asked shows no place line and no `None`
    goal names       each 4.8 answer block holds its OWN goal's title and no other goal's, and no square bracket; the answers stand in the order they were asked (rank order here, which is also the
                     order they were saved); the words of each answer are unchanged
    No change        the 4.9 block says `No change` when no swap was made (with or without a goal that moved the centre most) and never when a swap was made; a swap still shows both goals and the reason
Must-allow beside each: a plain text answer is shown word for word; `Not yet known` under its goal's name; a swap is drawn with its goals and reason; the 4.3 reason under 4.10 is unchanged.
Sizes: 390 by 844 and desktop. Condition waits only.
"""

import re

import pytest
from support_keepv2 import HULL, LEARN, PEOPLE, SAILS, SAND, TITLES, TRAILER, save, seeded
from support_setup_app import (
    BROWSER,
    DESKTOP,
    NOT_YET,
    PHONE,
    clean,
    pages,  # noqa: F401
    service,  # noqa: F401
    squash,
)
from support_setup_drafts_and_tools import body  # noqa: E402
from test_month_choice_picker_app import REASON as SWAP_REASON  # noqa: E402
from test_month_choice_picker_app import at_4_9, complete_swap, named, press_next, tile  # noqa: E402

pytestmark = [pytest.mark.browser, BROWSER]

SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]
POSITIONS = [
    "Top left",
    "Top",
    "Top right",
    "Right",
    "Bottom right",
    "Bottom",
    "Bottom left",
    "Left",
]  # the placing screens' words (sitting_b.js NAMES), places 1 to 8
NEW_GOAL = "my body"
REASON_4_3 = "Kneeling in the hull all winter will wreck my back if I do not keep fit."
SAY_NO = {
    SAND: "every dry weekend goes on the planks first.",
    SAILS: "I don't spend a penny on sails before I know she floats.",
    LEARN: "the dinghy course can wait for the spring.",
    TRAILER: "I'm not paying for one that sits on the drive all winter.",
    PEOPLE: "Not yet known",
}
ASKED = [
    PEOPLE,
    SAND,
    SAILS,
    LEARN,
    TRAILER,
]  # the order the part asks the five waiting goals (their rank order, which is also the order they are saved in); the served drafts come in the order of their keys, SAND, SAILS, LEARN, TRAILER, PEOPLE
BLOCKS = "#keep [data-key]"
END = object()


# ---------------------------------------------------------------- stores
def with_answers(*answers):
    """`build(path)`: the seeded store (first sitting kept, the hull live, five goals waiting) and the answers saved in order, each `(qid, value, item, scope, session)`."""

    def build(path):
        store, who = seeded(path, "start")
        for qid, value, item, scope, session in answers:
            if value is END:  # `That is all`, the end of a list the AI kept adding to
                save(store, {**body(qid, item="end", scope=scope, that_is_all=True), "session": session}, who)
            else:
                save(store, {**body(qid, value, item=item, scope=scope), "session": session}, who)
        return store, who

    return build


def ring(position, title=NEW_GOAL):
    answer = {"choice": "Add one", "title": title, "position": position}
    return with_answers(
        ("4.10", answer, "1", "1", "ring-check"),
        ("4.3", REASON_4_3, "new:4.10.1", "1", "ring-check"),
        ("4.10", END, "end", "1", "ring-check"),
    )


def waits(order=ASKED):
    return with_answers(*[("4.8", SAY_NO[g], g, "centre", "what-waits") for g in order])


# ---------------------------------------------------------------- the page
def open_keep(p, part, nth=0):
    p.tap(p.button("Menu"))
    p.tap(p.page.locator("#main-menu").get_by_role("menuitem", name="Setup questions", exact=True))
    row = p.page.locator(f'[data-part="{part}"]').nth(nth)
    p.expect(row).to_be_visible()
    p.tap(p.button("Do this now", row))
    p.expect(p.page.locator("#keep")).to_be_visible()
    p.expect(p.page.locator(BLOCKS).first).to_be_visible()


def block(p, key):
    return p.page.locator(f'#keep [data-key="{key}"]')


def words(p, key):
    """The text of one answer block as the person reads it, on one line."""
    p.expect(block(p, key)).to_be_visible()
    return squash(block(p, key).inner_text())


def keys_in_order(p):
    return p.page.eval_on_selector_all(BLOCKS, "(els) => els.map((e) => e.dataset.key)")


# ================================================================ 1. the ring check shows the place in words
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("position", [6, 7])  # the two places the seeded grid leaves free
def test_a_place_is_shown_in_the_words_the_placing_screen_uses_never_as_a_number(service, pages, size, position):
    url, store, _ = service(ring(position))
    p = pages(url, size=size)
    open_keep(p, "ring-check")
    text = words(p, "1|4.10|1")
    place = POSITIONS[position - 1]
    assert re.search(rf"(?<![\w-]){re.escape(place)}(?![\w-])", text), f"the place `{place}` is not named in: {text!r}"
    assert "Position" not in text and not re.search(r"\b[1-8]\b", text), f"a number stands for the place: {text!r}"
    for other in POSITIONS:  # no other place is named beside it ("Top left" holds "Top", so only whole phrases of the other places are looked for)
        if other != place and other not in place:
            assert not re.search(rf"(?<![\w-]){re.escape(other)}(?![\w-])", text), (
                f"`{other}` is named beside `{place}`: {text!r}"
            )
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_the_new_goals_name_and_the_choice_and_the_reason_stay_word_for_word_beside_the_place(service, pages, size):
    url, store, _ = service(ring(6))
    p = pages(url, size=size)
    open_keep(p, "ring-check")
    text = words(p, "1|4.10|1")
    assert "Add one" in text and NEW_GOAL in text, text  # must-allow: what shows today keeps showing
    assert REASON_4_3 in words(p, "1|4.3|new:4.10.1")
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_no_place_asked_shows_no_place_line_and_no_none(service, pages, size):
    url, store, _ = service(ring(None))
    p = pages(url, size=size)
    open_keep(p, "ring-check")
    text = words(p, "1|4.10|1")
    assert NEW_GOAL in text, text  # must-allow: the name still shows
    assert "Position" not in text and "None" not in text and "null" not in text.lower(), text
    assert not any(place in text for place in POSITIONS), text
    clean(p)


# ================================================================ 2. weekly review part 6: each answer under its own goal's name, in the order asked
@pytest.mark.parametrize("size", SIZES)
def test_each_answer_names_its_own_goal_with_no_bracket_and_its_words_unchanged(service, pages, size):
    url, store, _ = service(waits())
    p = pages(url, size=size)
    open_keep(p, "what-waits")
    for goal in ASKED:
        text = words(p, f"centre|4.8|{goal}")
        assert TITLES_OF[goal] in text, f"the answer for {goal} does not name its goal ({TITLES_OF[goal]!r}): {text!r}"
        assert "[" not in text and "]" not in text, f"a placeholder shows: {text!r}"
        assert SAY_NO[goal] in text, f"the person's words changed: {text!r}"  # must-allow, `Not yet known` included
        for other in ASKED:
            if other != goal:
                assert TITLES_OF[other] not in text, f"the answer for {goal} names {other}'s goal: {text!r}"
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_the_answers_stand_in_the_order_they_were_asked(service, pages, size):
    url, store, _ = service(waits())
    p = pages(url, size=size)
    open_keep(p, "what-waits")
    assert [k for k in keys_in_order(p) if "|4.8|" in k] == [f"centre|4.8|{g}" for g in ASKED], keys_in_order(p)
    clean(p)


# ================================================================ 3. month choice: `No change` is on the screen
def month_keep(service, pages, size, act):
    """The month part opened as the person opens it (`Menu` > `Setup questions`), 4.9 answered on its screen by `act(p)`, `Next`, then the Keep screen."""
    _url, _store, p = at_4_9(service, pages, size=size)
    act(p)
    p.saving(lambda: press_next(p))
    p.expect(p.page.locator("#keep")).to_be_visible()
    p.expect(p.page.locator(BLOCKS).first).to_be_visible()
    return p


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("moved", [HULL, None], ids=["goal-moved-most", "no-goal"])
def test_no_change_is_said_on_the_screen(service, pages, size, moved):
    def act(p):
        if moved:
            p.tap(tile(p, "moved-most", moved))
        p.tap(named(p, "No change"))

    p = month_keep(service, pages, size, act)
    text = words(p, "centre|4.9|0")
    assert "No change" in text, f"the answer `No change` is not on the screen: {text!r}"
    if moved:
        assert TITLES_OF[HULL] in text, text  # must-allow: the goal that moved the centre most still shows
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_a_swap_shows_both_goals_and_the_reason_and_never_says_no_change(service, pages, size):
    def act(p):
        complete_swap(p)  # the hull moved most, sails made live, learning to sail parked
        p.page.locator('[data-question="4.9"] textarea, [data-question="4.9"] input[type=text]').first.fill(SWAP_REASON)

    p = month_keep(service, pages, size, act)
    text = words(p, "centre|4.9|0")
    for goal in (HULL, SAILS, LEARN):
        assert TITLES_OF[goal] in text, text
    assert SWAP_REASON in text, text
    assert "No change" not in text, f"a swap is not `No change`: {text!r}"
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_not_yet_known_is_not_called_no_change(service, pages, size):
    p = month_keep(service, pages, size, lambda p: p.tap(named(p, NOT_YET)))
    text = words(p, "centre|4.9|0")
    assert "Not yet known" in text and "No change" not in text, text
    clean(p)


# The goals' titles as the seeded store holds them (support_keepv2 TITLES holds only the first five, by handle).
TITLES_OF = {
    HULL: TITLES["new:4.1.1"],
    SAND: TITLES["new:4.1.2"],
    SAILS: TITLES["new:4.1.3"],
    LEARN: TITLES["new:4.1.4"],
    TRAILER: TITLES["new:4.1.5"],
    PEOPLE: TITLES["new:4.2.1"],
}
