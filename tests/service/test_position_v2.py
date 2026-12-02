"""Slice 5a-position: where the setup stands and which question comes next, computed from script 2.0's own data. Written by the tester; the builder never edits tests/.

Pins N1 (parts, order, labels and questions from the file), N2 (the first sitting, its loop through `another-goal`), N6 (a part asks another part's
question: `block` asks 4.4 first for its own unfinished goal), N7 (`first_run`), N8 (crossed-out items are not asked), N9 (4.7 picks the goal to start
with), N10 (L.0 is never the position), the branches `1.no-goal`, `4.more-than-eight` and `5.ongoing` with their twins, 4.7 and the loop, the questions
only the person answers, a suggestion-only draft, and the position's reading of what is repeated, per item and per handle (the known limit of the merged
reader). Read through `read_session_script`, on stores whose drafts and Settings are written with raw Cypher (see `support_setup_position.py`).

Names the builder must implement (none new: these exist and change behaviour):

    intendora.ops.setup_read.read_session_script(store, *, actor, via, session=None, scope=None, now=None, connection=None) -> dict
        `session` is a part id (text) from the file; None means the next part of the setup (N2), a blank store giving the file's first
        position = {session, scope, question_id, item, label, reminder, to_answer_in_app}; `label` is the part's own `label` from the file
        `session` of the result is the part object without its questions (its branches stay in it); `script_version` is the file's
    rule ids   no_such_session (a number, or any id the file does not have), a_part_for_a_goal_names_its_goal (new; replaces `session_5_names_its_goal`)

Choices of the tester (derived from the note, where the brief was silent):
  * A draft's `session` is the part id (text). A question asked by a part's `asks_also` (4.4 in `block`) is saved with that part's id.
  * `read_session_script(session=None)` names the first part of the first sitting that is not done, `another-goal` after each kept `routine` (N2).
  * A `for_each` question is asked per handle: 4.3 `new:4.1.<n>` in 4.1's order then 4.2's added titles (`new:4.2.<n>`); 4.8 per parked related goal
    without `parked_reason`, the item being its id; 5.2 per `new:5.1.<n>` not crossed out by 5.1b; L.1 per L.0 draft; 4.4 in `start` for 4.7's goal.
  * `entity_count related_goal` counts 4.1's items and the titles 4.2 adds; `entity_count later_idea` counts L.0 drafts; `entity_count habit` is 0 for
    a goal with no Habit under it and no repeated item in 5.2.
  * The page asks `1.4b`; an AI is told it waits in the app (`to_answer_in_app`) and is never asked it.
"""

import json
from datetime import date

import pytest
from support_setup_position import (
    AI,
    MARK,
    OTHER_AI,
    PAGE,
    POSITION_KEYS,
    QUESTION,
    V2,
    at,
    blank,
    kept,
    loaded,
    pos,
    put,
    read,
    rm,
    set_settings,
    walk,
    without_test_of_done,
)

from conftest import mod
from intendora.ops import OpError
from script_v2_walk import part as part_of

CENTRE = part_of(V2, "centre")
EXPECTS = QUESTION["1.8b"]["when"]["equals"]  # the answer to 1.8a that makes 1.8b follow
NO_GOAL_SENTENCE = CENTRE["branches"][0]["when"]["equals"]
OTHER_1_8A = next(c for c in QUESTION["1.8a"]["choices"] if c != EXPECTS)


@pytest.fixture
def empty(tmp_path):
    s = blank(tmp_path)
    yield s
    s.close()


@pytest.fixture
def store(tmp_path):
    s = loaded(tmp_path)
    yield s
    s.close()


