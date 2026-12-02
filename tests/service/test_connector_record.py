"""Slice 5b1: my AI records what I report (the square moves at once) or what it did itself (it waits for me), and can undo only its own last change
(Story 4.2; AD-7, section 8.2 rows `record_event` and `reverse_last`, section 11). Written by the tester; the builder never edits tests/.

The connector (m-split, 5a1) has the door, the private token, the privacy filter and the read tools. This slice adds two WRITE tools, driven here as the AI's own
client would: a FastMCP client on a live `create_app`, with a token made by `connect_ai` on the store.

Names the builder implements (section 8.2, section 11, Story 4.2; the tests use only these):
    tool `record_event`   arguments `kind` (done, skipped, planned_today, extra), `node_id`, `who_did_it` (`person` or `this_ai`), `idempotency_key`, and optionally
                          `time_slot`, `note`, `evidence`; `writes` True, hints readOnlyHint false, destructiveHint false, idempotentHint true, a title; its description says
                          that done is an event. It calls `ops.record.record_event` with the actor and via the connection fixes: `who_did_it: person` is actor `person` via
                          `ai:<connection id>`, `who_did_it: this_ai` is actor `agent:<connection slug>` via `ai:<connection id>` (AD-7).
    tool `reverse_last`   argument `idempotency_key`; `writes` True, destructiveHint false; reverses the latest `done`, `skipped`, `planned_today` or `extra` THIS connection
                          recorded (by `seq`) with one `undone` event, or refuses.
    Refusals in the one error shape: a read-only connection's call is refused with rule `this_connection_is_read_only`; `reverse_last` on a latest event that is already undone
    is refused with rule `the_last_change_through_this_ai_is_already_undone` and the message `Your last change through this AI is already undone.`; with nothing recorded
    through this AI it is refused, saying so (rule id not given in the spec: the tests do not pin it).

Where the spec leaves a choice (also in the tester's report): the rule id for "nothing recorded through this AI" is free; a missing `who_did_it` or key may be refused by the
tool's own schema or by the operation, so those checks pin "refused, nothing written" and, when the refusal has the one error shape, its code `invalid`.
Every secret-looking value here is invented and made at run time.
"""

import json

import pytest
from support_connector_serve import call_json, connect, live_app, make_store, refusal_in, run_client
from support_record_and_patch import NOW_MON, new_key

from conftest import mod

HINT_KEYS = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")


class World:
    def __init__(self, store, live, token, connection_id):
        self.store, self.live, self.token, self.connection_id = store, live, token, connection_id


@pytest.fixture
def world(tmp_path):
    made = []

    def make(read_only=False, name="Claude Code"):
        store = make_store(tmp_path / f"store-{len(made)}")
        token, connection_id = connect(store, name=name, read_only=read_only)
        live = live_app(store)
        made.append((live, store))
        return World(store, live, token, connection_id)

    yield make
    for live, store in reversed(made):
        live.stop()
        store.close()


# ---------------------------------------------------------------- helpers
def tools_of(w, token=None):
    return {t.name: t for t in run_client(w.live, token or w.token, lambda c: c.list_tools())}


def counts(w):
    events = w.store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    seq = w.store.query("MATCH (m:Meta) RETURN m.seq AS seq")[0]["seq"]
    return events, seq


def attempt(w, name, arguments, token=None):
    """The exception a call raises, or None when it was accepted. A tool that does not exist yet fails the test in plain words."""

    async def go(client):
        try:
            await client.call_tool(name, arguments)
        except Exception as exc:  # noqa: BLE001
            return exc
        return None

    exc = run_client(w.live, token or w.token, go)
    if exc is not None:
        fail_if_missing(name, exc)
    return exc


def fail_if_missing(name, exc):
    text = str(exc).lower()
    if "unknown tool" in text or "not found or not authorized" in text:
        pytest.fail(f"the connector has no tool '{name}' yet: {exc}")


def call(w, name, arguments, token=None):
    try:
        return call_json(w.live, token or w.token, name, arguments)
    except Exception as exc:  # noqa: BLE001
        fail_if_missing(name, exc)
        raise


def refusal(w, name, arguments, token=None):
    exc = attempt(w, name, arguments, token)
    assert exc is not None, f"{name} was accepted; it had to be refused"
    return refusal_in(exc)


