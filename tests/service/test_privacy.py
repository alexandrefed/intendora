"""Step 5c5: when I switch it off, no AI or agent reads my why, my look back or my obstacle plans, in any read (Story 4.5; architecture AD-23, Appendix C B3, 7.5, 8.3). Written by the
tester; the builder never edits tests/.

Spec wording tested:
    AD-23: "one function in `intendora/view.py`, applied ... to every result while `ai_reads_why` is off": on the centre Goal drop "every `purpose_*`, `sentence_by_date`,
        `sentence_for_others`, `named_person`, `why_more`, `price`, `price_worth_it`, `look_back_json` and `obstacles_json`"; "In `read_history`: drop the same keys from every
        `before_json` and `after_json`"; "In `read_session_script`: drop the drafts of the private questions"; "the header's `obstacle_plans` never reach an AI".
    B3: "applied by the operations layer to every read result for a caller whose via is `ai:*` or whose actor is `agent:*`, while `ai_reads_why` is off ... whichever door the call came
        through. `obstacle_plans` never reaches those callers."  Node check: "a request bearing an AI connection token on /api is refused, never read as the person".
    Story 4.5: "a unique marker string planted in every private field and in a draft of every private question, and `ai_reads_why: false`, ... no output contains any marker"; "with
        `ai_reads_why: true`, `goal_chain` ... the purposes are at the top"; "`ai_reads_why: false` ... `save_draft` or `propose` on a private question ... refused with
        `this_answer_is_kept_from_ais`"; "`obstacle_plans` is never present"; "the web page reads the centre goal, then the person still sees everything".
    Section 8.2 `export_all`: person only (an agent's export is refused).

The markers are planted by support_privacy.py. Each read through the connector is one test per read tool, listed from the connector's own tools, so a new read tool is covered at once.
Where a check passes before the build it says "guard". "derived" marks the tester's own reading.
"""

import json

import pytest
from support_cli import loaded_path, run
from support_connector_serve import call_json, connect, live_app, refusal_in, run_client
from support_privacy import (
    DRAFT_MARKERS,
    FIELD_MARKERS,
    LOOK_BACK_MARKER,
    OBSTACLE_MARKERS,
    leaks,
    parts_with_drafts,
    plant,
    planted_store,
)
from support_record_and_patch import CLOCK_MON, ORIGIN, new_key
from support_setup_drafts_and_tools import set_setting

from conftest import mod

AGENT = {"Intendora-Agent": "helper"}
READ_TOOLS = sorted(t.name for t in mod("mcp").load_tools("intendora.mcp") if not t.writes)


class Planted:
    def __init__(self, store, live, token):
        self.store, self.live, self.token = store, live, token


@pytest.fixture
def planted(tmp_path):
    made = []

    def make(reads_why=False):
        store = planted_store(tmp_path / f"s{len(made)}", reads_why)
        token, _ = connect(store)
        live = live_app(store)
        made.append((live, store))
        return Planted(store, live, token)

    yield make
    for live, store in reversed(made):
        live.stop()
        store.close()


def argument_sets(w, tool):  # noqa: ARG001
    """Every way the test calls a read tool, built from the tool's own schema: a node id is the centre, a range is December, a part is each setup part."""
    props = (tool.inputSchema or {}).get("properties", {})
    required = set((tool.inputSchema or {}).get("required", []))
    calls = [{}] if not required else []
    base = {}
    for name in required:
        if name == "node_id":
            base[name] = "g-centre"
        elif name in ("from", "to"):
            base[name] = "2026-12-01" if name == "from" else "2026-12-31"
        else:
            pytest.fail(f"teach this test an argument for the required field '{name}' of {tool.name}")
    if required:
        calls.append(base)
    if "node_id" in props and "node_id" not in required:
        calls.append({"node_id": "g-centre"})
    if tool.name == "read_node" or tool.name == "goal_chain":
        calls.append({"node_id": "g-a"})
    if "status" in props:
        calls.append({"status": "all"})
    if "session" in props:
        calls += [{"session": part} for part in parts_with_drafts()]
    return calls


def everything_a_tool_says(w, name):
    tools = {t.name: t for t in run_client(w.live, w.token, lambda c: c.list_tools())}
    assert name in tools, f"{name} is not listed"
    out = []
    for arguments in argument_sets(w, tools[name]):
        try:
            out.append(json.dumps(call_json(w.live, w.token, name, arguments)))
        except Exception as exc:  # noqa: BLE001 - a refusal is text too; what it says must be free of markers as well
            out.append(str(exc))
    return "\n".join(out)


# ---------------------------------------------------------------- 1. the connector, every read tool, the switch off
@pytest.mark.parametrize("name", READ_TOOLS)
def test_a_connector_read_returns_no_marker_while_the_switch_is_off(planted, name):
    w = planted(reads_why=False)
    assert leaks(everything_a_tool_says(w, name)) == []


