"""Slice 5a1: my AI reads today's grid and the settings through the connector (Story 4.1; AD-13, AD-11, section 20.1 row 5). Written by the tester; the builder never edits tests/.

The connector already carries the door, the private token, the one privacy filter and the rate limit (m-split, 5b); its only tool is `read_method_guide`. This slice adds two
read tools: `read_day` (the 81 cells and the nodes of one day, as `GET /api/day` and `ops.day.read_day` give them) and `read_settings` (the stored settings with no secret and no
connection token; Story 4.1 and section 8.2). Everything is driven as the AI's own client would: a FastMCP client or raw MCP calls on a live `create_app`, with a token made by
`connect_ai` on the store. Every secret-looking value here is invented and made at run time.

Names the builder implements (derived from section 8.2 and Story 4.1; the tests use only these):
    tool `read_day`       arguments `date` (YYYY-MM-DD, optional, default today) and `centre` (a Goal or Milestone id, optional); returns the body of `ops.day.read_day`
                          (keys `day`, `cells` with 81 entries, `nodes`, `header`) through the privacy filter; `writes` False, readOnlyHint true, openWorldHint false, a title.
                          A bad date is refused with rule `a_date_is_year_month_day`, an unknown centre with `no_such_node`, a node that is no grid centre with
                          `a_grid_is_centred_on_a_goal_or_milestone`: the same rules the web door gives.
    tool `read_settings`  no arguments; returns the stored settings the person can see on the page (`time_zone`, `day_start`, ...), and never a field whose name says secret, key or
                          token, nor any connection token or hash; `writes` False, the same hints, a title.
    The rate limit is the one of m-split (5 a second, a burst of 20; see test_connector_package.py): the story's "more than five a second" is that limit, so the sixth call in a
    second is not refused alone; the check here is the burst, as the m-split and fix-ai-1 tests have it, and its twin sends calls one after another.

Where the check line and the code disagree (the code is the fact): the node's check says "the sixth call in a second is refused". The limit is 5 a second WITH a burst of 20, pinned by two
passing test files; this file does not change it and pins the same thresholds on `read_day`.
"""

import concurrent.futures
import hashlib
import json
import time

import pytest
from support_connector_serve import (
    INIT,
    UNKNOWN_TOKEN,
    call_json,
    connect,
    live_app,
    make_store,
    open_session,
    raw_call,
    raw_post,
    refusal_in,
    revoke,
    rpc,
    run_client,
)
from support_record_and_patch import NOW_MON

from conftest import mod


class World:
    def __init__(self, store, live, token, connection_id, path):
        self.store, self.live, self.token, self.connection_id, self.path = store, live, token, connection_id, path


@pytest.fixture
def world(tmp_path):
    made = []

    def make(read_only=False, **app_kw):
        path = tmp_path / f"store-{len(made)}"
        store = make_store(path)
        token, connection_id = connect(store, read_only=read_only)
        live = live_app(store, **app_kw)
        made.append((live, store))
        return World(store, live, token, connection_id, path)

    yield make
    for live, store in reversed(made):
        live.stop()
        store.close()


def tools_of(w, token=None):
    return {t.name: t for t in run_client(w.live, token or w.token, lambda c: c.list_tools())}


def web_day(w):
    """The same day as the web door gives it (the page's own read), as the plain body."""
    return mod("ops.day").read_day(w.store, actor="person", via="web", now=NOW_MON)


def counts(w):
    events = w.store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    seq = w.store.query("MATCH (m:Meta) RETURN m.seq AS seq")[0]["seq"]
    return events, seq


# ---------------------------------------------------------------- the two tools are listed, read-only, with a title
@pytest.mark.parametrize("name", ["read_day", "read_settings"])
def test_the_read_tool_is_listed_with_its_hints_and_a_title(world, name):
    w = world()
    tools = tools_of(w)
    assert name in tools, sorted(tools)
    hints = tools[name].annotations.model_dump(by_alias=True, exclude_none=True)
    assert hints.get("readOnlyHint") is True and hints.get("openWorldHint") is False
    assert (tools[name].title or hints.get("title") or "").strip()


def test_a_read_only_connection_sees_both_read_tools_too(world):  # the twin: hiding writes must not hide reads
    w = world(read_only=True)
    names = sorted(tools_of(w))
    assert "read_day" in names and "read_settings" in names, names


