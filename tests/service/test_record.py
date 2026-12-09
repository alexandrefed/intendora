"""Slice 2d: record and undo, over HTTP. Written by the tester; the builder never edits tests/.

The contract, the names and the tester's choices are in the docstring of `support_record_and_patch.py`. Every test passes `clock=` a
fixed instant (Monday 2026-12-07 or Tuesday 2026-12-08, 10:00 in Paris), so none depends on today's real date, and every
write is checked by the number of events and `Meta.seq` before and after. Items marked "derived" are the tester's own
reading of the architecture (7.6, 8.2, 8.4), not a line of the brief.
"""

import pytest
from starlette.testclient import TestClient
from support_record_and_patch import (
    CLOCK_MON,
    CLOCK_TUE,
    LOADED_AT,
    MON,
    NOW_MON,
    NOW_TUE,
    ORIGIN,
    TUE,
    WED,
    bad,
    counts,
    day_body,
    deliver,
    delivered_at,
    good,
    new_key,
    nodes_of,
    open_loaded,
    post,
    record,
    reverse,
    reversed_by,
    stored,
    without_seq,
)

from conftest import mod


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)


@pytest.fixture
def tue(client, store):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_TUE)


def state_on(store, node_id, day=MON, now=NOW_MON):
    got = nodes_of(day_body(store, day, now))
    assert node_id in got, f"{node_id} has no square: {sorted(got)}"
    return got[node_id]


# ---------------------------------------------------------------- guard: the days the tests stand on (already true after 2c)
def test_the_days_the_tests_stand_on_are_what_they_say(store):
    mon = nodes_of(day_body(store, MON, NOW_MON))
    tue = nodes_of(day_body(store, TUE, NOW_TUE))
    assert {i: mon[i]["target"] for i in ("h-daily", "h-weekdays", "h-monthly", "h-slots", "h-count2", "s-placed", "q-trip")} == {
        "h-daily": 1, "h-weekdays": 1, "h-monthly": 1, "h-slots": 2, "h-count2": 2, "s-placed": 1, "q-trip": 1,
    }  # fmt: skip
    assert (tue["h-daily"]["state"], tue["h-weekdays"]["state"], tue["h-monthly"]["state"]) == (
        "active",
        "resting",
        "resting",
    )
    assert mon["h-parked"]["state"] == "parked" and mon["g-a"]["state"] == "goal"
    assert [i for i, n in mon.items() if n["suggested_next"]] == ["h-slots"]


# ---------------------------------------------------------------- one Done on a Step
def test_one_done_on_a_step_writes_one_done_one_seq_above_and_moves_the_state(mon, store):
    before = counts(store)
    body = good(record(mon, "done", "s-placed", note="Booked it.", evidence="https://example.test/proof"))
    assert counts(store) == (before[0] + 1, before[1] + 1)
    assert len(body["events"]) == 1
    ev = body["events"][0]
    assert ev["kind"] == "done" and ev["seq"] == before[1] + 1 and body["seq"] == before[1] + 1
    row = stored(store, ev["id"])
    assert (row["kind"], row["seq"], row["node_id"], row["actor"], row["via"]) == (
        "done",
        before[1] + 1,
        "s-placed",
        "person",
        "web",
    )
    assert (row["day"], row["at"], row["note"], row["evidence"]) == (
        MON,
        NOW_MON,
        "Booked it.",
        "https://example.test/proof",
    )
    s = state_on(store, "s-placed")
    assert (s["done_today"], s["level"], s["badge"], s["seq"]) == (1, 1, "1/1", ev["seq"])
    assert body["undo"] == {"operation": "reverse_event", "event_id": ev["id"]}
    assert body["result"].get("replayed") in (None, False)  # twin of the retry: a first write is not a replay
    # the caller's own key is the stored key (AD-5)
    key = new_key()
    other = good(record(mon, "done", "h-daily", key=key))
    assert stored(store, other["events"][0]["id"])["key"] == key


def test_a_second_write_takes_the_next_seq_and_leaves_the_first_alone(mon, store):
    first = good(record(mon, "done", "h-daily"))
    second = good(record(mon, "done", "h-weekdays"))
    assert second["events"][0]["seq"] == first["events"][0]["seq"] + 1 == second["seq"]
    assert stored(store, first["events"][0]["id"])["node_id"] == "h-daily"
    assert state_on(store, "h-daily")["done_today"] == 1


