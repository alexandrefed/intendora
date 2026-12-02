"""Slice 12a2, the settings read: `GET /api/settings` for the person. Written by the tester; the builder never edits tests/.

Names the tests expect (the design is the server owner's; where it was silent the reading is marked "derived"):
    GET /api/settings   the person only (the page's own door, and the command line without an agent name). An agent, named by `Intendora-Agent`, is
        refused the way `GET /api/connector` refuses one: HTTP 403, the one error shape (`ok` false), and nothing of the settings in the body.
        The person gets HTTP 200 `{"ok": true, "settings": {...}}` where `settings` is EXACTLY what the connector's `read_settings` returns for the same
        store: every key of `AI_SETTINGS_KEYS` that the record holds, `ai_reads_why` included. Both read through one operations function, so after
        any `set_settings` the route and the connector agree, with no delay (a day start or a time zone shows as `pending_*` on both).
    The route is in the route golden as a GET (tests/fixtures/hosted-signin-golden/routes.json) and is a declared phone route
    (`web.phone_reach.collect` finds it in a route module's PHONE_ROUTES; the phone already may `set_settings`).
    The refusal of a value that is not a boolean stays where tests/service/test_ai_reads_why_switch.py pins it.
"""

import json

import httpx2 as httpx
import pytest
from support_connector_serve import call_json, connect, live_app, make_store
from support_record_and_patch import ORIGIN, new_key

from conftest import mod


@pytest.fixture
def world(tmp_path):
    store = make_store(tmp_path / "s")
    live = live_app(store, allowed_origins=[ORIGIN])
    token, _cid = connect(store)
    yield store, live, token
    live.stop()
    store.close()


def get_settings(live, **headers):
    return httpx.get(live.url + "/api/settings", headers=headers)


def write(live, body):
    r = httpx.post(
        live.url + "/api/ops/set_settings", json={**body, "idempotency_key": new_key()}, headers={"Origin": ORIGIN}
    )
    assert r.status_code == 200, (r.status_code, r.text)


def connector_view(live, token):
    return call_json(live, token, "read_settings")["settings"]


def test_the_person_gets_the_settings_the_connector_would_read(world):
    _store, live, token = world
    r = get_settings(live)
    assert r.status_code == 200, (r.status_code, r.text)
    body = r.json()
    assert body["ok"] is True and set(body) == {"ok", "settings"}, body
    assert body["settings"] == connector_view(live, token)
    assert set(body["settings"]) <= set(mod("model").AI_SETTINGS_KEYS), "a key outside the AI settings list leaked"
    assert "time_zone" in body["settings"], body


def test_the_switch_is_in_the_answer_and_follows_a_write_at_once_on_both_doors(world):
    _store, live, token = world
    seen = []
    for value in (False, True, False):
        write(live, {"ai_reads_why": value})
        mine = get_settings(live).json()["settings"]
        assert mine["ai_reads_why"] is value, mine
        assert connector_view(live, token)["ai_reads_why"] is value
        seen.append(mine["ai_reads_why"])
    assert seen == [False, True, False]


def test_a_day_start_and_a_time_zone_read_the_same_on_both_doors(world):
    _store, live, token = world
    write(live, {"day_start": "05:00"})
    write(live, {"time_zone": "America/New_York"})
    write(live, {"ai_reads_why": False})
    mine = get_settings(live).json()["settings"]
    theirs = connector_view(live, token)
    assert mine == theirs
    assert mine["ai_reads_why"] is False
    assert any(k.startswith("pending_") for k in mine), (
        "a day start or a time zone waits for the next day on both doors"
    )


def test_no_secret_and_no_token_is_in_the_answer(world):
    store, live, token = world
    text = get_settings(live).text
    assert token not in text and token.split("_", 1)[-1] not in text
    assert "token_hash" not in text and "secret" not in text.lower()
    assert json.loads(text)["settings"] == connector_view(live, token)


@pytest.mark.parametrize("name", ["helper", "other-helper"])
def test_an_agent_is_refused_and_the_person_beside_it_is_not(world, name):
    _store, live, _token = world
    write(live, {"ai_reads_why": False})
    refused = get_settings(live, **{"Intendora-Agent": name})
    assert refused.status_code == 403 and refused.json()["ok"] is False, (refused.status_code, refused.text)
    assert "settings" not in refused.json() and "ai_reads_why" not in refused.text and "time_zone" not in refused.text
    assert get_settings(live).status_code == 200  # the twin: the person on the page


def test_the_person_on_the_command_line_without_an_agent_name_may_read(world):
    _store, live, _token = world
    r = get_settings(live, **{"Intendora-Client": "cli"})
    assert r.status_code == 200 and r.json()["ok"] is True, (r.status_code, r.text)  # derived: actor person, via cli


def test_the_route_is_a_read_only_get(world):
    _store, live, _token = world
    for method in ("POST", "PUT", "DELETE", "PATCH"):
        r = httpx.request(method, live.url + "/api/settings", headers={"Origin": ORIGIN}, json={})
        assert r.status_code in (404, 405), (method, r.status_code)
    assert get_settings(live).status_code == 200


def test_its_neighbour_read_is_a_get_only_and_still_answers(world):
    _store, live, _token = world
    assert httpx.get(live.url + "/api/connector").status_code == 200  # the allowed twin
    for method in ("POST", "PUT", "DELETE", "PATCH"):
        r = httpx.request(method, live.url + "/api/connector", headers={"Origin": ORIGIN}, json={})
        assert r.status_code in (404, 405), (method, r.status_code)


def test_it_is_a_declared_phone_route_and_the_phone_may_still_set_settings():
    reach = mod("web.phone_reach")
    routes, operations = reach.collect("intendora.web.routes")
    assert "/api/settings" in {*reach.APP_PHONE_ROUTES, *routes}, "the phone door would refuse the page's own read"
    assert "set_settings" in {*reach.APP_PHONE_OPERATIONS, *operations}
    assert "/api/connector" in routes  # the allowed twin