# ---------------------------------------------------------------- the first part, labels, numbers are not parts (N1)
def test_a_blank_store_gives_the_files_first_part_with_its_own_label_and_first_question(empty):
    r = read(empty)
    assert r["ok"] is True and r["script_version"] == V2["version"] and V2["version"].startswith("2.0")
    assert r["rules"] == V2["rules"]
    assert r["session"] == {k: v for k, v in CENTRE.items() if k != "questions"}
    assert [q["id"] for q in r["questions"]] == [q["id"] for q in CENTRE["questions"]] + [
        q["id"] for b in CENTRE["branches"] for q in b["questions"]
    ]
    assert r["drafts"] == [] and r["ai_reads_why"] is True
    p = r["position"]
    assert set(p) == POSITION_KEYS
    assert (p["session"], p["scope"], p["question_id"], p["item"]) == ("centre", "centre", "1.1", "0")
    assert p["label"] == CENTRE["label"] and p["reminder"] is None and p["to_answer_in_app"] == []
    assert r["how_to_run"] == mod("content").connector_text()


def test_a_part_is_named_by_its_id_in_the_file_and_a_number_names_none(empty):
    kept(empty, "centre")
    ring = read(empty, session="ring")
    assert ring["position"]["label"] == part_of(V2, "ring")["label"] != CENTRE["label"]
    for number in (0, 1, 5, 8, "1", "5"):
        with pytest.raises(OpError) as seen:
            read(empty, session=number)
        assert seen.value.rule == "no_such_session", number
    with pytest.raises(OpError) as seen:
        read(empty, session="no-such-part")
    assert seen.value.rule == "no_such_session"


# ---------------------------------------------------------------- N2: the first sitting, in the file's order, with its one loop
@pytest.mark.parametrize(
    ("done", "next_part"),
    [
        ((), "centre"),
        (("centre",), "ring"),
        (("centre", "ring"), "start"),
        (("ring", "centre"), "start"),
    ],
)
def test_the_next_part_is_the_first_of_the_first_sitting_not_done_in_the_files_order(store, done, next_part):
    kept(store, *done)
    r = read(store)
    assert r["session"]["id"] == next_part == r["position"]["session"]
    assert r["position"]["label"] == part_of(V2, next_part)["label"]


def test_the_first_block_opens_on_the_goal_4_7_names_and_the_loop_runs_through_another_goal_until_the_grid(store):
    put(store, "4.7", "0", {"item": "g-c", "because": "The rest waits for it."})
    kept(store, "centre", "ring", "start")
    r = read(store)
    assert (r["session"]["id"], r["position"]["scope"]) == ("block", "g-c")  # N9: 4.7 picks the goal to start with
    assert r["position"]["question_id"] == "5.1"
    kept(store, "centre", "ring", "start", "block:g-c")
    r = read(store)
    assert (r["session"]["id"], r["position"]["scope"]) == ("routine", "g-c")
    kept(store, "centre", "ring", "start", "block:g-c", "routine:g-c")
    r = read(store)  # one goal broken down: another goal is offered, and a person who leaves here comes back here
    assert (r["session"]["id"], at(r["position"])) == ("another-goal", ("4.11", "1"))
    assert read(store)["position"] == r["position"]
    put(store, "4.11", "1", {"item": "g-d"})
    r = read(store)
    assert (r["session"]["id"], r["position"]["scope"], r["position"]["question_id"]) == ("block", "g-d", "5.1")
    kept(store, "centre", "ring", "start", "block:g-c", "routine:g-c", "block:g-d")
    assert (read(store)["session"]["id"], read(store)["position"]["scope"]) == ("routine", "g-d")
    kept(store, "centre", "ring", "start", "block:g-c", "routine:g-c", "block:g-d", "routine:g-d")
    r = read(store)  # after the second routine: another goal again, its second offer
    assert (r["session"]["id"], at(r["position"])) == ("another-goal", ("4.11", "2"))
    put(store, "4.11", "2", {"choice": "Go to my grid"})
    r = read(store)
    assert (r["session"]["id"], r["position"]["scope"]) == ("first-day", "centre")