# ---------------------------------------------------------------- the caller's key
def test_a_retry_with_the_same_key_returns_the_same_event_and_writes_nothing(mon, store):
    key = new_key()
    first = good(record(mon, "done", "s-placed", key=key))
    after_first = counts(store)
    again = good(record(mon, "done", "s-placed", key=key))  # a Step is done once: a replay must come BEFORE that rule
    assert counts(store) == after_first
    assert again["result"]["replayed"] is True
    assert again["events"] == first["events"]
    assert again["seq"] == after_first[1]
    assert again["patch"]["nodes"] == [] and again["patch"]["cells"] == [] and again["patch"]["header"] == {}
    assert state_on(store, "s-placed")["done_today"] == 1


def test_the_same_key_with_another_node_is_refused_and_nothing_is_written(mon, store):
    key = new_key()
    good(record(mon, "done", "h-daily", key=key))
    before = counts(store)
    bad(record(mon, "done", "h-weekdays", key=key), 409, "this_key_was_used_for_another_command")
    assert counts(store) == before
    assert state_on(store, "h-weekdays")["done_today"] == 0
    good(record(mon, "done", "h-weekdays", key=new_key()))  # twin: the same command with its own key goes through
    assert state_on(store, "h-weekdays")["done_today"] == 1


@pytest.mark.parametrize("missing", ["absent", "empty", "null"])
def test_a_command_without_a_key_is_refused_for_each_operation(mon, store, missing):
    done = good(record(mon, "done", "h-daily"))
    key = {} if missing == "absent" else {"idempotency_key": "" if missing == "empty" else None}
    bodies = {
        "record_event": {"kind": "done", "node_id": "h-weekdays", **key},
        "reverse_event": {"event_id": done["events"][0]["id"], **key},
        "mark_delivered": {"node_id": "q-trip", **key},
    }
    before = counts(store)
    for operation, body in bodies.items():
        bad(post(mon, operation, body), 422, "a_command_needs_an_idempotency_key")
    assert counts(store) == before
    assert state_on(store, "h-daily")["done_today"] == 1 and delivered_at(store, "q-trip") is None


def test_a_reversal_and_a_delivery_replay_the_same_way(mon, store):
    done = good(record(mon, "done", "h-daily"))
    k1, k2 = new_key(), new_key()
    first = good(reverse(mon, done["events"][0]["id"], key=k1))
    again = good(reverse(mon, done["events"][0]["id"], key=k1))  # not `this_is_already_undone`: it is a retry
    assert again["result"]["replayed"] is True and again["events"] == first["events"]
    delivered = good(deliver(mon, "q-trip", key=k2))
    after = counts(store)
    twice = good(deliver(mon, "q-trip", key=k2))  # not `a_quest_is_delivered_once`: it is a retry
    assert twice["result"]["replayed"] is True and twice["events"] == delivered["events"]
    assert counts(store) == after


# ---------------------------------------------------------------- a Step is done once
def test_a_step_is_done_once_and_an_undo_lets_it_be_done_again(mon, store):
    first = good(record(mon, "done", "s-placed"))
    before = counts(store)
    err = bad(record(mon, "done", "s-placed"), 409, "a_step_is_done_once")
    assert err["message"] == "This Step is already done. Undo the last Done to change it."
    assert counts(store) == before
    good(reverse(mon, first["events"][0]["id"]))  # twin: once the Done is undone, a new Done is allowed
    again = good(record(mon, "done", "s-placed"))
    assert again["events"][0]["kind"] == "done"
    assert state_on(store, "s-placed")["done_today"] == 1


def test_a_habit_may_be_done_again_so_the_once_rule_is_for_steps_only(mon, store):
    good(record(mon, "done", "h-daily"))
    good(record(mon, "done", "h-daily"))  # twin of the Step rule
    assert state_on(store, "h-daily")["done_today"] == 2


