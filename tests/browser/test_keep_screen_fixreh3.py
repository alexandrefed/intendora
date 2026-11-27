# ruff: noqa: F811
"""Slice fix-rehearsal-3, finding C: the Keep screen in plain words. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Skipped unless INTENDORA_BROWSER=1.

Run on the browser test machine:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_keep_screen_fixreh3.py

The Keep screen is built in the page from the served script and the dry run, so there is no server-side view of its text: these tests read what the screen shows.
What the rehearsal showed, and what is pinned (every refusal beside its twin):
  * the sweep, one test per part of the main run (centre, ring, start, block, routine of the first goal): the screen's text holds no unfilled placeholder `[...]`,
    no handle `new:`, no draft key `draft:` or `|`, no ISO date, no raw object key (`mode:`, `title:`, `due date:`, `test of done:`... lower case, with or without the underscore),
    and no snake_case word. (Derived: 5.3's answer, an object with a title, a test of done and a date, is shown as words too, so the sweep reaches it.)
  * 5.1 and 5.r name the goal where the script says `[related goal]`;
  * 5.3's question quotes the goal's own test of done (its 4.4 answer), not the centre's (1.4a);
  * 5.4 names the Milestone by its words, not `new:5.3.3`;
  * 5.9 names each Step with its date as the screen's own long date (`13 December 2026`);
  * 6.1 shows the chosen items' words;
  * 6.3 to 6.5b name their Habit; 6.5a and 6.5b show plain words, not object keys;
  * 4.7 names the goal chosen when the answer was saved with the handle the AI had in mind (after the ring was kept, the drafts that gave the handle its title are gone).
Not pinned (builder's choice): the exact sentence that joins a Habit's name or a Step's name to its answer.
"""

import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))

from support_keepv2 import HULL_TEST, SEED_IDS, TITLES, Sitting, block_items, entries, save_entries  # noqa: E402
from test_keep_browser_12c import (  # noqa: E402,F401  (fixtures and helpers of the screen's own tests)
    block_waiting,
    centre_kept_ring_waiting,
    clean,
    day1_checked,
    long_date,
    pages,
    routine_waiting,
    service,
)
from test_keep_screen_values_fixreh1 import start_waiting  # noqa: E402

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

HULL = SEED_IDS["new:4.1.1"]  # g-a: the goal of the seeded block and routine
HULL_TITLE = TITLES["new:4.1.1"]
CENTRE_TEST = "She is on Cawsand beach and I sailed her there alone."
ITEMS = block_items()  # {"1": "Strip the old varnish off the hull", ...}
THREE, FOUR = ITEMS["3"], ITEMS["4"]  # the two items typed `repeated`: the routine's Habits
REF = f"draft:{HULL}|5.1|"
MILESTONE_3 = "all the old varnish is off and every plank that needs replacing has a chalk cross on it."

RAW_KEY = re.compile(
    r"\b(mode|title|item|because|kind|weekdays|time[ _]slots|daily[ _]target|due[ _]date|target[ _]date|test[ _]of[ _]done|choice|position|make[ _]live|that[ _]is[ _]all)\s*:"
)  # lower case only: a label the page writes itself (`Test of done:`) is words, a raw key is not


def start_by_handle(path):
    """The ring is kept for real and 4.7 and 4.4 wait, saved with the HANDLE the AI had in mind (the ring's drafts, which gave the handle its title, are gone)."""
    sitting = Sitting(path)
    sitting.centre()
    sitting.save("ring")
    sitting.keep("ring")
    save_entries(sitting.store, entries("start"), {h: h for h in SEED_IDS}, sitting.who)
    return sitting.store, sitting.who


def screen(p):
    return p.keep_view.inner_text()


def words_of(p, key):
    block = p.block(key)
    p.expect(block).to_have_count(1)
    return block.inner_text()


def questions_of(p, prefix):
    """The question line of each block whose key starts with `prefix`."""
    blocks = p.page.locator(f'#keep [data-key^="{prefix}"]')
    assert blocks.count() >= 1, prefix
    return [blocks.nth(i).locator(".keep-question").first.inner_text() for i in range(blocks.count())]


# ---------------------------------------------------------------- the sweep, one test per part
def problems_in(text):
    found = []
    for name, pattern in {
        "an unfilled placeholder": r"\[[^\]]*\]",
        "a handle": r"new:",
        "a draft key": r"draft:",
        "a joined key": r"\|",
        "an ISO date": r"\b\d{4}-\d{2}-\d{2}\b",
        "a snake_case word": r"\b[a-z]+_[a-z]+\b",
    }.items():
        found += [f"{name}: {m.group(0)!r}" for m in re.finditer(pattern, text)]
    found += [f"a raw object key: {m.group(0)!r}" for m in RAW_KEY.finditer(text)]
    return found


STORES = {
    "centre": day1_checked,
    "ring": centre_kept_ring_waiting,
    "start": start_by_handle,
    "block": block_waiting,
    "routine": routine_waiting,
}


@pytest.mark.parametrize("part", list(STORES))
def test_the_keep_screen_of_each_part_is_plain_words(service, pages, part):
    url, _store, _ = service(STORES[part])
    p = pages(url)
    p.open_keep()
    text = screen(p)
    assert len(p.keep_view.locator("[data-key]").all()) >= 1  # guard: there are answers on the screen
    assert problems_in(text) == [], text
    clean(p)


