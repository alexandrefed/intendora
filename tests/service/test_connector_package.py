"""Slice m-split: the connector as a package. FastMCP at `/mcp` in the same app, private tokens, each tool family in its own file, every
result through one AI privacy filter, the rate limit, and the first tool (`read_method_guide`). Written by the tester; the builder never
edits tests/.

Pins acceptance checks 18 (the guide's body word for word), 21 (the rate limit), 74 (obstacle plans never in what an AI reads), the
filter half of 71 (no private field while the switch is off) and the private-token half of 7 (no, unknown or revoked token refused, a
revocation felt on the next call), plus the door every route passes since r-split (device list, host check, the caller) and the
privacy of the token itself.

Names the builder must implement (plan section 3 and the m-split brief; "derived" marks the tester's reading where the brief is silent):

    intendora.mcp.Tool(name, run, title, writes, annotations=None)         run(store, caller, **arguments) -> dict;
                                                                           caller = {"connection", "actor", "via"}
    intendora.mcp.build_mcp(store, *, auth, tools_package="intendora.mcp", now=None) -> FastMCP
        loads every module of `tools_package` except `__init__`, `auth` and names that start with an underscore, in file-name order;
        a tool name declared twice refuses the build with rule `a_tool_is_declared_once`, the text naming both files;
        `instructions` = `content.connector_text()`; the rate limit is 5 a second with a burst of 20; a list-tools middleware hides every
        `writes=True` tool from a read-only connection
    the one wrapper: resolves the caller from the access token (`actor` `agent:<slug>`, `via` `ai:<connection id>`), runs the tool on a
        worker thread, passes the result through `view.ai_filter` (reading `Settings.ai_reads_why`, unset meaning on, derived from 5a),
        and turns a refusal into `ToolError(json.dumps(error_body(exc)))`
    intendora.mcp.auth.IntendoraTokens(store).verify_token(token) -> AccessToken(token, client_id=<connection id>, scopes=[],
        claims={"intendora_connection": <connection id>}) or None; intendora.mcp.auth.build_auth(store) returns an IntendoraTokens
    intendora.mcp.guide_tools: tool `read_method_guide` (writes False; readOnlyHint true, openWorldHint false, title
        "Read the Intendora method guide") returning {"guide": <guide.md after its frontmatter's closing --- line>}
    intendora.web.app.create_app(...) mounts the connector at `/mcp` (the route itself, no redirect) and enters its lifespan inside the
        app's own, after the day roll; every existing middleware wraps `/mcp` too; FastMCP's own host protection is off

Where the plan and the code disagree (the code is the fact), and what each test does about it:
  * The plan asks for "at least 20" of 40 calls sent at once to succeed. With a burst of 20, the `initialize` and `initialized` requests
    of the same session already take two tokens, so at most 19 can succeed. The test asks for at least 15 successes and at least 10
    refusals, and its twin sends ten calls one after another and needs all ten.
  * The plan's `method-guide-v1.md` (the planning copy) is the older text; the app ships `content/guide.md` 1.1. The test compares with
    the packaged file read by path.
"""

import asyncio
import concurrent.futures
import json
import re
import time

import httpx2 as httpx
import pytest
from support_connector_serve import (
    GUIDE_TITLE,
    INIT,
    UNKNOWN_TOKEN,
    Captured,
    call_json,
    call_text,
    connect,
    forget_copies,
    guide_body,
    live_app,
    make_store,
    open_session,
    raw_call,
    raw_post,
    refusal_in,
    revoke,
    rpc,
    run_client,
    serve_copy,
    text_of,
    tool_module,
    tool_names,
)

from conftest import mod

RO_RULE = "this_connection_is_read_only"
READ_ONLY_TEXT = "This AI may read but not write, so nothing was saved. Open your Intendora app, Settings, Connected AIs, to let it write."
PLANT = {
    "centre": {"purpose_for_me_counted": "MARKER-1", "title": "T"},
    "drafts": [{"question": "2.1", "value": "MARKER-2"}, {"question": "4.3", "value": "kept"}],
    "header": {"obstacle_plans": ["MARKER-3"]},
}


class World:
    def __init__(self, store, live, token, connection_id):
        self.store, self.live, self.token, self.connection_id = store, live, token, connection_id


