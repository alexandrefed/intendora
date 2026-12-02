"""Slice 12b5: the setup in the `/app` shell asks one question per screen from the served script, saves as the person types, offers `Not yet known`
and `Add another`, and keeps typed text offline until `Retry`. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_questions_app.py

Story 7.2. The DOM and the words are in `support_setup_app.py` (read its docstring first); this file adds nothing to them but the checks.

Mapping of the check's words to script version 2 (derived): the old label `Sitting A · 1 of 2` is the served label of the open part, here
`First sitting · 1 of 6` (part `centre`); the test reads it from the service and never types it. "The file's text verbatim" is the served question text.
The question numbers keep their 1.5 numbers in version 2 (1.1, 1.1b, 1.2, 1.3a, 1.4a ... are in the part `centre`; 4.1 to 4.6 in `ring`).

What each test pins (a must-refuse case sits beside each must-allow case):
    entry                 blank store: `Start with your main Goal` and no grid; the loaded twin: the grid and no such key
    one question          one `[data-question]` visible, its text verbatim, the part's label, no timer, score or percentage
    one material          pit fields (inset, 16 px or more, enterkeyhint), no bare checkbox, radio or select, one primary key, 44 px targets, no overflow
    saving                a pause saves (few writes, `base_rev` from the second), `Saved as a draft.` only after the answer; typing never shows `Offline`
    Not yet known         offered on 1.1 and saved as {"not_yet_known": true}; never on 1.4a; `Skip` on the optional 1.1b
    coming back           opens the first unanswered question with a reminder of the answer before it and `Earlier answers` one tap away
    repeated question     4.1: each item on its own screen, `Add another`, `That is all`
    offline               `Offline · this answer is not saved yet`, the text stays, `Retry` saves; a twin that never goes offline shows neither
    phone contract        the CSRF header on every write when the meta exists, none without it; nothing polls
"""

# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
import re

import pytest
from support_polling import watch_for
from support_setup_app import (
    BROWSER,
    CONTINUE,
    DESKTOP,
    KEEP_BUTTON,  # noqa: F401
    NOT_YET,
    OFFLINE,
    SAVED,
    START,
    blank,
    centre_kept,
    clean,
    draft,
    mod,
    pages,  # noqa: F401
    part_label,
    question_text,
    served,
    service,  # noqa: F401
    squash,
    through_questions,
)

pytestmark = [pytest.mark.browser, BROWSER]

MARK = {"not_yet_known": True}


def loaded(demo):
    def build(path):
        store = mod("store").open_store(str(path))
        mod("loader").load_grid(store, demo)
        return store

    return build


def start(p):
    p.tap(p.button(START))
    p.expect(p.q("1.1")).to_be_visible()


def open_next(p):
    p.tap(p.button(CONTINUE))
    p.expect(p.shown.first).to_be_visible()


# ================================================================ entry
def test_a_blank_store_shows_start_with_your_main_goal_and_no_wall_of_squares(service, pages):
    url, _store, _ = service(blank)
    p = pages(url)
    p.expect(p.button(START)).to_be_visible()
    assert p.page.locator('[role="grid"]:visible').count() == 0, "the 81-square wall is never the blank start"
    assert p.page.locator('[role="gridcell"]:visible').count() == 0
    assert p.button(CONTINUE).count() == 0, "nothing was answered, so there is nothing to continue"
    clean(p)


def test_a_loaded_grid_shows_the_grid_and_no_start_key(service, pages, demo):
    url, _store, _ = service(loaded(demo))
    p = pages(url)
    p.expect(p.page.locator('[role="grid"]')).to_be_visible()
    assert p.page.locator('[role="gridcell"]:visible').count() == 81
    assert p.button(START).count() == 0
    assert START not in p.text()
    clean(p)


