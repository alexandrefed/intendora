"""Reading proposals by the part and the question they were made for, in process and through the page's route.

Spec wording tested: `read_proposals` keeps, when asked, only the proposals made for one part (`session`) and one question (`question`); asked for neither, it
answers as it always did (the waiting ones, oldest first); `status` and `batch_id` still narrow the same list. `GET /api/proposals` passes `status`, `batch_id`,
`session` and `question` straight through and answers what `read_proposals` answers. It answers the person's page door only, as the other page reads do, and it is
not on the phone. Written by the tester; the builder never edits tests/.

Three kinds of proposal are made through the real `propose`: part `block` question 5.2 (two nodes and a link), part `block` question 5.3 (two nodes), part
`morning-1` question 3.1 (one node). Every refusal sits beside the allowed read that shows it does not refuse everything.
"""

import importlib

import pytest
from support_public_sign_in import CONNECTOR, DEVICE_RULE, HOST, PERSON, STRANGER, door_app, door_client, rule_of, via
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN
from support_setup_drafts_and_tools import connect_who, loaded_store
from test_proposals import propose_body, session3

from conftest import mod
from intendora.ops import OpError


@pytest.fixture
def store(tmp_path):
    s = loaded_store(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def made(store):
    """Three batches by one AI: {"a": block/5.2, "b": block/5.3, "c": morning-1/3.1}, each the batch id the call gave."""
    ai = connect_who(store, name="ChatGPT")
    ops = mod("ops.proposals")
    out = {}
    for key, body in (
        ("a", propose_body()),
        ("b", propose_body(question="5.3", links=[])),
        ("c", session3()),
    ):
        out[key] = ops.propose(store, body, now=NOW_MON, **ai.kw)["result"]["batch_id"]
    return out


def read(store, **kw):
    return mod("ops.proposals").read_proposals(store, now=NOW_MON, actor="person", via="web", **kw)["proposals"]


def where(proposals):
    return sorted({(p["session"], p["question"]) for p in proposals})


def ids(proposals):
    return [p["id"] for p in proposals]


# ---------------------------------------------------------------- in process: the filters
def test_the_three_batches_hold_two_parts_and_three_questions_to_begin_with(
    store,
    made,  # noqa: ARG001
):  # the base every test below narrows
    everything = read(store)
    assert len(everything) == 6
    assert where(everything) == [("block", "5.2"), ("block", "5.3"), ("morning-1", "3.1")]


def test_a_part_alone_keeps_only_that_part(store, made):  # noqa: ARG001
    assert where(read(store, session="block")) == [("block", "5.2"), ("block", "5.3")]
    assert len(read(store, session="block")) == 5
    assert (
        where(read(store, session="morning-1")) == [("morning-1", "3.1")] and len(read(store, session="morning-1")) == 1
    )


def test_a_part_nobody_made_proposals_for_gives_an_empty_list_beside_the_parts_that_have_some(store, made):  # noqa: ARG001
    assert read(store, session="ring") == []
    assert read(store, session="block") != []


def test_a_question_alone_keeps_only_that_question(store, made):  # noqa: ARG001
    assert where(read(store, question="5.2")) == [("block", "5.2")] and len(read(store, question="5.2")) == 3
    assert where(read(store, question="5.3")) == [("block", "5.3")] and len(read(store, question="5.3")) == 2
    assert where(read(store, question="3.1")) == [("morning-1", "3.1")]


def test_a_question_nobody_made_proposals_for_gives_an_empty_list_beside_the_questions_that_have_some(store, made):  # noqa: ARG001
    assert read(store, question="9.9") == []
    assert read(store, question="5.2") != []


def test_a_part_and_a_question_together_keep_only_what_matches_both(store, made):  # noqa: ARG001
    assert where(read(store, session="block", question="5.3")) == [("block", "5.3")]
    assert len(read(store, session="block", question="5.3")) == 2
    assert read(store, session="morning-1", question="5.3") == []  # each alone has proposals; together they have none
    assert read(store, session="block", question="3.1") == []
    assert read(store, session="morning-1", question="3.1") != []


def test_neither_filter_answers_as_it_always_did(store, made):  # GUARD: the default is unchanged  # noqa: ARG001
    default = read(store)
    assert default == read(store, session=None, question=None)
    assert {p["status"] for p in default} == {"waiting"} and len(default) == 6
    created = [p["created_at"] for p in default]
    assert created == sorted(created)  # oldest first


def test_the_filters_leave_the_order_of_the_kept_ones_as_it_was(store, made):  # noqa: ARG001
    everything = ids(read(store))
    assert ids(read(store, session="block")) == [i for i in everything if i in set(ids(read(store, session="block")))]
    assert ids(read(store, question="5.2")) == [i for i in everything if i in set(ids(read(store, question="5.2")))]


def test_the_part_and_the_question_combine_with_a_status_and_a_batch(store, made):
    first = read(store, batch_id=made["a"])
    node = next(p for p in first if p["kind"] == "node")
    store.query("MATCH (p:Proposal {id: $id}) SET p.status = 'rejected' RETURN p.id AS id", {"id": node["id"]})
    # status
    assert ids(read(store, session="block", question="5.2", status="rejected")) == [node["id"]]
    assert len(read(store, session="block", question="5.2")) == 2  # the waiting ones: the rejected one is out
    assert len(read(store, session="block", question="5.2", status="all")) == 3
    assert (
        read(store, session="morning-1", status="rejected") == []
    )  # the filter still narrows a status that has a hit elsewhere
    # batch
    assert len(read(store, session="block", question="5.2", status="all", batch_id=made["a"])) == 3
    assert (
        read(store, session="block", question="5.2", status="all", batch_id=made["b"]) == []
    )  # the batch holds no 5.2
    assert len(read(store, session="block", question="5.3", status="all", batch_id=made["b"])) == 2
    assert read(store, session="morning-1", status="all", batch_id=made["a"]) == []


def test_a_status_that_is_not_one_the_proposals_have_is_still_refused_with_a_filter_given(store, made):  # noqa: ARG001
    with pytest.raises(OpError) as raised:
        mod("ops.proposals").read_proposals(
            store, status="done", session="block", now=NOW_MON, actor="person", via="web"
        )
    assert (
        "a_status_is_one_the_proposals_have" in str(raised.value)
        or getattr(raised.value, "rule", None) == "a_status_is_one_the_proposals_have"
    )
    assert len(read(store, session="block", status="waiting")) == 5  # the twin: a real status with the same filter


def test_reading_with_the_filters_changes_nothing(store, made):  # noqa: ARG001
    def shape():
        return store.query("MATCH (n) RETURN count(n) AS n")[0]["n"], store.query("MATCH (m:Meta) RETURN m.seq AS seq")

    before = shape()
    read(store, session="block", question="5.2", status="all")
    assert shape() == before


# ---------------------------------------------------------------- through the page: GET /api/proposals
@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def test_the_route_with_no_parameters_answers_what_read_proposals_answers(mon, store, made):  # noqa: ARG001
    r = mon.get("/api/proposals")
    assert r.status_code == 200, r.text
    assert r.json()["proposals"] == read(store) and len(r.json()["proposals"]) == 6


@pytest.mark.parametrize(
    "params",
    [
        {"session": "block"},
        {"question": "5.3"},
        {"session": "block", "question": "5.2"},
        {"status": "all", "session": "morning-1"},
    ],
    ids=["session", "question", "both", "status-and-session"],
)
def test_the_route_passes_the_session_and_the_question_straight_through(mon, store, made, params):  # noqa: ARG001
    r = mon.get("/api/proposals", params=params)
    assert r.status_code == 200, r.text
    assert r.json()["proposals"] == read(store, **params)
    assert r.json()["proposals"] != read(store)  # the filter did narrow it: the route is not ignoring it


def test_the_route_passes_the_status_and_the_batch_straight_through(mon, store, made):
    node = next(p for p in read(store, batch_id=made["a"]) if p["kind"] == "node")
    store.query(
        "MATCH (p:Proposal {id: $id}) SET p.status = 'confirmed', p.result_id = 'n-made-1' RETURN p.id AS id",
        {"id": node["id"]},
    )
    params = {"status": "confirmed", "batch_id": made["a"]}
    r = mon.get("/api/proposals", params=params)
    assert r.status_code == 200, r.text
    assert ids(r.json()["proposals"]) == [node["id"]] == ids(read(store, **params))
    assert len(mon.get("/api/proposals", params={"status": "all", "batch_id": made["a"]}).json()["proposals"]) == 3


def test_a_status_the_proposals_do_not_have_is_refused_by_the_route_and_a_real_one_is_not(mon, made):  # noqa: ARG001
    refused = mon.get("/api/proposals", params={"status": "nonsense"})
    assert refused.status_code in (409, 422) and refused.json()["ok"] is False
    assert refused.json()["error"]["rule"] == "a_status_is_one_the_proposals_have"
    assert mon.get("/api/proposals", params={"status": "all"}).status_code == 200


def test_the_route_changes_nothing(mon, store, made):  # noqa: ARG001
    before = store.query("MATCH (n) RETURN count(n) AS n")[0]["n"]
    for _ in range(3):
        assert mon.get("/api/proposals", params={"session": "block", "status": "all"}).status_code == 200
    assert store.query("MATCH (n) RETURN count(n) AS n")[0]["n"] == before


# ---------------------------------------------------------------- the answer's shape and who is read as the caller
def test_the_route_answers_the_result_shape_ok_and_proposals_beside_a_refusal_that_does_not(mon, store, made):  # noqa: ARG001
    body = mon.get("/api/proposals").json()
    assert body["ok"] is True
    assert set(body) == {"ok", "proposals"}  # the 8.1 shape, as /api/agent_work answers
    assert isinstance(body["proposals"], list) and len(body["proposals"]) == 6
    refused = mon.get("/api/proposals", params={"status": "nonsense"}).json()
    assert refused["ok"] is False and "proposals" not in refused  # the twin: a refusal is not this shape


@pytest.fixture
def seen(monkeypatch, made):  # noqa: ARG001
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


def test_an_agent_name_that_is_not_a_usable_name_is_refused_beside_one_that_is(mon, seen):  # noqa: ARG001
    refused = mon.get("/api/proposals", headers={"Intendora-Agent": "Not A Name!"})
    assert refused.status_code in (400, 422) and refused.json()["ok"] is False
    assert mon.get("/api/proposals", headers={"Intendora-Agent": "walker"}).status_code == 200


def test_an_ai_connection_token_on_the_page_door_is_refused_and_never_read_as_the_person(store, made, monkeypatch):  # noqa: ARG001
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
def test_the_route_answers_the_persons_own_device_and_this_machine(store, made):  # noqa: ARG001
    with door_client(door_app(store)) as c:
        for headers in (via(PERSON), {}):
            r = c.get("/api/proposals", params={"session": "block"}, headers=headers)
            assert r.status_code == 200, (headers, r.status_code, r.text)
            assert len(r.json()["proposals"]) == 5


@pytest.mark.parametrize("device", [CONNECTOR, STRANGER], ids=["connector-device", "stranger"])
def test_a_connector_device_and_a_stranger_are_refused_beside_the_person(store, made, device):  # noqa: ARG001
    with door_client(door_app(store)) as c:
        r = c.get("/api/proposals", headers=via(device))
        assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE)
        assert c.get("/api/proposals", headers=via(PERSON)).status_code == 200  # the twin


def test_the_public_name_has_no_such_route_beside_the_private_one(store, made):  # noqa: ARG001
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