@pytest.fixture
def world(tmp_path):
    """`make(...)` -> World: a store, one private-token connection and a live server. `files` is the copy mode (a copy of the connector
    package plus those modules, served on its own); without `files` the real `create_app` is served."""
    made = []

    def make(reads_why=None, files=None, read_only=False, **app_kw):
        store = make_store(tmp_path / f"store-{len(made)}", reads_why)
        token, connection_id = connect(store, read_only=read_only)
        if files is not None:
            live, _ = serve_copy(store, tmp_path, files)
        else:
            live = live_app(store, **app_kw)
        made.append((live, store))
        return World(store, live, token, connection_id)

    yield make
    for live, store in reversed(made):
        live.stop()
        store.close()
    forget_copies()


# ---------------------------------------------------------------- the package's names
def test_the_package_has_the_names_the_plan_gives():
    built = mod("mcp")
    auth = mod("mcp.auth")
    for name in ("Tool", "build_mcp"):
        assert hasattr(built, name), name
    for name in ("IntendoraTokens", "build_auth"):
        assert hasattr(auth, name), name
    one = built.Tool(name="x", run=lambda store, caller: {}, title="X", writes=False)  # noqa: ARG005
    assert one.name == "x" and one.title == "X" and one.writes is False and one.annotations is None


# ---------------------------------------------------------------- the first tool (check 18)
def test_the_first_tool_is_listed_with_its_hints_and_title(world):
    w = world()
    tools = {t.name: t for t in run_client(w.live, w.token, lambda c: c.list_tools())}
    assert "read_method_guide" in tools, sorted(tools)
    tool = tools["read_method_guide"]
    hints = tool.annotations.model_dump(by_alias=True, exclude_none=True)
    assert hints.get("readOnlyHint") is True and hints.get("openWorldHint") is False
    assert GUIDE_TITLE in (tool.title, hints.get("title"))


def test_the_guide_comes_back_word_for_word_without_its_frontmatter(world):  # check 18
    w = world()
    guide = call_json(w.live, w.token, "read_method_guide")["guide"]
    body = guide_body()
    assert len(body) > 1000
    assert guide.strip() == body.strip()
    assert not re.search(r"^title:", guide, re.M) and "served_by:" not in guide and not guide.lstrip().startswith("---")
    assert guide.lstrip().startswith("# The Intendora method guide")


def test_a_read_only_connection_reads_the_guide_too(world):  # the twin of hiding writes from it
    w = world(read_only=True)
    assert call_json(w.live, w.token, "read_method_guide")["guide"].strip() == guide_body().strip()


def test_the_servers_instructions_are_the_connectors_file(world):
    w = world()
    given = run_client(w.live, w.token, lambda c: _instructions(c))
    expected = mod("content").connector_text()
    assert expected.strip() and given == expected


async def _instructions(client):
    await client.list_tools()
    return client.instructions


# ---------------------------------------------------------------- the token (check 7, the private half)
@pytest.mark.parametrize("method", ["POST", "GET"])
def test_no_token_is_refused_at_the_connector_with_a_challenge(world, method):
    w = world()
    with httpx.Client(base_url=w.live.url, follow_redirects=False) as client:
        r = client.request(
            method,
            "/mcp",
            json=INIT if method == "POST" else None,
            headers={"Accept": "text/event-stream, application/json"},
        )
    assert r.status_code == 401, (r.status_code, r.text[:200])  # not a redirect, not a 404
    assert r.headers.get("www-authenticate", "").lower().startswith("bearer")


def test_an_unknown_token_is_refused_and_a_known_one_is_admitted(world):
    w = world()
    refused = raw_post(w.live, INIT, UNKNOWN_TOKEN)
    assert refused.status_code == 401 and "www-authenticate" in refused.headers
    assert UNKNOWN_TOKEN not in refused.text and UNKNOWN_TOKEN not in str(dict(refused.headers))
    admitted = raw_post(w.live, INIT, w.token)
    assert admitted.status_code == 200 and rpc(admitted)["result"]["serverInfo"]["name"]


def test_a_revoked_token_is_refused_on_the_next_call(world):
    w = world()
    other_token, _ = connect(w.store, name="Second")

    async def go(client):
        first = text_of(await client.call_tool("read_method_guide", {}))
        assert "The Intendora method guide" in first
        revoke(w.store, w.connection_id)
        with pytest.raises(Exception):  # noqa: B017
            await client.call_tool("read_method_guide", {})

    run_client(w.live, w.token, go)
    assert raw_post(w.live, INIT, w.token).status_code == 401  # a fresh connection with it is refused too
    assert raw_post(w.live, INIT, other_token).status_code == 200  # the twin: revoking one leaves the other