def test_go_to_my_grid_at_the_first_offer_ends_the_loop_after_one_goal(store):
    put(store, "4.7", "0", {"item": "g-c", "because": "The rest waits for it."})
    kept(store, "centre", "ring", "start", "block:g-c", "routine:g-c")
    assert read(store)["session"]["id"] == "another-goal"  # the twin: before the answer, the offer stands
    put(store, "4.11", "1", {"choice": "Go to my grid"})
    r = read(store)
    assert r["session"]["id"] == "first-day" and r["position"]["question_id"] == "8.5"
    assert part_of(V2, "another-goal")["keep"] == "none"  # it has no Keep: answering it is what moves the position on


def test_an_ai_and_the_page_read_the_same_loop(store):
    put(store, "4.7", "0", {"item": "g-c", "because": "x"})
    kept(store, "centre", "ring", "start", "block:g-c", "routine:g-c")
    for caller in (PAGE, AI, OTHER_AI):
        assert read(store, caller)["session"]["id"] == "another-goal", caller


# ---------------------------------------------------------------- the order of a part and which of its questions hold
def test_the_centre_asks_its_questions_in_the_files_order_the_page_every_one_and_an_ai_all_but_the_ones_only_the_person_answers(
    tmp_path,
):
    expected = [q["id"] for q in CENTRE["questions"]]
    assert "1.4b" in expected and QUESTION["1.4b"]["ai"] == "none"
    for caller, left_out in ((PAGE, set()), (AI, {"1.4b"})):
        s = blank(tmp_path / caller["via"])
        try:
            asked, last = walk(
                s, caller, session="centre", give={"1.8a": OTHER_1_8A, "1.1": "I want to sail the Wren."}
            )
        finally:
            s.close()
        assert [q for q, _ in asked] == [q for q in expected if q != "1.8b" and q not in left_out], caller
        assert {i for _, i in asked} == {"0"}
        assert last["to_answer_in_app"] == (["1.4b"] if left_out else [])


def test_1_8b_follows_1_8a_only_for_the_answer_the_file_names_and_the_twin_does_not(tmp_path):
    for answer, follows in ((EXPECTS, True), (OTHER_1_8A, False)):
        s = blank(tmp_path / "x" if follows else tmp_path / "y")
        try:
            put(s, "1.1", "0", "I want to sail the Wren.")
            asked, _ = walk(s, session="centre", give={"1.8a": answer})
        finally:
            s.close()
        assert ("1.8b" in [q for q, _ in asked]) is follows, answer
        if follows:
            ids = [q for q, _ in asked]
            assert ids[ids.index("1.8a") + 1] == "1.8b"


def test_the_detour_replaces_the_questions_the_branch_names_when_there_is_no_goal_and_a_goal_takes_the_twin_way(
    tmp_path,
):
    branch = CENTRE["branches"][0]
    replaced = set(branch["replaces_questions"])
    assert {"1.1b", "1.2", "1.4b"} <= replaced
    detour = [q["id"] for q in branch["questions"]]
    assert detour == ["1.d1", "1.d2", "1.d3", "1.d4"]
    for caller in (PAGE, AI):
        s = blank(tmp_path / caller["via"])
        try:
            put(s, "1.1", "0", NO_GOAL_SENTENCE)
            asked, last = walk(s, caller, session="centre")
        finally:
            s.close()
        ids = [q for q, _ in asked]
        assert ids[: len(detour)] == detour, caller  # straight after 1.1, which is already answered
        assert not (replaced & set(ids[: len(detour)])), caller  # none of 1.2 to 1.4b during the detour
        # 1 Dec (the walk of the no-goal path): the detour done, the goal question comes back, never 1.8a about no goal
        assert ids[len(detour)] == "1.1", caller
    s = blank(tmp_path / "goal")
    try:
        put(s, "1.1", "0", "I want to sail the Wren.")
        assert at(pos(s, session="centre")) == ("1.1b", "0")  # the short name comes right after the goal
        put(s, "1.1b", "0", "Sail the Wren")
        assert at(pos(s, session="centre")) == ("1.2", "0")
        put(s, "1.1", "0", NO_GOAL_SENTENCE)  # the person changes their mind back: nothing is remembered
        assert at(pos(s, session="centre")) == ("1.d1", "0")
        put(s, "1.1", "0", "I want to sail the Wren.")
        assert at(pos(s, session="centre")) == ("1.2", "0")
    finally:
        s.close()


