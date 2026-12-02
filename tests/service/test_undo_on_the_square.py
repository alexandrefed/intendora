"""Slice 2k: a done Step looks done and offers Undo, also after a reload (service side). Written by the tester; the builder never edits tests/.

The contract (the lead's amendment of architecture 9.3, pinned here):
  A. Node state gains the key `undo_event_id`: the id of the latest effective (not reversed) `done` event ON this node that
     carries the day shown and has actor `person` (through any door), else `None`/null. An agent's done (actor `agent:*`) never
     gives one, acknowledged or not. After that event is reversed it falls back to the previous effective person done of that
     day on the node, or null.
  B. `actions` holds `undo` exactly when `undo_event_id` is not null; it comes right after `done` when both are present, else first.
  C. A Step whose done counts (done by the person, `done_today >= target`) has no `done` in `actions`; a Habit keeps `done`
     after a Done and also has `undo`; a Quest keeps its actions and gains `undo` when it has a person done today.
  D. The patch of a Done holds the node with `undo_event_id` == the written event's id (== the answer's `undo.event_id`); the
     patch of the `reverse_event` that undoes it holds the node with `done` back, no `undo`, `undo_event_id` null.
  E. `GET /api/day` on a fresh service instance over the same store ("after a reload") returns the same id and action.

Grid: `ready_grid()` of support_readiness_and_acknowledge (a superset of `day_grid()`), clock Monday 2026-12-07 10:00 Paris. Used: the Step `s-placed`
(target 1), the Step `s-a`, the Habit `h-daily` (target 1, daily), the Quest `q-trip`. `GET /api/day?date=` is supported by the
service, so the earlier-day twin is written. Items are the tester's reading of the lead's contract, not of the architecture alone.
"""

import pytest
from support_readiness_and_acknowledge import CLI, agent_done, ai_done, day_json, node_of, open_ready
from support_record_and_patch import CLOCK_MON, MON, NOW_MON, ORIGIN, TUE, good, record, reverse