# ---------------------------------------------------------------- time slots
@pytest.mark.parametrize("habit", ["h-slots", "h-count2"])
def test_a_skipped_morning_and_a_done_evening_give_one_of_two(mon, store, habit):
    before = counts(store)
    skipped = good(record(mon, "skipped", habit, time_slot="Morning"))
    done = good(record(mon, "done", habit, time_slot="Evening"))
    assert counts(store) == (before[0] + 2, before[1] + 2)
    assert stored(store, skipped["events"][0]["id"])["time_slot"] == "Morning"
    assert stored(store, done["events"][0]["id"])["time_slot"] == "Evening"
    s = state_on(store, habit)
    assert (s["target"], s["done_today"], s["badge"], s["level"]) == (2, 1, "1/2", 0.5)
    assert s["time_slots"] == [{"name": "Morning", "status": "skipped"}, {"name": "Evening", "status": "done"}]


@pytest.mark.parametrize("kind", ["skipped", "done"])
def test_a_time_slot_that_is_not_scheduled_today_is_refused(mon, store, kind):  # `done` with it: derived from 8.2
    before = counts(store)
    bad(record(mon, kind, "h-slots", time_slot="Noon"), 409, "that_time_slot_is_not_scheduled_today", field="time_slot")
    assert counts(store) == before
    good(record(mon, kind, "h-slots", time_slot="Morning"))  # twin: a scheduled slot is accepted
    assert counts(store)[0] == before[0] + 1


@pytest.mark.parametrize("habit", ["h-daily", "h-count2"])
def test_a_habit_cannot_be_skipped_without_a_time_slot(mon, store, habit):
    before = counts(store)
    bad(record(mon, "skipped", habit), 422, "a_habit_skips_a_time_slot")
    assert counts(store) == before
    assert state_on(store, habit)["done_today"] == 0


def test_a_step_can_be_skipped_without_a_slot_and_it_never_counts(mon, store):
    before = counts(store)
    body = good(record(mon, "skipped", "s-placed"))  # twin of the Habit rule
    assert body["events"][0]["kind"] == "skipped" and counts(store) == (before[0] + 1, before[1] + 1)
    s = state_on(store, "s-placed")
    assert (s["done_today"], s["level"]) == (0, 0) and s["seq"] == body["events"][0]["seq"]


# ---------------------------------------------------------------- a resting square (Tuesday: h-monthly and h-weekdays rest)
def test_a_resting_square_refuses_done_and_accepts_it_once_planned_for_today(tue, store):
    assert state_on(store, "h-monthly", TUE, NOW_TUE)["state"] == "resting"  # guard
    before = counts(store)
    bad(record(tue, "done", "h-monthly"), 409, "a_resting_square_needs_plan_for_today_or_do_it_anyway")
    assert counts(store) == before
    good(record(tue, "planned_today", "h-monthly"))  # twin
    s = state_on(store, "h-monthly", TUE, NOW_TUE)
    assert (s["target"], s["state"], s["done_today"]) == (1, "active", 0)
    good(record(tue, "done", "h-monthly"))
    s = state_on(store, "h-monthly", TUE, NOW_TUE)
    assert (s["done_today"], s["level"], s["badge"]) == (1, 1, "1/1")


def test_planned_today_makes_the_target_1_for_that_day_only(tue, store):
    assert state_on(store, "h-monthly", WED, NOW_TUE)["target"] == 0
    good(record(tue, "planned_today", "h-monthly"))
    assert state_on(store, "h-monthly", TUE, NOW_TUE)["target"] == 1
    assert state_on(store, "h-monthly", WED, NOW_TUE)["target"] == 0


def test_extra_on_a_resting_square_changes_neither_the_target_nor_the_level(tue, store):
    before = state_on(store, "h-monthly", TUE, NOW_TUE)
    n = counts(store)
    body = good(record(tue, "extra", "h-monthly"))
    assert body["events"][0]["kind"] == "extra" and counts(store) == (n[0] + 1, n[1] + 1)
    after = state_on(store, "h-monthly", TUE, NOW_TUE)
    assert (after["target"], after["level"], after["done_today"], after["state"]) == (0, 0, 0, "resting")
    assert after["seq"] == body["events"][0]["seq"] > before["seq"]
    assert without_seq({"x": after}) == without_seq({"x": before})


def test_planned_today_on_an_active_square_or_a_second_time_is_refused(tue, store):
    before = counts(store)
    bad(
        record(tue, "planned_today", "h-daily"), 409, "it_is_already_planned_today"
    )  # h-daily has a target on a Tuesday
    assert counts(store) == before
    good(record(tue, "planned_today", "h-monthly"))  # twin: a resting square may be planned
    again = counts(store)
    bad(record(tue, "planned_today", "h-monthly"), 409, "it_is_already_planned_today")
    assert counts(store) == again


