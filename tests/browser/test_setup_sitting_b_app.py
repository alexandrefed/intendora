# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Slice 12e: the later parts of the setup in the `/app` shell: what has worked, the habits in the way, obstacles as `When ___, I will ___`, the date check,
a ninth goal, and placing each goal on the block with a list alternative. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_sitting_b_app.py

Story 7.5. The hooks are `support_setup_app.py`'s. The plan's checks name the questions of script 1.5; this file maps each to script version 2 (read from the
service, never typed):

    3.1 successes, one per screen, up to three      ->  3.1 of the part `morning-1` (v2 3.2 offers the ten foundations, not the four areas of 1.5)
    3.5 habits in the way, one per screen           ->  3.5 of the part `cost-and-obstacles`
    3.7 `When ___, I will ___`, one to three        ->  3.7 of `cost-and-obstacles` (a part of the first weekly review: opened by `Setup questions`, `Do this now`)
    3.8 and its check `Keep my date` / `Change my date` -> 3.8b of the part `two-weeks-in` (v2 gives the check its own number; `ai` is none: only the page answers)
    4.1 to 4.3 and `Eight fit around the centre...` ->  4.1, 4.2, 4.3 of the part `ring` (4.1 three to five; 4.2 ranks the ten foundations)
    4.6 places each goal on the block, with a list    ->  4.6 of `ring` (positions 1 to 8, clockwise from the top left)