def test_no_tool_takes_a_query_string_or_cypher_and_the_two_reads_are_not_writers(world):
    w = world()
    tools = tools_of(w)
    assert "read_day" in tools and "read_settings" in tools
    for name, tool in tools.items():
        arguments = set((tool.input_schema or {}).get("properties", {}))
        assert not arguments & {"query", "cypher", "statement", "sql", "q"}, (name, arguments)
    assert {"date", "centre"} <= set(tools["read_day"].input_schema["properties"])
    assert not set(tools["read_settings"].input_schema.get("properties", {}))


# ---------------------------------------------------------------- read_day: the 81 cells
def test_a_token_from_connect_ai_reads_the_81_cells_of_today(world):
    w = world()
    out = call_json(w.live, w.token, "read_day")
    assert len(out["cells"]) == 81, len(out["cells"])
    assert out["nodes"] and len(out["day"]) == 10, out.keys()
    assert "header" in out and "seq" in out


def test_the_cells_are_the_ones_the_page_reads_and_the_read_wrote_nothing(world):
    w = world()
    before = counts(w)
    out = call_json(w.live, w.token, "read_day", {"date": "2026-12-07"})  # the page's clock stands on this Monday
    web = web_day(w)
    assert out["cells"] == web["cells"], "the AI sees another grid than the page"
    assert [n["node_id"] for n in out["nodes"]] == [n["node_id"] for n in web["nodes"]]
    assert counts(w) == before, "a read changed the event count or the sequence"


def test_a_read_only_token_reads_the_day_the_same(world):  # the twin of the write refusals
    w = world(read_only=True)
    assert len(call_json(w.live, w.token, "read_day")["cells"]) == 81


def test_a_date_can_be_asked_for_and_a_bad_one_is_refused_in_the_one_error_shape(world):
    w = world()
    other = call_json(w.live, w.token, "read_day", {"date": "2026-12-08"})
    assert other["day"] == "2026-12-08" and len(other["cells"]) == 81

    async def bad(client):
        try:
            await client.call_tool("read_day", {"date": "tomorrow"})
        except Exception as exc:
            return exc
        return None

    exc = run_client(w.live, w.token, bad)
    assert exc is not None, "a bad date was accepted"
    assert refusal_in(exc)["rule"] == "a_date_is_year_month_day"


def test_a_centre_that_is_not_there_or_not_a_goal_or_milestone_is_refused_and_a_real_one_is_read(world):
    w = world()
    goal = next(n["node_id"] for n in web_day(w)["nodes"] if n["type"] == "goal" and n["node_id"] != "g-centre")
    ok = call_json(w.live, w.token, "read_day", {"date": "2026-12-07", "centre": goal})
    assert len(ok["cells"]) == 81

    async def refused(client, centre):
        try:
            await client.call_tool("read_day", {"centre": centre})
        except Exception as exc:
            return refusal_in(exc)["rule"]
        return None

    assert run_client(w.live, w.token, lambda c: refused(c, "n-does-not-exist")) == "no_such_node"
    step = next(n["node_id"] for n in web_day(w)["nodes"] if n["type"] == "step")
    assert run_client(w.live, w.token, lambda c: refused(c, step)) == "a_grid_is_centred_on_a_goal_or_milestone"


# ---------------------------------------------------------------- no, unknown or revoked token: refused (twin: the right one reads)
def test_no_token_an_unknown_token_and_a_revoked_one_are_refused_and_the_right_one_reads(world):
    w = world()
    assert len(call_json(w.live, w.token, "read_day")["cells"]) == 81  # the allowed twin first
    assert raw_post(w.live, INIT, None).status_code == 401
    unknown = raw_post(w.live, INIT, UNKNOWN_TOKEN)
    assert unknown.status_code == 401 and UNKNOWN_TOKEN not in unknown.text
    other, _ = connect(w.store, name="Second")
    revoke(w.store, w.connection_id)
    assert raw_post(w.live, INIT, w.token).status_code == 401, "a revoked token still opens the connector"
    assert len(call_json(w.live, other, "read_day")["cells"]) == 81  # revoking one leaves the other


def test_a_revocation_is_felt_on_the_next_call_of_a_connection_already_open(world):
    w = world()

    async def go(client):
        assert len((await client.call_tool("read_day", {})).structured_content["cells"]) == 81
        revoke(w.store, w.connection_id)
        with pytest.raises(Exception):  # noqa: B017
            await client.call_tool("read_day", {})
        with pytest.raises(Exception):  # noqa: B017
            await client.call_tool("read_settings", {})

    run_client(w.live, w.token, go)