# ---------------------------------------------------------------- done twice
def test_a_target_1_habit_done_twice_shows_1_plus(mon, store):
    good(record(mon, "done", "h-daily"))
    once = state_on(store, "h-daily")
    assert (once["level"], once["done_today"], once["badge"]) == (1, 1, "1/1")  # twin: once is 1/1
    n = counts(store)
    good(record(mon, "done", "h-daily"))
    assert counts(store) == (n[0] + 1, n[1] + 1)
    twice = state_on(store, "h-daily")
    assert (twice["level"], twice["done_today"], twice["badge"]) == (1, 2, "1+")


# ---------------------------------------------------------------- not allowed here
@pytest.mark.parametrize("goal", ["g-a", "g-centre"])
def test_a_goal_takes_no_events(mon, store, goal):
    before = counts(store)
    bad(record(mon, "done", goal), 422, "events_are_for_quests_steps_and_habits")
    assert counts(store) == before
    good(record(mon, "done", "h-daily"))  # twin: a Habit takes one


def test_a_node_in_the_parked_branch_takes_no_events_but_one_also_in_a_live_branch_does(mon, store):
    before = counts(store)
    bad(record(mon, "done", "h-parked"), 409, "a_parked_or_archived_node_takes_no_events")
    assert counts(store) == before
    good(record(mon, "done", "h-both"))  # twin: it also supports the live g-b


def test_an_archived_node_takes_no_events(mon, store):  # derived from 8.2
    good(record(mon, "done", "h-b-only"))  # twin, before it is archived
    store.query("MATCH (n:Node {id:'h-b-only'}) SET n.archived_at = $at", {"at": NOW_MON})
    before = counts(store)
    bad(record(mon, "done", "h-b-only"), 409, "a_parked_or_archived_node_takes_no_events")
    assert counts(store) == before


def test_an_unknown_node_is_not_found_and_nothing_is_written(mon, store):  # derived
    good(record(mon, "done", "h-daily"))  # twin: a known node is recorded, so the route exists
    before = counts(store)
    r = record(mon, "done", "no-such-node")
    assert r.status_code == 404 and r.json()["ok"] is False and r.json()["error"]["code"] == "not_found"
    assert r.json()["error"]["rule"] not in (
        "no_such_route",
        "no_such_operation",
    )  # the route exists; the node does not
    assert r.json()["error"]["nothing_written"] is True
    assert counts(store) == before


@pytest.mark.parametrize("kind", ["undone", "delivered", "achieved", "banana", ""])
def test_record_event_takes_only_four_kinds(
    mon, store, kind
):  # derived from 8.2: kind (done, skipped, planned_today, extra)
    before = counts(store)
    r = record(mon, kind, "h-daily")
    assert r.status_code == 422 and r.json()["ok"] is False and r.json()["error"]["code"] == "invalid"
    assert counts(store) == before
    good(record(mon, "done", "h-daily"))  # twin


def test_record_event_without_a_kind_or_a_node_is_invalid(mon, store):  # derived
    before = counts(store)
    for body in ({"node_id": "h-daily"}, {"kind": "done"}):
        r = post(mon, "record_event", {**body, "idempotency_key": new_key()})
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid", body
    assert counts(store) == before


# ---------------------------------------------------------------- undo
UNDO_CASES = {
    "done": ("mon", lambda c: record(c, "done", "s-placed")),
    "skipped": ("mon", lambda c: record(c, "skipped", "h-slots", time_slot="Morning")),
    "planned_today": ("tue", lambda c: record(c, "planned_today", "h-monthly")),
    "extra": ("tue", lambda c: record(c, "extra", "h-monthly")),
    "delivered": ("mon", lambda c: deliver(c, "q-trip")),
    "done_on_the_quest": ("mon", lambda c: record(c, "done", "q-trip")),
}


