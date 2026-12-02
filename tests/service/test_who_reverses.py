"""Slice 2f-fix, review finding 4: an agent undoes only what it recorded, and a key replays only for whoever made it.
Written by the tester; the builder never edits tests/.

Names the tests expect (the rule ids are the tester's; the statuses follow the table of 8.1):
    reverse_event by an actor `agent:<name>` on an event recorded by anyone else: Refused (HTTP 409), rule
        `an_agent_reverses_only_its_own_events`, nothing written. The person may undo anything (AD-7: an agent's work is
        never undone unseen by another agent, and the person is the owner). This holds on every door: the operation called
        in-process, the command line with `--agent`, and the `Intendora-Agent` header.
    The same idempotency key sent by another actor, even with the same command: Refused (HTTP 409), rule
        `this_key_was_used_by_someone_else`, no `undo` handle in the answer, nothing written. The same actor through the
        same door replays as before (`result.replayed`, an `undo` handle, nothing written).
Derived: one agent may not undo another agent's event either; the person's own key sent by an agent, and an agent's key sent
by the person, are both "someone else".
"""

import pytest
from support_cli import loaded_path, node_of, record_events, run, today_body
from support_record_and_patch import (
    CLOCK_MON,
    NOW_MON,
    ORIGIN,
    bad,
    counts,
    day_body,
    good,
    new_key,
    nodes_of,
    open_loaded,
    post,
    record,
)

from conftest import mod

RULE = "an_agent_reverses_only_its_own_events"
KEY_RULE = "this_key_was_used_by_someone_else"


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def as_agent(c, operation, body, name="bot"):
    """The command line's way in: no Origin, an Intendora-Agent header."""
    return c.post(f"/api/ops/{operation}", json=body, headers={"Intendora-Agent": name})


def done_by(c, who, node="h-daily", key=None):
    body = {"kind": "done", "node_id": node, "idempotency_key": key or new_key()}
    if who == "person":
        return good(post(c, "record_event", body))
    return good(as_agent(c, "record_event", body, who))


def undo_by(c, who, event_id, key=None):
    body = {"event_id": event_id, "idempotency_key": key or new_key()}
    return post(c, "reverse_event", body) if who == "person" else as_agent(c, "reverse_event", body, who)


def done_today(store):
    return nodes_of(day_body(store))["h-daily"]["done_today"]


# ---------------------------------------------------------------- the header door
def test_an_agent_cannot_undo_the_persons_event_over_http(mon, store):
    event = done_by(mon, "person")["events"][0]["id"]
    before = counts(store)
    bad(undo_by(mon, "bot", event), 409, RULE)
    assert counts(store) == before and done_today(store) == 1  # the person's count did not move
    good(undo_by(mon, "person", event))  # must-allow: the person may undo their own
    assert done_today(store) == 0


def test_an_agent_undoes_its_own_event_over_http(mon, store):  # noqa: ARG001
    event = done_by(mon, "bot")["events"][0]["id"]
    out = good(undo_by(mon, "bot", event))
    assert [e["kind"] for e in out["events"]] == ["undone"]


def test_the_person_may_undo_an_agents_event(mon, store):  # noqa: ARG001
    event = done_by(mon, "bot")["events"][0]["id"]
    out = good(undo_by(mon, "person", event))
    assert [e["kind"] for e in out["events"]] == ["undone"]


def test_one_agent_cannot_undo_another_agents_event(mon, store):
    event = done_by(mon, "bot")["events"][0]["id"]
    before = counts(store)
    bad(undo_by(mon, "other", event), 409, RULE)
    assert counts(store) == before
    good(undo_by(mon, "bot", event))  # must-allow: its owner can


