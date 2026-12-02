"""Slice 2l: agent work that waits for acknowledgement is counted over the whole store and listed (`GET /api/agent_work`), on any
day and any grid, with or without a square (architecture 9.1 amended, 9.3 amended; H1, A-28, FR-30). Written by the tester; the
builder never edits tests/.

The grid, the names and the choices are in `support_around_centre.py` (and `ready_grid()` of `support_readiness_and_acknowledge.py`). Each must-refuse sits beside a
must-allow twin; every count is checked against a number that could have been different. A test that passes today (before the
builder) is a GUARD and says so.
"""

from datetime import datetime

import pytest
from support_around_centre import (
    AGENT,
    CLOCK_MON,
    CLOCK_TUE,
    NOW_MON,
    ORIGIN,
    OTHER_AGENT,
    acknowledge,
    agent_done,
    agent_work,
    ai_done,
    around,
    bad,
    by_id,
    cell_map,
    counts,
    good,
    main_day,
    node_of,
    open_ready,
    person_done,
    wait_on,
)
from support_header import HEADER_KEYS
from support_readiness_and_acknowledge import reverse_by_person

from conftest import mod

ITEM_KEYS = {"event_id", "node_id", "title", "type", "agent", "day", "at", "evidence", "note"}
RULE = "this_step_already_has_work_waiting_for_acknowledgement"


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


def waiting(c):
    return main_day(c)["header"]["agent_work_waiting"]


def agrees(c):
    """The list and the header count say the same number; returns the items."""
    items = agent_work(c)["items"]
    assert len(items) == waiting(c)
    return items


def agent_reverses(c, event_id, headers=AGENT):
    return c.post(
        "/api/ops/reverse_event", json={"event_id": event_id, "idempotency_key": "k-" + event_id}, headers=headers
    )


# ---------------------------------------------------------------- counted with no square
def test_an_agents_done_on_a_step_with_no_square_is_counted_and_the_main_patch_says_only_that(mon):
    assert waiting(mon) == 0
    assert "s-shared" not in by_id(main_day(mon))  # guard: no square on the main sheet
    body = good(agent_done(mon, "s-shared"))
    assert waiting(mon) == 1
    assert body["patch"]["nodes"] == [] and body["patch"]["cells"] == []
    assert body["patch"]["header"] == {"agent_work_waiting": 1}


def test_the_twin_a_persons_done_on_the_same_kind_of_step_is_not_counted(mon):
    good(person_done(mon, "s-og"))
    assert waiting(mon) == 0
    assert agent_work(mon)["items"] == []


def test_the_header_keeps_its_keys(
    mon,
):  # GUARD: the ten of 9.3 and step 7e's `what_mattered_done`; an agent's work adds none
    assert set(main_day(mon)["header"]) == HEADER_KEYS
    good(agent_done(mon, "s-shared"))
    assert set(main_day(mon)["header"]) == HEADER_KEYS


# ---------------------------------------------------------------- still waiting the next day
def test_an_agents_done_still_waits_the_next_day_and_its_square_says_so(mon, tue):
    done_id = wait_on(mon, "s-a")
    on_monday = node_of(mon, "s-a")
    assert (on_monday["waiting_ack"], on_monday["ack_event_id"]) == (True, done_id)
    assert waiting(tue) == 1
    on_tuesday = node_of(tue, "s-a")
    assert on_tuesday["waiting_ack"] is True and on_tuesday["ack_event_id"] == done_id
    assert main_day(tue)["day"] == "2026-12-08"  # guard: the read really is Tuesday's


def test_the_twin_after_accept_the_next_day_nothing_waits_and_the_id_is_null(mon, tue):
    done_id = wait_on(mon, "s-a")
    assert waiting(tue) == 1  # it did wait: the falls below are real
    good(acknowledge(tue, done_id, "accept"))
    assert waiting(tue) == 0
    after = node_of(tue, "s-a")
    assert (after["waiting_ack"], after["ack_event_id"]) == (False, None)


def test_a_step_with_work_waiting_does_not_offer_done_on_the_next_day_and_the_refusal_stands(mon, tue, store):
    wait_on(mon, "s-ag")
    state = node_of(tue, "s-ag")
    assert "acknowledge" in state["actions"] and "done" not in state["actions"]  # the offer agrees with the refusal
    n0 = counts(store)
    err = bad(person_done(tue, "s-ag"), 409, RULE)
    assert err["nothing_written"] is True and counts(store) == n0