@pytest.mark.parametrize("case", sorted(UNDO_CASES))
def test_each_kind_can_be_undone_nothing_is_deleted_and_the_state_comes_back(request, store, case):
    which, make = UNDO_CASES[case]
    c = request.getfixturevalue(which)
    day, now = (MON, NOW_MON) if which == "mon" else (TUE, NOW_TUE)
    kind = "done" if case == "done_on_the_quest" else case
    before_nodes = nodes_of(day_body(store, day, now))
    n0 = counts(store)
    first = good(make(c))
    ev = first["events"][0]
    assert ev["kind"] == kind
    assert first["undo"] == {"operation": "reverse_event", "event_id": ev["id"]}
    assert nodes_of(day_body(store, day, now)) != before_nodes  # the write was visible, so the undo means something
    if case == "delivered":
        assert delivered_at(store, "q-trip") == NOW_MON

    r = good(reverse(c, ev["id"]))
    assert [e["kind"] for e in r["events"]] == ["undone"]
    assert r["events"][0]["seq"] == ev["seq"] + 1 == r["seq"] and r["undo"] is None  # undo of an undo does not exist
    assert counts(store) == (n0[0] + 2, n0[1] + 2)  # nothing deleted: both events stay
    assert reversed_by(store, r["events"][0]["id"]) == [ev["id"]]
    original, undone = stored(store, ev["id"]), stored(store, r["events"][0]["id"])
    assert original["kind"] == kind and undone["kind"] == "undone" and undone["node_id"] == original["node_id"]
    assert (undone["actor"], undone["via"]) == ("person", "web")

    after_body = day_body(store, day, now)
    after_nodes = nodes_of(after_body)
    assert without_seq(after_nodes) == without_seq(before_nodes)
    touched = [i for i in after_nodes if after_nodes[i]["seq"] != before_nodes[i]["seq"]]
    assert len(touched) == 1 and after_nodes[touched[0]]["seq"] == r["events"][0]["seq"]  # undone events are in the seq
    if case == "delivered":
        assert delivered_at(store, "q-trip") is None  # `delivered_at` removed


def test_an_undone_event_cannot_be_undone(mon, store):
    done = good(record(mon, "done", "h-daily"))
    undone = good(reverse(mon, done["events"][0]["id"]))
    before = counts(store)
    err = bad(reverse(mon, undone["events"][0]["id"]), 409, "an_undo_cannot_be_undone")
    assert err["message"] == "Record it again instead."
    assert counts(store) == before
    assert state_on(store, "h-daily")["done_today"] == 0
    good(record(mon, "done", "h-daily"))  # the way out: record it again
    assert state_on(store, "h-daily")["done_today"] == 1


def test_reversing_twice_is_refused_and_reversing_once_is_not(mon, store):
    done = good(record(mon, "done", "h-daily"))
    good(reverse(mon, done["events"][0]["id"]))  # twin
    before = counts(store)
    bad(reverse(mon, done["events"][0]["id"]), 409, "this_is_already_undone")
    assert counts(store) == before


def test_an_unknown_event_is_not_found(mon, store):
    before = counts(store)
    bad(reverse(mon, "e-no-such-event"), 404, "no_such_event")
    assert counts(store) == before


# ---------------------------------------------------------------- the Quest (Monday: s-trip1, s-trip2, s-trip3 at pos 1 to 3)
def test_a_done_on_the_quest_lands_on_its_first_step_and_the_next_step_moves(mon, store):
    assert state_on(store, "q-trip")["next_step"] == {"node_id": "s-trip1", "title": "Trip step 1"}  # guard
    n = counts(store)
    first = good(record(mon, "done", "q-trip"))
    assert counts(store) == (n[0] + 1, n[1] + 1)
    assert stored(store, first["events"][0]["id"])["node_id"] == "s-trip1"
    q = state_on(store, "q-trip")
    assert q["next_step"] == {"node_id": "s-trip2", "title": "Trip step 2"}
    assert (q["done_today"], q["badge"], q["level"]) == (1, "1/1", 1)
    second = good(record(mon, "done", "q-trip"))  # choice 9: the next Step each time, so not `a_step_is_done_once`
    assert stored(store, second["events"][0]["id"])["node_id"] == "s-trip2"
    assert state_on(store, "q-trip")["next_step"] == {"node_id": "s-trip3", "title": "Trip step 3"}


def test_a_skip_on_the_quest_shows_the_next_step_with_no_level_change(mon, store):
    before = state_on(store, "q-trip")
    body = good(record(mon, "skipped", "q-trip"))
    assert stored(store, body["events"][0]["id"])["node_id"] == "s-trip1"
    after = state_on(store, "q-trip")
    assert before["next_step"]["node_id"] == "s-trip1" and after["next_step"] == {
        "node_id": "s-trip2",
        "title": "Trip step 2",
    }
    assert (after["done_today"], after["level"], after["badge"], after["target"]) == (
        before["done_today"], before["level"], before["badge"], before["target"],
    )  # fmt: skip