def test_a_not_yet_known_marker_counts_as_answered_and_a_skip_is_not_asked_again(empty):
    put(empty, "1.1", "0", "I want to sail the Wren.")
    put(empty, "1.1b", "0", "Sail the Wren")
    put(empty, "1.2", "0", MARK)
    assert at(pos(empty, session="centre")) == ("1.3a", "0") and at(pos(empty, AI, session="centre")) == ("1.3a", "0")


def test_a_suggestion_alone_does_not_answer_a_question_and_a_value_does(empty):
    put(empty, "1.1", "0", "I want to sail the Wren.")
    put(empty, "1.1b", "0", "Sail the Wren")
    put(empty, "1.2", "0", "2027-08-31")
    put(empty, "1.3a", "0", "By a day, I will have done it.")
    put(empty, "1.4a", "0", None, suggestion="Done when the Wren has crossed the Sound.")
    for caller in (PAGE, AI):
        p = pos(empty, caller, session="centre")
        assert at(p) == ("1.4a", "0"), (
            caller
        )  # the question is still to be asked: a suggestion is not the person's answer
    put(empty, "1.4a", "0", "The Wren has crossed the Sound.", suggestion="Done when the Wren has crossed the Sound.")
    assert at(pos(empty, session="centre")) == ("1.4b", "0")  # twin: with a value of its own it moves on


def test_the_reminder_is_the_last_answer_before_the_question_and_never_a_private_one_for_an_ai_with_the_switch_off(
    empty,
):
    put(empty, "1.1", "0", "A public goal sentence")
    put(empty, "1.3a", "0", "PLANTED-DO-NOT-LEAK-7431")
    for caller in (PAGE, AI):
        assert pos(empty, caller, session="centre")["reminder"] is not None
    set_settings(empty, ai_reads_why=False)
    assert "PLANTED-DO-NOT-LEAK-7431" not in json.dumps(read(empty, AI, session="centre"))
    assert "PLANTED-DO-NOT-LEAK-7431" in json.dumps(read(empty, PAGE, session="centre"))  # twin: the page sees it


def test_l_0_is_never_the_position_and_an_idea_set_aside_changes_nothing(empty):
    before = pos(empty, session="centre")
    put(empty, "L.0", "1", "Ask the leisure centre about the pool.", part="centre")
    put(empty, "L.0", "2", "Money: what the whole restoration will cost.", part="ring")
    assert pos(empty, session="centre") == before
    asked, _ = walk(empty, session="centre")
    assert "L.0" not in [q for q, _ in asked] and len(asked) >= 9


# ---------------------------------------------------------------- the ring: repeats, handles, the branch of more than eight (N1)
def four_handles(store, extra_titles):
    for n in range(1, 6):
        put(store, "4.1", str(n), f"A goal {n}")
    put(store, "4.1", "end", {"that_is_all": True})
    put(
        store,
        "4.2",
        "0",
        [{"item": f"new:4.1.{n}"} for n in range(1, 6)] + [{"title": f"Added {n}"} for n in range(extra_titles)],
    )


def test_a_repeated_question_asks_for_the_next_item_until_its_end_mark(store):
    kept(store, "centre")
    assert at(pos(store, session="ring")) == ("4.1", "1")
    put(store, "4.1", "1", "Repair the hull")
    put(store, "4.1", "2", "Sanding and varnishing")
    assert at(pos(store, session="ring")) == ("4.1", "3")
    put(store, "4.1", "end", {"that_is_all": True})
    assert at(pos(store, session="ring")) == ("4.2", "0")