Derived hooks: a goal to place is `[data-goal="<handle>"]` (a button with aria-pressed) holding its title; an empty position is a button
`#draft-block [data-place="n"]`; the list alternative is a group named `Position around the centre Goal` of tiles named `Top left`, `Top`, `Top right`,
`Right`, `Bottom right`, `Bottom`, `Bottom left`, `Left` (positions 1 to 8); a placed position is no longer offered; the two times of 3.8b are
`[data-role="my-time"]` and `[data-role="their-time"]`, side by side; a sentence blank is a field.
Must-refuse beside must-allow: no `That is all` before one obstacle exists; no `Add another` after the third; eight goals say nothing about eight; a taken
position cannot take a second goal.
"""

import re

import pytest
from support_keepv2 import TITLES
from support_polling import watch_for
from support_setup_app import (
    BROWSER,
    CONTINUE,
    KEEP_BUTTON,
    NEXT,
    NOT_YET,
    all_drafts,  # noqa: F401
    body,
    centre_kept,
    clean,
    draft,
    entries,
    eventually,
    long_date,
    pages,  # noqa: F401
    save,
    save_entries,
    served,
    service,  # noqa: F401
    squash,
    waiting_after_centre,
)

pytestmark = [pytest.mark.browser, BROWSER]

EIGHT = "Eight fit around the centre. Which of these belong inside another one?"
LATER = "Not now, later"
POSITIONS = ["Top left", "Top", "Top right", "Right", "Bottom right", "Bottom", "Bottom left", "Left"]
GROUP = "Position around the centre Goal"
ADVICE = re.compile(r"\b(should|recommend|advise|unrealistic|too short|too long|too ambitious)\b", re.I)


def role_named(p, name):
    page = p.page
    return (
        page.get_by_role("button", name=name, exact=True)
        .or_(page.get_by_role("link", name=name, exact=True))
        .or_(page.get_by_role("menuitem", name=name, exact=True))
    )


def open_part(p, part):
    p.tap(p.button("Menu"))
    p.tap(role_named(p, "Setup questions"))
    row = p.page.locator(f'[data-part="{part}"]')
    p.expect(row).to_be_visible()
    p.tap(p.button("Do this now", row))
    p.expect(p.shown.first).to_be_visible()


def fields(p, qid):
    return p.field(p.q(qid))


# ================================================================ successes and habits, one per screen
def test_each_success_has_its_own_screen_up_to_three_and_the_third_offers_no_add_another(service, pages):
    url, store, _ = service(waiting_after_centre("morning-1", "3.1"))
    spec = next(q for q in served(url, "morning-1")["questions"] if q["id"] == "3.1")
    assert spec["repeat_max"] == 3
    p = pages(url)
    open_part(p, "morning-1")
    p.expect(p.q("3.1")).to_be_visible()
    for number in (1, 2, 3):
        assert fields(p, "3.1").first.input_value() == "", "each success opens on an empty field"
        fields(p, "3.1").first.fill(f"A success, number {number}.")
        assert eventually(lambda n=number: draft(store, f"centre|3.1|{n}")), number
        if number < 3:
            p.tap(p.button("Add another"))
            p.expect(fields(p, "3.1").first).to_have_value("")
    assert p.button("Add another").count() == 0, "three is the most"
    clean(p)


def test_each_habit_in_the_way_has_its_own_screen_with_what_replaces_it(service, pages):
    url, store, _ = service(waiting_after_centre("cost-and-obstacles", "3.5"))
    p = pages(url)
    open_part(p, "cost-and-obstacles")
    p.expect(p.q("3.5")).to_be_visible()
    assert fields(p, "3.5").count() == 2, "the habit and what he will do instead"
    fields(p, "3.5").nth(0).fill("Scrolling in bed.")
    fields(p, "3.5").nth(1).fill("The phone charges in the hall.")
    got = eventually(lambda: draft(store, "centre|3.5|1"))
    assert got and got["value"] == {"habit": "Scrolling in bed.", "replaced_by": "The phone charges in the hall."}, got
    p.expect(p.button("That is all")).to_be_visible()  # after any of them
    p.tap(p.button("Add another"))
    p.expect(fields(p, "3.5").nth(0)).to_have_value("")
    p.tap(p.button("That is all"))
    assert eventually(lambda: draft(store, "centre|3.5|end"))
    clean(p)


# ================================================================ the obstacles: When ___, I will ___
def test_an_obstacle_is_one_sentence_with_two_blanks_saved_as_when_and_i_will(service, pages):
    url, store, _ = service(waiting_after_centre("cost-and-obstacles", "3.7"))
    text = next(q for q in served(url, "cost-and-obstacles")["questions"] if q["id"] == "3.7")["text"]
    lead = text.split("___")[0].strip()  # `Take the most likely reason. ... Finish the sentence: When`
    p = pages(url)
    open_part(p, "cost-and-obstacles")
    p.expect(p.q("3.7")).to_be_visible()
    shown = squash(p.q("3.7").inner_text())
    assert lead.removesuffix("When").strip() in shown and "When" in shown and "I will" in shown, shown
    assert fields(p, "3.7").count() == 2, "two blanks, two fields"
    assert p.button(NOT_YET, p.q("3.7")).count() == 0, "an obstacle plan is never `Not yet known`"
    assert p.button("That is all").count() == 0, "at least one obstacle is needed before the person can say that is all"
    p.tap(p.button(NEXT))
    p.expect(p.q("3.7")).to_be_visible()  # an empty sentence does not go on
    fields(p, "3.7").nth(0).fill("the garage is too cold to work")
    fields(p, "3.7").nth(1).fill("put the heater lamp on and work an hour")
    got = eventually(lambda: draft(store, "centre|3.7|1"))
    assert got and got["value"] == {
        "when": "the garage is too cold to work",
        "i_will": "put the heater lamp on and work an hour",
    }, got
    p.expect(p.button("That is all")).to_be_visible()
    clean(p)


def test_up_to_three_obstacles_one_per_screen_and_no_add_another_after_the_third(service, pages):
    url, store, _ = service(waiting_after_centre("cost-and-obstacles", "3.7"))
    p = pages(url)
    open_part(p, "cost-and-obstacles")
    for number in (1, 2, 3):
        fields(p, "3.7").nth(0).fill(f"obstacle {number} happens")
        fields(p, "3.7").nth(1).fill(f"plan {number}")
        assert eventually(lambda n=number: draft(store, f"centre|3.7|{n}")), number
        if number < 3:
            p.tap(p.button("Add another"))
            p.expect(fields(p, "3.7").nth(0)).to_have_value("")
    assert p.button("Add another").count() == 0
    clean(p)


# ================================================================ the date check
def times_waiting(path):
    return waiting_after_centre("two-weeks-in", "3.8b")(path)


def test_the_two_times_are_shown_side_by_side_with_keep_my_date_and_change_my_date_and_no_advice(service, pages):
    url, store, _ = service(times_waiting)
    mine = draft(store, "centre|3.8|0")["value"]
    p = pages(url)
    open_part(p, "two-weeks-in")
    p.expect(p.q("3.8b")).to_be_visible()
    a, b = p.page.locator('[data-role="my-time"]'), p.page.locator('[data-role="their-time"]')
    p.expect(a).to_be_visible()
    p.expect(b).to_be_visible()
    assert long_date("2027-08-31") in a.inner_text() and squash(mine) in squash(b.inner_text())
    ba, bb = a.bounding_box(), b.bounding_box()
    assert abs(ba["y"] - bb["y"]) <= 4 and ba["x"] + ba["width"] <= bb["x"] + 2, ("side by side", ba, bb)
    assert ADVICE.search(p.q("3.8b").inner_text()) is None, "no advice (decision 36)"
    p.expect(p.button("Keep my date", p.q("3.8b"))).to_be_visible()
    p.expect(p.button("Change my date", p.q("3.8b"))).to_be_visible()
    clean(p)


def test_keep_my_date_saves_the_choice_and_change_my_date_asks_for_a_date(service, pages):
    url, store, _ = service(times_waiting)
    p = pages(url)
    open_part(p, "two-weeks-in")
    p.tap(p.button("Change my date", p.q("3.8b")))
    date_field = p.page.locator('#setup input[type="date"]:visible')
    p.expect(date_field).to_have_count(1)
    date_field.fill("2027-10-31")
    got = eventually(
        lambda: (
            (draft(store, "centre|3.8b|0") or {}).get("value")
            == {"choice": "Change my date", "target_date": "2027-10-31"}
        )
    )
    assert got, draft(store, "centre|3.8b|0")
    p.tap(p.button("Keep my date", p.q("3.8b")))
    assert eventually(lambda: (draft(store, "centre|3.8b|0") or {}).get("value") == {"choice": "Keep my date"})
    clean(p)


def test_no_date_check_is_asked_when_the_other_persons_time_was_not_answered(service, pages):
    url, _store, _ = service(waiting_after_centre("two-weeks-in", "3.8"))
    p = pages(url)
    open_part(p, "two-weeks-in")
    p.expect(p.q("3.8")).to_be_visible()  # 3.8 first; the check follows only an answer
    assert p.q("3.8b").count() == 0 or not p.q("3.8b").is_visible()
    clean(p)


# ================================================================ a ninth goal
def goals_named(foundations):
    """The centre kept; 4.1's five goals and 4.2's foundations saved: five plus the number of foundations are named, the next question is 4.3."""

    def build(path):
        store, sitting = centre_kept(path)
        save_entries(store, [e for e in entries("ring") if e["id"] == "4.1"], {}, sitting.who)
        save(store, body("4.2", [{"title": t} for t in foundations]), sitting.who)
        return store, sitting

    return build


def test_a_ninth_goal_says_eight_fit_around_the_centre_and_offers_not_now_later_beside_each_name(service, pages):
    url, _store, _ = service(goals_named(["body", "mind", "learning", "money"]))  # 5 + 4 = 9
    p = pages(url)
    p.tap(p.button(CONTINUE))
    p.expect(p.page.get_by_text(EIGHT)).to_be_visible()
    assert p.button(LATER).count() == 9, "one `Not now, later` beside each of the nine names"
    clean(p)


def test_eight_goals_say_nothing_about_eight(service, pages):
    url, _store, _ = service(goals_named(["body", "mind", "learning"]))  # 5 + 3 = 8
    p = pages(url)
    p.tap(p.button(CONTINUE))
    p.expect(p.shown.first).to_be_visible()
    assert EIGHT not in p.text() and p.button(LATER).count() == 0
    clean(p)


# ================================================================ placing each goal on the block
def placing(path):
    store, sitting = centre_kept(path)
    save_entries(store, [e for e in entries("ring") if e["id"] != "4.6"], sitting.ids, sitting.who)
    return store, sitting


def chip(p, handle):
    return p.page.locator(f'#setup [data-goal="{handle}"]')


def placed(store):
    row = draft(store, "centre|4.6|0")
    return row["value"] if row else None


def test_the_block_is_on_screen_with_eight_empty_positions_and_every_goal_to_place(service, pages):
    url, _store, _ = service(placing)
    text = next(q for q in served(url, "ring")["questions"] if q["id"] == "4.6")["text"]
    p = pages(url)
    p.tap(p.button(CONTINUE))
    p.expect(p.q("4.6")).to_be_visible()
    assert squash(text) in squash(p.q("4.6").inner_text())
    p.expect(p.page.locator("#draft-block")).to_be_visible()
    for n in range(1, 9):
        assert p.page.locator(f'#draft-block [data-place="{n}"][data-empty="true"]').count() == 1, n
    for handle in ("new:4.1.1", "new:4.1.4", "new:4.2.1"):
        p.expect(chip(p, handle)).to_contain_text(TITLES[handle])
    assert p.page.locator('#draft-block [data-draft="true"]').count() == 0
    clean(p)


def test_a_goal_is_placed_by_tapping_it_and_then_an_empty_position_on_the_block(service, pages):
    url, store, _ = service(placing)
    p = pages(url)
    p.tap(p.button(CONTINUE))
    p.tap(chip(p, "new:4.1.1"))
    p.expect(chip(p, "new:4.1.1")).to_have_attribute("aria-pressed", "true")
    p.tap(p.page.locator('#draft-block [data-place="2"]'))
    assert eventually(lambda: placed(store) == {"new:4.1.1": 2}), placed(store)
    square = p.page.locator('#draft-block [data-place="2"]')
    p.expect(square).to_have_attribute("data-draft", "true")
    assert TITLES["new:4.1.1"] in square.inner_text()
    clean(p)


def test_a_goal_is_placed_by_the_list_alternative_with_the_keyboard_reachable_tiles(service, pages):
    url, store, _ = service(placing)
    p = pages(url)
    p.tap(p.button(CONTINUE))
    group = p.page.get_by_role("group", name=GROUP)
    p.expect(group).to_be_visible()
    assert group.get_by_role("button").evaluate_all("(els) => els.map(e => e.innerText.trim())") == POSITIONS
    p.tap(chip(p, "new:4.1.4"))
    tile = group.get_by_role("button", name="Top right", exact=True)
    tile.focus()
    assert p.page.evaluate("() => document.activeElement.innerText.trim()") == "Top right", "reachable by keyboard"
    p.tap(tile)
    assert eventually(lambda: placed(store) == {"new:4.1.4": 3}), placed(store)
    p.tap(chip(p, "new:4.1.1"))
    p.tap(group.get_by_role("button", name="Top", exact=True))
    assert eventually(lambda: placed(store) == {"new:4.1.4": 3, "new:4.1.1": 2}), placed(store)
    left = group.get_by_role("button").evaluate_all(
        "(els) => els.filter(e => !e.disabled).map(e => e.innerText.trim())"
    )
    assert "Top" not in left and "Top right" not in left, ("a placed position is no longer offered", left)
    clean(p)


def test_a_taken_position_cannot_take_a_second_goal_and_fewer_than_eight_goes_on(service, pages):
    url, store, _ = service(placing)
    p = pages(url)
    p.tap(p.button(CONTINUE))
    p.tap(chip(p, "new:4.1.1"))
    p.tap(p.page.locator('#draft-block [data-place="2"]'))
    assert eventually(lambda: placed(store) == {"new:4.1.1": 2})
    p.tap(chip(p, "new:4.1.2"))
    p.tap(p.page.locator('#draft-block [data-place="2"]'))
    # the window is the test's subject: nothing may happen in it (a second goal is not placed at a taken position)
    watch_for(p.page, lambda: placed(store) != {"new:4.1.1": 2}, 0.8)
    assert placed(store) == {"new:4.1.1": 2}, ("one goal to a position", placed(store))
    assert TITLES["new:4.1.2"] not in p.page.locator('#draft-block [data-place="2"]').inner_text()
    p.tap(p.button(NEXT))  # six goals, one placed: the rest take the lowest free places at Keep
    p.expect(
        p.button(KEEP_BUTTON)
    ).to_be_visible()  # the end of the part is the Keep screen, which has no question on it
    assert p.q("4.6").count() == 0 or not p.q("4.6").is_visible()
    clean(p)


def test_the_foundation_asked_after_each_success_shows_its_choices_as_tiles_on_its_own_screen(service, pages):
    """Question 3.2 (`Which of these did it lean on most?`, a choice): no test of 12b5 or 12e named it; this pins it after 3.1."""
    url, store, _ = service(waiting_after_centre("morning-1", "3.2"))
    spec = next(q for q in served(url, "morning-1")["questions"] if q["id"] == "3.2")
    assert spec["kind"] == "choice" and len(spec["choices"]) >= 5
    p = pages(url)
    open_part(p, "morning-1")
    p.expect(p.q("3.2")).to_be_visible()
    p.expect(p.shown).to_have_count(1)  # one question on the screen: not 3.1 beside it
    assert squash(spec["text"]) in squash(p.q("3.2").inner_text())
    tiles = p.q("3.2").get_by_role("button")
    for choice in spec["choices"]:  # every choice of the script, verbatim, as a tile that can be pressed
        tile = tiles.filter(has_text=re.compile("^" + re.escape(choice) + "$"))
        p.expect(tile).to_have_count(1)
        p.expect(tile).to_have_attribute("aria-pressed", "false")
    assert p.field(p.q("3.2")).count() == 0, "tiles, not a text field"
    p.tap(tiles.filter(has_text=re.compile("^" + re.escape(spec["choices"][1]) + "$")))
    p.expect(tiles.filter(has_text=re.compile("^" + re.escape(spec["choices"][1]) + "$"))).to_have_attribute(
        "aria-pressed", "true"
    )
    p.expect(tiles.filter(has_text=re.compile("^" + re.escape(spec["choices"][0]) + "$"))).to_have_attribute(
        "aria-pressed", "false"
    )
    assert eventually(lambda: (draft(store, "centre|3.2|1") or {}).get("value") == spec["choices"][1]), (
        "saved as the choice, verbatim"
    )
    clean(p)
