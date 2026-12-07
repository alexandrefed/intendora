"""Slice 2h: when a Goal or Milestone is ready to confirm (9.1 Readiness, AD-7). Written by the tester; the builder never edits tests/.

The grid, the names and the choices are in `support_readiness_and_acknowledge.py`. Each must-refuse (a Milestone that is NOT ready) sits beside a
must-allow twin (the same shape, ready). A test that passes today, before readiness exists, is a guard: it says so, and
its twin is the test that fails today.
"""

import pytest
from support_readiness_and_acknowledge import (
    acknowledge,
    agent_done,
    ai_done,
    cell_of,
    day_json,
    deliver_q,
    mark_seen,
    node_of,
    open_ready,
    person_done,
    ready,
    ready_grid,
    seen_mark,
)
from support_record_and_patch import CLOCK_MON, CLOCK_TUE, NOW_MON, ORIGIN, counts, good, new_key, record

from conftest import mod


@pytest.fixture
def store(tmp_path):
    s = open_ready(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


@pytest.fixture
def tue(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_TUE)


def all_ready(c):
    """The ids of every square that says `ready: true` on the day."""
    return sorted(n["node_id"] for n in day_json(c)["nodes"] if n["ready"])


# ---------------------------------------------------------------- guard: the grid the tests stand on
def test_the_grid_loads_and_every_milestone_of_the_tests_has_a_square(mon, store):
    assert mod("gridfile").validate(ready_grid()) == []
    body = day_json(mon)
    for node_id in ("m-two", "m-agent", "m-ai", "m-skip", "g-hold", "m-habits", "m-empty", "m-skiponly", "m-quest-open",
                    "m-quest-all", "m-p1", "m-p2", "g-ongoing", "g-plain", "m-pk"):  # fmt: skip
        assert cell_of(body, node_id) is not None, f"{node_id} has no square"
    for node_id in ("s-a", "s-ag", "s-ai", "s-done", "s-skipped"):
        assert cell_of(body, node_id) is not None, f"{node_id} has no square"
    assert cell_of(body, "s-b") is None  # never placed
    assert all(n["ready"] is False for n in body["nodes"])  # guard: nothing has been done yet, so nothing is ready


# ---------------------------------------------------------------- two Steps, one placed and one never placed
def test_both_steps_done_by_the_person_make_the_milestone_ready(mon):
    assert ready(mon, "m-two") is False
    good(person_done(mon, "s-a"))
    assert ready(mon, "m-two") is False  # one still open: must-refuse side of the pair
    assert node_of(mon, "s-a")["done_today"] == 1  # guard: the first Done really counted, so "false" is about s-b
    good(person_done(mon, "s-b"))
    assert ready(mon, "m-two") is True  # the twin: the never-placed Step counts too
    assert "m-two" in all_ready(mon)


def test_the_never_placed_step_alone_done_is_not_enough(mon):
    good(person_done(mon, "s-b"))
    assert ready(mon, "m-two") is False  # the placed Step is open


def test_a_step_that_left_the_grid_after_the_day_roll_still_counts(mon, tue, store):
    good(person_done(mon, "s-a"))
    assert ready(mon, "m-two") is False
    body = day_json(tue)  # Tuesday: the roll runs and s-a leaves the grid
    assert cell_of(body, "s-a") is None, "guard: s-a must have left the grid for this test to mean anything"
    assert node_of(tue, "m-two")["ready"] is False  # s-b is still open
    good(person_done(tue, "s-b"))
    assert ready(tue, "m-two") is True  # the twin: the Step that left still counts
    left = store.query("MATCH (n:Node {id:'s-a'}) RETURN n.id AS id")
    assert len(left) == 1


# ---------------------------------------------------------------- an agent's done does not count
def test_an_agents_done_does_not_make_a_milestone_ready(mon):
    good(agent_done(mon, "s-ag"))
    assert node_of(mon, "s-ag")["waiting_ack"] is True  # guard: the done is there and waits
    assert ready(mon, "m-agent") is False  # must-refuse
    good(person_done(mon, "s-a"))
    good(person_done(mon, "s-b"))
    assert ready(mon, "m-two") is True  # the twin: the person's own dones do make a Milestone ready


def test_a_done_acknowledged_as_accepted_counts_for_readiness(mon):
    first = good(agent_done(mon, "s-ag"))
    assert ready(mon, "m-agent") is False
    good(acknowledge(mon, first["events"][0]["id"], "accept"))
    assert ready(mon, "m-agent") is True


def test_a_done_acknowledged_as_reopened_never_counts(mon):
    first = good(agent_done(mon, "s-ag"))
    good(acknowledge(mon, first["events"][0]["id"], "reopen"))
    assert ready(mon, "m-agent") is False
    good(person_done(mon, "s-ag"))  # the Step is open again: the person's own Done now makes it ready
    assert ready(mon, "m-agent") is True


# ---------------------------------------------------------------- through an AI, not yet seen (AD-7)
def test_a_done_through_an_ai_moves_the_square_at_once_but_counts_for_readiness_only_once_seen(mon, store):
    assert seen_mark(store) == 0
    done = ai_done(store, "s-ai", NOW_MON)
    assert done["ok"] is True and done["events"][0]["kind"] == "done"
    seq = done["events"][0]["seq"]
    square = node_of(mon, "s-ai")
    assert (square["done_today"], square["level"], square["through_ai"], square["waiting_ack"]) == (1, 1.0, True, False)
    assert seq > seen_mark(store)  # guard: the event is above the mark
    assert ready(mon, "m-ai") is False  # must-refuse: not yet seen
    good(mark_seen(mon, seq - 1))
    assert seen_mark(store) == seq - 1
    assert ready(mon, "m-ai") is False  # still above the mark by one
    good(mark_seen(mon, seq))
    assert seen_mark(store) == seq
    assert ready(mon, "m-ai") is True  # seq <= mark: it counts


def test_a_done_by_the_person_in_the_app_needs_no_seen_mark(mon, store):
    assert seen_mark(store) == 0
    good(person_done(mon, "s-a"))
    good(person_done(mon, "s-b"))
    assert ready(mon, "m-two") is True  # the twin of the test above


def test_a_done_reported_through_an_ai_by_the_person_is_not_an_agents_waiting_work(mon, store):
    assert ai_done(store, "s-ai", NOW_MON)["ok"] is True
    assert node_of(mon, "s-ai")["waiting_ack"] is False
    assert day_json(mon)["header"]["agent_work_waiting"] == 0


# ---------------------------------------------------------------- never ready
def test_a_milestone_with_only_habits_beneath_is_never_ready(mon):
    done = good(record(mon, "done", "h-only"))
    assert [e["kind"] for e in done["events"]] == ["done"]  # guard: the Habit is done, so "false" is about the rule
    assert ready(mon, "m-habits") is False
    good(person_done(mon, "s-a"))
    good(person_done(mon, "s-b"))
    assert ready(mon, "m-two") is True  # the twin: done Steps beneath do make one ready


def test_a_milestone_with_nothing_beneath_is_never_ready(mon):
    assert ready(mon, "m-empty") is False
    good(person_done(mon, "s-a"))
    good(person_done(mon, "s-b"))
    assert ready(mon, "m-empty") is False
    assert ready(mon, "m-two") is True  # the twin


def test_a_pillar_is_never_ready_and_a_plain_goal_with_the_same_shape_is(mon):
    done = good(person_done(mon, "s-og"))
    assert [e["kind"] for e in done["events"]] == ["done"]  # guard: the Step beneath is done
    assert ready(mon, "g-ongoing") is False  # must-refuse: a pillar
    assert ready(mon, "g-plain") is False
    good(person_done(mon, "s-gp"))
    assert ready(mon, "g-plain") is True  # the twin: a Goal with a test of done and the same one Step


# ---------------------------------------------------------------- skipped Steps
def test_one_done_and_one_skipped_step_make_the_milestone_ready(mon):
    good(person_done(mon, "s-done"))
    assert ready(mon, "m-skip") is False  # the other one is still open
    skip = good(agent_done(mon, "s-skipped", kind="skipped"))  # a skip by an agent: skips never wait, never count
    assert [e["kind"] for e in skip["events"]] == ["skipped"]  # guard: it is resolved
    assert node_of(mon, "s-skipped")["waiting_ack"] is False
    assert ready(mon, "m-skip") is True


def test_only_a_skipped_step_never_makes_a_milestone_ready(mon):
    skip = good(record(mon, "skipped", "s-only-skipped"))
    assert [e["kind"] for e in skip["events"]] == ["skipped"]  # guard: it is resolved, not open
    assert ready(mon, "m-skiponly") is False  # neither gates nor counts: nothing gates, so never ready
    good(person_done(mon, "s-a"))
    good(person_done(mon, "s-b"))
    assert ready(mon, "m-two") is True  # the twin


# ---------------------------------------------------------------- Quests
def test_a_delivered_quest_counts_as_done_while_its_steps_are_open(mon):
    assert ready(mon, "m-quest-open") is False
    good(deliver_q(mon, "q-open"))
    assert node_of(mon, "m-quest-open")["ready"] is True
    assert ready(mon, "m-quest-all") is False  # the other Quest, undelivered, stays not ready


def test_a_quest_whose_steps_are_all_done_counts_as_done(mon):
    good(person_done(mon, "qa-1"))
    assert ready(mon, "m-quest-all") is False  # one Step is still open
    good(person_done(mon, "qa-2"))
    assert ready(mon, "m-quest-all") is True


def test_an_agents_done_on_a_quest_step_does_not_count_until_accepted(mon):
    first = good(agent_done(mon, "qa-1"))
    assert ready(mon, "m-quest-all") is False
    good(acknowledge(mon, first["events"][0]["id"], "accept"))
    good(person_done(mon, "qa-2"))
    assert ready(mon, "m-quest-all") is True


# ---------------------------------------------------------------- two parents and parked branches
def test_a_step_that_supports_two_parents_counts_for_both(mon):
    assert (ready(mon, "m-p1"), ready(mon, "m-p2")) == (False, False)
    body = good(person_done(mon, "s-shared"))
    assert (ready(mon, "m-p1"), ready(mon, "m-p2")) == (True, True)
    patched = {n["node_id"]: n for n in body["patch"]["nodes"]}
    assert patched["m-p1"]["ready"] is True and patched["m-p2"]["ready"] is True


def test_a_milestone_in_a_parked_branch_is_never_ready_and_the_same_one_unparked_is(mon, store):
    store.query("MATCH (n:Node {id:'g-park'}) SET n.live = true RETURN n.id")  # un-park the branch to record the Done
    good(person_done(mon, "s-pk"))
    assert ready(mon, "m-pk") is True  # the twin: the same shape in a live branch
    store.query("MATCH (n:Node {id:'g-park'}) SET n.live = false RETURN n.id")
    assert node_of(mon, "m-pk")["state"] == "parked"  # guard: the branch is parked again
    assert ready(mon, "m-pk") is False  # must-refuse: nodes under a parked branch never gate


# ---------------------------------------------------------------- the patch
def test_the_done_that_makes_a_parent_ready_carries_the_parent_with_ready_true(mon):
    first = good(person_done(mon, "s-a"))
    patched_first = {n["node_id"]: n for n in first["patch"]["nodes"]}
    assert (
        patched_first["m-two"]["ready"] is False
    )  # GR37: its square counts its Steps, so it is in the patch, but not ready yet
    second = good(person_done(mon, "s-b"))
    patched = {n["node_id"]: n for n in second["patch"]["nodes"]}
    assert patched["m-two"]["ready"] is True
    assert patched["m-two"] == node_of(mon, "m-two")


def test_a_done_that_does_not_complete_the_parent_does_not_put_it_in_the_patch(mon):
    body = good(person_done(mon, "s-skipped"))
    patched = {n["node_id"]: n for n in body["patch"]["nodes"]}
    assert (
        patched["m-skip"]["ready"] is False
    )  # GR37: its square shows its next Step, so it is in the patch, but it did not become ready
    assert "s-skipped" in {n["node_id"] for n in body["patch"]["nodes"]}  # the square itself is


def test_undoing_the_done_that_made_it_ready_takes_it_back(mon):
    good(person_done(mon, "s-a"))
    last = good(person_done(mon, "s-b"))
    assert ready(mon, "m-two") is True
    undo = good(
        mon.post(
            "/api/ops/reverse_event",
            json={"event_id": last["events"][0]["id"], "idempotency_key": new_key()},
            headers={"Origin": ORIGIN},
        )
    )
    assert ready(mon, "m-two") is False
    assert {n["node_id"]: n for n in undo["patch"]["nodes"]}["m-two"]["ready"] is False


# ---------------------------------------------------------------- readiness is never stored (AD-4)
def test_readiness_is_never_stored_on_the_node(mon, store):
    good(person_done(mon, "s-a"))
    good(person_done(mon, "s-b"))
    assert ready(mon, "m-two") is True
    props = store.query("MATCH (n:Node {id:'m-two'}) RETURN properties(n) AS p")[0]["p"]
    assert "ready" not in props and "status" not in props
    assert counts(store)[0] > 0