# ================================================================ one question per screen
def test_the_first_question_is_alone_on_its_screen_with_the_files_words_and_the_parts_label(service, pages):
    url, _store, _ = service(blank)
    text, label = question_text(url, "centre", "1.1"), part_label(url, "centre")
    p = pages(url)
    start(p)
    assert p.shown.count() == 1, "one question per screen"
    assert squash(text) in squash(p.q("1.1").inner_text()), (text, p.q("1.1").inner_text())
    assert squash(question_text(url, "centre", "1.2")) not in p.text(), "the next question is not on this screen"
    p.expect(p.page.get_by_text(label, exact=True)).to_be_visible()  # `First sitting · 1 of 6`
    p.expect(p.page.get_by_role("textbox", name=re.compile(re.escape(text[:40])))).to_have_count(1)
    shown = p.text()
    assert "%" not in shown and not re.search(r"\b\d+\s*(minutes?|min|seconds?)\b", shown), shown
    assert p.page.locator('[role="timer"], [role="progressbar"], progress, meter').count() == 0
    clean(p)


def test_the_screen_is_cut_from_the_one_material_and_fits_a_phone(service, pages):
    url, _store, _ = service(blank)
    p = pages(url)
    start(p)
    field = p.field().first
    style = field.evaluate(
        "e => { const c = getComputedStyle(e); return {size: parseFloat(c.fontSize), shadow: c.boxShadow, hint: e.getAttribute('enterkeyhint'), mode: e.getAttribute('inputmode')}; }"
    )
    assert style["size"] >= 16, "a text field at 16 px or more, so a phone does not zoom"
    assert "inset" in style["shadow"], "a pit pressed into the slab"
    assert style["hint"], "an enterkeyhint on the field"
    assert p.page.locator('select:visible, input[type="checkbox"]:visible, input[type="radio"]:visible').count() == 0
    green = p.page.evaluate(
        "() => { const e = document.createElement('i'); e.style.background = 'var(--ember-end)'; document.body.append(e); const c = getComputedStyle(e).backgroundColor; e.remove(); return c; }"
    )
    keys = p.page.locator("#setup button:visible")
    sizes = keys.evaluate_all(
        "(els) => els.map(e => ({name: e.innerText.trim(), h: e.getBoundingClientRect().height, bg: getComputedStyle(e).backgroundColor}))"
    )
    primaries = [k for k in sizes if k["bg"] == green]
    assert len(primaries) == 1, ("exactly one primary key per screen", sizes)
    assert primaries[0]["h"] >= 56, primaries
    assert all(k["h"] >= 44 for k in sizes), ("every key is at least 44 px tall", sizes)
    assert p.page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    clean(p)


def test_the_screen_fits_a_desktop_too(service, pages):
    url, _store, _ = service(blank)
    p = pages(url, size=DESKTOP)
    start(p)
    assert p.page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    assert p.shown.count() == 1
    clean(p)


def test_back_returns_to_the_question_before_with_the_typed_words_still_there(service, pages):
    url, _store, _ = service(through_questions("centre", "1.1b"))  # 1.1 is answered through the AI
    p = pages(url)
    open_next(p)
    p.expect(p.q("1.1b")).to_be_visible()
    p.tap(p.button("Back"))
    p.expect(p.q("1.1")).to_be_visible()
    assert p.field(p.q("1.1")).first.input_value() != "", "the answer given before is in its field"
    assert p.shown.count() == 1
    clean(p)


# ================================================================ saving as he types
def test_a_pause_saves_the_draft_and_the_next_save_carries_the_base_revision(service, pages):
    url, store, _ = service(blank)
    p = pages(url)
    start(p)
    assert p.page.get_by_role("status").filter(has_text=SAVED).count() == 0, (
        "nothing is shown as saved before the first save"
    )
    first = "I want to sail across the Sound"
    p.field(p.q("1.1")).first.press_sequentially(first, delay=15)
    p.expect(p.page.get_by_role("status").filter(has_text=SAVED)).to_be_visible()
    writes = p.writes("save_draft")
    assert 1 <= len(writes) <= 3, ("a pause saves; each keystroke does not", len(writes))
    last = writes[-1]
    assert (last["session"], last["question"], last["value"]) == ("centre", "1.1", first), last
    assert str(last.get("item", "0")) == "0" and last.get("idempotency_key"), last
    saved = draft(store, "centre|1.1|0")
    assert saved and saved["value"] == first and saved["rev"] >= 1, saved
    before = len(p.writes("save_draft"))
    p.field(p.q("1.1")).first.press_sequentially(" alone", delay=15)
    p.expect(p.page.get_by_role("status").filter(has_text=SAVED)).to_be_visible()
    again = p.writes("save_draft")[before:]
    assert any(w.get("base_rev") == saved["rev"] for w in again), (
        "the second save names the revision it builds on",
        again,
        saved,
    )
    assert draft(store, "centre|1.1|0")["value"] == first + " alone"
    assert p.button("Retry").count() == 0 and OFFLINE not in p.text(), "online typing never says offline"
    clean(p)


