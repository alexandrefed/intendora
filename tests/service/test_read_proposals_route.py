"""Reading proposals through the page's route: `GET /api/proposals` answers what `read_proposals` answers, the page door only, never the phone.

`status` and `batch_id` narrow the list. The part and question filters are gone with the setup's parts: a proposal is one empty square now. Three proposals are made through the real `propose`, one per batch.
Every refusal sits beside the allowed read that shows it does not refuse everything.
"""

import importlib

import pytest
from support_public_sign_in import CONNECTOR, DEVICE_RULE, HOST, PERSON, STRANGER, door_app, door_client, rule_of, via
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN
from support_store import connect_who, loaded_store
from test_proposals import propose_body

from conftest import mod


@pytest.fixture
def store(tmp_path):
    s = loaded_store(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def made(store):
    """Three batches by one AI, one empty square each: {"a", "b", "c"}, each the batch id the call gave."""
    ai = connect_who(store, name="ChatGPT")
    ops = mod("ops.proposals")
    out = {}
    for key, body in (
        ("a", propose_body()),
        ("b", propose_body(position=5)),
        ("c", propose_body(position=6, type="Habit", title="Walk the hull")),
    ):
        out[key] = ops.propose(store, body, now=NOW_MON, **ai.kw)["result"]["batch_id"]
    return out


def read(store, **kw):
    return mod("ops.proposals").read_proposals(store, now=NOW_MON, actor="person", via="web", **kw)["proposals"]


def ids(proposals):
    return [p["id"] for p in proposals]


# ---------------------------------------------------------------- through the page: GET /api/proposals
@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def test_the_route_with_no_parameters_answers_what_read_proposals_answers(mon, store, made):
    r = mon.get("/api/proposals")
    assert r.status_code == 200, r.text
    assert r.json()["proposals"] == read(store) and len(r.json()["proposals"]) == 3


def test_the_route_passes_the_status_and_the_batch_straight_through(mon, store, made):
    node = read(store, batch_id=made["a"])[0]
    store.query(
        "MATCH (p:Proposal {id: $id}) SET p.status = 'confirmed', p.result_id = 'n-made-1' RETURN p.id AS id",
        {"id": node["id"]},
    )
    params = {"status": "confirmed", "batch_id": made["a"]}
    r = mon.get("/api/proposals", params=params)
    assert r.status_code == 200, r.text
    assert ids(r.json()["proposals"]) == [node["id"]] == ids(read(store, **params))
    assert len(mon.get("/api/proposals", params={"status": "all", "batch_id": made["a"]}).json()["proposals"]) == 1


def test_a_status_the_proposals_do_not_have_is_refused_by_the_route_and_a_real_one_is_not(mon, made):
    refused = mon.get("/api/proposals", params={"status": "nonsense"})
    assert refused.status_code in (409, 422) and refused.json()["ok"] is False
    assert refused.json()["error"]["rule"] == "a_status_is_one_the_proposals_have"
    assert mon.get("/api/proposals", params={"status": "all"}).status_code == 200


def test_the_route_changes_nothing(mon, store, made):
    before = store.query("MATCH (n) RETURN count(n) AS n")[0]["n"]
    for _ in range(3):
        assert mon.get("/api/proposals", params={"status": "all"}).status_code == 200
    assert store.query("MATCH (n) RETURN count(n) AS n")[0]["n"] == before


# ---------------------------------------------------------------- the answer's shape and who is read as the caller
def test_the_route_answers_the_result_shape_ok_and_proposals_beside_a_refusal_that_does_not(mon, store, made):
    body = mon.get("/api/proposals").json()
    assert body["ok"] is True
    assert set(body) == {"ok", "proposals"}  # the 8.1 shape, as /api/agent_work answers
    assert isinstance(body["proposals"], list) and len(body["proposals"]) == 3
    refused = mon.get("/api/proposals", params={"status": "nonsense"}).json()
    assert refused["ok"] is False and "proposals" not in refused  # the twin: a refusal is not this shape


@pytest.fixture
def seen(monkeypatch, made):
    """Every call the route makes to read_proposals, recorded (actor, via), answered by the real one."""
    route = importlib.import_module("intendora.web.routes.proposals")
    real = route.read_proposals
    calls = []

    def spy(*args, **kw):
        calls.append((kw.get("actor"), kw.get("via")))
        return real(*args, **kw)

    monkeypatch.setattr(route, "read_proposals", spy)
    return calls


def test_a_request_with_no_header_is_read_as_the_person(mon, seen):
    assert mon.get("/api/proposals").status_code == 200
    assert [actor for actor, _ in seen] == ["person"]


def test_a_request_naming_an_agent_is_read_as_that_agent_and_not_the_person(mon, seen):
    r = mon.get("/api/proposals", headers={"Intendora-Agent": "walker"})
    assert r.status_code == 200, r.text
    assert [actor for actor, _ in seen] == ["agent:walker"]
    mon.get("/api/proposals", headers={"Intendora-Agent": "other-one"})
    assert [actor for actor, _ in seen][-1] == "agent:other-one"  # the name is the one sent, not a fixed one


def test_the_command_line_alone_is_the_person_beside_an_agent_that_is_not(mon, seen):
    assert mon.get("/api/proposals", headers={"Intendora-Client": "cli"}).status_code == 200
    assert mon.get("/api/proposals", headers={"Intendora-Agent": "walker"}).status_code == 200
    assert [actor for actor, _ in seen] == ["person", "agent:walker"]


def test_an_agent_name_that_is_not_a_usable_name_is_refused_beside_one_that_is(mon, seen):
    refused = mon.get("/api/proposals", headers={"Intendora-Agent": "Not A Name!"})
    assert refused.status_code in (400, 422) and refused.json()["ok"] is False
    assert mon.get("/api/proposals", headers={"Intendora-Agent": "walker"}).status_code == 200


def test_an_ai_connection_token_on_the_page_door_is_refused_and_never_read_as_the_person(store, made, monkeypatch):
    token = mod("ops.connections").connect_ai(
        store, {"name": "Reader", "read_only": False}, actor="person", via="web", now=NOW_MON
    )["result"]["token"]
    route = importlib.import_module("intendora.web.routes.proposals")
    called = []
    real = route.read_proposals
    monkeypatch.setattr(route, "read_proposals", lambda *a, **kw: called.append(kw.get("actor")) or real(*a, **kw))
    with door_client(door_app(store)) as c:
        for headers in ({"Authorization": f"Bearer {token}"}, {"Authorization": f"Bearer {token}", **via(PERSON)}):
            r = c.get("/api/proposals", headers=headers)
            assert r.status_code in (401, 403), (r.status_code, r.text)
            assert r.json().get("ok") is False and "proposals" not in r.json()
            assert token not in r.text  # a refusal never repeats the token
        assert called == []  # not once read, as the person or as anyone
        assert c.get("/api/proposals", headers=via(PERSON)).status_code == 200  # the twin: no token, the person
    assert called == ["person"]


# ---------------------------------------------------------------- the page's door only, as the other page reads
def test_the_route_answers_the_persons_own_device_and_this_machine(store, made):
    with door_client(door_app(store)) as c:
        for headers in (via(PERSON), {}):
            r = c.get("/api/proposals", headers=headers)
            assert r.status_code == 200, (headers, r.status_code, r.text)
            assert len(r.json()["proposals"]) == 3


@pytest.mark.parametrize("device", [CONNECTOR, STRANGER], ids=["connector-device", "stranger"])
def test_a_connector_device_and_a_stranger_are_refused_beside_the_person(store, made, device):
    with door_client(door_app(store)) as c:
        r = c.get("/api/proposals", headers=via(device))
        assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE)
        assert c.get("/api/proposals", headers=via(PERSON)).status_code == 200  # the twin


def test_the_public_name_has_no_such_route_beside_the_private_one(store, made):
    with door_client(door_app(store)) as c:
        r = c.get("/api/proposals", headers=via(PERSON, HOST))
        assert (r.status_code, rule_of(r)) == (404, "no_such_route")
        r = c.get("/api/proposals", headers=via(CONNECTOR, HOST))
        assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE)
        assert c.get("/api/proposals", headers=via(PERSON)).status_code == 200


# ---------------------------------------------------------------- not on the phone
def test_the_route_module_declares_no_phone_route_and_no_phone_operation(store):
    module = importlib.import_module("intendora.web.routes.proposals")
    assert module.PHONE_ROUTES == []
    assert module.PHONE_OPERATIONS == []
    with door_client(door_app(store)) as c:  # the twin: the route still answers the person
        assert c.get("/api/proposals", headers=via(PERSON)).status_code == 200
