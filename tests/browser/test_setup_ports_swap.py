# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""The old Keep screen's tests, ported to the shell at `/`. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_ports_swap.py

Ported from the retired `test_keep_screen_fixreh3.py` (the Keep screen in plain words, one sweep per part), `test_fix_rehearsal_4_browser.py` (no doubled
full stop after a placeholder), `test_keep_screen_values_fixreh1.py` (the long date and its ISO edit field, 4.7's goal and because words) and
`test_keep_browser_12c.py` (no 1.4a draft: it stays a draft and the Keep writes nothing; the time zone goes with the first Keep and not the next).
Hooks as `support_setup_app.py` has them: `Continue your setup` opens the Keep screen `#keep` when every question of the part is answered; each answer is
`[data-key="<draft key>"]` with its question (and, for a Habit's question, the Habit's name) as `.sremind` lines; `Edit` opens a field; `Kept.` after.
The store builders are copied from the retired file, never imported from it.
"""

import json
import re

import pytest
from support_keep_session import ai_store, node_count
from support_keepv2 import SEED_IDS, TITLES, Sitting, seeded
from support_polling import watch_for
from support_setup_app import (
    AI,
    BROWSER,
    BROWSER_ZONE,
    CONTINUE,
    KEEP_BUTTON,
    body,
    clean,
    entries,
    long_date,
    pages,  # noqa: F401
    ring_waiting,
    save,
    save_entries,
    service,  # noqa: F401
)

pytestmark = [pytest.mark.browser, BROWSER]

ISO = "2027-08-31"
WORDS = "Restore the transom"
HULL = SEED_IDS["new:4.1.1"]  # g-a: the goal of the seeded block and routine
HULL_TITLE = TITLES["new:4.1.1"]
NO_TEST_OF_DONE = "This stays a draft until it has a test of done."
RAW_KEY = re.compile(
    r"\b(mode|title|item|because|kind|weekdays|time[ _]slots|daily[ _]target|due[ _]date|target[ _]date|test[ _]of[ _]done|choice|position|make[ _]live|that[ _]is[ _]all)\s*:"
)  # lower case only: a label the page writes itself (`Test of done:`) is words, a raw key is not


# ---------------------------------------------------------------- stores (copied from the retired file: the invented person's answers saved through the AI)
def day1_checked(path, skip=()):
    """The centre's answers saved through the AI and the page's own check (1.4b) answered `Yes`: the part is ready to keep."""
    store, who = ai_store(path, AI)
    save_entries(store, entries("centre", skip=set(skip)), {}, who)
    save(store, body("1.4b", "Yes"))
    return store, who


def block_waiting(path):
    """The ring and the start are kept (related goals around the centre, one live); the hull's `block` drafts wait."""
    store, who = seeded(path, "start")
    save_entries(store, entries("block", scope="new:4.1.1"), SEED_IDS, who)
    return store, who


def routine_waiting(path):
    store, who = seeded(path, "block")
    save_entries(store, entries("routine", scope="new:4.1.1"), SEED_IDS, who)
    return store, who


def start_by_handle(path):
    """The ring is kept for real and 4.7 and 4.4 wait, saved with the HANDLE the AI had in mind."""
    sitting = Sitting(path)
    sitting.centre()
    sitting.save("ring")
    sitting.keep("ring")
    save_entries(sitting.store, entries("start"), {h: h for h in SEED_IDS}, sitting.who)
    return sitting.store, sitting.who


def start_waiting(path):
    """The ring is kept; 4.7 and 4.4 wait, saved with the id of the kept goal."""
    store, who = seeded(path, "ring")
    save_entries(store, entries("start"), {"new:4.1.1": SEED_IDS["new:4.1.1"]}, who)
    return store, who


# ---------------------------------------------------------------- the page
def role_named(p, name):
    page = p.page
    return (
        page.get_by_role("button", name=name, exact=True)
        .or_(page.get_by_role("link", name=name, exact=True))
        .or_(page.get_by_role("menuitem", name=name, exact=True))
    )


def open_keep(p, part=None, scope=None):
    """The Keep screen of a part whose every question is answered. By default the part the day's `Continue your setup` key opens; with `part`, the
    part's row of `Menu`, `Setup questions` (a goal's block and routine are told apart by `scope`), whose `Do this now` opens on `#keep`."""
    if part is None:
        p.tap(p.button(CONTINUE))
    else:
        p.tap(p.page.get_by_role("button", name=re.compile(r"^Menu\b")))
        p.tap(role_named(p, "Setup questions"))
        row = p.page.locator(f'[data-part="{part}"]' + (f'[data-scope="{scope}"]' if scope else ""))
        p.expect(row).to_be_visible()
        p.tap(p.button("Do this now", row))
    p.expect(p.page.locator("#keep")).to_be_visible()
    p.expect(p.button(KEEP_BUTTON)).to_have_count(1)
    p.expect(p.page.locator("#keep [data-key]").first).to_be_visible()


def block(p, key):
    return p.page.locator(f'#keep [data-key="{key}"]')


def words_of(p, key):
    found = block(p, key)
    p.expect(found).to_have_count(1)
    return found.inner_text()


def questions_of(p, prefix, mark=None):
    """The question lines (the `.sremind` paragraphs that are not 'through <AI>') of each block whose key starts with `prefix`."""
    blocks = p.page.locator(f'#keep [data-key^="{prefix}"]')
    assert blocks.count() >= 1, prefix
    lines = []
    for i in range(blocks.count()):
        texts = [t.strip() for t in blocks.nth(i).locator(".sremind").all_inner_texts()]
        lines.append([t for t in texts if not t.startswith("through ") and (mark is None or mark in t)])
    return lines


def keeps(p):
    return [w for w in p.writes("keep_session") if not w.get("dry_run")]


# ---------------------------------------------------------------- the Keep screen in plain words, one sweep per part
def problems_in(text):
    found = []
    for name, pattern in {
        "an unfilled placeholder": r"\[[^\]]*\]",
        "a handle": r"new:",
        "a draft key": r"draft:",
        "a joined key": r"\|",
        "an ISO date": r"\b\d{4}-\d{2}-\d{2}\b",
        "a snake_case word": r"\b[a-z]+_[a-z]+\b",
        "a doubled full stop": r"\.\.",
    }.items():
        found += [f"{name}: {m.group(0)!r}" for m in re.finditer(pattern, text)]
    found += [f"a raw object key: {m.group(0)!r}" for m in RAW_KEY.finditer(text)]
    return found


STORES = {
    "centre": (day1_checked, None),
    "ring": (ring_waiting, None),
    "start": (start_by_handle, None),
    "block": (block_waiting, HULL),
    "routine": (routine_waiting, HULL),
}


@pytest.mark.parametrize("part", list(STORES))
def test_the_keep_screen_of_each_part_is_plain_words(service, pages, part):
    build, scope = STORES[part]
    url, _store, _ = service(build)
    p = pages(url, path="/")
    open_keep(p, part, scope)
    assert p.page.locator("#keep [data-key]").count() >= 1  # guard: there are answers on the screen
    text = p.page.locator("#keep").inner_text()
    assert problems_in(text) == [], text
    clean(p)


def test_the_sweep_looks_at_text_that_has_these_faults(service, pages):  # noqa: ARG001
    """The sweep's own twin: the same patterns find each fault in the text the rehearsal showed (so a screen that passes is not just a blind scan)."""
    shown = "5.4 new:5.3.3 | 5.9 due date: 2026-12-13 | mode: time_slots | draft:g-a|5.1|3 | [related goal] | transom.."
    assert len(problems_in(shown)) >= 7
    assert problems_in("She is on 13 December 2026: sail the Wren, test of done.") == []


# ---------------------------------------------------------------- no doubled full stop after a placeholder
def with_goal(p, value):
    """Every script the page reads comes back with the related goal's words set to `value`."""

    def handler(route):
        response = route.fetch()
        data = response.json()
        if isinstance(data.get("placeholders"), dict):
            data["placeholders"] = {**data["placeholders"], "related goal": value}
        route.fulfill(
            response=response, body=json.dumps(data), headers={**response.headers, "content-type": "application/json"}
        )

    p.page.route(re.compile(r".*/api/setup/script.*"), handler)


@pytest.mark.parametrize("ending", [".", "!", "?"])
def test_a_value_that_ends_with_a_mark_is_not_followed_by_a_second_full_stop(service, pages, ending):
    url, _store, _ = service(block_waiting)
    p = pages(url, path="/", load=False)
    with_goal(p, WORDS + ending)
    p.load()
    open_keep(p, "block", HULL)
    asked = [line for lines in questions_of(p, f"{HULL}|5.1|", WORDS) for line in lines]
    assert asked, "no question of 5.1 names the goal"
    for q in asked:
        assert WORDS + ending in q, q  # the person's words stay whole
        assert not re.search(r"[.!?]\.", q), q  # and no `..`, `!.` or `?.` after them


def test_a_value_without_a_mark_still_gets_the_questions_own_full_stop(service, pages):
    """Twin: the fix removes the double, not the question's own full stop."""
    url, _store, _ = service(block_waiting)
    p = pages(url, path="/", load=False)
    with_goal(p, WORDS)
    p.load()
    open_keep(p, "block", HULL)
    asked = [line for lines in questions_of(p, f"{HULL}|5.1|", WORDS) for line in lines]
    assert asked and all(q.rstrip().endswith(WORDS + ".") for q in asked), asked


# ---------------------------------------------------------------- 1.2: the date, and 4.7: the chosen goal
def test_a_date_answer_is_shown_the_long_way_and_its_edit_field_holds_the_iso_value(service, pages):
    url, _store, _ = service(day1_checked)
    p = pages(url, path="/")
    open_keep(p)
    text = words_of(p, "centre|1.2|0")
    assert long_date(ISO) in text and long_date(ISO) == "31 August 2027", text
    assert ISO not in text, text  # the date is shown once, in words, never as its ISO value
    assert not re.search(r"\b\d{4}-\d{2}-\d{2}\b", p.page.locator("#keep").inner_text()), (
        "no ISO date anywhere on the screen"
    )
    p.tap(
        p.button("Edit", block(p, "centre|1.2|0"))
    )  # twin: the display changes, the stored value and the date input do not
    p.expect(block(p, "centre|1.2|0").locator("input[type=date]")).to_have_value(ISO)
    clean(p)


def test_a_sentence_answer_is_still_shown_word_for_word(service, pages):
    url, _store, _ = service(day1_checked)
    p = pages(url, path="/")
    open_keep(p)
    sentence = next(e["value"] for e in entries("centre") if e["id"] == "1.1")
    assert sentence in words_of(p, "centre|1.1|0")


def test_4_7_shows_the_chosen_goals_title_and_the_because_words_and_no_key_or_id(service, pages):
    url, _store, _ = service(start_waiting)
    p = pages(url, path="/")
    open_keep(p, "start")
    text = words_of(p, "centre|4.7|0")
    assert HULL_TITLE in text, text
    assert "No sound hull, no boat: the rigging, the trailer and the sailing all wait for it." in text, text
    assert "because:" not in text and "item:" not in text and "new:" not in text and HULL not in text, text
    clean(p)


# ---------------------------------------------------------------- no 1.4a answer: the part cannot be kept
def test_without_a_1_4a_answer_the_part_opens_on_that_question_and_offers_no_keep_and_writes_nothing(service, pages):
    """The old screen showed `This stays a draft until it has a test of done.` and refused a Keep. In the shell a part with a question unanswered opens on
    that question, so the Keep key does not exist: the refusal is as strong (nothing can be kept, nothing is written); the sentence itself only shows
    for what the dry run holds back."""
    url, store, _ = service(lambda path: day1_checked(path, skip=("1.4a",)))
    p = pages(url, path="/")
    p.tap(p.button(CONTINUE))
    p.expect(p.q("1.4a")).to_be_visible()
    assert p.page.locator("#keep:visible").count() == 0 and p.button(KEEP_BUTTON).count() == 0
    p.tap(p.button("Next"))  # an empty answer does not move on
    watch_for(
        p.page, lambda: not p.q("1.4a").is_visible(), 0.4
    )  # the window is the test's subject: the screen must not change
    p.expect(p.q("1.4a")).to_be_visible()
    assert node_count(store) == 0 and keeps(p) == [] and p.writes("keep_session") == []
    clean(p)


def test_with_a_1_4a_draft_the_keep_goes_through_and_says_kept(service, pages):  # the twin of the refusal above
    url, store, _ = service(day1_checked)
    p = pages(url, path="/")
    open_keep(p)
    assert NO_TEST_OF_DONE not in p.page.locator("#keep").inner_text()
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    assert node_count(store) > 0, "the centre was written"
    clean(p)


# ---------------------------------------------------------------- the time zone goes with the first Keep and not the next
def test_the_first_keep_on_an_empty_store_sends_the_browsers_time_zone_and_the_next_part_does_not(service, pages):
    def build(path):
        sitting = Sitting(path)
        sitting.save("centre")
        save(sitting.store, body("1.4b", "Yes"))
        sitting.save("ring")
        return sitting.store, sitting.who

    url, store, _ = service(build)
    p = pages(url, path="/")
    open_keep(p)
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    p.tap(p.button(CONTINUE))  # on the `Kept.` screen: back to the day, which offers the next part (the ring)
    p.expect(p.page.get_by_text("2 of 6")).to_be_visible()
    p.tap(p.button(CONTINUE))
    p.expect(p.page.locator("#keep [data-key]").first).to_be_visible()
    p.expect(p.button(KEEP_BUTTON)).to_have_count(1)
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.locator("#keep")).to_contain_text("Kept.")
    first, second = keeps(p)
    assert first["time_zone"] == BROWSER_ZONE, first
    assert "time_zone" not in second, second
    assert first["session"] == "centre" and second["session"] == "ring"
    clean(p)