def refused_loosely(w, name, arguments):
    """Refused by the tool's schema or by the operation, whichever the builder chose: an error, nothing written; in the one error shape its code is `invalid`."""
    before = counts(w)
    exc = attempt(w, name, arguments)
    assert exc is not None, f"{name} {arguments} was accepted; it had to be refused"
    assert counts(w) == before, "a refused call wrote something"
    text = str(exc)
    start, end = text.find("{"), text.rfind("}")
    if 0 <= start < end:
        try:
            body = json.loads(text[start : end + 1])
        except ValueError:
            return exc
        if isinstance(body, dict) and "error" in body:
            assert body["error"]["code"] == "invalid", body["error"]
    return exc


def record(w, token=None, **more):
    args = {"kind": "done", "node_id": "h-daily", "who_did_it": "person", "idempotency_key": new_key(), **more}
    args = {k: v for k, v in args.items() if v is not None}
    return call(w, "record_event", args, token)


def reverse_last(w, token=None, key=None):
    return call(w, "reverse_last", {"idempotency_key": key or new_key()}, token)


def recorded(w):
    """Every event `record_event` wrote, oldest first."""
    return w.store.query(
        "MATCH (e:Event)-[:ON]->(n:Node) WHERE e.op = 'record_event' "
        "RETURN e.id AS id, e.kind AS kind, e.actor AS actor, e.via AS via, e.evidence AS evidence, n.id AS node ORDER BY e.seq"
    )


def undone(w):
    """Every `undone` event: its actor, its door and the id of the event it reverses."""
    return w.store.query(
        "MATCH (u:Event {kind:'undone'})-[:REVERSES]->(e:Event) RETURN u.id AS id, u.actor AS actor, u.via AS via, e.id AS reverses ORDER BY u.seq"
    )


def square(w, node_id, token=None):
    nodes = call_json(w.live, token or w.token, "read_day")["nodes"]
    found = [n for n in nodes if n["node_id"] == node_id]
    assert len(found) == 1, f"{node_id} has no square on the day"
    return found[0]


def person_reverses(w, event_id):
    """The person undoes an event in the app (the web door's own operation)."""
    mod("ops.record").reverse_event(
        w.store, {"event_id": event_id, "idempotency_key": new_key()}, actor="person", via="web", now=NOW_MON
    )


# ---------------------------------------------------------------- the tools are listed with their hints
def test_the_writing_connection_sees_record_event_and_reverse_last_with_their_hints(world):
    w = world()
    tools = tools_of(w)
    assert "record_event" in tools and "reverse_last" in tools, sorted(tools)
    rec = tools["record_event"].annotations.model_dump(by_alias=True, exclude_none=True)
    assert (rec.get("readOnlyHint"), rec.get("destructiveHint"), rec.get("idempotentHint")) == (False, False, True), rec
    assert (
        tools["reverse_last"].annotations.model_dump(by_alias=True, exclude_none=True).get("destructiveHint") is False
    )
    assert (tools["record_event"].title or "").strip() and (tools["reverse_last"].title or "").strip()
    assert (
        "done is an event" in (tools["record_event"].description or "").lower()
    )  # Story 4.2: the description says it, in plain words
    assert {"kind", "node_id", "who_did_it", "idempotency_key"} <= set(tools["record_event"].inputSchema["properties"])
    for tool in tools.values():  # no tool takes a query string
        assert not set((tool.inputSchema or {}).get("properties", {})) & {"query", "cypher", "statement", "sql", "q"}


def test_a_read_only_connection_sees_neither_write_tool_but_still_sees_the_reads(world):
    w = world(read_only=True)
    names = sorted(tools_of(w))
    assert "record_event" not in names and "reverse_last" not in names, names
    assert "read_day" in names, names  # hiding the writes must not hide the reads


# ---------------------------------------------------------------- refusals first, each beside its allowed twin
def test_a_read_only_connection_that_calls_record_event_anyway_is_refused_and_nothing_is_written(world):
    w = world(read_only=True)
    before = counts(w)
    err = refusal(
        w, "record_event", {"kind": "done", "node_id": "h-daily", "who_did_it": "person", "idempotency_key": new_key()}
    )
    assert err["rule"] == "this_connection_is_read_only", err
    assert counts(w) == before and recorded(w) == []


