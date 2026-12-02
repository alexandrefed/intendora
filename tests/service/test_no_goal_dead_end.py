"""Walk of 1 Dec 2026, findings 1, 2 and 8: the "no goal yet" path must not end in a dead end. Written by the tester; the builder never edits tests/.

What it pins:
  * 1.1 saved as "I do not have a goal yet", then 1.d1 to 1.d4 answered: the next position of `centre` is 1.1 again, never 1.8a (finding 1).
  * While 1.1 still holds that answer, none of 1.8a, 1.9, 2.1, 2.2, 2.6 is ever the position (finding 2).
  * The twins: a real goal saved again at 1.1 goes on to 1.1b and later asks 1.8a as usual; with only 1.d1 answered the next step is 1.d2.
  * `read_grid` with no `node_id` is a refusal of its own, never `something_went_wrong` (finding 8).
"""

import pytest
from support_connector_reads import close_world, make_world
from support_setup_position import at, blank, pos, put

NO_GOAL = "I do not have a goal yet"
REAL_GOAL = "By 31 December, I will try drawing city maps"
ABOUT_NOTHING = {"1.8a", "1.9", "2.1", "2.2", "2.6"}


@pytest.fixture
def empty(tmp_path):
    return blank(tmp_path)


def detour(store, upto=4):
    put(store, "1.1", "0", NO_GOAL)
    for n in range(1, upto + 1):
        put(store, f"1.d{n}", "0", f"a short answer {n}")


# ================================================================ finding 1: back to 1.1
def test_after_the_detour_the_position_is_1_1_again_not_1_8a(empty):
    detour(empty)
    p = pos(empty, session="centre")
    assert at(p) == ("1.1", "0"), at(p)


def test_before_the_detour_is_finished_the_next_step_is_1_d2(empty):
    detour(empty, upto=1)
    assert at(pos(empty, session="centre")) == ("1.d2", "0")  # twin: the detour still runs in order


def test_a_real_goal_saved_again_at_1_1_goes_on_to_1_1b_and_later_asks_1_8a(empty):
    detour(empty)
    put(empty, "1.1", "0", REAL_GOAL, rev=2)  # the person's own goal replaces the no-goal answer
    p = pos(empty, session="centre")
    assert at(p) == ("1.1b", "0"), at(p)
    asked = []
    for _ in range(20):
        p = pos(empty, session="centre")
        if p["question_id"] is None:
            break
        asked.append(p["question_id"])
        put(empty, p["question_id"], p["item"], "yes, a short answer", part="centre")
    assert "1.8a" in asked, asked


# ================================================================ finding 2: no questions about a goal that does not exist
def test_while_1_1_holds_the_no_goal_answer_no_question_about_the_goal_is_asked(empty):
    put(empty, "1.1", "0", NO_GOAL)
    seen = []
    for _ in range(20):
        p = pos(empty, session="centre")
        if p["question_id"] is None or at(p) == ("1.1", "0"):
            break  # 1.1 is the place to write a goal; it is never answered with one here
        seen.append(p["question_id"])
        put(empty, p["question_id"], p["item"], "a short answer", part="centre")
    assert not ABOUT_NOTHING & set(seen), seen
    assert seen[:4] == ["1.d1", "1.d2", "1.d3", "1.d4"], seen  # twin: the detour itself is still walked


# ================================================================ finding 8: read_grid with no node_id
@pytest.fixture
def world(tmp_path):
    w = make_world(tmp_path, name="store-0")
    yield w
    close_world(w)


def test_read_grid_without_node_id_is_a_refusal_not_an_internal_error(world):
    err = world.refusal("read_grid", {})
    assert "something_went_wrong" not in str(err), err
    assert err.get("code") != "something_went_wrong", err
    assert err.get("rule") != "something_went_wrong", err


def test_read_grid_with_a_goal_still_answers(world):
    assert (
        world.call("read_grid", {"node_id": "g-b"})["centre"]["id"] == "g-b"
    )  # twin: the refusal is only for the missing argument