def test_mark_delivered_is_recorded_once_and_again_after_an_undo(mon, store):
    n = counts(store)
    body = good(deliver(mon, "q-trip"))
    assert counts(store) == (n[0] + 1, n[1] + 1)
    ev = body["events"][0]
    assert ev["kind"] == "delivered" and stored(store, ev["id"])["node_id"] == "q-trip"
    assert delivered_at(store, "q-trip") == NOW_MON
    assert state_on(store, "q-trip")["target"] == 0  # a delivered Quest has no target
    assert body["undo"] == {"operation": "reverse_event", "event_id": ev["id"]}
    after = counts(store)
    bad(deliver(mon, "q-trip"), 409, "a_quest_is_delivered_once")
    assert counts(store) == after
    good(reverse(mon, ev["id"]))  # twin: delivered again once the first is undone
    good(deliver(mon, "q-trip"))
    assert delivered_at(store, "q-trip") == NOW_MON


def test_mark_delivered_is_for_a_quest_only(mon, store):  # derived
    before = counts(store)
    r = deliver(mon, "h-daily")
    assert r.status_code in (409, 422) and r.json()["ok"] is False and r.json()["error"]["nothing_written"] is True
    assert counts(store) == before


# ---------------------------------------------------------------- doors: the Origin check
FOREIGN = ["http://evil.example", "http://testserver.evil.example", "https://testserver", "null"]  # last three: derived


@pytest.mark.parametrize("origin", FOREIGN)
def test_a_foreign_origin_is_refused_with_403_and_nothing_is_written(mon, store, origin):
    done = good(record(mon, "done", "h-daily"))
    before = counts(store)
    key = new_key()
    for r in (
        record(mon, "done", "h-weekdays", key=key, origin=origin),
        reverse(mon, done["events"][0]["id"], origin=origin),
        deliver(mon, "q-trip", origin=origin),
    ):
        bad(r, 403, "a_write_must_come_from_this_app")
    assert counts(store) == before
    assert state_on(store, "h-daily")["done_today"] == 1 and delivered_at(store, "q-trip") is None
    allowed = good(
        record(mon, "done", "h-weekdays", key=key)
    )  # twin: this app's own origin, the same key, goes through
    assert stored(store, allowed["events"][0]["id"])["key"] == key


def test_a_request_with_no_origin_and_no_client_header_is_refused(mon, store):  # slice 3a: it was allowed
    before = counts(store)
    bad(record(mon, "done", "h-daily", origin=None), 403, "a_write_names_its_door")
    assert counts(store) == before