# ---------------------------------------------------------------- only the hash is stored
def test_only_the_sha256_of_the_token_is_stored_and_the_token_is_nowhere_in_the_store(world):
    w = world()
    call_json(w.live, w.token, "read_day")
    call_json(w.live, w.token, "read_settings")
    rows = w.store.query("MATCH (c:Connection {id: $id}) RETURN properties(c) AS p", {"id": w.connection_id})
    assert rows and rows[0]["p"]["token_hash"] == hashlib.sha256(w.token.encode()).hexdigest()
    everything = json.dumps(w.store.query("MATCH (n) RETURN properties(n) AS p"), default=str)
    assert w.token not in everything and w.token.split("_", 1)[-1] not in everything
    for blob in (p.read_bytes() for p in sorted(w.path.rglob("*")) if p.is_file()):
        assert w.token.encode() not in blob, "the token itself is in a store file"


def test_the_token_and_its_hash_are_in_nothing_the_ai_reads(world):
    w = world()
    out = json.dumps([call_json(w.live, w.token, "read_day"), call_json(w.live, w.token, "read_settings")])
    assert w.token not in out and hashlib.sha256(w.token.encode()).hexdigest() not in out


# ---------------------------------------------------------------- read_settings: no secret, no connection token
def plant(w, **props):
    w.store.query("MATCH (s:Settings {key: 'settings'}) SET s += $p RETURN s.key AS k", {"p": props})


def test_read_settings_gives_the_settings_the_person_set_and_nothing_secret(world):
    w = world()
    plant(
        w,
        github_client_secret="DO-NOT-LEAK-secret-1",
        signing_key="DO-NOT-LEAK-key-2",
        access_token="DO-NOT-LEAK-token-3",
    )
    out = call_json(w.live, w.token, "read_settings")
    flat = json.dumps(out)
    assert "Europe/Paris" in flat and "04:00" in flat, out  # the twin: what the person set is shown
    assert "DO-NOT-LEAK" not in flat, "a secret reached the AI"
    assert w.token not in flat and hashlib.sha256(w.token.encode()).hexdigest() not in flat
    assert "token_hash" not in flat and "connections" not in {k.lower() for k in (out if isinstance(out, dict) else {})}


def test_read_settings_writes_nothing(world):
    w = world()
    before = counts(w)
    call_json(w.live, w.token, "read_settings")
    assert counts(w) == before


def test_the_privacy_switch_still_holds_through_the_new_tools(world):
    w = world()
    mod("ops.settings")  # the switch is the stored `ai_reads_why`; unset reads as on
    w.store.query("MATCH (s:Settings {key: 'settings'}) SET s.ai_reads_why = false RETURN s.key AS k")
    out = json.dumps(call_json(w.live, w.token, "read_day"))
    assert '"obstacle_plans":' not in out and '"purpose_' not in out


# ---------------------------------------------------------------- the rate limit, on read_day (thresholds as m-split pins them)
class _FrozenTime:
    """The limiter's own clock, held still: a loaded machine spreads 40 calls over seconds and the bucket refills 5 a second, so the count of refusals
    would depend on speed. With the clock frozen the burst is exactly the bucket: 20 allowed, the rest refused."""

    @staticmethod
    def monotonic():
        return 1000.0


def test_more_than_the_burst_of_read_day_calls_at_once_is_refused_and_the_rest_are_real_days(world, monkeypatch):
    from fastmcp.server.middleware import rate_limiting

    monkeypatch.setattr(rate_limiting, "time", _FrozenTime)
    w = world()
    session = open_session(w.live, w.token)

    def one(n):
        return rpc(raw_call(w.live, w.token, "read_day", 100 + n, session))

    with concurrent.futures.ThreadPoolExecutor(40) as pool:
        messages = list(pool.map(one, range(40)))
    refused = [m for m in messages if "error" in m and "rate limit" in json.dumps(m).lower()]
    allowed = [m for m in messages if "result" in m and not m["result"].get("isError")]
    # the limiter's clock is frozen, so the burst is exactly the bucket: 20 tokens, one already spent opening the session, so 19 allowed and 21 refused
    assert (len(allowed), len(refused)) == (19, 21), (len(allowed), len(refused), messages[:1])
    assert all(len(m["result"]["structuredContent"]["cells"]) == 81 for m in allowed)


def test_read_day_calls_one_after_another_are_not_limited(world):  # the twin
    w = world()
    session = open_session(w.live, w.token)
    for n in range(10):
        message = rpc(raw_call(w.live, w.token, "read_day", 200 + n, session))
        assert "result" in message and not message["result"].get("isError"), (n, message)
        time.sleep(0.02)