# ---------------------------------------------------------------- the operation called directly
def test_the_operation_refuses_an_agent_on_the_persons_event_and_allows_the_others(store):
    ops = mod("ops.record")
    first = ops.record_event(
        store,
        {"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()},
        actor="person",
        via="web",
        now=NOW_MON,
    )
    event = first["events"][0]["id"]
    before = counts(store)
    with pytest.raises(mod("ops").Refused) as caught:
        ops.reverse_event(
            store, {"event_id": event, "idempotency_key": new_key()}, actor="agent:bot", via="cli", now=NOW_MON
        )
    assert caught.value.rule == RULE
    assert counts(store) == before
    own = ops.record_event(
        store,
        {"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()},
        actor="agent:bot",
        via="cli",
        now=NOW_MON,
    )
    for actor in ("agent:bot", "person"):  # must-allow: its own, and the person over anyone's
        again = ops.reverse_event(
            store,
            {"event_id": own["events"][0]["id"], "idempotency_key": new_key()},
            actor=actor,
            via="cli",
            now=NOW_MON,
        )
        assert [e["kind"] for e in again["events"]] == ["undone"]
        own = ops.record_event(
            store,
            {"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()},
            actor="agent:bot",
            via="cli",
            now=NOW_MON,
        )


# ---------------------------------------------------------------- the command line, in-process
def test_the_command_line_refuses_an_agent_on_the_persons_event(tmp_path, capsys):
    path = loaded_path(tmp_path)
    person = run(capsys, "done", "h-daily", "--store", path, "--json")
    assert person.code == 0, person.text
    event = person.json()["events"][0]["id"]
    refused = run(capsys, "undo", event, "--store", path, "--agent", "bot")
    assert refused.code == 2 and RULE in refused.text, (refused.code, refused.text)
    assert [r["kind"] for r in record_events(path)] == ["done"]  # nothing written
    assert node_of(today_body(capsys, "--store", path), "h-daily")["done_today"] == 1  # the person's count is unchanged
    assert run(capsys, "undo", event, "--store", path).code == 0  # must-allow: the person undoes their own


def test_the_command_line_lets_an_agent_undo_its_own_and_the_person_undo_an_agents(tmp_path, capsys):
    path = loaded_path(tmp_path)
    own = run(capsys, "done", "h-daily", "--store", path, "--agent", "bot", "--json").json()["events"][0]["id"]
    assert run(capsys, "undo", own, "--store", path, "--agent", "bot").code == 0
    again = run(capsys, "done", "h-daily", "--store", path, "--agent", "bot", "--json").json()["events"][0]["id"]
    assert run(capsys, "undo", again, "--store", path).code == 0
    assert [(r["kind"], r["actor"]) for r in record_events(path)] == [
        ("done", "agent:bot"), ("undone", "agent:bot"), ("done", "agent:bot"), ("undone", "person"),
    ]  # fmt: skip


# ---------------------------------------------------------------- replaying a key
def test_the_persons_key_sent_again_by_an_agent_is_refused_and_hands_over_no_undo(mon, store):
    key = new_key()
    first = good(record(mon, "done", "h-daily", key=key))
    before = counts(store)
    body = {"kind": "done", "node_id": "h-daily", "idempotency_key": key}
    r = as_agent(mon, "record_event", body)
    bad(r, 409, KEY_RULE)
    assert "undo" not in r.json() and counts(store) == before
    again = good(record(mon, "done", "h-daily", key=key))  # must-allow: the same actor and door replays as before
    assert again["result"]["replayed"] is True and again["undo"] == first["undo"] and counts(store) == before


def test_an_agents_key_replays_for_that_agent_and_is_refused_for_the_person_and_for_another_agent(mon, store):
    key = new_key()
    body = {"kind": "done", "node_id": "h-daily", "idempotency_key": key}
    first = good(as_agent(mon, "record_event", body, "bot"))
    before = counts(store)
    replay = good(as_agent(mon, "record_event", body, "bot"))
    assert replay["result"]["replayed"] is True and replay["undo"] == first["undo"] and counts(store) == before
    for r in (as_agent(mon, "record_event", body, "other"), post(mon, "record_event", body)):
        out = bad(r, 409, KEY_RULE)
        assert "undo" not in r.json() and out["nothing_written"] is True
    assert counts(store) == before


def test_a_reverse_key_is_someone_elses_too(mon, store):
    event = done_by(mon, "bot")["events"][0]["id"]
    key = new_key()
    good(undo_by(mon, "bot", event, key=key))
    before = counts(store)
    r = post(mon, "reverse_event", {"event_id": event, "idempotency_key": key})  # the person sends the agent's undo key
    bad(r, 409, KEY_RULE)
    assert "undo" not in r.json() and counts(store) == before
    assert good(undo_by(mon, "bot", event, key=key))["result"]["replayed"] is True  # must-allow: its own retry