def test_the_sweep_looks_at_text_that_has_these_faults(service, pages):
    """The sweep's own twin: the same patterns find each fault in the text the rehearsal showed (so a screen that passes is not just a blind scan)."""
    shown = "5.4 new:5.3.3 | 5.9 due date: 2026-12-13 | mode: time_slots | draft:g-a|5.1|3 | [related goal]"
    assert len(problems_in(shown)) >= 6
    assert problems_in("She is on 13 December 2026: sail the Wren, test of done.") == []


# ---------------------------------------------------------------- 5.1 and 5.r: [related goal]
def test_5_1_and_5_r_name_the_goal_not_the_placeholder(service, pages):
    url, _store, _ = service(block_waiting)
    p = pages(url)
    p.open_keep()
    asked = questions_of(p, f"{HULL}|5.1|") + questions_of(p, f"{HULL}|5.r|")
    assert asked and all(HULL_TITLE in q for q in asked), asked
    assert "[" not in " ".join(asked)


def test_what_the_person_wrote_in_5_1_is_still_shown_word_for_word(service, pages):
    """Twin: only the question's placeholder changes; the answers do not."""
    url, _store, _ = service(block_waiting)
    p = pages(url)
    p.open_keep()
    for number, title in ITEMS.items():
        assert title in words_of(p, f"{HULL}|5.1|{number}"), number


# ---------------------------------------------------------------- 5.3: the goal's own test of done
def test_5_3_quotes_the_goals_own_test_of_done_and_not_the_centres(service, pages):
    url, _store, _ = service(block_waiting)
    p = pages(url)
    p.open_keep()
    asked = questions_of(p, f"{HULL}|5.3|")
    assert len(asked) == 3
    for q in asked:
        assert HULL_TEST in q, q
        assert CENTRE_TEST not in q, q


# ---------------------------------------------------------------- 5.4: the Milestone by its words
def test_5_4_names_the_milestone_by_its_words(service, pages):
    url, _store, _ = service(block_waiting)
    p = pages(url)
    p.open_keep()
    text = words_of(p, f"{HULL}|5.4|0")
    assert MILESTONE_3 in text or MILESTONE_3.rstrip(".") in text, text
    assert "new:" not in text and "5.3.3" not in text, text


# ---------------------------------------------------------------- 5.9: the Steps with their dates
def test_5_9_names_each_step_with_its_date_in_the_screens_long_form(service, pages):
    url, _store, _ = service(block_waiting)
    p = pages(url)
    p.open_keep()
    text = words_of(p, f"{HULL}|5.9|0")
    for title, iso in (
        (ITEMS["1"], "2026-12-13"),
        (ITEMS["5"], "2026-11-02"),
    ):
        assert title in text, (title, text)
        assert long_date(iso) in text, (iso, text)
    assert not re.search(r"\d{4}-\d{2}-\d{2}", text), text


# ---------------------------------------------------------------- 6.1 and 6.3 to 6.5b
def test_6_1_shows_the_words_of_the_chosen_items_most_important_first(service, pages):
    url, _store, _ = service(routine_waiting)
    p = pages(url)
    p.open_keep()
    text = words_of(p, f"{HULL}|6.1|0")
    assert THREE in text and FOUR in text, text
    assert text.index(THREE) < text.index(FOUR), text  # the order of the list
    assert "draft:" not in text and "5.1" not in text, text


@pytest.mark.parametrize("question", ["6.3", "6.4", "6.5a", "6.5b"])
@pytest.mark.parametrize("number, title", [("3", THREE), ("4", FOUR)], ids=["first-habit", "second-habit"])
def test_6_3_to_6_5b_name_their_habit(service, pages, question, number, title):
    url, _store, _ = service(routine_waiting)
    p = pages(url)
    p.open_keep()
    text = words_of(p, f"{HULL}|{question}|{REF}{number}")
    assert title in text, text
    other = FOUR if number == "3" else THREE
    assert other not in text, text  # the twin: each block names its own Habit, not both


def test_6_5a_and_6_5b_show_plain_words_for_the_times_and_the_days(service, pages):
    url, _store, _ = service(routine_waiting)
    p = pages(url)
    p.open_keep()
    first_times = words_of(p, f"{HULL}|6.5a|{REF}3")
    assert "any time in the evening" in first_times, first_times
    second_times = words_of(p, f"{HULL}|6.5a|{REF}4")
    assert "in the morning" in second_times, second_times
    second_days = words_of(p, f"{HULL}|6.5b|{REF}4").lower()
    assert "sunday" in second_days, second_days
    for text in (first_times, second_times, second_days):
        assert problems_in(text) == [], text


# ---------------------------------------------------------------- 4.7: the goal chosen
def test_4_7_names_the_goal_chosen_when_it_was_saved_with_the_handle(service, pages):
    url, _store, _ = service(start_by_handle)
    p = pages(url)
    p.open_keep()
    text = words_of(p, "centre|4.7|0")
    assert HULL_TITLE in text, text
    assert "No sound hull, no boat: the rigging, the trailer and the sailing all wait for it." in text, text
    assert "new:" not in text and "because:" not in text and "item:" not in text, text


def test_4_7_names_the_goal_chosen_when_it_was_saved_with_the_id(service, pages):
    """Twin: the id of the kept goal (what the position hands out now) was already shown by its title."""
    url, _store, _ = service(start_waiting)
    p = pages(url)
    p.open_keep()
    text = words_of(p, "centre|4.7|0")
    assert HULL_TITLE in text and SEED_IDS["new:4.1.1"] not in text, text
