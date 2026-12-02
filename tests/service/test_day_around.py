"""Slice 2l: the day read around any Goal or Milestone (`GET /api/day?centre=<id>`; architecture 8.2 `read_day`, 9.1 "the 9x9 around
another centre", 9.3; FR-3, FR-47, FR-20). Written by the tester; the builder never edits tests/.

The grid, the names and the choices are in `support_around_centre.py` (and `ready_grid()` of `support_readiness_and_acknowledge.py`). Each must-refuse sits beside a
must-allow twin. A test that passes today (before the builder) is a GUARD and says so; every other test fails today because
`centre` is ignored (the answer is the centre Goal's 9x9) or refused nowhere.
"""

import pytest
from support_around_centre import (
    CLOCK_MON,
    HOLD_DEEP,
    HOLD_NODES,
    HOLD_RING,
    MON,
    NOW_MON,
    ORIGIN,
    around,
    around_raw,
    bad,
    by_id,
    cell_map,
    cells_of,
    counts,
    main_day,
    open_ready,
)

from conftest import mod


@pytest.fixture
def store(tmp_path):
    s = open_ready(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def expected_cells_around_hold():
    """The filled cells of the 9x9 around g-hold, worked out from the fixture's own links and the formula of Appendix C, B10,
    written here independently of the service (`intendora.view.cell_of` and `intendora.model.READING_INDEX`)."""
    from support_readiness_and_acknowledge import ready_grid

    cell_of, ri = mod("view").cell_of, mod("model").READING_INDEX
    links = [x for x in ready_grid()["links"] if x["type"] == "SUPPORTS" and x["position"] is not None]
    expected = {"5-5": "g-hold"}
    ring = {x["from"]: x["position"] for x in links if x["to"] == "g-hold"}
    for node, p in ring.items():
        expected[cell_of(4, ri[p])] = node
        expected[cell_of(ri[p], 4)] = node
    for x in links:
        if x["to"] in ring:
            expected[cell_of(ri[ring[x["to"]]], ri[x["position"]])] = x["from"]
    return expected


# ---------------------------------------------------------------- the cells around g-hold
def test_around_g_hold_the_81_cells_are_where_b10_puts_them(mon):
    body = around(mon, "g-hold")
    assert len(body["cells"]) == 81 and len({c["cell"] for c in body["cells"]}) == 81
    expected = expected_cells_around_hold()
    assert len(expected) == 24  # the guard on the expectation itself: g-hold, 8 ring Goals twice, 7 deeper squares
    assert cell_map(body) == expected
    got = cell_map(body)
    # the literal cells of the brief, so the formula above cannot agree with a wrong service by sharing its mistake
    assert got["5-5"] == "g-hold"
    assert (got["4-4"], got["2-2"], got["1-1"]) == ("m-habits", "m-habits", "h-only")
    assert (got["6-5"], got["8-5"]) == ("m-p1", "m-p1")
    assert (got["6-4"], got["8-2"]) == ("m-p2", "m-p2")
    assert (got["7-4"], got["7-1"]) == ("s-shared", "s-shared")


def test_the_non_null_cells_and_the_nodes_name_the_same_set_and_a_shared_step_has_two_cells(mon):
    body = around(mon, "g-hold")
    filled = {c["node_id"] for c in body["cells"] if c["node_id"] is not None}
    states = by_id(body)
    assert filled == set(states) == HOLD_NODES
    assert len(body["nodes"]) == len(states) == 15  # once each, up to 73
    assert cells_of(body, "s-shared") == ["7-1", "7-4"]
    assert [n["node_id"] for n in body["nodes"]].count("s-shared") == 1


def test_guard_s_shared_has_no_square_on_the_main_read(mon):  # the premise of everything here; passes today
    main = main_day(mon)
    assert "s-shared" not in by_id(main)
    assert cells_of(main, "s-shared") == []
    assert {"g-hold", *HOLD_RING} <= set(by_id(main))  # and the nine nodes the two grids share are on it


def test_the_main_read_still_has_its_own_81_cells_and_34_nodes(mon):  # GUARD: the read without centre is unchanged
    main = main_day(mon)
    assert len(main["cells"]) == 81 and len(main["nodes"]) == 34
    assert cell_map(main)["5-5"] == "g-centre"


# ---------------------------------------------------------------- one state per node, whichever grid shows it
def test_a_node_on_both_grids_has_the_same_state_in_every_key(mon):
    main, hold = by_id(main_day(mon)), by_id(around(mon, "g-hold"))
    shared = sorted(set(main) & set(hold))
    assert len(shared) >= 9, shared
    assert set(shared) >= {"g-hold", *HOLD_RING}
    for node_id in shared:
        got, want = dict(hold[node_id]), dict(main[node_id])
        if node_id == "g-hold":  # actions depend on the view: a grid's own centre does not offer open_goal_grid
            for d in (got, want):
                d["actions"] = [x for x in d["actions"] if x != "open_goal_grid"]
        assert got == want, node_id  # every key, `seq` and `label` included
    assert len(set(hold) - set(main)) == len(HOLD_DEEP)  # and the twin: six squares exist only around g-hold


def test_the_header_and_the_clock_of_the_day_are_the_days_whatever_the_centre(mon):
    main, hold = main_day(mon), around(mon, "g-hold")
    assert set(by_id(hold)) == HOLD_NODES  # a real read around g-hold, so the equality below is about it
    assert hold["header"] == main["header"]
    assert hold["seq"] == main["seq"] and hold["day"] == main["day"] == "2026-12-07"
    assert hold["next_day_start_at"] == main["next_day_start_at"]


# ---------------------------------------------------------------- a Step one hop deeper
def test_a_step_one_hop_deeper_has_its_state_and_offers_done(mon):
    s = by_id(around(mon, "g-hold"))["s-shared"]
    assert (s["type"], s["target"], s["badge"], s["done_today"]) == ("step", 1, "0/1", 0)
    assert "done" in s["actions"] and s["suggested_next"] is False
    assert (s["waiting_ack"], s["ack_event_id"]) == (False, None)


def test_a_quest_one_hop_deeper_carries_its_next_step(mon):
    q = by_id(around(mon, "g-hold"))["q-open"]
    assert q["type"] == "quest" and q["next_step"] is not None and q["next_step"]["node_id"] == "qo-1"


def test_suggested_next_is_decided_on_the_centre_goals_grid_only(mon):
    main, hold = by_id(main_day(mon)), by_id(around(mon, "g-hold"))
    assert sum(1 for n in hold.values() if n["suggested_next"]) <= 1
    absent = set(hold) - set(main)
    assert absent  # the check below could fail
    assert not [i for i in absent if hold[i]["suggested_next"]]
    assert [i for i, n in hold.items() if n["suggested_next"] and i in main] == [
        i for i, n in main.items() if n["suggested_next"] and i in hold
    ]  # a shared node is marked exactly as on the main sheet


# ---------------------------------------------------------------- a Milestone as centre (the must-allow twin of the refusals)
def test_a_milestone_is_accepted_as_centre(mon):
    body = around(mon, "m-p1")
    got = cell_map(body)
    assert got["5-5"] == "m-p1" and got["4-4"] == "s-shared"
    assert cells_of(body, "s-shared") == ["2-2", "4-4"]
    assert {"m-p1", "s-shared"} <= set(by_id(body))
    assert by_id(body)["s-shared"]["done_today"] == 0 and "done" in by_id(body)["s-shared"]["actions"]


def test_a_milestone_centre_still_has_the_days_header(mon):
    body = around(mon, "m-p1")
    assert cell_map(body)["5-5"] == "m-p1"  # a real read around m-p1
    assert body["header"] == main_day(mon)["header"]


# ---------------------------------------------------------------- refusals
@pytest.mark.parametrize("node_id", ["h-only", "q-open", "s-shared"])
def test_a_habit_a_quest_or_a_step_is_not_a_centre(mon, node_id):
    err = bad(around_raw(mon, node_id), 422, "a_grid_is_centred_on_a_goal_or_milestone", field="centre")
    assert err["nothing_written"] is True


@pytest.mark.parametrize("centre", ["no-such", ""])
def test_an_unknown_or_an_empty_centre_is_not_found_never_the_default(mon, centre):
    bad(around_raw(mon, centre), 404, "no_such_node", field="centre")


def test_an_archived_node_is_not_a_centre_and_the_twin_is(mon, store):
    store.query("MATCH (n:Node {id:'m-empty'}) SET n.archived_at = $at", {"at": NOW_MON})
    bad(around_raw(mon, "m-empty"), 404, "no_such_node", field="centre")
    assert around(mon, "m-skiponly")["day"] == "2026-12-07"  # the twin: a live Milestone beside it is allowed


# ---------------------------------------------------------------- the centre Goal as centre
def test_the_centre_goal_as_centre_is_the_main_read(mon):  # GUARD: passes today, must keep passing
    main, same = main_day(mon), around(mon, "g-centre")
    main.pop("generated_at"), same.pop("generated_at")
    assert same == main
    assert len(same["nodes"]) == 34  # not an empty body equal to an empty body


# ---------------------------------------------------------------- with a date
def test_centre_and_date_together_answer_that_day_around_that_centre(mon):
    body = around(mon, "g-hold", date_="2026-12-08")
    assert body["day"] == "2026-12-08"
    assert set(by_id(body)) == HOLD_NODES and cell_map(body)["5-5"] == "g-hold"
    assert main_day(mon, "2026-12-08")["day"] == "2026-12-08"  # the twin: the date alone


# ---------------------------------------------------------------- a parked branch
def test_around_a_parked_goal_its_milestone_and_step_are_parked_with_no_target(mon):
    body = by_id(around(mon, "g-park"))
    assert {"m-pk", "s-pk"} <= set(body)
    for node_id in ("m-pk", "s-pk"):
        assert (body[node_id]["state"], body[node_id]["target"]) == ("parked", 0), node_id
    assert by_id(around(mon, "g-hold"))["s-shared"]["state"] == "active"  # the twin: a live branch is active


# ---------------------------------------------------------------- the python door
def test_read_day_with_a_centre_is_the_same_body_as_the_door(mon, store):
    via_door = around(mon, "g-hold")
    direct = mod("ops.day").read_day(store, day=MON, now=NOW_MON, centre="g-hold")
    assert cell_map(direct) == cell_map(via_door)
    assert by_id(direct) == by_id(via_door) and len(direct["nodes"]) == 15
    assert direct["header"] == via_door["header"]


# ---------------------------------------------------------------- reads write nothing
def test_five_reads_around_g_hold_write_nothing(mon, store):
    n0 = counts(store)
    for _ in range(5):
        assert set(by_id(around(mon, "g-hold"))) == HOLD_NODES  # each is a real read around g-hold, not the main one
    assert counts(store) == n0
    for _ in range(2):
        around_raw(mon, "h-only")  # and a refused read writes nothing either
        around_raw(mon, "no-such")
    assert counts(store) == n0
