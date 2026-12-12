"""Slice 2h: acknowledging an agent's work, the seen mark, no stacked agent dones, and the invariant check after a write
(7.6 `acknowledged`, AD-7, AD-3 step 5, 8.2 `acknowledge` and `mark_ai_list_seen`, 8.4). Written by the tester; the builder never edits tests/.

The grid, the names and the choices are in `support_readiness_and_acknowledge.py`. Each must-refuse sits beside a must-allow twin. A test that passes
today (before the operations exist) is a guard and says so.
"""

import pytest
from support_readiness_and_acknowledge import (
    AGENT,
    CLI,
    OTHER_AGENT,
    acknowledge,
    acks,
    agent_done,
    ai_done,
    day_json,
    events_of_op,
    mark_seen,
    node_of,
    open_ready,
    person_done,
    ready,
    reverse_by_person,
    seen_mark,
)
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN, bad, counts, good, new_key


@pytest.fixture
def store(tmp_path):
    s = open_ready(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def agent_work(mon, node_id="s-ag"):
    """An agent's Done that waits: returns its event id."""
    body = good(agent_done(mon, node_id))
    assert node_of(mon, node_id)["waiting_ack"] is True  # guard: it waits, so what follows is about acknowledging
    return body["events"][0]["id"]


# ---------------------------------------------------------------- accept
def test_accept_writes_one_acknowledged_event_and_the_work_counts(mon, store):
    done_id = agent_work(mon)
    before = node_of(mon, "s-ag")
    assert (before["done_today"], before["level"], before["waiting_ack"]) == (0, 0, True)
    assert day_json(mon)["header"]["agent_work_waiting"] == 1
    assert ready(mon, "m-agent") is False
    n0 = counts(store)
    body = good(acknowledge(mon, done_id, "accept", note="Looks right."))
    assert counts(store) == (n0[0] + 1, n0[1] + 1)
    assert [e["kind"] for e in body["events"]] == ["acknowledged"]
    written = acks(store)
    assert len(written) == 1
    ack = written[0]
    assert ack["id"] == body["events"][0]["id"]
    assert (ack["outcome"], ack["actor"], ack["via"], ack["note"]) == ("accepted", "person", "web", "Looks right.")
    assert ack["acknowledged"] == done_id and ack["node"] == "s-ag"
    after = node_of(mon, "s-ag")
    assert (after["done_today"], after["level"], after["waiting_ack"], after["badge"]) == (1, 1.0, False, "1/1")
    assert day_json(mon)["header"]["agent_work_waiting"] == 0
    assert ready(mon, "m-agent") is True


def test_the_acknowledge_patch_carries_the_square_and_the_parent_that_became_ready(mon):
    done_id = agent_work(mon)
    body = good(acknowledge(mon, done_id, "accept"))
    patched = {n["node_id"]: n for n in body["patch"]["nodes"]}
    assert set(patched) == {"s-ag", "m-agent"}  # exactly what differs: the square and its parent
    assert (patched["s-ag"]["done_today"], patched["s-ag"]["waiting_ack"]) == (1, False)
    assert patched["m-agent"]["ready"] is True
    assert body["patch"]["header"]["agent_work_waiting"] == 0
    assert body["patch"]["cells"] == []


def test_the_acknowledge_patch_has_no_parent_when_it_does_not_become_ready(mon):
    done_id = agent_work(mon, "s-skipped")  # m-skip still has s-done open
    body = good(acknowledge(mon, done_id, "accept"))
    assert {n["node_id"] for n in body["patch"]["nodes"]} == {
        "s-skipped",
        "m-skip",
    }  # GR37: m-skip's square shows its next Step, which moved on; it did not become ready
    assert ready(mon, "m-skip") is False


def test_a_waiting_square_offers_acknowledge_and_a_settled_one_does_not(mon):
    done_id = agent_work(mon)
    assert "acknowledge" in node_of(mon, "s-ag")["actions"]
    good(acknowledge(mon, done_id, "accept"))
    assert "acknowledge" not in node_of(mon, "s-ag")["actions"]
    assert "acknowledge" not in node_of(mon, "s-a")["actions"]  # never offered on a square nothing waits on


# ---------------------------------------------------------------- reopen
def test_reopen_writes_reopened_the_done_never_counts_and_the_step_is_open_again(mon, store):
    done_id = agent_work(mon)
    h0 = day_json(mon)["header"]["agent_work_waiting"]
    assert h0 == 1
    n0 = counts(store)
    body = good(acknowledge(mon, done_id, "reopen", note="Not what I meant."))
    assert counts(store) == (n0[0] + 1, n0[1] + 1)
    assert [e["kind"] for e in body["events"]] == ["acknowledged"]
    ack = acks(store)[0]
    assert (ack["outcome"], ack["acknowledged"], ack["node"]) == ("reopened", done_id, "s-ag")
    after = node_of(mon, "s-ag")
    assert (after["waiting_ack"], after["done_today"], after["target"], after["level"]) == (False, 0, 1, 0)
    assert after["badge"] == "0/1"
    assert day_json(mon)["header"]["agent_work_waiting"] == h0 - 1
    assert ready(mon, "m-agent") is False


def test_after_a_reopen_the_step_can_be_done_again_by_the_person_and_by_an_agent(mon, store):
    done_id = agent_work(mon)
    good(acknowledge(mon, done_id, "reopen"))
    good(person_done(mon, "s-ag"))  # allowed: the reopened done is not a done
    assert (node_of(mon, "s-ag")["done_today"], ready(mon, "m-agent")) == (1, True)


# ---------------------------------------------------------------- refusals, each with its allowed twin
def test_acknowledging_a_persons_event_is_refused_and_an_agents_is_allowed(mon, store):
    mine = good(person_done(mon, "s-a"))["events"][0]["id"]
    n0 = counts(store)
    err = bad(acknowledge(mon, mine), 409, "only_an_agents_work_is_acknowledged")
    assert counts(store) == n0 and acks(store) == [] and err["nothing_written"] is True
    theirs = agent_work(mon)
    good(acknowledge(mon, theirs))  # the twin
    assert len(acks(store)) == 1


def test_acknowledging_a_persons_done_through_an_ai_is_refused_too(mon, store):
    done = ai_done(store, "s-ai", NOW_MON)
    assert done["ok"] is True and done["events"][0]["kind"] == "done"
    n0 = counts(store)
    bad(acknowledge(mon, done["events"][0]["id"]), 409, "only_an_agents_work_is_acknowledged")
    assert counts(store) == n0


@pytest.mark.parametrize("first,second", [("accept", "accept"), ("accept", "reopen"), ("reopen", "accept")])
def test_acknowledging_twice_is_refused(mon, store, first, second):
    done_id = agent_work(mon)
    good(acknowledge(mon, done_id, first))
    n0 = counts(store)
    bad(acknowledge(mon, done_id, second), 409, "this_is_already_acknowledged")
    assert counts(store) == n0 and len(acks(store)) == 1


def test_acknowledging_an_unknown_event_is_404(mon, store):
    n0 = counts(store)
    err = bad(acknowledge(mon, "e-nothing-like-it"), 404, "no_such_event")
    assert counts(store) == n0 and err["nothing_written"] is True
    good(acknowledge(mon, agent_work(mon)))  # the twin: a real event is acknowledged


@pytest.mark.parametrize("who", ["cli", "agent"])
def test_acknowledging_happens_in_the_app_only(mon, store, who):
    done_id = agent_work(mon)
    n0 = counts(store)
    headers = CLI if who == "cli" else OTHER_AGENT
    bad(acknowledge(mon, done_id, headers=headers, origin=None), 409, "acknowledging_happens_in_the_app")
    assert counts(store) == n0 and acks(store) == []
    assert node_of(mon, "s-ag")["waiting_ack"] is True  # still waits
    good(acknowledge(mon, done_id))  # the twin: the same event, from the app
    assert len(acks(store)) == 1


def test_an_agent_cannot_acknowledge_its_own_work(mon, store):
    done_id = agent_work(mon)
    bad(acknowledge(mon, done_id, headers=AGENT, origin=None), 409, "acknowledging_happens_in_the_app")
    assert acks(store) == []


def test_a_foreign_origin_cannot_acknowledge(mon, store):
    done_id = agent_work(mon)
    r = acknowledge(mon, done_id, origin="http://evil.test")
    assert r.status_code == 403
    assert acks(store) == []


def test_a_retry_with_the_same_key_acknowledges_once(mon, store):
    done_id = agent_work(mon)
    k = new_key()
    first = good(acknowledge(mon, done_id, k=k))
    n0 = counts(store)
    again = good(acknowledge(mon, done_id, k=k))
    assert again["result"]["replayed"] is True and again["events"] == first["events"]
    assert counts(store) == n0 and len(acks(store)) == 1


# ---------------------------------------------------------------- reversing an acknowledgement (8.4)
@pytest.mark.parametrize("outcome", ["accept", "reopen"])
def test_reversing_an_acknowledgement_makes_the_done_wait_again(mon, store, outcome):
    done_id = agent_work(mon)
    ack_id = good(acknowledge(mon, done_id, outcome))["events"][0]["id"]
    assert node_of(mon, "s-ag")["waiting_ack"] is False  # guard: settled
    n0 = counts(store)
    body = good(reverse_by_person(mon, ack_id))
    assert counts(store) == (n0[0] + 1, n0[1] + 1)
    assert [e["kind"] for e in body["events"]] == ["undone"]
    again = node_of(mon, "s-ag")
    assert (again["waiting_ack"], again["done_today"], again["level"]) == (True, 0, 0)
    assert day_json(mon)["header"]["agent_work_waiting"] == 1
    assert ready(mon, "m-agent") is False
    good(acknowledge(mon, done_id, "accept"))  # the twin: it can be acknowledged afresh
    assert ready(mon, "m-agent") is True


def test_an_acknowledgement_cannot_be_reversed_twice(mon):
    ack_id = good(acknowledge(mon, agent_work(mon)))["events"][0]["id"]
    good(reverse_by_person(mon, ack_id))
    bad(reverse_by_person(mon, ack_id), 409, "this_is_already_undone")


# ---------------------------------------------------------------- an agent cannot stack dones
def test_a_second_done_by_an_agent_while_the_first_waits_is_refused(mon, store):
    first = good(agent_done(mon, "s-ag"))
    n0 = counts(store)
    err = bad(agent_done(mon, "s-ag"), 409, "this_step_already_has_work_waiting_for_acknowledgement")
    assert counts(store) == n0 and err["nothing_written"] is True
    assert node_of(mon, "s-ag")["waiting_ack"] is True
    bad(agent_done(mon, "s-ag", headers=OTHER_AGENT), 409, "this_step_already_has_work_waiting_for_acknowledgement")
    assert counts(store) == n0
    assert day_json(mon)["header"]["agent_work_waiting"] == 1
    good(agent_done(mon, "s-skipped"))  # the twin: another Step of the same agent is fine
    assert first["events"][0]["kind"] == "done"


def test_after_a_reopen_the_agent_may_record_the_step_again(mon, store):
    done_id = agent_work(mon)
    bad(agent_done(mon, "s-ag"), 409, "this_step_already_has_work_waiting_for_acknowledgement")
    good(acknowledge(mon, done_id, "reopen"))
    second = good(agent_done(mon, "s-ag"))  # the twin
    assert node_of(mon, "s-ag")["waiting_ack"] is True
    assert day_json(mon)["header"]["agent_work_waiting"] == 1
    assert second["events"][0]["id"] != done_id


def test_an_agents_skip_is_not_work_that_waits(mon):
    good(agent_done(mon, "s-skipped", kind="skipped"))
    assert day_json(mon)["header"]["agent_work_waiting"] == 0


# ---------------------------------------------------------------- mark_ai_list_seen
def test_the_seen_mark_moves_forward_with_one_changed_event_on_settings(mon, store):
    done = ai_done(store, "s-ai", NOW_MON)
    assert done["ok"] is True and done["events"][0]["kind"] == "done"
    through = done["events"][0]["seq"]
    assert seen_mark(store) == 0
    n0 = counts(store)
    body = good(mark_seen(mon, through))
    assert counts(store) == (n0[0] + 1, n0[1] + 1)
    assert seen_mark(store) == through
    written = events_of_op(store, "mark_ai_list_seen")
    assert (
        len(written) == 1
        and written[0]["kind"] == "changed"
        and [e["id"] for e in body["events"]] == [written[0]["id"]]
    )
    on = store.query("MATCH (:Event {op:'mark_ai_list_seen'})-[:ON]->(s:Settings) RETURN s.key AS key")
    assert [r["key"] for r in on] == ["settings"]


def test_a_seen_mark_past_the_last_event_is_refused_and_one_at_the_last_event_is_allowed(mon, store):
    last = counts(store)[1]
    n0 = counts(store)
    err = bad(mark_seen(mon, last + 1), 422, "the_seen_mark_never_goes_past_the_last_event")
    assert counts(store) == n0 and err["nothing_written"] is True and seen_mark(store) == 0
    good(mark_seen(mon, last))  # the twin: exactly the last event
    assert seen_mark(store) == last


def test_a_lower_seen_mark_never_moves_the_mark_back(mon, store):
    last = counts(store)[1]
    good(mark_seen(mon, last))
    n0 = counts(store)
    body = good(mark_seen(mon, last - 1))
    assert body["events"] == [] and counts(store) == n0
    assert seen_mark(store) == last
    again = good(mark_seen(mon, last))  # the same mark again: nothing moves either
    assert again["events"] == [] and counts(store) == n0
    assert len(events_of_op(store, "mark_ai_list_seen")) == 1


@pytest.mark.parametrize("value", ["3", 2.5, -1, None, True])
def test_a_seen_mark_is_a_whole_number_of_zero_or_more(mon, store, value):
    n0 = counts(store)
    r = mon.post(
        "/api/ops/mark_ai_list_seen",
        json={"through_seq": value, "idempotency_key": new_key()},
        headers={"Origin": ORIGIN},
    )
    assert r.status_code == 422, r.text
    assert r.json()["error"]["code"] == "invalid" and counts(store) == n0 and seen_mark(store) == 0


# ---------------------------------------------------------------- invariant checks after a write (AD-3 step 5)
def plant_empty_reason(store, child, parent):
    rows = store.query(
        "MATCH (:Node {id:$c})-[r:SUPPORTS]->(:Node {id:$p}) SET r.reason = '' RETURN r.id AS id, r.reason AS reason",
        {"c": child, "p": parent},
    )
    assert len(rows) == 1 and rows[0]["reason"] == "", rows  # guard: the database took the empty text
    return rows[0]["id"]


def test_a_write_is_refused_when_a_touched_node_holds_a_link_with_an_empty_reason(mon, store):
    link_id = plant_empty_reason(store, "s-placed", "g-a")
    n0 = counts(store)
    err = bad(person_done(mon, "s-placed"), 409, "a_reason_cannot_be_empty")
    assert link_id in err["message"] + err["field"], err  # it names the link
    assert counts(store) == n0 and err["nothing_written"] is True
    assert node_of(mon, "s-placed")["done_today"] == 0


def test_the_same_write_on_a_clean_store_succeeds(mon, store):
    n0 = counts(store)
    good(person_done(mon, "s-placed"))
    assert counts(store) == (n0[0] + 1, n0[1] + 1)
    assert node_of(mon, "s-placed")["done_today"] == 1


def test_a_bad_link_on_a_node_the_write_does_not_touch_does_not_block_it(mon, store):
    plant_empty_reason(store, "h-daily", "g-a")
    n0 = counts(store)
    good(person_done(mon, "s-placed"))  # the twin: only the touched nodes are checked
    assert counts(store) == (n0[0] + 1, n0[1] + 1)