# ---------------------------------------------------------------- a node with no position
def test_a_positionless_step_is_counted_and_listed_but_has_no_square(mon):
    done_id = wait_on(mon, "s-b")
    assert waiting(mon) == 1
    items = agent_work(mon)["items"]
    assert [(i["event_id"], i["node_id"]) for i in items] == [(done_id, "s-b")]
    main = main_day(mon)
    assert "s-b" not in by_id(main) and "s-b" not in cell_map(main).values()
    around_m_two = around(mon, "m-two")
    assert "s-b" not in by_id(around_m_two) and "s-b" not in cell_map(around_m_two).values()
    assert "s-a" in by_id(around_m_two)  # the twin: its positioned sibling is on that grid


# ---------------------------------------------------------------- what stops waiting
def test_an_agent_reversing_its_own_done_stops_the_waiting(mon):
    done_id = wait_on(mon, "s-shared")
    assert waiting(mon) == 1
    good(agent_reverses(mon, done_id))
    assert waiting(mon) == 0 and agent_work(mon)["items"] == []


def test_accept_stops_the_waiting(mon):
    done_id = wait_on(mon, "s-shared")
    assert waiting(mon) == 1
    good(acknowledge(mon, done_id, "accept"))
    assert waiting(mon) == 0 and agent_work(mon)["items"] == []


def test_reopen_stops_the_waiting(mon):
    done_id = wait_on(mon, "s-shared")
    assert waiting(mon) == 1
    good(acknowledge(mon, done_id, "reopen"))
    assert waiting(mon) == 0 and agent_work(mon)["items"] == []


@pytest.mark.parametrize("outcome", ["accept", "reopen"])
def test_reversing_an_acknowledgement_brings_the_waiting_back(mon, outcome):
    done_id = wait_on(mon, "s-shared")
    ack_id = good(acknowledge(mon, done_id, outcome))["events"][0]["id"]
    assert waiting(mon) == 0
    good(reverse_by_person(mon, ack_id))
    assert waiting(mon) == 1
    assert [i["event_id"] for i in agent_work(mon)["items"]] == [done_id]


# ---------------------------------------------------------------- an archived node
def test_work_waiting_on_an_archived_node_is_not_counted_and_on_a_live_one_it_is(mon, store):
    gone, kept = wait_on(mon, "s-shared"), wait_on(mon, "s-og")
    assert waiting(mon) == 2
    store.query("MATCH (n:Node {id:'s-shared'}) SET n.archived_at = $at", {"at": NOW_MON})
    assert waiting(mon) == 1
    items = agent_work(mon)["items"]
    assert [i["event_id"] for i in items] == [kept] and gone not in [i["event_id"] for i in items]


# ---------------------------------------------------------------- the list
def test_the_list_carries_exactly_the_item_keys_and_the_recorded_text(mon):
    body = mon.post(
        "/api/ops/record_event",
        json={
            "kind": "done",
            "node_id": "s-og",
            "idempotency_key": "k-list-1",
            "note": "Booked it.",
            "evidence": "https://example.test/proof",
        },  # fmt: skip
        headers=AGENT,
    )
    done_id = good(body)["events"][0]["id"]
    items = agrees(mon)
    assert len(items) == 1
    item = items[0]
    assert set(item) == ITEM_KEYS
    assert item["event_id"] == done_id and item["node_id"] == "s-og" and item["title"] == "s-og"
    assert item["type"] == "step" and item["agent"] == "helper"
    assert item["evidence"] == "https://example.test/proof" and item["note"] == "Booked it."
    assert item["day"] == "2026-12-07"
    assert datetime.fromisoformat(item["at"]).utcoffset() is not None  # ISO text with its offset


def test_the_list_is_oldest_first_across_two_agents_and_agrees_with_the_header(mon):
    first = wait_on(mon, "s-shared")  # no square
    second = wait_on(mon, "s-og", headers=OTHER_AGENT)  # no square, another agent
    third = wait_on(mon, "s-a")  # a square on the main sheet
    items = agrees(mon)
    assert [i["event_id"] for i in items] == [first, second, third]
    assert [i["agent"] for i in items] == ["helper", "scribe", "helper"]


