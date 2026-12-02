"""`GET /api/chain?node=<id>`: the Why chain for the page (steps 13d2 and 16a; architecture 8.2 `goal_chain`; Story 11.1). Written by the tester; the builder never edits tests/.

What it pins (derived, the brief names the route and the rules):
    * the person's answer is `{"ok": true, ...}` plus EXACTLY what `ops.chain.goal_chain(store, node)` returns (`node_id`, `centre` with its purposes, `paths`: every path from the node up to the centre, each hop with its reason and `reason_source`);
    * the connector's `goal_chain` tool answers the same function's result, unchanged (the control, green today);
    * an agent caller is answered through the page door's `AiReadFilter` (`view.ai_filter`): with `ai_reads_why` off the centre's purposes and private keys are gone, and nothing else differs; with it on the agent reads what the person reads, minus what is always removed;
    * an unknown node is 404 with the rule `no_such_node`, beside the known one;
    * `/api/chain` is a phone route (`APP_PHONE_ROUTES` or a route module's `PHONE_ROUTES`) and is in the hosted route golden as a GET (the golden file is changed here; `test_hosted_signin_pin` reads it).
"""

import importlib

import pytest
from support_backup_restore_export import demo_store
from support_readiness_and_acknowledge import AGENT
from support_record_and_patch import CLOCK_MON, ORIGIN, good, post

from conftest import mod

NODE = "s-clean-out"  # a Step under g-pantry under the centre g-kitchen: a two-hop chain


@pytest.fixture
def store(tmp_path):
    s = demo_store(tmp_path)
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def ops_chain(store, node=NODE):
    return mod("ops.chain").goal_chain(store, node)


def purposes_of(result):
    return [k for k in result["centre"] if str(k).startswith("purpose_")]


def test_the_person_gets_the_ok_flag_and_exactly_what_goal_chain_returns(page, store):
    answer = page.get(f"/api/chain?node={NODE}")
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body == {"ok": True, **ops_chain(store)}
    assert [hop["to"] for hop in body["paths"][0]] == ["g-pantry", "g-kitchen"]  # the chain up to the centre
    assert body["paths"][0][0]["reason"] and body["paths"][0][0]["reason_source"]
    assert purposes_of(body)  # the centre's purposes are on top


def test_the_connector_tool_answers_the_same_function_unchanged(store):
    tools = importlib.import_module("intendora.mcp.history_tools")
    assert tools.goal_chain(store, {"actor": "person", "via": "web"}, NODE) == ops_chain(store)


def test_an_unknown_node_is_not_found_and_a_known_one_is_answered(page):
    missing = page.get("/api/chain?node=no-such-node")
    assert missing.status_code == 404, missing.text
    assert missing.json()["error"]["rule"] == "no_such_node"
    assert page.get(f"/api/chain?node={NODE}").status_code == 200  # the twin


def test_an_agent_is_answered_through_the_ai_filter_while_the_why_is_off_and_not_filtered_out_once_it_is_on(
    page,
    store,  # noqa: ARG001
):
    first = page.get(f"/api/chain?node={NODE}")
    assert first.status_code == 200, first.text
    person = first.json()
    assert purposes_of(person)
    private = mod("content").private_questions(mod("content").load_script())
    good(post(page, "set_settings", {"ai_reads_why": False, "idempotency_key": "off-1"}))
    off = page.get(f"/api/chain?node={NODE}", headers=AGENT)
    assert off.status_code == 200, off.text
    expected = mod("view").ai_filter(person, False, private)
    assert off.json() == expected
    assert purposes_of(off.json()) == [] and "sentence_by_date" not in off.json()["centre"]
    assert off.json()["paths"] == person["paths"]  # the chain itself is not private
    good(post(page, "set_settings", {"ai_reads_why": True, "idempotency_key": "on-1"}))
    on = page.get(f"/api/chain?node={NODE}", headers=AGENT).json()
    assert on == mod("view").ai_filter(person, True, private) and purposes_of(on) == purposes_of(person)


def test_it_is_a_phone_route():
    reach = mod("web.phone_reach")
    routes, _operations = reach.collect("intendora.web.routes")
    assert "/api/chain" in {*reach.APP_PHONE_ROUTES, *routes}
    assert "/api/node/{node_id}" in {*reach.APP_PHONE_ROUTES, *routes}  # the twin: the other page read stays declared


def test_it_is_a_read_only_get_and_its_neighbour_read_still_answers(page):
    assert page.get(f"/api/chain?node={NODE}").status_code == 200
    for method in ("POST", "PUT", "DELETE", "PATCH"):
        answer = page.request(method, f"/api/chain?node={NODE}", headers={"Origin": ORIGIN}, json={})
        assert answer.status_code in (404, 405), (method, answer.status_code)
    assert page.get(f"/api/node/{NODE}").status_code == 200  # the twin: the other page read