def test_next_goes_on_to_the_following_question_with_the_answer_saved(service, pages):
    url, store, _ = service(blank)
    p = pages(url)
    start(p)
    p.field(p.q("1.1")).first.fill("Sail the Wren to Cawsand")
    p.tap(p.button("Next"))
    p.expect(p.q("1.1b")).to_be_visible()
    assert p.shown.count() == 1
    assert draft(store, "centre|1.1|0")["value"] == "Sail the Wren to Cawsand", (
        "the answer was saved by the time the next screen shows"
    )
    clean(p)


# ================================================================ Not yet known and Skip
def test_not_yet_known_is_offered_on_1_1_and_saved_as_the_marker(service, pages):
    url, store, _ = service(blank)
    p = pages(url)
    start(p)
    key = p.button(NOT_YET, p.q("1.1"))
    p.expect(key).to_have_attribute("aria-pressed", "false")
    p.saving(lambda: p.tap(key))
    p.expect(key).to_have_attribute("aria-pressed", "true")
    assert p.writes("save_draft")[-1]["value"] == MARK
    assert draft(store, "centre|1.1|0")["value"] == MARK
    clean(p)


def test_a_question_that_never_accepts_not_yet_known_does_not_offer_it(service, pages):
    url, _store, _ = service(through_questions("centre", "1.4a"))
    by_id = {q["id"]: q for q in served(url, "centre")["questions"]}
    assert by_id["1.4a"]["accepts_not_yet_known"] is False and by_id["1.1"]["accepts_not_yet_known"] is True
    p = pages(url)
    open_next(p)
    p.expect(p.q("1.4a")).to_be_visible()
    assert p.button(NOT_YET).count() == 0, "1.4a is never `Not yet known`"
    assert p.page.get_by_text(NOT_YET, exact=True).count() == 0
    clean(p)


def test_an_optional_question_is_passed_with_skip_and_never_opened_again(service, pages):
    url, store, _ = service(through_questions("centre", "1.1b"))
    p = pages(url)
    open_next(p)
    p.expect(p.q("1.1b")).to_be_visible()
    p.saving(lambda: p.tap(p.button("Skip")))
    p.expect(p.q("1.2")).to_be_visible()
    assert p.writes("save_draft")[-1].get("skip") is True
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    open_next(p)
    assert p.q("1.1b").count() == 0 or not p.q("1.1b").is_visible(), "coming back never opens a skipped question"
    p.expect(p.q("1.2")).to_be_visible()
    clean(p)


# ================================================================ coming back
def test_coming_back_opens_the_first_unanswered_question_with_a_reminder_and_the_ais_words_marked(service, pages):
    url, _store, _ = service(through_questions("centre", "1.3a"))  # 1.1, 1.1b and 1.2 were saved through the AI
    p = pages(url)
    p.expect(p.button(CONTINUE)).to_be_visible()
    p.expect(p.page.get_by_text(part_label(url, "centre"), exact=False).first).to_be_visible()
    open_next(p)
    p.expect(p.q("1.3a")).to_be_visible()
    assert p.shown.count() == 1
    assert "31 August 2027" in p.text(), "a one-line reminder of the answer just before it"
    earlier = p.button("Earlier answers")
    p.expect(earlier).to_have_attribute("aria-expanded", "false")
    p.tap(earlier)
    p.expect(earlier).to_have_attribute("aria-expanded", "true")
    assert "Wren" in p.text() and "through Replay Helper" in p.text(), p.text()
    clean(p)