def test_nine_goals_ask_the_branch_question_and_eight_do_not(store):
    kept(store, "centre")
    four_handles(store, 4)  # five of 4.1 and four added in 4.2: nine
    assert at(pos(store, session="ring")) == ("4.b1", "0")
    put(
        store, "4.2", "0", [{"item": f"new:4.1.{n}"} for n in range(1, 6)] + [{"title": f"Added {n}"} for n in range(3)]
    )  # eight
    assert at(pos(store, session="ring")) == ("4.3", "new:4.1.1")


def test_a_goal_placed_inside_another_is_not_asked_about_around_the_centre(store):
    kept(store, "centre")
    four_handles(store, 4)
    put(store, "4.b1", "0", [{"item": "new:4.1.2", "inside": "new:4.1.1"}])
    expected = [
        "new:4.1.1",
        "new:4.1.3",
        "new:4.1.4",
        "new:4.1.5",
        "new:4.2.6",
        "new:4.2.7",
        "new:4.2.8",
        "new:4.2.9",
    ]  # a title added in 4.2 is named by its place there
    assert at(pos(store, session="ring")) == ("4.3", expected[0])
    for k, handle in enumerate(expected):
        put(store, "4.3", handle, f"A reason for {handle}")
        want = ("4.3", expected[k + 1]) if k + 1 < len(expected) else ("4.6", "0")
        assert at(pos(store, session="ring")) == want, handle
    put(store, "4.6", "0", {"new:4.1.1": 1})
    assert pos(store, session="ring")["question_id"] is None


def test_4_3_is_asked_in_the_order_of_4_1_then_the_titles_added_in_4_2_at_their_place(store):
    kept(store, "centre")
    put(store, "4.1", "1", "Repair the hull")
    put(store, "4.1", "2", "Sanding and varnishing")
    put(store, "4.1", "end", {"that_is_all": True})
    put(
        store, "4.2", "0", [{"item": "new:4.1.2"}, {"title": "money"}, {"item": "new:4.1.1"}]
    )  # the title is at place 2
    assert at(pos(store, session="ring")) == ("4.3", "new:4.1.1")
    put(store, "4.3", "new:4.1.1", "No hull, no boat.")
    assert at(pos(store, session="ring")) == ("4.3", "new:4.1.2")
    put(store, "4.3", "new:4.1.2", "It is the finish.")
    assert at(pos(store, session="ring")) == ("4.3", "new:4.2.2")


# ---------------------------------------------------------------- start: 4.7 and the 4.4 of its goal
def test_start_asks_4_7_and_then_4_4_for_the_goal_4_7_names_and_for_no_other(store):
    kept(store, "centre", "ring")
    for goal in ("g-d", "g-e"):
        without_test_of_done(store, goal)
    assert at(pos(store, session="start")) == ("4.7", "0")
    put(store, "4.7", "0", {"item": "g-d", "because": "x"}, part="start")
    assert at(pos(store, session="start")) == ("4.4", "g-d")
    put(store, "4.7", "0", {"item": "g-e", "because": "x"}, part="start")
    assert at(pos(store, session="start")) == ("4.4", "g-e")  # the item follows the pick, it is not typed in the code
    put(store, "4.4", "g-e", "Done when it floats.", part="start")
    assert pos(store, session="start")["question_id"] is None


def test_the_block_scope_is_the_goal_4_7_names_unless_a_scope_is_given_and_the_centre_is_no_goal(store):
    kept(store, "centre", "ring", "start")
    put(store, "4.7", "0", {"item": "g-c", "because": "x"}, part="start")
    assert pos(store, session="block")["scope"] == "g-c"
    assert pos(store, session="block", scope="g-d")["scope"] == "g-d"  # twin: a scope that is given wins
    with pytest.raises(OpError) as seen:
        read(store, session="block", scope="centre")
    assert seen.value.rule == "a_part_for_a_goal_names_its_goal"