def test_an_empty_list_says_why_in_a_loaded_store_and_after_everything_was_acknowledged(mon):
    first = agent_work(mon)
    assert first["items"] == [] and first["empty_reason"] == "nothing_waiting"
    done_id = wait_on(mon, "s-shared")
    full = agent_work(mon)
    assert len(full["items"]) == 1 and "empty_reason" not in full  # the twin: not empty, so no reason
    good(acknowledge(mon, done_id, "accept"))
    again = agent_work(mon)
    assert again["items"] == [] and again["empty_reason"] == "nothing_waiting"


def test_an_unloaded_store_has_an_empty_list_with_its_reason(tmp_path, client):
    s = mod("store").open_store(str(tmp_path / "empty"))
    c = client(s, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    body = agent_work(c)
    assert body["items"] == [] and body["empty_reason"] == "nothing_waiting"
    s.close()


def test_five_reads_of_the_list_write_nothing(mon, store):
    wait_on(mon, "s-shared")
    n0 = counts(store)
    for _ in range(5):
        assert len(agent_work(mon)["items"]) == 1  # a real read each time
    assert counts(store) == n0


def test_the_python_read_gives_the_same_items(mon, store):
    done_id = wait_on(mon, "s-shared")
    direct = mod("ops.agent_work").read_agent_work(store, now=NOW_MON)
    assert [i["event_id"] for i in direct["items"]] == [done_id] and "empty_reason" not in direct
    assert direct["items"] == agent_work(mon)["items"]


# ---------------------------------------------------------------- a Quest
def test_an_agents_done_on_the_quests_one_step_names_that_event(mon):
    done_id = wait_on(mon, "qo-1")
    q = by_id(around(mon, "g-hold"))["q-open"]
    assert (q["waiting_ack"], q["ack_event_id"]) == (True, done_id)
    assert by_id(around(mon, "g-hold"))["s-shared"]["ack_event_id"] is None  # the twin: nothing waits there


# ---------------------------------------------------------------- the actions
def test_a_step_with_work_waiting_offers_acknowledge_and_not_done_and_the_refusal_is_the_same(mon, store):
    done_id = wait_on(mon, "s-ag")
    state = node_of(mon, "s-ag")
    assert state["ack_event_id"] == done_id and state["waiting_ack"] is True
    assert "acknowledge" in state["actions"] and "done" not in state["actions"]
    n0 = counts(store)
    bad(person_done(mon, "s-ag"), 409, RULE)
    assert counts(store) == n0
    good(person_done(mon, "s-og"))  # the twin: a Step with nothing waiting takes the person's Done


def test_a_step_with_nothing_waiting_offers_done_and_never_acknowledge_or_an_id(mon):
    state = node_of(mon, "s-ag")
    assert "done" in state["actions"] and "acknowledge" not in state["actions"]
    assert (state["waiting_ack"], state["ack_event_id"]) == (False, None)


def test_a_habit_with_work_waiting_offers_both_and_the_persons_done_is_accepted(mon):
    done_id = wait_on(mon, "h-only")
    state = by_id(around(mon, "g-hold"))["h-only"]
    assert state["ack_event_id"] == done_id and state["waiting_ack"] is True
    assert "acknowledge" in state["actions"] and "done" in state["actions"]
    good(person_done(mon, "h-only"))  # a Habit counts again and again


def test_a_quest_with_work_waiting_offers_acknowledge_and_no_done(mon):
    wait_on(mon, "qo-1")
    actions = by_id(around(mon, "g-hold"))["q-open"]["actions"]
    assert "acknowledge" in actions and "done" not in actions
    assert "done" in by_id(around(mon, "g-hold"))["q-all"]["actions"]  # the twin: a Quest nothing waits on


# ---------------------------------------------------------------- through an AI
def test_a_persons_done_through_an_ai_never_gives_an_ack_event_id(mon, store):
    assert ai_done(store, "s-ai", NOW_MON)["ok"] is True
    state = node_of(mon, "s-ai")
    assert state["through_ai"] is True and state["done_today"] == 1  # it happened and it counted
    assert (state["waiting_ack"], state["ack_event_id"]) == (False, None)
    assert waiting(mon) == 0 and agent_work(mon)["items"] == []