def test_a_store_with_nothing_answered_has_nothing_to_continue(service, pages):
    url, _store, _ = service(blank)
    p = pages(url)
    assert p.button(CONTINUE).count() == 0 and p.button("Earlier answers").count() == 0
    clean(p)


# ================================================================ a repeated question
def test_each_part_of_the_goal_gets_its_own_screen_with_add_another_and_that_is_all(service, pages):
    url, store, _ = service(lambda path: centre_kept(path)[0])
    p = pages(url)
    open_next(p)
    p.expect(p.q("4.1")).to_be_visible()
    words = ["Repair the hull.", "Sand and varnish her.", "New sails and rigging."]
    for number, text in enumerate(words, 1):
        field = p.field(p.q("4.1")).first
        assert field.input_value() == "", "each item opens on an empty field"
        p.saving(lambda t=text, f=field: f.fill(t))
        if number < len(words):
            p.tap(p.button("Add another"))
            p.expect(p.field(p.q("4.1")).first).to_have_value("")
        assert draft(store, f"centre|4.1|{number}")["value"] == text
    p.saving(lambda: p.tap(p.button("That is all")))
    assert p.writes("save_draft")[-1].get("that_is_all") is True
    assert draft(store, "centre|4.1|end") is not None
    p.expect(p.q("4.2")).to_be_visible()
    clean(p)


def test_a_question_that_is_not_repeated_offers_neither_add_another_nor_that_is_all(service, pages):
    url, _store, _ = service(blank)
    p = pages(url)
    start(p)
    assert p.button("Add another").count() == 0 and p.button("That is all").count() == 0
    clean(p)


# ================================================================ offline
def test_offline_keeps_the_words_says_so_and_retry_saves_them(service, pages):
    url, store, _ = service(blank)
    p = pages(url)
    start(p)
    p.offline(True)
    words = "Typed with no network"
    p.field(p.q("1.1")).first.fill(words)
    p.expect(p.page.get_by_text(OFFLINE)).to_be_visible()
    assert p.page.get_by_role("status").filter(has_text=SAVED).count() == 0, "nothing is shown as saved before it is"
    assert p.field(p.q("1.1")).first.input_value() == words, "the typed text stays on the screen"
    assert draft(store, "centre|1.1|0") is None
    p.offline(False)
    with p.page.expect_response(lambda r: r.url.endswith("/api/ops/save_draft")):
        p.tap(p.button("Retry"))
    p.expect(p.page.get_by_role("status").filter(has_text=SAVED)).to_be_visible()
    assert draft(store, "centre|1.1|0")["value"] == words
    assert p.button("Retry").count() == 0 and OFFLINE not in p.text()
    clean(p, allowed=3)


# ================================================================ the phone contract
@pytest.mark.parametrize("csrf", ["csrf-token-12b5", None])
def test_every_write_carries_the_csrf_header_when_the_shell_has_the_meta_and_none_without_it(service, pages, csrf):
    url, _store, _ = service(blank)
    p = pages(url, csrf=csrf)
    start(p)
    p.saving(lambda: p.field(p.q("1.1")).first.fill("Words"))
    sent = p.write_requests()
    assert sent, "the answer was written"
    for path, _body, headers in sent:
        assert headers.get("intendora-csrf") == csrf, (path, headers)
    gets = [h for m, _p, _b, _q, h in p.requests if m == "GET"]
    assert all("intendora-csrf" not in h for h in gets), "only a write carries it"
    clean(p)


def test_nothing_is_polled_while_the_page_rests(service, pages):
    url, _store, _ = service(blank)
    p = pages(url)
    start(p)
    p.page.wait_for_load_state("networkidle")  # the start screen has been painted before the requests are counted
    before = len(p.requests)
    # the window is the test's subject: nothing may happen in it (nothing is polled while the page rests)
    watch_for(p.page, lambda: len(p.requests) != before, 3, 0.1)
    assert len(p.requests) == before, ("a resting page makes no request", p.requests[before:])
    clean(p)
