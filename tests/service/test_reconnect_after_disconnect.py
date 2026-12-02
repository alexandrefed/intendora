"""An AI disconnected in Intendora can come back: a sign-in completed after the Disconnect makes a new connection waiting for approval. Written by the lead
(no tester could run on 30 Nov).

The fault, seen in the ChatGPT rehearsal of 30 Nov: after Disconnect, every call of ChatGPT mapped back to the disconnected connection (one per
client and account), so even a fresh sign-in was refused and the page showed no "wants to connect". The first fix judged by the token's `iat`, but
on the GitHub path the library hands the connector GitHub's own claims, with no `iat` (part 2a of the rehearsal). Now the provider records, when
it exchanges an authorization code (a real sign-in; a refresh does not), the time that registered client signed in; a disconnected record whose
Disconnect is older than that sign-in gives way to a new one. A refresh after the Disconnect never brings it back.
"""

import asyncio
from datetime import timedelta

import pytest
from support_record_and_patch import NOW_MON, open_loaded

from conftest import mod

CHATGPT = "https://chatgpt.com/oauth/client.json"


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    mod("schema").ensure(s)
    yield s
    s.close()


def sign_in(store, now=NOW_MON):
    """What every call of a signed-in AI does: find or make its connection."""
    return mod("ops.connections").ensure_oauth_connection(
        store, client_id=CHATGPT, subject="owner-1", name="ChatGPT", provider="OpenAI", now=now
    )


def completed_sign_in(store, now):
    """What the provider records when it exchanges an authorization code: a real sign-in, never a refresh."""
    mod("ops.connections").record_sign_in(store, CHATGPT, now=now)


def disconnect(store, cid, now=NOW_MON):
    out = mod("ops.connections").revoke_ai(store, {"connection_id": cid}, actor="person", via="web", now=now)
    assert out["ok"] is True, out


def stored(store, cid):
    return store.query("MATCH (c:Connection {id: $id}) RETURN properties(c) AS p", {"id": cid})[0]["p"]


def count(store):
    return store.query("MATCH (c:Connection) RETURN count(c) AS n")[0]["n"]


def test_a_call_after_the_disconnect_with_no_new_sign_in_still_maps_to_the_disconnected_connection(store):
    completed_sign_in(store, NOW_MON - timedelta(hours=2))
    first = sign_in(store, now=NOW_MON - timedelta(hours=2))
    disconnect(store, first["id"], now=NOW_MON)
    again = sign_in(
        store, now=NOW_MON + timedelta(minutes=5)
    )  # an old token, or one refreshed: no code was exchanged since
    assert again["id"] == first["id"] and stored(store, again["id"]).get("revoked_at"), (
        again
    )  # must-refuse: the caller refuses it
    assert count(store) == 1


def test_a_sign_in_completed_after_the_disconnect_is_a_new_connection_waiting_for_approval_and_stays_one(store):
    completed_sign_in(store, NOW_MON - timedelta(hours=2))
    first = sign_in(store, now=NOW_MON - timedelta(hours=2))
    disconnect(store, first["id"], now=NOW_MON)
    later = NOW_MON + timedelta(minutes=10)
    completed_sign_in(store, later)  # the person pressed Reconnect and Allow Access: a code was exchanged
    new = sign_in(store, now=later)
    assert new["id"] != first["id"], "the disconnected record was reused"  # must-allow: it can come back
    props = stored(store, new["id"])
    assert not props.get("revoked_at") and not props.get("approved_at") and props.get("read_only") is True
    assert stored(store, first["id"]).get("revoked_at"), "the old record stays disconnected, for History"
    again = sign_in(store, now=later + timedelta(minutes=1))
    assert again["id"] == new["id"] and count(store) == 2, "each later call made yet another connection"


def test_the_provider_records_a_sign_in_when_it_exchanges_a_code(store, monkeypatch):
    """The GitHub provider's code exchange records the sign-in of the client that exchanged it, after the library's own exchange."""
    auth = mod("mcp.auth")

    async def library_exchange(self, client, code):  # noqa: ARG001
        return "the library's token"

    monkeypatch.setattr(auth.GitHubProvider, "exchange_authorization_code", library_exchange)
    provider = object.__new__(auth._Provider)
    provider.intendora_store = store

    class Client:
        client_id = CHATGPT

    assert asyncio.run(provider.exchange_authorization_code(Client(), object())) == "the library's token"
    rows = store.query("MATCH (s:OAuthSignIn {client_id: $c}) RETURN s.at AS at", {"c": CHATGPT})
    assert rows and rows[0]["at"], "the exchange did not record the sign-in"


def test_the_tool_list_reads_the_new_connection_not_the_disconnected_one(store):
    """Part 2a, day 1: after the reconnect and Approve, ChatGPT was still offered only the read tools, because the tool list took the first
    stored row for the client, the disconnected one. It reads the same connection a call maps to."""
    completed_sign_in(store, NOW_MON - timedelta(hours=2))
    first = sign_in(store, now=NOW_MON - timedelta(hours=2))
    disconnect(store, first["id"], now=NOW_MON)
    later = NOW_MON + timedelta(minutes=10)
    completed_sign_in(store, later)
    new = sign_in(store, now=later)

    class Token:  # a signed-in token as the connector sees it: GitHub's account in `sub`, the registered client beside it
        claims = {"sub": "owner-1", mod("mcp.auth").REGISTERED_CLIENT_CLAIM: CHATGPT}
        original_client_id = None
        client_id = "github"

    seen = mod("mcp")._signed_in_connection(store, Token())
    assert seen is not None and seen["id"] == new["id"], seen  # must-match: the live one
    assert not seen.get("revoked_at")
