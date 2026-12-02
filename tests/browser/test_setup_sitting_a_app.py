# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Slice 12d-app: the first parts of the first sitting in the `/app` shell: the goal, its test of done and the check on it, the detour for a person with
no goal yet, the why, and the price. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser` and skipped
unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_sitting_a_app.py

Story 7.4. The hooks are `support_setup_app.py`'s. The checks of the plan name the questions of script 1.5; this file maps each to script version 2 (the
script the service serves; every text is read from it, never typed):

    1.4a's check `If this line is true on [date], is it done?`  ->  question 1.4b of the part `centre` (v2 keeps 1.4a as the one line and gives its check
                                                                    its own number, 1.4b, `check_of` 1.4a)
    `I do not have a goal yet` and its three questions           ->  the branch `1.no-goal` of `centre`: v2 asks FOUR, 1.d1 to 1.d4 (the lists of what
                                                                    he loved and could do, the goals they lead to, the one to test, the weekend test)
    the four-quarter why                                           ->  1.9 (four ticks, as tiles) and 2.1, 2.2, 2.6 of `centre`, shown as a plain list
    the price, 2.7a and 2.7b `No`, `reopen Session 1`             ->  2.7a and 2.7b of the part `cost-and-obstacles` (a part of the first weekly review: it
                                                                    is opened from `Setup questions` then `Do this now`); `Session 1` is the part `centre`
    1.3a `By [date], I will ___` without a date                   ->  1.3a of `centre` when 1.2 is `Not yet known`
    1.8a `one someone expects of you` asks once 1.8b                ->  1.8a and 1.8b of `centre`

Derived: a choice is a row of tiles (buttons with aria-pressed); `Next` goes on after a choice (the check's `Yes` goes on by itself); `Setup questions` in the
menu lists every part as `[data-part="<part id>"]` with its label, and `Do this now` only where the part's needs hold; the price screen's words are the
script's own (`Then one of three things can move: the goal, the date or the least that would count.`, read from the part's screen notes) and its two keys
are named `Reopen the first part` (any name that says reopen) and `Go on as it is`.
"""

import json
import re

import pytest
from support_keep_session import ai_store
from support_setup_app import (
    AI,
    BROWSER,
    CONTINUE,
    NEXT,
    NOT_YET,
    START,
    blank,
    body,
    centre_kept,
    clean,
    draft,
    entries,
    long_date,
    pages,  # noqa: F401
    save,
    save_entries,
    served,
    service,  # noqa: F401
    squash,
    through_questions,
)
from support_setup_drafts_and_tools import MARK

pytestmark = [pytest.mark.browser, BROWSER]

NO_GOAL = "I do not have a goal yet"
NOT_QUITE = "Not quite, let me rewrite it"
RUN = "variant: no goal yet"
PRICE_NO = "Then one of three things can move: the goal, the date or the least that would count."


def tile(p, qid, label):
    return p.q(qid).get_by_role("button", name=label, exact=True)


def choose(p, qid, label):
    p.tap(tile(p, qid, label))
    p.expect(tile(p, qid, label)).to_have_attribute("aria-pressed", "true")


def next_key(p):
    p.tap(p.button(NEXT))


def role_named(p, name):
    page = p.page
    return (
        page.get_by_role("button", name=name, exact=True)
        .or_(page.get_by_role("link", name=name, exact=True))
        .or_(page.get_by_role("menuitem", name=name, exact=True))
    )


def open_part(p, part):
    """Menu, `Setup questions`, then `Do this now` on the part."""
    p.tap(p.button("Menu"))
    p.tap(role_named(p, "Setup questions"))
    row = p.page.locator(f'[data-part="{part}"]')
    p.expect(row).to_be_visible()
    p.tap(p.button("Do this now", row))
    p.expect(p.shown.first).to_be_visible()


def through_checked(before):
    """The centre's answers before question `before`, and the page's own `Yes` on the check when the part goes past it."""

    def build(path):
        store, who = through_questions("centre", before)(path)
        if before not in ("1.1", "1.1b", "1.2", "1.3a", "1.4a", "1.4b"):
            save(store, body("1.4b", "Yes"))
        return store, who

    return build


def cost_waiting(upto):
    """The centre kept; the cost part's answers saved before question `upto` (the next unanswered one is `upto`)."""

    def build(path):
        store, sitting = centre_kept(path)
        ents = entries("cost-and-obstacles")
        cut = next((i for i, e in enumerate(ents) if e["id"] == upto), len(ents))
        save_entries(store, ents[:cut], {}, sitting.who)
        return store, sitting

    return build


# ================================================================ the goal and the detour
def test_the_first_question_offers_i_do_not_have_a_goal_yet_beside_the_field(service, pages):
    url, _store, _ = service(blank)
    p = pages(url)
    p.tap(p.button(START))
    p.expect(p.q("1.1")).to_be_visible()
    p.expect(p.button(NO_GOAL, p.q("1.1"))).to_be_visible()
    assert p.field(p.q("1.1")).count() == 1
    assert p.button(NO_GOAL).count() == 1, "offered once, on this question only"
    clean(p)


def test_a_question_after_the_first_does_not_offer_the_detour(service, pages):
    url, _store, _ = service(through_questions("centre", "1.1b"))
    p = pages(url)
    p.tap(p.button(CONTINUE))
    p.expect(p.q("1.1b")).to_be_visible()
    assert p.button(NO_GOAL).count() == 0
    clean(p)


def test_no_goal_yet_replaces_the_goal_questions_by_the_four_detour_questions_and_keeps_the_lists(service, pages):
    url, store, _ = service(blank)
    asked = [q for b in served(url, "centre")["session"]["branches"] if b["id"] == "1.no-goal" for q in b["questions"]]
    assert [q["id"] for q in asked] == ["1.d1", "1.d2", "1.d3", "1.d4"]
    mine = {e["id"]: e["value"] for e in entries("centre", run=RUN) if e["id"].startswith("1.d")}
    p = pages(url)
    p.tap(p.button(START))
    p.tap(p.button(NO_GOAL))
    p.expect(p.q("1.d1")).to_be_visible()
    assert squash(asked[0]["text"]) in squash(p.q("1.d1").inner_text())
    assert p.q("1.1").count() == 0 or not p.q("1.1").is_visible(), "questions 1 to 4 are replaced, not asked as well"
    for qid in ("1.d1", "1.d2"):
        p.saving(lambda q=qid: p.field(p.q(q)).first.fill(mine[q]))
        next_key(p)
    p.expect(p.q("1.d3")).to_be_visible()
    lines = [line for line in mine["1.d2"].split("\n") if line.strip()]
    for line in lines:
        p.expect(tile(p, "1.d3", line)).to_have_count(1)  # the goals of 1.d2, one tile each
    choose(p, "1.d3", mine["1.d3"])
    next_key(p)
    p.expect(p.q("1.d4")).to_be_visible()
    p.saving(lambda: p.field(p.q("1.d4")).first.fill(mine["1.d4"]))
    for qid in ("1.d1", "1.d2", "1.d3", "1.d4"):
        assert draft(store, f"centre|{qid}|0")["value"] == mine[qid], qid
    assert p.shown.count() == 1
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    p.tap(p.button(CONTINUE))
    p.expect(p.q("1.1")).to_be_visible()  # the sitting opens at question 1.1 again, with the lists one tap away
    p.tap(p.button("Earlier answers"))
    assert squash(mine["1.d1"]) in p.text() and lines[0] in p.text(), p.text()
    clean(p)


def test_answering_the_goal_without_the_detour_goes_on_to_the_short_name(service, pages):
    url, _store, _ = service(blank)
    p = pages(url)
    p.tap(p.button(START))
    p.saving(lambda: p.field(p.q("1.1")).first.fill("Sail the Wren to Cawsand"))
    next_key(p)
    p.expect(p.q("1.1b")).to_be_visible()
    assert p.q("1.d1").count() == 0 or not p.q("1.d1").is_visible()
    clean(p)


# ================================================================ the test of done and its check
def test_the_check_reads_if_this_line_is_true_on_the_date_with_the_test_of_done_word_for_word(service, pages):
    url, store, _ = service(through_questions("centre", "1.8a"))  # 1.1 to 1.4a answered; 1.4b is the first unanswered
    text = {q["id"]: q["text"] for q in served(url, "centre")["questions"]}
    assert text["1.4b"] == "If this line is true on [date], is it done?"
    p = pages(url)
    p.tap(p.button(CONTINUE))
    p.expect(p.q("1.4b")).to_be_visible()
    assert squash(text["1.4b"].replace("[date]", long_date("2027-08-31"))) in squash(p.q("1.4b").inner_text())
    assert "[date]" not in p.text()
    line = draft(store, "centre|1.4a|0")["value"]
    assert squash(line) in p.text(), "the test of done, word for word"
    p.expect(tile(p, "1.4b", "Yes")).to_be_visible()
    p.expect(tile(p, "1.4b", NOT_QUITE)).to_be_visible()
    clean(p)


def test_not_quite_returns_to_1_4a_with_the_words_and_yes_goes_on(service, pages):
    url, store, _ = service(through_questions("centre", "1.8a"))
    p = pages(url)
    p.tap(p.button(CONTINUE))
    p.tap(tile(p, "1.4b", NOT_QUITE))
    p.expect(p.q("1.4a")).to_be_visible()
    assert p.field(p.q("1.4a")).first.input_value() == draft(store, "centre|1.4a|0")["value"], (
        "the words are there to rewrite"
    )
    p.saving(lambda: p.field(p.q("1.4a")).first.fill("A rewritten line."))
    next_key(p)
    p.expect(p.q("1.4b")).to_be_visible()
    p.saving(lambda: p.tap(tile(p, "1.4b", "Yes")))
    assert p.writes("save_draft")[-1]["value"] == "Yes" and p.writes("save_draft")[-1]["question"] == "1.4b"
    p.expect(p.q("1.8a")).to_be_visible()
    assert draft(store, "centre|1.4b|0")["value"] == "Yes"
    clean(p)


def test_the_date_may_be_left_not_yet_known(service, pages):
    url, _store, _ = service(through_questions("centre", "1.2"))
    p = pages(url)
    p.tap(p.button(CONTINUE))
    p.expect(p.q("1.2")).to_be_visible()
    p.expect(p.button(NOT_YET, p.q("1.2"))).to_be_visible()  # the date may be left unknown
    clean(p)


def test_a_date_left_unknown_drops_by_date_from_the_sentence(service, pages):
    def unknown_date(path):
        store, who = ai_store(path, AI)
        first = [e for e in entries("centre") if e["id"] in ("1.1", "1.1b")]
        save_entries(store, first, {}, who)
        save(store, body("1.2", MARK))
        return store, who

    url, _store, _ = service(unknown_date)
    p = pages(url)
    p.tap(p.button(CONTINUE))
    p.expect(p.q("1.3a")).to_be_visible()
    shown = p.q("1.3a").inner_text()
    assert "By [date]" not in shown and not re.search(r"\bBy \d", shown), shown
    assert "I will" in shown
    clean(p)


def test_a_date_that_is_known_is_written_into_the_sentence(service, pages):
    url, _store, _ = service(through_questions("centre", "1.3a"))
    p = pages(url)
    p.tap(p.button(CONTINUE))
    p.expect(p.q("1.3a")).to_be_visible()
    assert f"By {long_date('2027-08-31')}, I will" in squash(p.q("1.3a").inner_text())
    clean(p)


# ================================================================ whose goal it is
def test_a_goal_someone_else_expects_is_not_objected_to_and_asks_once_what_part_is_yours(service, pages):
    url, store, _ = service(through_checked("1.8a"))
    asked = {q["id"]: q["text"] for q in served(url, "centre")["questions"]}
    p = pages(url)
    p.tap(p.button(CONTINUE))
    p.expect(p.q("1.8a")).to_be_visible()
    choose(p, "1.8a", "one someone expects of you")
    next_key(p)
    p.expect(p.q("1.8b")).to_be_visible()
    assert squash(asked["1.8b"]) in squash(p.q("1.8b").inner_text())  # `What part of it is yours?`
    assert p.page.locator('[role="alert"]:visible').count() == 0, "the app does not object"
    assert draft(store, "centre|1.8a|0")["value"] == "one someone expects of you"
    clean(p)


def test_a_goal_that_is_the_persons_own_does_not_ask_what_part_is_yours(service, pages):
    url, _store, _ = service(through_checked("1.8a"))
    p = pages(url)
    p.tap(p.button(CONTINUE))
    choose(p, "1.8a", "yours")
    next_key(p)
    p.expect(p.q("1.9")).to_be_visible()
    assert p.q("1.8b").count() == 0 or not p.q("1.8b").is_visible()
    clean(p)


# ================================================================ the why
def test_the_reasons_are_four_tiles_to_tick_with_no_total(service, pages):
    url, store, _ = service(through_checked("1.9"))
    choices = next(q for q in served(url, "centre")["questions"] if q["id"] == "1.9")["choices"]
    p = pages(url)
    p.tap(p.button(CONTINUE))
    p.expect(p.q("1.9")).to_be_visible()
    for label in choices:
        p.expect(tile(p, "1.9", label)).to_have_attribute("aria-pressed", "false")
    assert p.page.locator('#setup input[type="checkbox"]:visible').count() == 0, "tiles, not checkboxes"
    # the page saves the moment a tile is tapped, so each tap is where the save is awaited
    p.saving(lambda: p.tap(tile(p, "1.9", choices[1])))
    p.saving(lambda: p.tap(tile(p, "1.9", choices[3])))
    p.expect(tile(p, "1.9", choices[1])).to_have_attribute("aria-pressed", "true")
    assert re.search(r"\b[0-9]+ of [0-9]+ (ticked|chosen|selected)\b", p.text()) is None, "nothing is added up"
    next_key(p)
    assert draft(store, "centre|1.9|0")["value"] == [choices[1], choices[3]]
    clean(p)


# ================================================================ the price (2.7a and 2.7b of the part `cost-and-obstacles`)
def test_only_a_part_whose_needs_hold_offers_do_this_now(service, pages):
    url, _store, _ = service(lambda path: centre_kept(path))
    p = pages(url)
    p.tap(p.button("Menu"))
    p.tap(role_named(p, "Setup questions"))
    ready = p.page.locator('[data-part="cost-and-obstacles"]')
    p.expect(ready).to_be_visible()
    p.expect(p.button("Do this now", ready)).to_have_count(1)
    # A part whose needs do not hold is not offered: it has no row at all (Story 7.2, as the Setup questions list draws it).
    p.expect(p.page.locator('[data-part="start"]')).to_have_count(0)  # needs the ring kept, which it is not
    clean(p)


def test_no_on_the_price_says_what_could_change_and_offers_to_reopen_the_first_part_or_go_on(service, pages):
    url, store, _ = service(cost_waiting("2.7b"))
    note = served(url, "cost-and-obstacles")["session"]["screen_notes"]
    assert PRICE_NO in note
    p = pages(url)
    open_part(p, "cost-and-obstacles")
    p.expect(p.q("2.7b")).to_be_visible()
    choose(p, "2.7b", "No")
    p.expect(p.page.get_by_text(PRICE_NO)).to_be_visible()
    reopen = p.page.get_by_role("button", name=re.compile("reopen", re.I))
    p.expect(reopen).to_have_count(1)
    p.expect(p.button("Go on as it is")).to_have_count(1)
    assert draft(store, "centre|2.7b|0")["value"] == "No", "the answer is saved whichever way he goes"
    p.tap(p.button("Go on as it is"))
    p.expect(p.q("3.5")).to_be_visible()  # the next question of the part
    assert draft(store, "centre|2.7b|0")["value"] == "No"
    clean(p)


def test_other_answers_to_the_price_say_nothing_about_changing_anything(service, pages):
    url, _store, _ = service(cost_waiting("2.7b"))
    p = pages(url)
    open_part(p, "cost-and-obstacles")
    choose(p, "2.7b", "Yes")
    assert PRICE_NO not in p.text()
    assert p.page.get_by_role("button", name=re.compile("reopen", re.I)).count() == 0
    clean(p)


def test_reopening_the_first_part_and_keeping_it_returns_to_2_7a_with_the_cost_answers_kept(service, pages):
    url, store, _ = service(cost_waiting("2.7b"))
    p = pages(url)
    open_part(p, "cost-and-obstacles")
    choose(p, "2.7b", "No")
    p.tap(p.page.get_by_role("button", name=re.compile("reopen", re.I)))
    p.expect(p.q("1.1")).to_be_visible()  # the first part, with the answers kept
    assert p.field(p.q("1.1")).first.input_value() != ""
    shown = "() => { const q = document.querySelector('#setup [data-question]:not([aria-busy=true])'); return q ? q.dataset.question : null; }"
    for _ in range(20):  # go through the part's questions: each already holds its kept words
        # a screen or the Keep screen is on show: between two questions the page holds a gap card, which is neither
        p.page.wait_for_function(
            f"() => ({shown})() !== null || [...document.querySelectorAll('button')].some(b => b.textContent.trim() === 'Keep these answers')"
        )
        if p.button("Keep these answers").count():
            break
        before = p.page.evaluate(shown)
        next_key(p)
        # wait for the next screen (another question, or the Keep screen, which takes a few reads to appear)
        p.page.wait_for_function(
            f"() => ({shown})() !== {json.dumps(before)} || [...document.querySelectorAll('button')].some(b => b.textContent.trim() === 'Keep these answers')"
        )
    p.expect(p.button("Keep these answers")).to_be_visible()
    p.tap(p.button("Keep these answers"))
    p.expect(p.q("2.7a")).to_be_visible()  # back where he was
    assert draft(store, "centre|2.7a|0") is not None and draft(store, "centre|2.7b|0")["value"] == "No"
    clean(p, allowed=1)