def test_a_read_only_token_is_admitted_and_sees_no_writing_tool(world):
    w = world(read_only=True)
    assert raw_post(w.live, INIT, w.token).status_code == 200
    assert "read_method_guide" in tool_names(w.live, w.token)


def test_the_token_checker_answers_as_the_plan_says(tmp_path):
    store = make_store(tmp_path / "s")
    try:
        token, cid = connect(store)
        checker = mod("mcp.auth").build_auth(store)
        assert isinstance(checker, mod("mcp.auth").IntendoraTokens)
        got = asyncio.run(checker.verify_token(token))
        assert got is not None and got.token == token and got.client_id == cid
        assert list(got.scopes) == [] and got.claims == {"intendora_connection": cid}
        assert asyncio.run(checker.verify_token(UNKNOWN_TOKEN)) is None
        assert asyncio.run(checker.verify_token("")) is None
        revoke(store, cid)
        assert asyncio.run(checker.verify_token(token)) is None
    finally:
        store.close()


# ---------------------------------------------------------------- the one filter (checks 71 and 74)
@pytest.mark.parametrize("reads_why", [False, True, None], ids=["off", "on", "unset"])
def test_a_tool_in_a_new_module_cannot_return_a_field_the_filter_forbids(world, reads_why):
    w = world(reads_why=reads_why, files={"plant_a.py": tool_module(("plant", PLANT, False))})
    assert "plant" in tool_names(w.live, w.token)
    text = call_text(w.live, w.token, "plant")
    got = json.loads(text)
    assert got["centre"]["title"] == "T" and {"question": "4.3", "value": "kept"} in got["drafts"]
    assert "MARKER-3" not in text and "obstacle_plans" not in text  # check 74, with the switch on or off
    if reads_why is False:
        assert "MARKER-" not in text, text
        assert got["drafts"] == [{"question": "4.3", "value": "kept"}] and "purpose_for_me_counted" not in got["centre"]
    else:  # the twin: with the switch on (or unset) the person's own words are shown
        assert "MARKER-1" in text and "MARKER-2" in text


def test_every_module_goes_through_the_same_filter_and_the_page_keeps_the_switch_the_person_set(world):
    other = {
        "deep": [[{"price": "MARKER-4", "obstacle_plans": ["MARKER-5"], "fine": "ok"}]],
        "named_person": "MARKER-6",
    }
    w = world(
        reads_why=False,
        files={
            "plant_a.py": tool_module(("plant", PLANT, False)),
            "plant_b.py": tool_module(("plant_b", other, False)),
        },
    )
    assert {"plant", "plant_b"} <= set(tool_names(w.live, w.token))
    text = call_text(w.live, w.token, "plant_b")
    assert "MARKER-" not in text and json.loads(text) == {"deep": [[{"fine": "ok"}]]}
    from support_connector_serve import set_ai_reads_why

    set_ai_reads_why(w.store, True)  # the switch is read on every call, not once at the start
    text = call_text(w.live, w.token, "plant_b")
    assert "MARKER-4" in text and "MARKER-6" in text and "MARKER-5" not in text


# ---------------------------------------------------------------- how tools are loaded
def test_a_tool_name_declared_in_two_modules_refuses_the_build_naming_both_files(world):
    two = {"aa_one.py": tool_module(("same", {}, False)), "bb_two.py": tool_module(("same", {}, False))}
    with pytest.raises(Exception) as caught:
        world(files=two)
    said = " ".join([repr(caught.value), str(caught.value), str(getattr(caught.value, "rule", ""))])
    assert "a_tool_is_declared_once" in said and "aa_one" in said and "bb_two" in said, said


def test_distinct_names_in_two_modules_both_load_and_an_underscore_module_does_not(world):
    files = {
        "aa_one.py": tool_module(("first", {"n": 1}, False)),
        "bb_two.py": tool_module(("second", {"n": 2}, False)),
        "_off.py": tool_module(
            ("read_method_guide", {}, False), ("off_only", {}, False)
        ),  # loaded, it would be a duplicate
    }
    w = world(files=files)
    names = tool_names(w.live, w.token)
    assert {"first", "second", "read_method_guide"} <= set(names) and "off_only" not in names
    assert call_json(w.live, w.token, "second") == {"n": 2}