def test_the_read_tool_list_is_not_empty_and_holds_the_five_that_carry_the_why():
    """guard: the parametrised check above is only as wide as this list."""
    assert {"read_day", "read_node", "read_grid", "goal_chain", "read_history", "read_session_script"} <= set(
        READ_TOOLS
    ), READ_TOOLS


def test_the_person_reads_every_marker_the_ai_must_not(planted, client):
    """the must-match twin of 1 and 3: the page, as the person, sees each planted field, the look back, the event, the drafts and the obstacle plans."""
    w = planted(reads_why=False)
    page = client(w.store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    node = page.get("/api/node/g-centre").text
    wanted = [*FIELD_MARKERS.values(), LOOK_BACK_MARKER]
    assert all(m in node for m in wanted), [m for m in wanted if m not in node]
    script = " ".join(page.get(f"/api/setup/script?session={p}").text for p in parts_with_drafts())
    seen = [m for m in DRAFT_MARKERS.values() if m in script]
    assert len(seen) >= 3, f"the person must see several planted drafts for the twin to mean anything: {seen}"
    day = page.get("/api/day").json()["header"]["obstacle_plans"]
    assert {OBSTACLE_MARKERS[0], OBSTACLE_MARKERS[1]} <= {v for plan in day for v in plan.values()}, day


# ---------------------------------------------------------------- 6. the switch on: purposes and look back are read, the obstacle plans never
@pytest.mark.parametrize("name", ["read_node", "goal_chain"])
def test_with_the_switch_on_the_ai_reads_the_purposes_but_never_the_obstacle_plans(planted, name):
    w = planted(reads_why=True)
    text = everything_a_tool_says(w, name)
    assert FIELD_MARKERS["purpose_for_me_counted"] in text and FIELD_MARKERS["why_more"] in text, (
        f"{name} must carry the purposes while the switch is on"
    )
    assert leaks(text, OBSTACLE_MARKERS) == [], "the obstacle plans never reach an AI"


def test_with_the_switch_on_the_ai_reads_the_look_back_in_the_node(planted):
    w = planted(reads_why=True)
    assert LOOK_BACK_MARKER in everything_a_tool_says(w, "read_node")


@pytest.mark.parametrize("name", READ_TOOLS)
def test_with_the_switch_on_no_read_tool_still_carries_an_obstacle_plan(planted, name):
    w = planted(reads_why=True)
    assert leaks(everything_a_tool_says(w, name), OBSTACLE_MARKERS) == []


# ---------------------------------------------------------------- 5. save_draft on a private question
@pytest.mark.parametrize("question", ["2.1", "1.3a", "3.3", "7.1"])
def test_save_draft_on_a_private_question_is_refused_while_the_switch_is_off_and_a_plain_one_is_not(planted, question):
    """Story 4.5. The twin: question 1.1 is not private and takes the AI's save."""
    from support_setup_drafts_and_tools import SESSION_OF

    w = planted(reads_why=False)

    async def attempt(client, args):
        try:
            await client.call_tool("save_draft", args)
        except Exception as exc:  # noqa: BLE001
            return exc
        return None

    before = counts_of(w)
    exc = run_client(
        w.live,
        w.token,
        lambda c: attempt(c, {"session": SESSION_OF[question], "question": question, "value": "A new text."}),
    )
    assert exc is not None and refusal_in(exc)["rule"] == "this_answer_is_kept_from_ais", exc
    assert counts_of(w) == before
    ok = call_json(w.live, w.token, "save_draft", {"session": "centre", "question": "1.1", "value": "A text."})
    assert ok, "a question that is not private is saved"


def counts_of(w):
    return (
        w.store.query("MATCH (d:Draft) RETURN count(d) AS n")[0]["n"],
        w.store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"],
    )


# ---------------------------------------------------------------- 2. the command line with INTENDORA_AGENT
def test_the_command_line_as_an_agent_reads_no_marker_and_no_obstacle_plan(tmp_path, capsys, monkeypatch):
    """guard (the day read carries no private field today): `today --json` as the agent named in the environment."""
    path = loaded_path(tmp_path)
    store = mod("store").open_store(str(path))
    plant(store)
    set_setting(store, "ai_reads_why", False)
    store.close()
    monkeypatch.delenv("INTENDORA_URL", raising=False)
    monkeypatch.setenv("INTENDORA_AGENT", "helper")
    r = run(capsys, "today", "--store", path, "--json")
    assert r.code == 0, r.text
    assert leaks(r.text) == [], leaks(r.text)
    assert json.loads(r.out)["header"]["obstacle_plans"] == []


def test_the_command_line_export_is_refused_to_an_agent_and_holds_every_marker_for_the_person(
    tmp_path, capsys, monkeypatch
):
    """The agent's export writes nothing and says nothing private; the person's export is whole (the twin: the markers are really there)."""
    path = loaded_path(tmp_path)
    store = mod("store").open_store(str(path))
    plant(store)
    set_setting(store, "ai_reads_why", False)
    store.close()
    monkeypatch.delenv("INTENDORA_URL", raising=False)
    monkeypatch.delenv("INTENDORA_AGENT", raising=False)
    agent_dir, person_dir = tmp_path / "agent-exports", tmp_path / "person-exports"
    monkeypatch.setenv("INTENDORA_AGENT", "helper")
    refused = run(capsys, "export", "--store", path, "--out-dir", agent_dir)
    assert refused.code == 2 and leaks(refused.text) == [], refused.text
    assert not agent_dir.exists() or list(agent_dir.iterdir()) == []
    monkeypatch.delenv("INTENDORA_AGENT")
    assert run(capsys, "export", "--store", path, "--out-dir", person_dir, "--as-person").code == 0
    written = " ".join(p.read_text() for p in person_dir.iterdir())
    assert all(m in written for m in FIELD_MARKERS.values()) and OBSTACLE_MARKERS[0] in written


# ---------------------------------------------------------------- 3. the page door, called as an agent or as the person
def api_paths(app, parts):
    """Every GET path under /api the app serves (health excluded: a liveness probe), each with the parameters the tests can give it."""
    paths = []
    for route in app.routes:
        path = getattr(route, "path", "")
        methods = getattr(route, "methods", None) or ()
        if path.startswith("/api/") and "GET" in methods and path != "/api/health":
            filled = path.replace("{node_id}", "g-centre").replace("{operation}", "x")
            paths.append(filled)
    extra = [f"/api/setup/script?session={p}" for p in parts]
    return sorted({*paths, *extra, "/api/node/g-a", "/api/history?node_id=g-centre"})


@pytest.fixture
def page(planted, client):
    def make(reads_why=False):
        w = planted(reads_why)
        return w, client(w.store, allowed_origins=[ORIGIN], clock=CLOCK_MON)

    return make


def test_every_get_read_of_the_page_door_is_filtered_for_an_agent_and_whole_for_the_person(page):
    w, c = page(reads_why=False)
    paths = api_paths(c.app, parts_with_drafts())
    assert "/api/day" in paths and "/api/node/g-centre" in paths and "/api/export" in paths, paths
    leaked = {}
    for path in paths:
        text = c.get(path, headers=AGENT).text
        if leaks(text):
            leaked[path] = leaks(text)
    assert leaked == {}, f"an agent's read of the page door returned private text: {leaked}"
    assert FIELD_MARKERS["why_more"] in c.get("/api/node/g-centre").text, "the person sees it (twin)"


def test_the_agents_day_header_never_carries_the_obstacle_plans_whatever_the_switch(page):
    for reads_why in (False, True):
        w, c = page(reads_why)
        assert c.get("/api/day", headers=AGENT).json()["header"]["obstacle_plans"] == []
        person = c.get("/api/day").json()["header"]["obstacle_plans"]
        assert person and person[0]["when"] == OBSTACLE_MARKERS[0], "the person's page does carry them (twin)"


def test_with_the_switch_on_an_agent_reads_the_purposes_from_the_page_door_too(page):
    w, c = page(reads_why=True)
    assert FIELD_MARKERS["why_more"] in c.get("/api/node/g-centre", headers=AGENT).text
    assert leaks(c.get("/api/node/g-centre", headers=AGENT).text, OBSTACLE_MARKERS) == []


def test_an_operation_called_as_an_agent_on_the_page_door_returns_no_marker(page):
    """The read-like operations: opening a setup part returns its position and what is drafted. As an agent: filtered."""
    w, c = page(reads_why=False)
    leaked = {}
    for part in parts_with_drafts():
        r = c.post("/api/ops/open_session", json={"session": part, "idempotency_key": new_key()}, headers=AGENT)
        if leaks(r.text):
            leaked[part] = leaks(r.text)
    assert leaked == {}, leaked


# ---------------------------------------------------------------- 4. an AI token on the page door is refused, never read as the person
def test_an_ai_connection_token_on_any_api_read_is_refused_with_403_and_the_same_read_without_it_is_answered(page):
    w, c = page(reads_why=False)
    paths = api_paths(c.app, parts_with_drafts())
    bearer = {"Authorization": f"Bearer {w.token}"}
    answered_as_person = {}
    for path in paths:
        r = c.get(path, headers=bearer)
        if r.status_code != 403 or leaks(r.text) or w.token in r.text:
            answered_as_person[path] = (r.status_code, leaks(r.text))
    assert answered_as_person == {}, f"an AI token was read as the person (or its refusal leaked): {answered_as_person}"
    assert c.get("/api/day").status_code == 200  # the twin: the person, no token


def test_an_ai_connection_token_on_a_write_is_refused_and_nothing_is_written(page):
    w, c = page(reads_why=False)
    body = {"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()}
    before = counts_of(w)
    r = c.post("/api/ops/record_event", json=body, headers={"Origin": ORIGIN, "Authorization": f"Bearer {w.token}"})
    assert r.status_code == 403 and w.token not in r.text, (r.status_code, r.text)
    assert counts_of(w) == before
    ok = c.post("/api/ops/record_event", json={**body, "idempotency_key": new_key()}, headers={"Origin": ORIGIN})
    assert ok.status_code == 200, ok.text  # the twin: the person's own tap