@pytest.fixture
def store(tmp_path):
    s = open_ready(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def done(c, node_id, **more):
    body = good(record(c, "done", node_id, **more))
    return body, body["events"][0]["id"]


def patch_node(body, node_id):
    found = [n for n in body["patch"]["nodes"] if n["node_id"] == node_id]
    assert len(found) == 1, f"the patch holds no state of {node_id}: {[n['node_id'] for n in body['patch']['nodes']]}"
    return found[0]


def consistent(state):
    """B in one place: `undo` is in `actions` exactly when `undo_event_id` is set."""
    assert "undo_event_id" in state, sorted(state)
    assert ("undo" in state["actions"]) == (state["undo_event_id"] is not None), state


# ---------------------------------------------------------------- a Step done by the person (A, B, C, D)
def test_a_step_never_done_has_no_undo_and_still_has_done(mon):
    s = node_of(mon, "s-placed")
    assert s["undo_event_id"] is None and "undo" not in s["actions"]
    assert "done" in s["actions"] and (s["done_today"], s["target"]) == (0, 1)


def test_a_step_done_by_the_person_has_undo_with_the_id_of_that_event_and_no_done(mon):
    body, event_id = done(mon, "s-placed")
    s = node_of(mon, "s-placed")
    assert (s["done_today"], s["target"], s["badge"]) == (1, 1, "1/1")  # guard: the done counts
    assert s["undo_event_id"] == event_id
    assert "done" not in s["actions"]
    assert s["actions"][0] == "undo"  # no done, so undo comes first
    consistent(s)
    assert body["undo"]["event_id"] == event_id  # the answer's handle is the same id


def test_the_patch_of_a_done_holds_the_node_with_the_id_of_the_event_just_written(mon):
    body, event_id = done(mon, "s-placed")
    p = patch_node(body, "s-placed")
    assert p["undo_event_id"] == event_id == body["undo"]["event_id"]
    assert "done" not in p["actions"] and p["actions"][0] == "undo"
    assert p == node_of(mon, "s-placed")  # the patch and a read of the day say the same thing


def test_undoing_it_brings_done_back_and_removes_undo_and_the_patch_says_so(mon):
    _body, event_id = done(mon, "s-placed")
    undone = good(reverse(mon, event_id))
    p = patch_node(undone, "s-placed")
    assert p["undo_event_id"] is None
    assert "undo" not in p["actions"] and "done" in p["actions"]
    assert (p["done_today"], p["badge"]) == (0, "0/1")
    assert p == node_of(mon, "s-placed")
    consistent(p)


def test_another_step_done_does_not_give_this_one_an_undo(mon):  # twin: the id belongs to its own node
    done(mon, "s-placed")
    other = node_of(mon, "s-a")
    assert other["undo_event_id"] is None and "undo" not in other["actions"] and "done" in other["actions"]


# ---------------------------------------------------------------- a Habit: done stays, undo is added, the id falls back
def test_a_habit_done_once_keeps_done_and_gains_undo_right_after_it(mon):
    _body, event_id = done(mon, "h-daily")
    s = node_of(mon, "h-daily")
    assert s["undo_event_id"] == event_id
    assert "done" in s["actions"] and "undo" in s["actions"]
    assert s["actions"].index("undo") == s["actions"].index("done") + 1
    consistent(s)


def test_a_habit_done_twice_then_the_second_reversed_falls_back_to_the_first(mon):
    _b1, first = done(mon, "h-daily")
    b2, second = done(mon, "h-daily")
    assert first != second
    assert patch_node(b2, "h-daily")["undo_event_id"] == second  # the latest effective one
    assert node_of(mon, "h-daily")["undo_event_id"] == second
    undone = good(reverse(mon, second))
    after = patch_node(undone, "h-daily")
    assert after["undo_event_id"] == first
    assert "undo" in after["actions"] and "done" in after["actions"]
    assert node_of(mon, "h-daily")["undo_event_id"] == first
    final = good(reverse(mon, first))  # and with nothing left it is null
    last = patch_node(final, "h-daily")
    assert last["undo_event_id"] is None and "undo" not in last["actions"] and "done" in last["actions"]
    assert node_of(mon, "h-daily")["undo_event_id"] is None


# ---------------------------------------------------------------- who made it
def test_an_agents_done_gives_no_undo_and_the_person_s_done_on_the_same_kind_of_node_does(mon):
    agent_id = good(agent_done(mon, "s-ag"))["events"][0]["id"]
    s = node_of(mon, "s-ag")
    assert s["undo_event_id"] is None and "undo" not in s["actions"]  # an agent's work is acknowledged, not undone
    assert agent_id  # the event exists: the null is not for want of an event
    _body, mine = done(mon, "s-placed")  # twin: the same door shape for a person gives one
    assert node_of(mon, "s-placed")["undo_event_id"] == mine


def test_the_person_s_done_through_the_command_line_and_through_an_ai_gives_undo(mon, store):
    cli_body = good(
        mon.post(
            "/api/ops/record_event",
            json={"kind": "done", "node_id": "s-placed", "idempotency_key": "k2k-cli-1"},
            headers=CLI,
        )
    )
    assert node_of(mon, "s-placed")["undo_event_id"] == cli_body["events"][0]["id"]  # guard + must-allow: any door
    ai = ai_done(store, "h-daily", NOW_MON)
    event_id = (ai.get("events") or [{}])[0].get("id") if isinstance(ai, dict) else None
    got = node_of(mon, "h-daily")
    assert got["through_ai"] is True  # guard: it really was recorded through an AI
    assert got["undo_event_id"] is not None and (event_id is None or got["undo_event_id"] == event_id)
    assert "undo" in got["actions"]


def test_an_agents_done_that_was_not_yet_acknowledged_never_hides_the_person_s_earlier_done(mon):
    # Habit: the person's done, then an agent's done on the same Habit: the id stays the person's.
    _body, mine = done(mon, "h-daily")
    good(agent_done(mon, "h-daily"))
    s = node_of(mon, "h-daily")
    assert s["undo_event_id"] == mine
    consistent(s)


# ---------------------------------------------------------------- other kinds of events, other days
def test_a_skip_is_not_a_done_so_it_gives_no_undo(mon):
    good(record(mon, "skipped", "s-placed"))
    s = node_of(mon, "s-placed")
    assert s["undo_event_id"] is None and "undo" not in s["actions"]


def test_a_done_of_an_earlier_day_gives_no_undo_on_another_day_and_does_on_its_own_day(mon):
    _body, event_id = done(mon, "h-daily")  # stamped Monday 2026-12-07
    on_tuesday = {n["node_id"]: n for n in mon.get(f"/api/day?date={TUE.isoformat()}").json()["nodes"]}["h-daily"]
    assert (
        on_tuesday["target"] == 1 and on_tuesday["done_today"] == 0
    )  # guard: Tuesday really is another day, with a target
    assert (
        on_tuesday["undo_event_id"] is None and "undo" not in on_tuesday["actions"] and "done" in on_tuesday["actions"]
    )
    on_monday = {n["node_id"]: n for n in mon.get(f"/api/day?date={MON.isoformat()}").json()["nodes"]}["h-daily"]
    assert on_monday["undo_event_id"] == event_id and "undo" in on_monday["actions"]  # the twin


# ---------------------------------------------------------------- a Quest
def test_a_quest_with_a_person_done_keeps_its_actions_and_gains_undo(mon):
    before = node_of(mon, "q-trip")["actions"]
    assert "done" in before and "mark_delivered" in before and "undo" not in before
    _body, event_id = done(mon, "q-trip")
    s = node_of(mon, "q-trip")
    assert s["undo_event_id"] == event_id
    assert [a for a in s["actions"] if a != "undo"] == before  # same actions, in the same order, plus undo
    assert s["actions"].index("undo") == s["actions"].index("done") + 1
    consistent(s)


# ---------------------------------------------------------------- the whole day: the key is everywhere and null by default
def test_every_node_of_the_day_carries_the_key_and_only_the_one_done_has_a_value(mon):
    _body, event_id = done(mon, "s-placed")
    nodes = day_json(mon)["nodes"]
    assert len(nodes) > 10  # not an empty read
    for n in nodes:
        consistent(n)
    with_id = {n["node_id"]: n["undo_event_id"] for n in nodes if n["undo_event_id"] is not None}
    assert with_id == {"s-placed": event_id}


# ---------------------------------------------------------------- after a reload (E)
def test_a_fresh_service_instance_over_the_same_store_returns_the_same_id_and_action(client, store, mon):
    _body, event_id = done(mon, "s-placed")
    _b2, habit_id = done(mon, "h-daily")
    reloaded = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    assert reloaded is not mon
    s = node_of(reloaded, "s-placed")
    assert s["undo_event_id"] == event_id and s["actions"][0] == "undo" and "done" not in s["actions"]
    h = node_of(reloaded, "h-daily")
    assert h["undo_event_id"] == habit_id and "done" in h["actions"] and "undo" in h["actions"]
    # and what the reloaded instance hands out works: reversing that id gives the Step its Done back
    back = patch_node(good(reverse(reloaded, s["undo_event_id"])), "s-placed")
    assert back["undo_event_id"] is None and "done" in back["actions"]


def test_a_reversed_done_is_gone_after_a_reload_too(client, store, mon):  # twin of the reload case: null stays null
    _body, event_id = done(mon, "s-placed")
    good(reverse(mon, event_id))
    reloaded = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    s = node_of(reloaded, "s-placed")
    assert s["undo_event_id"] is None and "undo" not in s["actions"] and "done" in s["actions"]
