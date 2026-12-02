"""Slice short-title: setup script 2.0.2 adds question 1.1b, the goal's short name. Written by the tester; the builder never edits tests/.

What it pins (derived from the build note's N26 and the served script's `keep_writes`; every question id is read from the served script at run time, so a script that does not hold 1.1b
fails each test on its own, never the whole collection):

  * Keep of `centre` with 1.1b answered: the centre Goal's `title` is 1.1b's words and `told_as` holds 1.1's words; with 1.1b never saved or skipped: `title` is 1.1's words and there is
    no `told_as`; 1.1b refuses `Not yet known` and writes nothing.
  * The `centre goal` placeholder: 1.1b's draft while the centre is not kept (else 1.1's), the kept title (the short name) once it is, in `centre` and in `ring` (where 4.3 reads it).
  * The position asks 1.1b right after 1.1 and nothing between; the no-goal detour never asks it.
  * No answer is left behind: 1.1b's words are in the store after Keep.
"""

import pytest
from support_keep_session import centre, everything_stored
from support_keepv2 import Sitting
from support_setup_drafts_and_tools import MARK, body, draft_count, fixture_value, refuse, save
from support_setup_position import AI, PAGE, at, blank, pos, put, read, walk

NOT_YET = "not_yet_known_is_not_an_answer_here"
SHORT = "Sail the Wren to Cawsand"
LONG = fixture_value("1.1")
NO_GOAL = "I do not have a goal yet"


def short_body(value=None, **what):
    """A `save_draft` body for 1.1b written by hand: the fixture of script 2.0.1 has no such answer."""
    out = {"session": "centre", "question": "1.1b", "item": "0", "scope": "centre"}
    if value is not None:
        out["value"] = value
    return {**out, **what}


@pytest.fixture
def empty(tmp_path):
    s = blank(tmp_path)
    yield s
    s.close()


@pytest.fixture
def sitting(tmp_path):
    s = Sitting(tmp_path / "sitting")
    yield s
    s.close()


def keep_centre(sitting, short=None, skipped=False):
    """The centre answered as the first sitting does, with 1.1b saved between 1.1 and 1.2 (or not), then kept. Returns the Keep's result."""
    sitting.save(
        "centre", skip=("1.1b",)
    )  # the fixture now carries 1.1b; each test says for itself whether it is answered
    if short is not None:
        save(sitting.store, short_body(short), sitting.who)
    if skipped:
        save(sitting.store, short_body(skip=True), sitting.who)
    save(sitting.store, body("1.4b", "Yes"))
    return sitting.keep("centre")


# ================================================================ (a) what Keep writes
def test_keep_with_1_1b_answered_makes_its_words_the_title_and_keeps_1_1s_words_as_told_as(sitting):
    out = keep_centre(sitting, SHORT)
    assert out["kept"] is True
    props = centre(sitting.store)
    assert props["title"] == SHORT
    assert props["told_as"] == LONG


@pytest.mark.parametrize("how", ["never saved", "skipped"])
def test_keep_with_1_1b_left_empty_keeps_1_1s_words_as_title_and_writes_no_told_as(sitting, how):
    """The twin: an empty short name changes nothing from script 2.0.1."""
    out = keep_centre(sitting, skipped=(how == "skipped"))
    assert out["kept"] is True
    props = centre(sitting.store)
    assert props["title"] == LONG
    assert props.get("told_as") is None


def test_1_1b_refuses_not_yet_known_and_writes_nothing_and_a_text_is_allowed(empty):
    before = draft_count(empty)
    refuse(lambda: save(empty, short_body(MARK)), NOT_YET)
    assert draft_count(empty) == before
    save(empty, short_body(SHORT))  # the twin: words are an answer
    assert draft_count(empty) == before + 1


# ================================================================ (b) the `centre goal` placeholder
def test_the_placeholder_is_1_1bs_words_while_the_centre_is_not_kept_and_1_1s_when_1_1b_is_empty(empty):
    put(empty, "1.1", "0", LONG)
    assert read(empty, session="centre")["placeholders"]["centre goal"] == LONG  # the twin: no short name yet
    put(empty, "1.1b", "0", SHORT)
    assert read(empty, session="centre")["placeholders"]["centre goal"] == SHORT
    put(empty, "1.1b", "0", None, suggestion=SHORT)  # a suggestion alone is not an answer: back to 1.1's words
    assert read(empty, session="centre")["placeholders"]["centre goal"] == LONG


def test_once_the_centre_is_kept_the_ring_reads_the_short_name_as_the_centre_goal(sitting):
    keep_centre(sitting, SHORT)
    assert read(sitting.store, session="ring")["placeholders"]["centre goal"] == SHORT
    assert read(sitting.store, session="ring")["placeholders"]["centre goal"] != LONG


def test_once_the_centre_is_kept_without_a_short_name_the_ring_reads_1_1s_words(sitting):
    """The twin of the one above: the long title stays the placeholder."""
    keep_centre(sitting)
    assert read(sitting.store, session="ring")["placeholders"]["centre goal"] == LONG


# ================================================================ (c) the position
@pytest.mark.parametrize("caller", [PAGE, AI], ids=["page", "ai"])
def test_the_position_asks_1_1b_right_after_1_1_and_nothing_between(tmp_path, caller):
    s = blank(tmp_path / caller["via"])
    try:
        asked, _ = walk(s, caller, session="centre", give={"1.1": LONG})
    finally:
        s.close()
    ids = [q for q, _ in asked]
    assert ids[:3] == ["1.1", "1.1b", "1.2"], ids[:4]


def test_the_position_after_1_1b_is_answered_or_skipped_moves_on_to_1_2_and_the_empty_one_is_asked(empty):
    put(empty, "1.1", "0", LONG)
    assert at(pos(empty, session="centre")) == ("1.1b", "0")
    put(empty, "1.1b", "0", SHORT)
    assert at(pos(empty, session="centre")) == ("1.2", "0")


def test_the_no_goal_detour_never_asks_1_1b(empty):
    put(empty, "1.1", "0", NO_GOAL)
    asked, _ = walk(empty, session="centre")
    ids = [q for q, _ in asked]
    back = ids.index("1.1")  # after the detour the person writes their goal at 1.1 (the no-goal dead end fix)
    assert ids[:back] == ["1.d1", "1.d2", "1.d3", "1.d4"]  # the detour goes straight on after 1.1 and asks no 1.1b
    assert ids[back + 1] == "1.1b"  # the twin: once a goal is written at 1.1, its short name is asked


# ================================================================ (e) no answer is left behind
def test_1_1bs_words_are_kept_in_the_store_and_its_keep_writes_name_the_title(sitting):
    from script_v2_walk import approved_v2, question_index

    q = question_index(approved_v2())["1.1b"]
    assert any(w["writes"] == "property" and w.get("field") == "title" for w in q["keep_writes"]), q["keep_writes"]
    keep_centre(sitting, SHORT)
    assert SHORT in everything_stored(sitting.store)
    assert LONG in everything_stored(sitting.store)  # 1.1's words are kept too, as told_as