def test_a_read_only_connection_that_calls_reverse_last_anyway_is_refused(world):
    w = world(read_only=True)
    before = counts(w)
    assert refusal(w, "reverse_last", {"idempotency_key": new_key()})["rule"] == "this_connection_is_read_only"
    assert counts(w) == before


def test_the_same_call_from_a_writing_connection_is_accepted(world):  # the twin: refusing everything must not pass
    w = world()
    record(w)
    assert len(recorded(w)) == 1


@pytest.mark.parametrize("who", [None, "", "agent:scribe", "scribe", "someone_else"])
def test_a_missing_or_foreign_who_did_it_is_refused_beside_the_two_allowed_values(world, who):
    w = world()
    args = {"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()}
    if who is not None:
        args["who_did_it"] = who
    refused_loosely(w, "record_event", args)
    assert recorded(w) == []
    record(w, who_did_it="person", node_id="h-daily")
    record(w, who_did_it="this_ai", node_id="h-b-only")
    assert len(recorded(w)) == 2


def test_a_call_without_an_idempotency_key_is_refused(world):
    w = world()
    refused_loosely(w, "record_event", {"kind": "done", "node_id": "h-daily", "who_did_it": "person"})
    refused_loosely(
        w, "record_event", {"kind": "done", "node_id": "h-daily", "who_did_it": "person", "idempotency_key": "  "}
    )
    assert recorded(w) == []
    record(w)  # twin
    assert len(recorded(w)) == 1


@pytest.mark.parametrize(
    "extra", [{"actor": "person"}, {"via": "web"}, {"actor": "agent:scribe"}, {"done_yesterday": True}]
)
def test_an_input_never_sets_who_or_when_and_nothing_is_recorded_for_an_earlier_day_through_an_ai(world, extra):
    """Section 8.1 and 8.2: the caller never names actor or via; Done yesterday is refused through an AI."""
    w = world()
    refused_loosely(
        w,
        "record_event",
        {"kind": "done", "node_id": "h-daily", "who_did_it": "person", "idempotency_key": new_key(), **extra},
    )
    assert recorded(w) == []
    record(w)
    assert len(recorded(w)) == 1


# ---------------------------------------------------------------- who_did_it person: the square moves at once
def test_what_i_report_through_my_ai_is_my_own_done_via_that_connection_and_the_square_moves(world):
    w = world()
    before = square(w, "h-daily")
    assert (before["done_today"], before["level"], before["through_ai"]) == (0, 0, False)
    record(w, who_did_it="person")
    (event,) = recorded(w)
    assert (event["kind"], event["actor"], event["via"], event["node"]) == (
        "done",
        "person",
        f"ai:{w.connection_id}",
        "h-daily",
    )
    after = square(w, "h-daily")
    assert after["done_today"] == 1 and after["level"] == 1.0, after
    assert after["through_ai"] is True and after["waiting_ack"] is False, after


# ---------------------------------------------------------------- who_did_it this_ai: it waits for me
def test_what_my_ai_did_itself_is_the_agents_done_and_waits_for_my_acknowledgement(world):
    w = world()
    record(w, who_did_it="this_ai", evidence="Opened the file and checked it.")
    (event,) = recorded(w)
    assert (event["kind"], event["actor"], event["via"]) == ("done", "agent:claude-code", f"ai:{w.connection_id}"), (
        event
    )
    assert event["evidence"] == "Opened the file and checked it."
    after = square(w, "h-daily")
    assert after["done_today"] == 0 and after["level"] == 0, after  # the square does not move
    assert after["waiting_ack"] is True and after["through_ai"] is False, after
    assert after["ack_event_id"] == event["id"]


def test_the_two_attributions_on_one_connection_do_not_mix(world):
    w = world()
    record(w, who_did_it="person", node_id="h-daily")
    record(w, who_did_it="this_ai", node_id="h-b-only")
    assert (square(w, "h-daily")["done_today"], square(w, "h-daily")["waiting_ack"]) == (1, False)
    assert (square(w, "h-b-only")["done_today"], square(w, "h-b-only")["waiting_ack"]) == (0, True)


def test_a_retry_with_the_same_key_writes_nothing_more(world):
    w = world()
    key = new_key()
    record(w, idempotency_key=key)
    before = counts(w)
    record(w, idempotency_key=key)
    assert counts(w) == before and len(recorded(w)) == 1


# ---------------------------------------------------------------- reverse_last
def test_reverse_last_with_nothing_recorded_through_this_ai_is_refused_beside_the_twin_that_recorded(world):
    w = world()
    before = counts(w)
    exc = attempt(w, "reverse_last", {"idempotency_key": new_key()})
    assert exc is not None, "reverse_last with nothing recorded was accepted"
    message = refusal_in(exc)["message"].lower()
    assert "nothing" in message and "recorded" in message and "this ai" in message, (
        message
    )  # Story 4.2: "nothing was recorded through this AI"
    assert counts(w) == before and undone(w) == []
    record(w)
    reverse_last(w)
    assert len(undone(w)) == 1


def test_reverse_last_undoes_only_the_latest_of_two(world):
    w = world()
    record(w, node_id="h-daily")
    record(w, node_id="h-b-only")
    first, second = recorded(w)
    reverse_last(w)
    assert [(u["reverses"], u["via"]) for u in undone(w)] == [(second["id"], f"ai:{w.connection_id}")]
    assert square(w, "h-b-only")["done_today"] == 0  # the latest is undone
    assert square(w, "h-daily")["done_today"] == 1  # the older one is not touched


def test_a_second_reverse_last_never_steps_back_to_the_older_event(world):
    w = world()
    record(w, node_id="h-daily")
    record(w, node_id="h-b-only")
    reverse_last(w)
    before = counts(w)
    err = refusal(w, "reverse_last", {"idempotency_key": new_key()})
    assert err["rule"] == "the_last_change_through_this_ai_is_already_undone", err
    assert err["message"] == "Your last change through this AI is already undone.", err
    assert counts(w) == before and len(undone(w)) == 1
    assert square(w, "h-daily")["done_today"] == 1


def test_a_latest_event_the_person_already_undid_in_the_app_is_refused_and_the_older_one_stays(world):
    w = world()
    record(w, node_id="h-daily")
    record(w, node_id="h-b-only")
    _, second = recorded(w)
    person_reverses(w, second["id"])
    before = counts(w)
    assert (
        refusal(w, "reverse_last", {"idempotency_key": new_key()})["rule"]
        == "the_last_change_through_this_ai_is_already_undone"
    )
    assert counts(w) == before and len(undone(w)) == 1 and square(w, "h-daily")["done_today"] == 1


def test_reverse_last_reaches_only_this_connections_own_events(world):
    w = world()
    other_token, other_id = connect(w.store, name="Other AI")
    record(w, node_id="h-daily")
    mine = recorded(w)[0]
    call_json(
        w.live,
        other_token,
        "record_event",
        {"kind": "done", "node_id": "h-b-only", "who_did_it": "person", "idempotency_key": new_key()},
    )
    mod("ops.record").record_event(
        w.store,
        {"kind": "done", "node_id": "h-both", "idempotency_key": new_key()},
        actor="person",
        via="web",
        now=NOW_MON,
    )  # the person's own Done, the newest event of all
    reverse_last(w)
    assert [u["reverses"] for u in undone(w)] == [mine["id"]]  # not the other AI's, not the person's
    assert square(w, "h-b-only")["done_today"] == 1 and square(w, "h-both")["done_today"] == 1
    reverse_last(w, token=other_token)  # the other AI can undo its own
    # through its own connection, not this one
    assert undone(w)[-1]["via"] == f"ai:{other_id}"


def test_a_connection_that_recorded_nothing_cannot_undo_another_connections_work(world):
    w = world()
    other_token, _ = connect(w.store, name="Other AI")
    record(w)
    before = counts(w)
    exc = attempt(w, "reverse_last", {"idempotency_key": new_key()}, token=other_token)
    assert exc is not None, "a connection that recorded nothing undid another's event"
    assert counts(w) == before and undone(w) == [] and square(w, "h-daily")["done_today"] == 1


def test_reverse_last_undoes_the_ais_own_waiting_work_and_the_wait_ends(world):
    w = world()
    record(w, who_did_it="this_ai")
    assert square(w, "h-daily")["waiting_ack"] is True
    reverse_last(w)
    after = square(w, "h-daily")
    assert after["waiting_ack"] is False and after["done_today"] == 0, after
    assert len(undone(w)) == 1