# ---------------------------------------------------------------- block: the unfinished goal's 4.4 first (N6), crossed-out items (N8), ongoing (branch)
def test_block_asks_4_4_first_for_a_goal_without_a_test_of_done_and_5_1_first_for_one_that_has_it(store):
    kept(store, "centre", "ring")
    without_test_of_done(store, "g-b")
    p = pos(store, session="block", scope="g-b")
    assert (p["scope"], at(p)) == ("g-b", ("4.4", "g-b"))
    assert at(pos(store, session="block", scope="g-a")) == ("5.1", "1")  # twin: g-a has its test of done
    put(store, "4.4", "g-b", "Done when it floats.", scope="g-b", part="block")
    assert at(pos(store, session="block", scope="g-b")) == ("5.1", "1")


def test_5_1b_is_asked_after_the_brainstorm_ends_and_a_crossed_out_item_is_not_asked_in_5_2(store):
    kept(store, "centre", "ring")
    put(store, "5.1", "1", "Strip the old varnish", scope="g-a")
    put(store, "5.1", "2", "Replace the cracked planks", scope="g-a")
    assert at(pos(store, session="block", scope="g-a")) == ("5.1", "3")  # not 5.1b while the list is open
    put(store, "5.1", "3", "Buy the paint", scope="g-a")
    put(store, "5.1", "end", {"that_is_all": True}, scope="g-a")
    assert at(pos(store, session="block", scope="g-a")) == ("5.1b", "0")
    put(store, "5.1b", "0", ["new:5.1.2"], scope="g-a")
    assert at(pos(store, session="block", scope="g-a")) == ("5.2", "new:5.1.1")
    put(store, "5.2", "new:5.1.1", "once", scope="g-a")
    assert at(pos(store, session="block", scope="g-a")) == ("5.2", "new:5.1.3")  # new:5.1.2 was crossed out
    put(store, "5.2", "new:5.1.3", "once", scope="g-a")
    assert at(pos(store, session="block", scope="g-a")) == ("5.3", "1")
    put(store, "5.1b", "0", [], scope="g-a")  # twin: nothing crossed out, so the second is asked as well
    rm(store, "5.2", "new:5.1.3", scope="g-a")
    assert at(pos(store, session="block", scope="g-a")) == ("5.2", "new:5.1.2")


def test_an_ongoing_goal_skips_5_3_and_5_4_and_an_ordinary_goal_does_not(store):
    kept(store, "centre", "ring")
    store.query("MATCH (n:Node {id: 'g-c'}) SET n.ongoing = true RETURN n.id AS id")
    for goal in ("g-c", "g-a"):
        put(store, "5.1", "1", "Strip the old varnish", scope=goal)
        put(store, "5.1", "end", {"that_is_all": True}, scope=goal)
        put(store, "5.1b", "0", [], scope=goal)
        put(store, "5.2", "new:5.1.1", "once", scope=goal)
    assert at(pos(store, session="block", scope="g-a")) == ("5.3", "1")
    assert at(pos(store, session="block", scope="g-c")) == ("5.6", "0")


def test_stopped_after_5_3_item_2_a_second_connection_reads_item_3_and_a_reminder_of_item_2(store):
    kept(store, "centre", "ring")
    put(store, "5.1", "1", "Strip the old varnish", scope="g-a")
    put(store, "5.1", "end", {"that_is_all": True}, scope="g-a")
    put(store, "5.1b", "0", [], scope="g-a")
    put(store, "5.2", "new:5.1.1", "once", scope="g-a")
    one = {"title": "she floats FIRST-MILESTONE", "test_of_done": "she floats", "target_date": MARK}
    two = {"title": "planks in SECOND-MILESTONE", "test_of_done": "planks are in", "target_date": "2027-02-28"}
    put(store, "5.3", "1", one, scope="g-a")
    put(store, "5.3", "2", two, scope="g-a")
    for caller in (AI, OTHER_AI, PAGE):
        p = pos(store, caller, session="block", scope="g-a")
        assert at(p) == ("5.3", "3"), caller
        assert "SECOND-MILESTONE" in json.dumps(p["reminder"]) and "FIRST-MILESTONE" not in json.dumps(p["reminder"]), (
            caller
        )


