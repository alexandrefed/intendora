"""Own sign-in, end to end: the MCP SDK's own OAuth client signs in to a live Intendora and ends in a working connector call.
Written by the tester; the builder never edits tests/.

The client is the SDK's `OAuthClientProvider` under a FastMCP `Client`: it discovers, registers itself, opens `/authorize`, waits for a person,
exchanges the code (PKCE S256) and speaks MCP with the token. The person is a function that opens the sign-in page, reads the code from what
Intendora showed on its terminal, types it and hands back the answer. Nothing secret may be left in a log or a file afterwards.
Everything here is invented; every secret-looking value is made at run time.
"""

import httpx2 as httpx
import pytest
from support_connector_serve import make_store
from support_public_sign_in import INIT, mcp_headers
from support_signin import DebugLogs, every_file_bytes, oauth_connections, sdk_sign_in, start_own_live

from conftest import mod

CLIENT_SIDE = ("httpx", "httpx2", "httpcore", "httpcore2", "mcp.client", "fastmcp.client", "asyncio")


@pytest.fixture
def signed_in(tmp_path):
    """`(live, store, what the SDK client got)` after one full sign-in, with every log record at DEBUG kept."""
    store = make_store(tmp_path / "store")
    logs = DebugLogs().start()
    live = start_own_live(store, tmp_path)
    try:
        got = sdk_sign_in(live)
        yield live, store, got, logs, tmp_path
    finally:
        live.stop()
        logs.stop()
        store.close()


def test_the_sdk_client_signs_in_with_the_code_and_calls_the_connector(signed_in):
    live, store, (storage, tools, read, draft, _answer), _logs, _tmp = signed_in
    assert storage.tokens and storage.tokens.access_token and storage.tokens.refresh_token
    assert {"save_draft", "read_session_script"} <= set(tools), "the write tools are visible at once"
    assert read.is_error is False and draft.is_error is False
    paired = oauth_connections(store)
    assert len(paired) == 1 and paired[0]["name"] == "E2E" and paired[0].get("approved_at")
    # the caller of both calls is the paired connection: its write is the one the store attributes to it
    events = store.query("MATCH (e:Event)-[:ON]->(:Settings) WHERE e.op = 'save_draft' RETURN e.via AS via")
    assert [e["via"] for e in events] == [f"ai:{paired[0]['id']}"]
    assert store.query("MATCH (c:Connection {id: $id}) RETURN c.last_write_at AS t", {"id": paired[0]["id"]})[0]["t"]


def test_the_terminal_showed_the_code_and_the_connection_and_nothing_else_of_it(signed_in):
    live, _store, _got, _logs, _tmp = signed_in
    lines = live.world.lines
    assert sum(1 for line in lines if line.startswith("Sign-in code for E2E (127.0.0.1): ")) == 1
    assert sum(1 for line in lines if line.startswith("Connected: E2E (127.0.0.1).")) == 1


def test_after_the_person_disconnects_the_ai_its_token_is_refused(signed_in):
    live, store, (storage, *_rest), _logs, _tmp = signed_in
    token = storage.tokens.access_token
    send = lambda: httpx.post(live.mcp_url, json=INIT, headers=mcp_headers(token))  # noqa: E731
    assert send().status_code == 200, "twin: the token works before the disconnect"
    paired = oauth_connections(store)
    mod("ops.connections").revoke_ai(store, {"connection_id": paired[0]["id"]}, actor="person", via="web", now=None)
    assert send().status_code == 401


def test_no_code_and_no_token_is_in_any_log_or_file(signed_in):
    live, store, (storage, _tools, _read, _draft, answer), logs, tmp_path = signed_in
    code = [line for line in live.world.lines if line.startswith("Sign-in code for")][0].split(": ")[1].split(" ")[0]
    secrets_ = [code, code.replace("-", ""), storage.tokens.access_token, storage.tokens.refresh_token, answer["code"]]
    assert all(len(s) >= 8 for s in secrets_)
    text = logs.text(
        skip=CLIENT_SIDE
    )  # what Intendora logged, not what the test's own browser and SDK client log about themselves
    assert text, "the logs were captured"
    for secret in secrets_:
        assert secret not in text, f"a secret of {len(secret)} characters reached a log"
    blobs = every_file_bytes(live.world.state_dir) + every_file_bytes(tmp_path / "store")
    assert blobs
    for secret in secrets_:
        assert all(secret.encode() not in blob for blob in blobs), f"a secret of {len(secret)} characters is on disk"