# ---------------------------------------------------------------- who calls, and the writer check
def test_the_tool_is_given_the_caller_the_token_names_and_never_the_token(world):
    w = world(files={"who.py": tool_module(("who", "CALLER", False))})
    text = call_text(w.live, w.token, "who")
    assert w.token not in text
    assert json.loads(text)["caller"] == {
        "connection": w.connection_id,
        "actor": "agent:walker",
        "via": f"ai:{w.connection_id}",
    }


def test_a_writing_tool_is_listed_to_a_read_only_connection_and_refused_if_called(world):  # GR31: it was hidden
    files = {"wr.py": tool_module(("wr", {"did": "it"}, True), ("rd", {"did": "read"}, False))}
    ro = world(files=files, read_only=True)
    assert "wr" in tool_names(ro.live, ro.token) and "rd" in tool_names(ro.live, ro.token)  # GR31: every tool, always

    async def go(client):
        try:
            await client.call_tool("wr", {})
        except Exception as exc:
            return exc
        return None

    exc = run_client(ro.live, ro.token, go)
    assert exc is not None, "a read-only connection wrote"
    error = refusal_in(exc)
    assert error["rule"] == RO_RULE and error["message"] == READ_ONLY_TEXT and error["code"] == "refused"
    assert ro.token not in str(exc)
    assert ro.store.query("MATCH (c:Connection {id: $id}) RETURN c.last_write_at AS t", {"id": ro.connection_id})[0][
        "t"
    ] in (None, "")


def test_a_writing_connection_sees_and_runs_the_writing_tool(world):  # the twin of the refusal above
    w = world(files={"wr.py": tool_module(("wr", {"did": "it"}, True))})
    assert "wr" in tool_names(w.live, w.token)
    assert call_json(w.live, w.token, "wr") == {"did": "it"}
    stamp = w.store.query("MATCH (c:Connection {id: $id}) RETURN c.last_write_at AS t", {"id": w.connection_id})[0]["t"]
    assert stamp, "the write was not recorded on the connection"


# ---------------------------------------------------------------- the token is never in a result, a log line or an error
def test_the_token_never_appears_in_a_result_a_log_line_or_an_error(world, capfd):
    files = {"who.py": tool_module(("who", "CALLER", False), ("wr", {"did": "it"}, True))}
    ro = world(files=files, read_only=True)
    rw_token, _ = connect(ro.store, name="Writer")
    seen = []
    logs = Captured()
    logs.start()
    try:
        import logging

        logging.getLogger("fastmcp").warning("control-line-DO-NOT-LEAK")  # proves the capture can see a line
        seen.append(call_text(ro.live, ro.token, "who"))
        seen.append(call_text(ro.live, ro.token, "read_method_guide"))
        seen.append(call_text(ro.live, rw_token, "wr"))

        async def refused(client):
            try:
                await client.call_tool("wr", {})
            except Exception as exc:
                return str(exc)
            return ""

        seen.append(run_client(ro.live, ro.token, refused))
        bad = raw_post(ro.live, INIT, UNKNOWN_TOKEN)
        seen.append(bad.text + str(dict(bad.headers)))
        revoke(ro.store, ro.connection_id)
        gone = raw_post(ro.live, INIT, ro.token)
        seen.append(gone.text + str(dict(gone.headers)))
    finally:
        logs.stop()
    out, err = capfd.readouterr()
    everything = "\n".join([*seen, logs.text(), out, err])
    assert "control-line-DO-NOT-LEAK" in logs.text()
    assert seen[3], "the refusal was not seen"
    for secret in (ro.token, rw_token, UNKNOWN_TOKEN):
        assert secret not in everything
        assert secret[4:] not in everything  # nor the part after the prefix


# ---------------------------------------------------------------- the same door as every route
def test_the_connector_passes_the_device_list_before_it_looks_at_the_token(world):
    w = world(person_devices=("fd7a:115c:a1e0::10",))
    listed, other = {"X-Forwarded-For": "fd7a:115c:a1e0::10"}, {"X-Forwarded-For": "100.64.0.9"}
    assert raw_post(w.live, INIT, w.token, listed).status_code == 200  # must allow: a listed device with its token
    assert "read_method_guide" in tool_names(w.live, w.token, listed)
    for token in (w.token, None, UNKNOWN_TOKEN):  # must refuse: any other device, whatever the token says
        r = raw_post(w.live, INIT, token, other)
        assert r.status_code == 403 and r.json()["error"]["rule"] == "this_device_cannot_open_this_grid", (
            token,
            r.status_code,
        )
    assert (
        raw_post(w.live, INIT, None, listed).status_code == 401
    )  # a listed device without a token is the token's to refuse