# ---------------------------------------------------------------- routine: first run only (N7)
def test_6_9_is_asked_on_the_first_run_of_routine_only(store):
    kept(store, "centre", "ring", "block:g-c")
    put(store, "6.1", "0", [], scope="g-c")
    p = pos(store, session="routine", scope="g-c")
    assert at(p) == ("6.9", "0")  # no Habit under g-c: 6.3 to 6.5b are not asked, and this is the first run
    kept(store, "centre", "ring", "block:g-c", "routine:g-c", "block:g-d")
    put(store, "6.1", "0", [], scope="g-d")
    assert pos(store, session="routine", scope="g-d")["question_id"] is None  # twin: a second run does not ask 6.9


# ---------------------------------------------------------------- a goal that waits: 4.8 per parked goal; L.1 per idea set aside
def test_4_8_is_asked_of_each_parked_goal_without_a_reason_and_names_it_in_the_placeholders(store):
    kept(store, "centre", "ring")
    r = read(store, session="what-waits")
    assert (
        at(r["position"]) == ("4.8", "g-park") and r["placeholders"]["goal"] == "g-park"
    )  # g-park is the grid's parked goal
    put(store, "4.8", "g-park", "every dry weekend goes on the planks first.", part="what-waits")
    assert pos(store, session="what-waits")["question_id"] is None
    rm(store, "4.8", "g-park")
    store.query("MATCH (n:Node {id: 'g-park'}) SET n.parked_reason = 'later' RETURN n.id AS id")
    assert (
        pos(store, session="what-waits")["question_id"] is None
    )  # twin: a goal that already has its reason is not asked


def test_l_1_is_asked_once_for_each_idea_set_aside_and_not_at_all_when_there_is_none(store):
    kept(store, "centre", "ring", "ring-check:1")
    put(store, "4.9", "0", {"moved_most": None, "make_live": None, "park": None, "reason": None}, part="month-choice")
    assert pos(store, session="month-choice")["question_id"] is None
    put(store, "L.0", "1", "Ask the leisure centre.", part="block")
    put(store, "L.0", "2", "Money.", part="ring")
    assert at(pos(store, session="month-choice")) == ("L.1", "1")
    put(store, "L.1", "1", "Keep it for later", part="month-choice")
    assert at(pos(store, session="month-choice")) == ("L.1", "2")
    put(store, "L.1", "2", "Let it go", part="month-choice")
    assert pos(store, session="month-choice")["question_id"] is None


# ---------------------------------------------------------------- the people-only date check, as in 1.5 and unchanged by 2.0
def test_the_date_check_3_8b_waits_in_the_app_only_when_the_centre_has_a_date_and_3_8_has_an_answer(empty, store):
    kept(empty, "centre")
    assert QUESTION["3.8b"]["ai"] == "none"
    assert "3.8b" not in pos(empty, AI, session="two-weeks-in")["to_answer_in_app"]  # no date and no 3.8
    put(empty, "1.2", "0", "2027-08-31")
    assert "3.8b" not in pos(empty, AI, session="two-weeks-in")["to_answer_in_app"]  # a date, but 3.8 is not answered
    put(empty, "3.8", "0", "A cousin took about two years of weekends.")
    assert "3.8b" in pos(empty, AI, session="two-weeks-in")["to_answer_in_app"]
    assert "3.8b" not in pos(empty, PAGE, session="two-weeks-in")["to_answer_in_app"] and at(
        pos(empty, PAGE, session="two-weeks-in")
    )[0] in ("3.8b",)
    put(empty, "3.8", "0", MARK)  # nothing to compare
    assert "3.8b" not in pos(empty, AI, session="two-weeks-in")["to_answer_in_app"]
    put(empty, "3.8", "0", "A cousin took about two years of weekends.")
    put(empty, "3.8b", "0", {"choice": "Keep my date"}, via="web")
    assert "3.8b" not in pos(empty, AI, session="two-weeks-in")["to_answer_in_app"]  # the page has answered it
    kept(store, "centre")
    put(store, "3.8", "0", "A cousin took about two years of weekends.")
    assert "3.8b" not in pos(store, AI, session="two-weeks-in")["to_answer_in_app"]
    store.query("MATCH (n:Goal {centre: true}) SET n.target_date = $d RETURN n.id AS id", {"d": date(2027, 8, 31)})
    assert "3.8b" in pos(store, AI, session="two-weeks-in")["to_answer_in_app"]  # a kept centre with a date counts


