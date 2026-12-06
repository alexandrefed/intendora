"""Slice 12a, the service half: the connected AIs on the page, at the door. Written by the tester; the builder never edits tests/.

What stays: the three checks of what the door lets a person and an agent do with the connections (read the list and the addresses, connect, approve,
disconnect, an empty store). The checks that read the old page's module files (`connections_12a.js` and its stylesheet) retired with those files;
the screen is now Settings of the shell, pinned by tests/browser/test_connect_ai_app.py.
"""

from unittest.mock import patch

import pytest
from support_record_and_patch import CLOCK_MON, ORIGIN, open_loaded

from conftest import ROOT, mod

STATIC = ROOT / "src" / "intendora" / "web" / "static"
WEB, AGENT = {"Origin": ORIGIN}, {"Intendora-Agent": "helper"}


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    mod("schema").ensure(s)
    yield s
    s.close()


@pytest.fixture
def empty_store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "empty"))
    mod("schema").ensure(s)  # what `serve` makes and nobody has loaded
    yield s
    s.close()


# ---------------------------------------------------------------- the doors the page uses (the person sees and acts; an agent does not)
def test_the_person_reads_the_list_and_the_addresses_and_an_agent_reads_neither(client, store):
    c = client(store, clock=CLOCK_MON, allowed_origins=[ORIGIN])
    listed, address = c.get("/api/connections", headers=WEB), c.get("/api/connector", headers=WEB)
    assert listed.status_code == 200 and listed.json() == {"ok": True, "connections": []}, listed.text
    assert address.status_code == 200 and address.json()["private_path"] == "/mcp", address.text
    for path in ("/api/connections", "/api/connector"):
        refused = c.get(path, headers=AGENT)
        assert refused.status_code == 403 and refused.json()["ok"] is False, (path, refused.text)


def test_an_agent_cannot_connect_approve_or_disconnect_and_the_person_can(client, store):
    c = client(store, clock=CLOCK_MON, allowed_origins=[ORIGIN])
    with patch.object(mod("signin"), "PAIRING_APPROVES_WRITES", False):  # GR30: an old record, waiting for approval
        mod("ops.connections").ensure_oauth_connection(
            store,
            client_id="https://chatgpt.com/oauth/client.json",
            subject="s-1",
            name="ChatGPT",
            provider="OpenAI",
            now=CLOCK_MON,
        )
    (waiting,) = c.get("/api/connections", headers=WEB).json()["connections"]
    refused = [
        c.post("/api/ops/connect_ai", json={"name": "Helper", "idempotency_key": "k-1"}, headers=AGENT),
        c.post(
            "/api/ops/approve_connection",
            json={"connection_id": waiting["id"], "idempotency_key": "k-2"},
            headers=AGENT,
        ),
        c.post("/api/ops/revoke_ai", json={"connection_id": waiting["id"], "idempotency_key": "k-3"}, headers=AGENT),
    ]
    assert all(r.status_code >= 400 and r.json()["ok"] is False for r in refused), [r.text for r in refused]
    (still,) = c.get("/api/connections", headers=WEB).json()["connections"]
    assert still["waiting_for_approval"] is True and not still.get("revoked_at"), still  # nothing changed
    ok = c.post(
        "/api/ops/approve_connection", json={"connection_id": waiting["id"], "idempotency_key": "k-4"}, headers=WEB
    )
    assert ok.status_code == 200 and ok.json()["ok"] is True, ok.text


def test_on_an_empty_store_the_list_is_empty_and_the_connector_answers(client, empty_store):
    c = client(empty_store, clock=CLOCK_MON, allowed_origins=[ORIGIN])
    assert c.get("/api/connections", headers=WEB).json() == {"ok": True, "connections": []}
    made = c.post(
        "/api/ops/connect_ai", json={"name": "walker", "idempotency_key": "k-1"}, headers=WEB
    )  # connecting needs no grid
    assert made.status_code == 200 and made.json()["result"]["token"].startswith("itd_"), made.text