def test_the_connector_answers_only_the_hosts_served_and_checks_the_host_first(world):
    w = world(allowed_hosts=["connector.example.org"])
    served = raw_post(w.live, INIT, w.token, {"Host": "connector.example.org"})
    assert served.status_code == 200, (served.status_code, served.text[:200])  # FastMCP's own host check is off
    for token in (w.token, None):
        r = raw_post(w.live, INIT, token, {"Host": "evil.example"})
        assert r.status_code == 421 and r.json()["error"]["rule"] == "this_host_is_not_served"


def test_the_connector_paths_leave_the_write_door_to_the_token_and_other_writes_still_name_theirs(world):
    w = world()
    bare = raw_post(w.live, {"x": 1}, None, {"Content-Type": "application/json"}, path="/api/ops/record_event")
    assert bare.status_code == 403 and bare.json()["error"]["rule"] == "a_write_names_its_door"  # must refuse
    assert (
        raw_post(w.live, INIT, w.token).status_code == 200
    )  # a POST with no Origin and no Intendora-* header, admitted by its token


def test_the_page_the_day_and_the_health_read_answer_beside_the_connector(world):
    w = world()
    assert raw_post(w.live, INIT, w.token).status_code == 200  # the connector's own lifespan is running
    with httpx.Client(base_url=w.live.url) as client:
        day = client.get("/api/day")
        health = client.get("/api/health")
        home = client.get("/")
        missing = client.get("/api/nothing_here")
    assert day.status_code == 200 and day.json()["ok"] is True and day.json()["cells"]
    assert health.status_code == 200 and health.json()["ok"] is True and "seq" in health.json()
    assert home.status_code == 200 and "text/html" in home.headers["content-type"]
    assert missing.status_code == 404 and missing.json()["error"]["rule"] == "no_such_route"


# ---------------------------------------------------------------- the rate limit (check 21)
class ControlledClock:
    """The limiter's time source, held by the test: the bucket (20, refilling 5 a second) sees time pass only when `advance` says so, so
    "at once" does not depend on how fast the machine is. The limiter reads `time.monotonic` in fastmcp's rate_limiting module; only that
    module is given this clock, nothing else in the process."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def bucket_clock(monkeypatch):
    from fastmcp.server.middleware import rate_limiting

    clock = ControlledClock()
    monkeypatch.setattr(rate_limiting, "time", clock)
    return clock


def _burst(w, session, count, first_id):
    def one(n):
        r = raw_call(w.live, w.token, "read_method_guide", first_id + n, session)
        return r.status_code, rpc(r)

    with concurrent.futures.ThreadPoolExecutor(count) as pool:
        outcomes = list(pool.map(one, range(count)))
    refused = [m for s, m in outcomes if "error" in m and "rate limit" in json.dumps(m).lower()]
    allowed = [m for s, m in outcomes if "result" in m and not m["result"].get("isError")]
    assert len(refused) + len(allowed) == count, outcomes
    assert all("The Intendora method guide" in json.dumps(m) for m in allowed)  # a success is a real answer
    return len(allowed), len(refused)


def test_more_than_the_burst_at_once_is_refused_and_the_rest_succeed(world, bucket_clock):
    w = world()
    session = open_session(w.live, w.token)
    bucket_clock.advance(
        10
    )  # opening the session spent a token or two: let the bucket be full, as it is for a person who has been idle
    assert _burst(w, session, 40, 100) == (
        20,
        20,
    )  # the clock is stopped: exactly the burst gets in, the other 20 are refused


def test_after_one_second_of_the_clock_five_more_calls_succeed(
    world, bucket_clock
):  # the twin: the bucket refills at 5 a second
    w = world()
    session = open_session(w.live, w.token)
    bucket_clock.advance(10)
    assert _burst(w, session, 40, 100) == (20, 20)
    assert _burst(w, session, 10, 200) == (0, 10)  # no time has passed: still refused
    bucket_clock.advance(1.0)
    assert _burst(w, session, 10, 300) == (5, 5)  # one second: five more


def test_calls_one_after_another_are_not_limited(world):  # the twin
    w = world()
    session = open_session(w.live, w.token)
    for n in range(10):
        message = rpc(raw_call(w.live, w.token, "read_method_guide", 200 + n, session))
        assert "result" in message and not message["result"].get("isError"), (n, message)
        time.sleep(0.02)
