"""When an update changed the AI's tools, the next call of a connection that saw the old list carries one line telling the AI to say so, once.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_refresh_say.py -q -p no:cacheprovider
"""

import pytest
from support_connector_serve import call_json, connect, live_app, make_store, run_client, serve_copy, tool_module

from conftest import mod

OLD = "0000000000000000"


@pytest.fixture
def world(tmp_path):
    made = []

    def make(files=None, read_only=False):
        store = make_store(tmp_path / f"store-{len(made)}")
        token, connection_id = connect(store, read_only=read_only)
        if files is not None:
            live, _ = serve_copy(store, tmp_path, files)
        else:
            live = live_app(store)
        made.append((live, store))
        return store, live, token, connection_id

    yield make
    for live, store in reversed(made):
        live.stop()
        store.close()


def current():
    return mod("mcp").tools_fingerprint(mod("mcp").load_tools("intendora.mcp"))


def seen(store, connection_id):
    rows = store.query("MATCH (c:Connection {id: $id}) RETURN c.tools_seen AS t", {"id": connection_id})
    return rows[0]["t"]


def set_seen(store, connection_id, value):
    store.query(
        "MATCH (c:Connection {id: $id}) SET c.tools_seen = $v RETURN c.id AS id", {"id": connection_id, "v": value}
    )


def says(result):
    return result.get("say") or []


def test_a_changed_tool_list_is_said_once(world):
    store, live, token, connection_id = world()
    set_seen(store, connection_id, OLD)
    first = call_json(live, token, "read_setup")
    assert mod("ops.connections").REFRESH_SAY in says(first)
    second = call_json(live, token, "read_setup")
    assert mod("ops.connections").REFRESH_SAY not in says(second)
    assert seen(store, connection_id) == current()


def test_a_new_connection_hears_nothing_on_its_first_call(world):
    store, live, token, connection_id = world()
    assert seen(store, connection_id) is None
    first = call_json(live, token, "read_setup")
    assert mod("ops.connections").REFRESH_SAY not in says(first)
    assert seen(store, connection_id) == current()


def test_a_refused_call_stamps_nothing(world):
    files = {"wr.py": tool_module(("wr", {"did": "it"}, True))}
    store, live, token, connection_id = world(files=files, read_only=True)
    set_seen(store, connection_id, OLD)

    async def go(client):
        try:
            await client.call_tool("wr", {})
        except Exception as exc:
            return exc
        return None

    assert run_client(live, token, go) is not None, "a read-only connection wrote"
    assert seen(store, connection_id) == OLD
