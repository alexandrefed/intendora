# ruff: noqa: F811
"""Slice fix-rehearsal-1, finding 3: the Keep screen showed raw values. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Skipped unless INTENDORA_BROWSER=1.

Run on the browser test machine:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_keep_screen_values_fixreh1.py

What the rehearsal showed on the Keep screen, and what is pinned (every refusal beside its twin):
  * 1.2 (a date answer) showed `2027-08-31`: it shows `31 August 2027`, as the page's own dates (the screen's `longDate`); the edit field of that answer still holds the
    ISO value `2027-08-31` (a date input takes nothing else), and a sentence answer (1.1) stays word for word;
  * 4.6 showed `new:4.1.1: 2`: a draft handle is shown as the title of its thing, with its place; no handle (`new:`) appears anywhere on the screen;
  * 4.2 showed `title: relationships and community`: an object answer is shown as its plain words, with no `title:` key in front;
  * (derived, same fault) 4.7's `{item, because}` shows the chosen goal's title and the person's because words, with no `because:` key and no goal id.
The existing 12c test that required the 1.2 draft's ISO text word for word (`test_the_keep_view_lists_every_answer...`) pinned the old wrong behaviour; it now skips date answers.
"""

import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))

from support_5c import body  # noqa: E402
from support_keepv2 import SEED_IDS, TITLES, entries, save, save_entries, seeded  # noqa: E402
from test_keep_browser_12c import (  # noqa: E402,F401  (fixtures and helpers of the screen's own tests)
    centre_kept_ring_waiting,
    clean,
    day1,
    long_date,
    pages,
    service,
)

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

ISO = "2027-08-31"


def start_waiting(path):
    """The ring is kept (six related goals, none live); 4.7 and 4.4 wait, saved with the handle the AI had in mind."""
    store, who = seeded(path, "ring")
    save_entries(store, entries("start"), {"new:4.1.1": SEED_IDS["new:4.1.1"]}, who)
    return store, who


# ---------------------------------------------------------------- 1.2: the date
def test_a_date_answer_is_shown_the_british_long_way_and_never_as_an_iso_date(service, pages):
    url, _store, _ = service(day1)
    p = pages(url)
    p.open_keep()
    block = p.block("centre|1.2|0")
    p.expect(block).to_have_count(1)
    text = block.inner_text()
    assert long_date(ISO) in text and long_date(ISO) == "31 August 2027", text
    assert ISO not in text, text
    assert not re.search(r"\b\d{4}-\d{2}-\d{2}\b", p.keep_view.inner_text().split("Keep these answers")[0]), (
        "no ISO date anywhere on the Keep screen"
    )
    clean(p)


def test_editing_the_date_answer_still_offers_the_iso_value_to_the_date_input(service, pages):
    """Twin: the display changes, the stored value and the date input do not."""
    url, _store, _ = service(day1)
    p = pages(url)
    p.open_keep()
    block = p.block("centre|1.2|0")
    p.button(block, "Edit").click()
    p.expect(block.locator("input[type=date]")).to_have_value(ISO)
    clean(p)


def test_a_sentence_answer_is_still_shown_word_for_word(service, pages):
    url, store, _ = service(day1)
    p = pages(url)
    p.open_keep()
    sentence = next(e["value"] for e in entries("centre") if e["id"] == "1.1")
    assert sentence in p.block("centre|1.1|0").inner_text()


# ---------------------------------------------------------------- 4.6 and 4.2: handles and objects
def test_4_6_shows_each_goals_title_and_its_place_and_no_handle_anywhere(service, pages):
    url, _store, _ = service(centre_kept_ring_waiting)
    p = pages(url)
    p.open_keep()
    block = p.block("centre|4.6|0")
    p.expect(block).to_have_count(1)
    lines = [ln for ln in block.inner_text().splitlines() if ln.strip()]
    places = {"new:4.1.1": 2, "new:4.1.4": 3, "new:4.2.1": 8}  # the fixture's own 4.6 answer
    for handle, place in places.items():
        title = TITLES[handle]
        mine = [ln for ln in lines if title in ln]
        assert mine, (title, lines)
        assert re.search(rf"(?<!\d){place}(?!\d)", mine[0]), (title, place, mine[0])
    assert "new:" not in p.keep_view.inner_text(), p.keep_view.inner_text()
    clean(p)


def test_4_2_shows_the_added_goal_as_its_words_not_as_a_title_key(service, pages):
    url, _store, _ = service(centre_kept_ring_waiting)
    p = pages(url)
    p.open_keep()
    text = p.block("centre|4.2|0").inner_text()
    assert "relationships and community" in text
    assert "title:" not in text and "title :" not in text, text


def test_a_plain_text_answer_that_names_a_handle_like_word_is_not_rewritten(service, pages):
    """Twin: only handles that name a thing are replaced; a sentence the person wrote is word for word, even if it contains `new:`-looking text."""
    url, store, _ = service(centre_kept_ring_waiting)
    odd = "I will note new:4.1.1 as a code my friend uses"
    save(store, body("4.3", odd, item="new:4.1.2", scope="centre"))
    p = pages(url)
    p.open_keep()
    assert odd in p.block("centre|4.3|new:4.1.2").inner_text()


# ---------------------------------------------------------------- 4.7: the chosen goal
def test_4_7_shows_the_chosen_goals_title_and_the_because_words_and_no_key_or_id(service, pages):
    url, _store, _ = service(start_waiting)
    p = pages(url)
    p.open_keep()
    block = p.block("centre|4.7|0")
    p.expect(block).to_have_count(1)
    text = block.inner_text()
    assert TITLES["new:4.1.1"] in text, text
    assert "No sound hull, no boat: the rigging, the trailer and the sailing all wait for it." in text, text
    assert "because:" not in text and "item:" not in text and SEED_IDS["new:4.1.1"] not in text, text
    clean(p)
