"""Slice 2f: who did it, decided by the door from the request headers (AD-7). Written by the tester; the builder never edits tests/.

Names the tests expect (the plan, "Request headers (2f)"): `Intendora-Client: cli` and `Intendora-Agent: <name>`, both
refused with HTTP 422, code `invalid`, on a request that carries `Origin`. With no `Origin` (the command line):
    * no header: actor `person`, via `web` (as in 2d, unchanged);
    * `Intendora-Client: cli`: actor `person`, via `cli`;
    * `Intendora-Agent: <name>`: actor `agent:<name>` (the name is checked as in the loader), and the agent's work waits
      for acknowledgement: the square's count and level do not move, `waiting_ack` is true;
    * both: actor `agent:<name>`, via `cli`.
A header can only lower trust: no header turns an agent into the person.
The rule id of the header refusal is the builder's to name; the tests pin status, code and that nothing was written.

An operation run with `Ctx(actor="person", via="ai:c-test")` is the person's report through an AI: `through_ai` is true
and the level moves at once. (The day read already derives it; these two checks are guards for the slice's builder.)
"""

import pytest
from support_2d import (
    CLOCK_MON,
    MON,
    NOW_MON,
    ORIGIN,
    bad,
    counts,
    day_body,
    good,
    new_key,
    nodes_of,
    open_loaded,
    stored,
)

from conftest import mod


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def body_of(node="h-daily"):
    return {"kind": "done", "node_id": node, "idempotency_key": new_key()}


def send(c, headers, node="h-daily"):
    return c.post("/api/ops/record_event", json=body_of(node), headers=headers)


def h_daily(result):
    states = {n["node_id"]: n for n in result["patch"]["nodes"]}
    assert "h-daily" in states, f"the patch does not carry h-daily: {sorted(states)}"
    return states["h-daily"]


def actor_via(store, result):
    row = stored(store, result["events"][0]["id"])
    return row["actor"], row["via"]


# ---------------------------------------------------------------- the headers and Origin
@pytest.mark.parametrize(
    "headers",
    [
        {"Intendora-Agent": "helper"},
        {"Intendora-Client": "cli"},
        {"Intendora-Agent": "helper", "Intendora-Client": "cli"},
    ],
    ids=["agent", "client", "both"],
)
def test_a_request_with_origin_and_one_of_the_command_line_headers_is_422_and_writes_nothing(mon, store, headers):
    before = counts(store)
    r = send(mon, {"Origin": ORIGIN, **headers})
    assert r.status_code == 422, (r.status_code, r.text)
    body = r.json()
    assert body["ok"] is False and body["error"]["code"] == "invalid" and body["error"]["nothing_written"] is True
    assert counts(store) == before
    # must-allow twin: the same body, with the Origin and no header, is the person tapping in the app
    ok = good(send(mon, {"Origin": ORIGIN}))
    assert actor_via(store, ok) == ("person", "web")
    assert counts(store) != before


def test_a_foreign_origin_with_an_agent_header_is_still_refused_and_writes_nothing(mon, store):
    before = counts(store)
    r = send(mon, {"Origin": "https://elsewhere.example", "Intendora-Agent": "helper"})
    assert r.status_code in (403, 422), (r.status_code, r.text)
    assert counts(store) == before


# ---------------------------------------------------------------- no Origin: the command line
def test_an_agent_header_without_origin_records_the_agent_and_its_work_waits(mon, store):
    r = good(send(mon, {"Intendora-Agent": "helper"}))
    assert actor_via(store, r)[0] == "agent:helper"
    h = h_daily(r)
    assert (h["waiting_ack"], h["done_today"], h["level"]) == (True, 0, 0)
    got = nodes_of(day_body(store, MON, NOW_MON))["h-daily"]
    assert (got["waiting_ack"], got["done_today"]) == (True, 0)


def test_no_header_and_no_origin_names_no_door_and_is_refused(mon, store):  # slice 3a: it was the person on the web
    before = counts(store)
    bad(send(mon, {}), 403, "a_write_names_its_door")
    assert counts(store) == before


def test_the_command_line_header_alone_is_the_person_and_moves_the_level(mon, store):  # the twin of the refusal above
    r = good(send(mon, {"Intendora-Client": "cli"}))
    assert actor_via(store, r) == ("person", "cli")
    h = h_daily(r)
    assert (h["waiting_ack"], h["done_today"], h["level"]) == (False, 1, 1.0)


def test_the_client_header_without_origin_records_via_cli_for_the_person(mon, store):
    r = good(send(mon, {"Intendora-Client": "cli"}))
    assert actor_via(store, r) == ("person", "cli")
    assert h_daily(r)["level"] == 1.0


def test_both_headers_without_origin_record_the_agent_through_cli(mon, store):
    r = good(send(mon, {"Intendora-Client": "cli", "Intendora-Agent": "helper"}))
    assert actor_via(store, r) == ("agent:helper", "cli")


def test_the_agent_header_applies_to_undo_too(mon, store):
    done = good(send(mon, {"Intendora-Agent": "helper"}))  # its OWN event: an agent undoes only what it recorded
    r = mon.post(
        "/api/ops/reverse_event",
        json={"event_id": done["events"][0]["id"], "idempotency_key": new_key()},
        headers={"Intendora-Agent": "helper"},
    )
    assert actor_via(store, good(r))[0] == "agent:helper"


@pytest.mark.parametrize("name", ["Helper", "has space", "-leading-dash", "under_score"], ids=repr)
def test_an_invalid_agent_name_is_refused_and_writes_nothing(mon, store, name):
    before = counts(store)
    r = send(mon, {"Intendora-Agent": name})
    assert r.status_code == 422, (r.status_code, r.text)
    assert r.json()["error"]["code"] == "invalid"
    assert counts(store) == before
    # must-allow twin: a name made of lowercase letters, digits and dashes is taken
    assert actor_via(store, good(send(mon, {"Intendora-Agent": "agent-7"})))[0] == "agent:agent-7"


def test_the_body_still_never_sets_who(mon, store):  # derived: the header is the only way to lower trust
    before = counts(store)
    r = mon.post("/api/ops/record_event", json={**body_of(), "actor": "agent:helper"}, headers={"Origin": ORIGIN})
    assert r.status_code == 422 and r.json()["error"]["rule"] == "the_caller_never_sets_who_or_when"
    assert counts(store) == before


# ---------------------------------------------------------------- through an AI (guards: the day read derives it)
def test_the_persons_report_through_an_ai_is_marked_and_moves_the_level_at_once(store):
    ops = mod("ops.record")
    r = ops.record_event(
        store, body_of(), actor="person", via="ai:c-test", now=NOW_MON
    )
    h = h_daily(r)
    assert (h["through_ai"], h["level"], h["done_today"], h["waiting_ack"]) == (True, 1.0, 1, False)
    assert stored(store, r["events"][0]["id"])["via"] == "ai:c-test"
    # must-refuse twin: the same Done from the web is not marked as through an AI
    web = ops.record_event(store, body_of("h-count2"), actor="person", via="web", now=NOW_MON)
    states = {n["node_id"]: n for n in web["patch"]["nodes"]}
    assert states["h-count2"]["through_ai"] is False


def test_an_ai_that_did_the_work_itself_waits(store):
    r = mod("ops.record").record_event(store, body_of(), actor="agent:c-test", via="ai:c-test", now=NOW_MON)
    h = h_daily(r)
    assert (h["waiting_ack"], h["through_ai"], h["level"], h["done_today"]) == (True, False, 0, 0)
