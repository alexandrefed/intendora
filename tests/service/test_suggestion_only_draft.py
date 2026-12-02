"""Fix slice fix-ai-1, fault 2: a draft that holds only an AI suggestion is not an answer. Written by the tester; the builder never edits tests/.

Today `ops.setup_read` counts any draft as an answer, so a suggestion saved before the person said anything (rev 0, status `open`, no
value) makes the position skip the question. Wanted: a draft counts as answered only when it holds a value, a `not_yet_known` marker, a
skip or `that_is_all`; a suggestion-only draft leaves the question to be asked, and the suggestion is still shown beside it.

Derived: drafts are written through the real `save_draft` as a connected AI (as the fault happens in life) and read through the real
`read_session_script`, as 5a's and 5c's tests do.
"""

import pytest
from support_setup_drafts_and_tools import MARK, blank_store, body, connect_who, read, save
from support_setup_position import set_settings

S1_BEFORE_1_4A = [
    ("1.1", "A boat that floats."),
    ("1.1b", "A boat that floats"),
    ("1.2", "2027-08-31"),
    ("1.3a", "Sailing by the end of summer."),
]
SUGGESTED = "Me at the helm, the boat dry, a friend on the pier."


@pytest.fixture
def store(tmp_path):
    s = blank_store(tmp_path / "blank")
    yield s
    s.close()


@pytest.fixture
def ai(store):
    return connect_who(store, "ChatGPT")


def up_to_1_4a(store, ai):
    for qid, text in S1_BEFORE_1_4A:
        save(store, body(qid, text), ai)
    assert read(store, who=ai)["position"]["question_id"] == "1.4a"  # the questions before it are answered


def where(store, ai, session=None):
    p = read(store, session=session, who=ai)["position"]
    return p["question_id"], p["item"]


# ---------------------------------------------------------------- a single answer
def test_a_suggestion_only_draft_leaves_the_question_to_be_asked_and_the_suggestion_is_shown(store, ai):
    up_to_1_4a(store, ai)
    save(store, body("1.4a", suggestion=SUGGESTED), ai)
    held = store.query(
        "MATCH (d:Draft {key: 'centre|1.4a|0'}) RETURN d.rev AS rev, d.status AS status, d.value_json AS v"
    )
    assert (
        held and held[0]["rev"] == 0 and held[0]["status"] == "open" and held[0]["v"] is None
    )  # the draft is as the fault describes it
    out = read(store, who=ai)
    assert out["position"]["question_id"] == "1.4a" and out["position"]["item"] == "0"
    shown = [d for d in out["drafts"] if d["key"] == "centre|1.4a|0"]
    assert len(shown) == 1 and shown[0]["suggestion"] == SUGGESTED and shown[0]["value"] is None


def test_the_same_question_is_answered_once_it_holds_a_value(store, ai):  # the twin
    up_to_1_4a(store, ai)
    save(store, body("1.4a", suggestion=SUGGESTED), ai)
    save(store, body("1.4a", "Me at the helm on the first sail."), ai)
    out = read(store, who=ai)
    assert out["position"]["question_id"] not in ("1.4a", None) and out["position"]["question_id"] != "1.4b"
    shown = [d for d in out["drafts"] if d["key"] == "centre|1.4a|0"]
    assert (
        len(shown) == 1
        and shown[0]["value"] == "Me at the helm on the first sail."
        and shown[0]["suggestion"] == SUGGESTED
    )


def test_a_value_saved_first_and_a_suggestion_after_it_is_still_answered(store, ai):  # the twin, the other order
    up_to_1_4a(store, ai)
    save(store, body("1.4a", "Me at the helm on the first sail."), ai)
    save(store, body("1.4a", suggestion=SUGGESTED), ai)
    assert read(store, who=ai)["position"]["question_id"] not in ("1.4a", None)


def test_a_suggestion_does_not_hide_the_question_from_the_page_either(store, ai):
    up_to_1_4a(store, ai)
    save(store, body("1.4a", suggestion=SUGGESTED), ai)
    assert read(store)["position"]["question_id"] == "1.4a"  # read as the person on the page


def test_a_skip_a_marker_and_that_is_all_still_count_as_answers(
    store, ai
):  # the twins: nothing but the suggestion-only case changes
    for qid, text in S1_BEFORE_1_4A:
        save(store, body(qid, text), ai)
    save(store, body("1.4a", "Me at the helm on the first sail."), ai)
    assert read(store, who=ai)["position"]["question_id"] == "1.8a"  # 1.4b waits in the app for an AI
    set_settings(store, setup_kept=["centre"])  # `two-weeks-in` is read once the centre is kept
    save(store, body("3.8", "My cousin took two years of weekends."), ai)
    assert (
        read(store, session="two-weeks-in", who=ai)["position"]["question_id"] == "6.10"
    )  # no date, so 3.8b is not offered
    save(store, body("6.10", skip=True), ai)  # optional: a skip is an answer
    assert read(store, session="two-weeks-in", who=ai)["position"]["question_id"] is None
    save(store, body("3.8", MARK), ai)  # the marker is an answer where the question allows it
    assert read(store, session="two-weeks-in", who=ai)["position"]["question_id"] is None


# ---------------------------------------------------------------- a repeated question
def at_3_1(store, ai):
    """`morning-1` is read once the centre is kept; its 1.5 is answered, so 3.1 is the question at hand."""
    set_settings(store, setup_kept=["centre"])
    save(store, body("1.5", "Last August, the dinghy race."), ai)


def test_a_suggestion_only_item_is_not_counted_as_one_of_the_answers_of_a_repeated_question(store, ai):
    at_3_1(store, ai)
    save(store, body("3.1", suggestion="The first sail in a gale.", item="1"), ai)
    assert where(store, ai, session="morning-1") == ("3.1", "1")  # still waiting for the person's first answer
    shown = [d for d in read(store, session="morning-1", who=ai)["drafts"] if d["key"] == "centre|3.1|1"]
    assert len(shown) == 1 and shown[0]["suggestion"] == "The first sail in a gale." and shown[0]["value"] is None


def test_a_repeated_question_moves_to_the_next_item_when_the_first_holds_a_value(store, ai):  # the twin
    at_3_1(store, ai)
    save(store, body("3.1", suggestion="The first sail in a gale.", item="1"), ai)
    save(store, body("3.1", "Rowing home in the fog.", item="1"), ai)
    assert where(store, ai, session="morning-1") == ("3.1", "2")
    save(store, body("3.1", item="end", that_is_all=True), ai)  # `That is all` ends the question
    assert where(store, ai, session="morning-1")[0] != "3.1"


def test_that_is_all_ends_a_repeated_question_even_beside_a_suggestion_only_item(store, ai):
    at_3_1(store, ai)
    save(store, body("3.1", "Rowing home in the fog.", item="1"), ai)
    save(store, body("3.1", suggestion="A second one.", item="2"), ai)
    assert where(store, ai, session="morning-1") == ("3.1", "2")  # the suggestion at 2 is not an answer
    save(store, body("3.1", item="end", that_is_all=True), ai)
    assert where(store, ai, session="morning-1")[0] != "3.1"