def test_a_request_with_no_origin_and_the_command_line_header_is_allowed(mon, store):  # the twin of the refusal above
    before = counts(store)
    r = mon.post(
        "/api/ops/record_event",
        json={"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()},
        headers={"Intendora-Client": "cli"},
    )
    body = good(r)
    assert counts(store) == (before[0] + 1, before[1] + 1)
    assert stored(store, body["events"][0]["id"])["via"] == "cli"


# ---------------------------------------------------------------- doors: the caller never sets who or when
FORBIDDEN = {
    "actor": "agent:someone", "via": "cli", "at": "2026-01-01T00:00:00+00:00", "day": "2026-12-06", "seq": 5,
    "connection": "c-1",
}  # fmt: skip


@pytest.mark.parametrize("name", sorted(FORBIDDEN))
def test_a_body_that_names_who_or_when_is_invalid(mon, store, name):
    before = counts(store)
    body = {"kind": "done", "node_id": "h-daily", "idempotency_key": new_key(), name: FORBIDDEN[name]}
    bad(post(mon, "record_event", body), 422, "the_caller_never_sets_who_or_when")
    assert counts(store) == before
    del body[name]
    row = stored(store, good(post(mon, "record_event", body))["events"][0]["id"])  # twin: the same body without it
    assert (row["actor"], row["via"], row["at"], row["day"]) == ("person", "web", NOW_MON, MON)


@pytest.mark.parametrize("operation", ["reverse_event", "mark_delivered"])
def test_the_other_two_operations_refuse_actor_and_day_too(mon, store, operation):
    done = good(record(mon, "done", "h-daily"))
    before = counts(store)
    base = {"event_id": done["events"][0]["id"]} if operation == "reverse_event" else {"node_id": "q-trip"}
    for name in ("actor", "day"):
        body = {**base, "idempotency_key": new_key(), name: FORBIDDEN[name]}
        bad(post(mon, operation, body), 422, "the_caller_never_sets_who_or_when")
    assert counts(store) == before


# ---------------------------------------------------------------- doors: the route
@pytest.mark.parametrize("operation", ["make_coffee", "reverse"])
def test_an_unknown_operation_is_404_and_a_known_one_is_not(mon, store, operation):
    before = counts(store)
    bad(post(mon, operation, {"idempotency_key": new_key()}), 404, "no_such_operation")
    assert counts(store) == before
    good(record(mon, "done", "h-daily"))  # twin


def test_the_operation_route_takes_posts_only(mon, store):
    before = counts(store)
    r = mon.get("/api/ops/record_event")
    assert r.status_code == 405 and r.json()["error"]["rule"] == "that_method_is_not_allowed_here"
    assert counts(store) == before
    good(record(mon, "done", "h-daily"))  # twin: the POST on the same address works


@pytest.mark.parametrize("raw", [b"{not json", b"[]", b'"text"', b""])
def test_a_body_that_is_not_a_json_object_is_invalid(mon, store, raw):  # derived
    before = counts(store)
    r = mon.post("/api/ops/record_event", content=raw, headers={"Origin": ORIGIN, "Content-Type": "application/json"})
    assert r.status_code == 422 and r.json()["ok"] is False and r.json()["error"]["code"] == "invalid"
    assert r.json()["error"]["nothing_written"] is True
    assert counts(store) == before
    good(record(mon, "done", "h-daily"))  # twin


# ---------------------------------------------------------------- failures in the middle of the write
BODIES = {
    "a_done": ("record_event", {"kind": "done", "node_id": "s-placed"}),
    "a_delivery": ("mark_delivered", {"node_id": "q-trip"}),
}


def _second_projection_fails(mp, calls):
    day_mod, run_mod = mod("ops.day"), mod("ops.run")
    real = day_mod.project

    def wrapper(*args, **kw):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("injected: the second projection")
        return real(*args, **kw)

    mp.setattr(day_mod, "project", wrapper)
    if hasattr(run_mod, "project"):  # a builder that imported the name into run.py
        mp.setattr(run_mod, "project", wrapper)


def _append_fails(mp, calls):
    def boom(*args, **kw):
        calls["n"] += 1
        raise RuntimeError("injected: the event append")

    for name in ("ops.events", "ops.record"):
        try:
            module = mod(name)
        except ImportError:  # slice 2d's own module: absent until the builder has made it
            continue
        if hasattr(module, "append_event"):
            mp.setattr(module, "append_event", boom)


@pytest.mark.parametrize("inject", [_second_projection_fails, _append_fails], ids=["second_projection", "event_append"])
@pytest.mark.parametrize("which", sorted(BODIES))
def test_a_failure_in_the_middle_gives_500_writes_nothing_and_the_next_write_works(store, monkeypatch, inject, which):
    operation, base = BODIES[which]
    body = {**base, "idempotency_key": new_key()}
    app = TestClient(
        mod("web.app").create_app(store, label="t", allowed_origins=[ORIGIN], clock=CLOCK_MON),
        raise_server_exceptions=False,
        base_url="http://127.0.0.1",
    )
    try:
        before = counts(store)
        calls = {"n": 0}
        with monkeypatch.context() as mp:
            inject(mp, calls)
            r = post(app, operation, body)
        bad(r, 500, "something_went_wrong")
        assert calls["n"] >= (2 if inject is _second_projection_fails else 1), calls  # the failure was reached
        assert counts(store) == before  # no event, and Meta.seq is where it was
        assert delivered_at(store, "q-trip") is None
        assert state_on(store, "s-placed")["done_today"] == 0
        again = good(post(app, operation, body))  # the same key: the failed try left no trace
        assert counts(store) == (before[0] + 1, before[1] + 1)
        assert again["events"][0]["seq"] == before[1] + 1
    finally:
        app.close()


# ---------------------------------------------------------------- a node with no square on the grid (added after the builder's first pass)
def test_a_live_habit_under_a_parent_without_a_position_takes_a_done_and_an_undo(mon, store):
    assert "h-nopos" not in nodes_of(day_body(store))  # guard: no square, so it is in no cell and not in `nodes`
    before = counts(store)
    body = good(record(mon, "done", "h-nopos"))
    assert counts(store) == (before[0] + 1, before[1] + 1)
    ev = body["events"][0]
    row = stored(store, ev["id"])
    assert (ev["kind"], row["node_id"], row["actor"], row["seq"]) == ("done", "h-nopos", "person", before[1] + 1)
    assert body["undo"] == {"operation": "reverse_event", "event_id": ev["id"]}
    assert body["patch"]["nodes"] == [] and body["patch"]["cells"] == []
    undone = good(reverse(mon, ev["id"]))
    assert undone["events"][0]["kind"] == "undone" and counts(store) == (before[0] + 2, before[1] + 2)


def test_a_quests_own_step_is_accepted_like_a_done_for_the_quest(mon, store):
    assert "s-trip1" not in nodes_of(day_body(store))  # guard: the Quest holds the square
    before = counts(store)
    body = good(record(mon, "done", "s-trip1"))
    assert counts(store) == (before[0] + 1, before[1] + 1)
    assert stored(store, body["events"][0]["id"])["node_id"] == "s-trip1"
    q = {n["node_id"]: n for n in body["patch"]["nodes"]}["q-trip"]
    assert q == nodes_of(day_body(store))["q-trip"]
    assert (q["done_today"], q["next_step"]) == (1, {"node_id": "s-trip2", "title": "Trip step 2"})


def test_a_quests_steps_are_taken_in_order(mon, store):
    before = counts(store)
    bad(record(mon, "done", "s-trip2"), 409, "a_quest_takes_its_steps_in_order")
    assert counts(store) == before
    good(record(mon, "done", "s-trip1"))  # twin: the first open Step is accepted
    good(record(mon, "done", "s-trip2"))  # and then the second


def test_a_waiting_node_takes_no_events(mon, store):
    rows = store.query(
        "MATCH (:Node {id:'s-waits'})-[r:SUPPORTS]->(:Node {id:'g-b'}) SET r.waiting = true RETURN count(r) AS n"
    )
    assert rows[0]["n"] == 1
    before = counts(store)
    bad(record(mon, "done", "s-waits"), 409, "a_node_waiting_for_its_turn_takes_no_events")
    assert counts(store) == before
    good(record(mon, "done", "h-nopos"))  # twin: a positionless node that is not waiting is accepted


def test_a_waiting_step_successor_with_no_link_takes_no_events(mon, store):
    made = store.query(
        "CREATE (n:Node:Step {id:'s-successor', title:'Successor step', important:false, urgent:false, owner:'person'"
        "}) RETURN count(n) AS n"
    )
    store.query(
        "MATCH (a:Node {id:'s-successor'}), (b:Node {id:'s-placed'}) CREATE (a)-[:FOLLOWS {id:'l-follow-s', after_id:'s-placed', "
        "follower_id:'s-successor', reason:'It comes next.', reason_source:'person'}]->(b)"
    )
    assert made[0]["n"] == 1 and "s-successor" not in nodes_of(day_body(store))  # guard: no link, so no square
    before = counts(store)
    bad(record(mon, "done", "s-successor"), 409, "a_node_waiting_for_its_turn_takes_no_events")
    assert counts(store) == before
    good(record(mon, "done", "s-placed"))  # twin: its predecessor, which has a square, is accepted


def test_a_milestone_successor_is_refused_for_its_waiting_now_that_a_milestone_takes_a_done(client, tmp_path):
    import json

    from conftest import DEMO

    s = mod("store").open_store(str(tmp_path / "demo"))
    try:
        mod("loader").load_grid(s, json.loads(DEMO.read_text()), now=LOADED_AT)
        c = client(s, label="t", allowed_origins=[ORIGIN], clock=CLOCK_MON)
        before = counts(s)
        bad(
            record(c, "done", "m-dinner-party-2"), 409, "a_node_waiting_for_its_turn_takes_no_events"
        )  # GR37: a Milestone takes a Done, so its type is no longer what refuses
        assert counts(s) == before
    finally:
        s.close()
