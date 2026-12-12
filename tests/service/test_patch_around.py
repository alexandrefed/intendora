"""Slice 2l: a write that names its grid (`POST /api/ops/<operation>?centre=<id>`) returns the patch of THAT grid (architecture 8.1
amended, AD-10 amended). Written by the tester; the builder never edits tests/.

The patch is the exact difference between the day read around `centre` before the write and after it, so each test computes that
difference itself from two reads with the same `centre` and compares. Each must-refuse sits beside a must-allow twin. A test that
passes today (before the builder) is a GUARD and says so; the others fail today because `centre` is ignored by the door.
"""

import pytest
from support_around_centre import (
    AGENT,
    CLOCK_MON,
    HOLD_NODES,
    ORIGIN,
    acknowledge,
    around,
    bad,
    by_id,
    cell_difference,
    counts,
    difference,
    done_around,
    good,
    header_difference,
    main_day,
    new_key,
    open_ready,
    person_done,
    post_around,
    wait_on,
)


@pytest.fixture
def store(tmp_path):
    s = open_ready(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


# ---------------------------------------------------------------- a Done on a Step one hop deeper
def test_a_done_around_g_hold_patches_exactly_the_squares_of_that_grid_that_changed(mon, store):
    before = around(mon, "g-hold")
    assert (
        "s-shared" in by_id(before) and by_id(before)["s-shared"]["done_today"] == 0
    )  # guard: the square exists to be patched
    n0 = counts(store)
    body = good(done_around(mon, "s-shared", "g-hold"))
    assert counts(store) == (n0[0] + 1, n0[1] + 1)
    after = around(mon, "g-hold")
    expected = difference(before, after)
    got = {n["node_id"]: n for n in body["patch"]["nodes"]}
    assert len(got) == len(body["patch"]["nodes"]), "a node appears once in the patch"
    assert got == expected
    assert {"s-shared", "m-p1", "m-p2"} <= set(got) and got  # never an empty patch for a real change
    assert got["s-shared"]["done_today"] == 1
    assert got["m-p1"]["ready"] is True and got["m-p2"]["ready"] is True
    assert set(got) <= HOLD_NODES  # nothing of another grid rides in it
    assert body["patch"]["base_seq"] == before["seq"] == n0[1]


def test_the_cells_of_that_patch_are_the_cells_that_differ_which_is_none(mon):
    before = around(mon, "g-hold")
    body = good(done_around(mon, "s-shared", "g-hold"))
    after = around(mon, "g-hold")
    assert cell_difference(before, after) == []
    assert body["patch"]["cells"] == []
    assert "s-shared" in difference(before, after)  # and the patch is not empty for want of a change


def test_the_header_of_that_patch_is_the_difference_of_the_days_header(mon, store):
    store.query(
        "CREATE (e:Event {id: 'e-earlier', kind: 'done', actor: 'person', day: date('2026-11-01')}) RETURN e.id AS id"
    )  # not the store's first Done
    before = main_day(mon)
    body = good(done_around(mon, "s-shared", "g-hold"))
    assert "s-shared" in {n["node_id"] for n in body["patch"]["nodes"]}  # a real patch around g-hold
    after = main_day(mon)
    assert body["patch"]["header"] == header_difference(before, after)
    assert body["patch"]["header"] == {}  # a Done by the person changes no header field here


def test_guard_without_a_centre_the_patch_is_the_main_sheets_and_has_no_square_for_s_shared(
    tmp_path, client
):  # GUARD: passes today
    s = open_ready(tmp_path / "fresh")
    c = client(s, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    before = main_day(c)
    body = good(person_done(c, "s-shared"))
    got = {n["node_id"] for n in body["patch"]["nodes"]}
    assert "s-shared" not in got and "m-p1" in got
    assert {n["node_id"]: n for n in body["patch"]["nodes"]} == difference(before, main_day(c))
    s.close()


def test_a_milestone_as_centre_patches_its_own_grid(mon):
    before = around(mon, "m-p1")
    body = good(done_around(mon, "s-shared", "m-p1"))
    got = {n["node_id"]: n for n in body["patch"]["nodes"]}
    assert got == difference(before, around(mon, "m-p1"))
    assert got["s-shared"]["done_today"] == 1 and "s-shared" in got


def test_the_centre_goal_as_centre_is_the_main_sheets_patch(mon):  # GUARD: passes today, must keep passing
    before = main_day(mon)
    body = good(done_around(mon, "h-daily", "g-centre"))
    assert {n["node_id"]: n for n in body["patch"]["nodes"]} == difference(before, main_day(mon))
    assert body["patch"]["nodes"]  # the twin of the refusals: a centre that is the default is allowed


# ---------------------------------------------------------------- refusals, each with its twin
def test_an_unknown_centre_on_a_write_is_refused_and_nothing_is_written(mon, store):
    n0 = counts(store)
    err = bad(done_around(mon, "s-shared", "no-such"), 404, "no_such_node", field="centre")
    assert err["nothing_written"] is True and counts(store) == n0
    good(done_around(mon, "s-shared", "g-hold"))  # the twin: the same Done around a real centre is accepted
    assert counts(store) == (n0[0] + 1, n0[1] + 1)


def test_an_empty_centre_on_a_write_is_refused_never_read_as_the_default(mon, store):
    n0 = counts(store)
    bad(done_around(mon, "h-daily", ""), 404, "no_such_node", field="centre")
    assert counts(store) == n0
    good(done_around(mon, "h-daily", "g-centre"))  # the twin


def test_a_habit_or_a_quest_as_centre_on_a_write_is_refused_and_nothing_is_written(mon, store):
    n0 = counts(store)
    for node in ("h-only", "q-open"):
        err = bad(done_around(mon, "s-shared", node), 422, "a_grid_is_centred_on_a_goal_or_milestone", field="centre")
        assert err["nothing_written"] is True
    assert counts(store) == n0
    good(done_around(mon, "s-shared", "m-p1"))  # the twin: a Milestone as centre is allowed


def test_a_centre_in_the_body_is_an_unknown_field_and_the_query_parameter_is_the_twin(mon, store):
    n0 = counts(store)
    body = {"kind": "done", "node_id": "s-shared", "centre": "g-hold", "idempotency_key": new_key()}
    err = bad(
        mon.post("/api/ops/record_event", json=body, headers={"Origin": ORIGIN}), 422, "an_unknown_field_is_refused"
    )
    assert err["nothing_written"] is True and counts(store) == n0
    twin = good(done_around(mon, "s-shared", "g-hold"))  # the same command, the centre where it belongs
    assert "s-shared" in {n["node_id"] for n in twin["patch"]["nodes"]}


def test_a_refused_write_burns_no_key(mon, store):
    k = new_key()
    bad(done_around(mon, "s-shared", "no-such", k=k), 404, "no_such_node")
    good(done_around(mon, "s-shared", "g-hold", k=k))  # the same key, now with a real centre: written, not a replay
    assert counts(store)[0] > 0 and by_id(around(mon, "g-hold"))["s-shared"]["done_today"] == 1


# ---------------------------------------------------------------- acknowledge around g-hold
def test_acknowledge_around_g_hold_patches_the_square_and_the_count(mon):
    event_id = wait_on(mon, "s-og")  # an agent's Done on a Step one hop deeper: no square on the main sheet
    before = around(mon, "g-hold")
    assert by_id(before)["s-og"]["waiting_ack"] is True and by_id(before)["s-og"]["ack_event_id"] == event_id
    assert main_day(mon)["header"]["agent_work_waiting"] == 1
    body = good(
        post_around(
            mon, "acknowledge", {"event_id": event_id, "outcome": "accept", "idempotency_key": new_key()}, "g-hold"
        )
    )
    after = around(mon, "g-hold")
    got = {n["node_id"]: n for n in body["patch"]["nodes"]}
    assert got == difference(before, after)
    assert (got["s-og"]["waiting_ack"], got["s-og"]["done_today"], got["s-og"]["ack_event_id"]) == (False, 1, None)
    assert body["patch"]["header"]["agent_work_waiting"] == 0


def test_the_twin_acknowledge_without_a_centre_still_works_and_zeroes_the_count(mon):
    event_id = wait_on(mon, "s-og")
    assert main_day(mon)["header"]["agent_work_waiting"] == 1  # the count does not depend on a square
    body = good(acknowledge(mon, event_id, "accept"))
    assert body["patch"]["header"]["agent_work_waiting"] == 0
    assert main_day(mon)["header"]["agent_work_waiting"] == 0


# ---------------------------------------------------------------- a retry
def test_a_retry_with_the_same_key_and_centre_replays_with_an_empty_patch(mon, store):
    k = new_key()
    first = good(done_around(mon, "s-shared", "g-hold", k=k))
    assert "s-shared" in {
        n["node_id"] for n in first["patch"]["nodes"]
    }  # the first answer was a real patch around g-hold
    n0 = counts(store)
    again = good(done_around(mon, "s-shared", "g-hold", k=k))
    assert again["result"]["replayed"] is True and again["events"] == first["events"]
    assert again["patch"]["nodes"] == [] and again["patch"]["cells"] == [] and again["patch"]["header"] == {}
    assert counts(store) == n0


# ---------------------------------------------------------------- every operation takes centre
def test_set_low_capacity_takes_a_centre(mon, store):
    n0 = counts(store)
    body = good(post_around(mon, "set_low_capacity", {"on": True, "idempotency_key": new_key()}, "g-hold"))
    assert counts(store)[0] == n0[0] + 1 and body["events"]
    bad(
        post_around(mon, "set_low_capacity", {"on": False, "idempotency_key": new_key()}, "no-such"),
        404,
        "no_such_node",
    )
    assert counts(store)[0] == n0[0] + 1  # the twin: the refused one wrote nothing


def test_reverse_event_takes_a_centre_and_patches_that_grid(mon):
    done = good(done_around(mon, "s-shared", "g-hold"))
    before = around(mon, "g-hold")
    event_id = done["events"][0]["id"]
    body = good(post_around(mon, "reverse_event", {"event_id": event_id, "idempotency_key": new_key()}, "g-hold"))
    got = {n["node_id"]: n for n in body["patch"]["nodes"]}
    assert got == difference(before, around(mon, "g-hold"))
    assert got["s-shared"]["done_today"] == 0 and got["m-p1"]["ready"] is False


def test_an_agents_done_around_a_centre_is_still_recorded_as_the_agent(mon, store):
    k = new_key()
    body = good(
        post_around(
            mon, "record_event", {"kind": "done", "node_id": "s-og", "idempotency_key": k}, "g-hold", headers=AGENT
        )
    )
    assert "s-og" in {n["node_id"] for n in body["patch"]["nodes"]}
    assert by_id(around(mon, "g-hold"))["s-og"]["waiting_ack"] is True


# ---------------------------------------------------------------- a kept projection is never reused for another centre (slice 2j's cache)
def test_a_write_on_the_top_sheet_then_a_write_with_a_centre_patches_the_nested_grid_exactly(mon):
    good(person_done(mon, "h-daily"))  # the top sheet's write: the service keeps its projection for the next one
    before = around(mon, "m-p1")
    body = good(done_around(mon, "s-shared", "m-p1"))
    after = around(mon, "m-p1")
    got = {n["node_id"]: n for n in body["patch"]["nodes"]}
    assert got == difference(before, after)
    assert (
        "s-shared" in got and got["s-shared"]["done_today"] == 1
    )  # a nested square, which the top sheet's projection lacks


def test_a_write_with_a_centre_then_a_write_on_the_top_sheet_patches_the_top_sheet_exactly(mon):
    good(done_around(mon, "s-shared", "m-p1"))  # the nested write first
    before = main_day(mon)
    body = good(person_done(mon, "h-daily"))
    after = main_day(mon)
    got = {n["node_id"]: n for n in body["patch"]["nodes"]}
    assert got == difference(before, after)
    assert "h-daily" in got and "s-shared" not in got  # nothing of the nested grid rides in the top sheet's patch
    assert "s-shared" in {n["node_id"] for n in around(mon, "m-p1")["nodes"]}  # the twin: it is on its own grid


def test_two_writes_with_different_centres_in_a_row_each_patch_their_own_grid(mon):
    good(done_around(mon, "s-shared", "m-p1"))
    before = around(mon, "g-hold")
    body = good(done_around(mon, "h-only", "g-hold"))
    got = {n["node_id"]: n for n in body["patch"]["nodes"]}
    assert got == difference(before, around(mon, "g-hold"))
    assert "h-only" in got  # a square of g-hold's 9x9 that the m-p1 grid does not hold