# ---------------------------------------------------------------- reading writes nothing
def test_reading_the_script_writes_nothing(store):
    kept(store, "centre", "ring")
    put(store, "1.1", "0", "A goal")
    read(store, session="ring")  # the first read may roll the day, which is the one write a read may make
    from support_record_and_patch import counts

    before = (counts(store), store.query("MATCH (d:Draft) RETURN count(d) AS n")[0]["n"])
    for caller in (PAGE, AI):
        read(store, caller)
        read(store, caller, session="block", scope="g-a")
    assert before == (counts(store), store.query("MATCH (d:Draft) RETURN count(d) AS n")[0]["n"]) and before[1] == 1


# ---------------------------------------------------------------- faults the replay found: the block opens on the goal chosen to start with, and items count from 1
def start_kept_with_leverage_on(store, goal):
    """`start` is kept: 4.7's draft is consumed, so the choice lives on the store only (the goal's link carries `leverage`, the goal is live)."""
    store.query(
        "MATCH (n:Node {id: $id})-[r:SUPPORTS]->(c:Goal {centre: true}) SET r.leverage = 'No sound hull, no boat.' RETURN n.id AS id",
        {"id": goal},
    )
    kept(store, "centre", "ring", "start")


@pytest.mark.parametrize("goal", ["g-c", "g-e"])
def test_after_start_is_kept_the_block_opens_on_the_goal_chosen_to_start_with_not_on_the_centre(store, goal):
    start_kept_with_leverage_on(store, goal)
    r = read(store)
    assert (r["session"]["id"], r["position"]["scope"]) == ("block", goal)  # the next part of the setup, scoped
    assert pos(store, session="block")["scope"] == goal  # and a read of the part with no scope names the same goal
    assert pos(store, session="block", scope="g-a")["scope"] == "g-a"  # twin: a scope that is given still wins
    kept(store, "centre", "ring", "start", f"block:{goal}")
    assert (read(store)["session"]["id"], read(store)["position"]["scope"]) == ("routine", goal)


def test_the_items_of_a_repeated_question_count_from_1_and_the_next_follows_the_drafts_that_hold_answers(store):
    from support_setup_drafts_and_tools import GOAL, body, refuse, save

    kept(store, "centre", "ring")
    assert at(pos(store, session="block", scope=GOAL)) == ("5.1", "1")  # never item 0
    refuse(lambda: save(store, body("5.1", "x", item="0", scope=GOAL)), "an_item_names_a_thing_of_this_question")
    save(store, body("5.1", "Strip the old varnish", item="1", scope=GOAL))
    assert at(pos(store, session="block", scope=GOAL)) == (
        "5.1",
        "2",
    )  # the position moved on after the answer was saved
    save(store, body("5.1", "Replace the cracked planks", item="2", scope=GOAL))
    assert at(pos(store, session="block", scope=GOAL)) == ("5.1", "3")
    save(store, body("5.1", item="end", that_is_all=True, scope=GOAL))
    assert at(pos(store, session="block", scope=GOAL)) == (
        "5.1b",
        "0",
    )  # a single answer is item 0, a repeated one is never asked at 0
