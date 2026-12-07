"""Obstacle plans as nodes (ADR 0008): checks written before the build, as the person and the AI see them.

Today a plan is one entry of the centre Goal's `obstacles_json` text. The decision is one `Obstacle` node per plan, `(:Obstacle {id, when_words,
i_will_words, position})-[:OBSTACLE_OF]->(:Goal)`, written by Keep and read by the person's page and no one else.

Three groups:
  * keep: a plan kept in the setup is an Obstacle node, linked to its goal, with the person's words exactly;
  * the AI never reads one: the connector's read tools, the page door called as an agent, the day header, the command line as an agent, the paste prompt;
    each test first checks the twin (the person's page does show the planted plan, which fails until the build reads nodes), then that no AI path carries the words;
  * the migration: a store at schema 3 with `obstacles_json` is moved to 4 with the same words, once, a damaged text skipped with a log line, a backup first.
"""

import json
import logging

import pytest
from support_cli import loaded_path, run
from support_connector_serve import call_json, connect, live_app, run_client
from support_record_and_patch import CLOCK_MON, ORIGIN, new_key
from support_setup import Sitting
from support_store import loaded_store, set_setting
from test_startup_backup import make_store, serve

from conftest import mod

WHEN, WILL = "MKON-when-x72", "MKON-iwill-x72"
MARKERS = [WHEN, WILL]
AGENT = {"Intendora-Agent": "helper"}
READ_TOOLS = sorted(t.name for t in mod("mcp").load_tools("intendora.mcp") if not t.writes)


def plant_nodes(store, goal="g-centre", plans=((WHEN, WILL),)):
    """The plans as the build stores them. Raw Cypher, so the person's side of the twin is what fails until the build reads them."""
    for position, (when, will) in enumerate(plans, 1):
        done = store.query(
            "MATCH (g:Goal {id: $goal}) CREATE (o:Obstacle {id: $id, when_words: $w, i_will_words: $i, position: $p})-[:OBSTACLE_OF]->(g) RETURN o.id AS id",
            {"goal": goal, "id": f"o-mkon-{position}", "w": when, "i": will, "p": position},
        )
        assert len(done) == 1


def obstacle_nodes(store, goal="g-centre"):
    rows = store.query(
        "MATCH (o:Obstacle)-[:OBSTACLE_OF]->(g:Goal {id: $goal}) RETURN o.when_words AS w, o.i_will_words AS i ORDER BY o.position",
        {"goal": goal},
    )
    return [(r["w"], r["i"]) for r in rows]


def leaks(text):
    return [m for m in MARKERS if m in text]


@pytest.fixture
def world(tmp_path, client):
    made = []

    def make(reads_why):
        store = loaded_store(tmp_path / f"s{len(made)}")
        plant_nodes(store)
        set_setting(store, "ai_reads_why", reads_why)
        token, _ = connect(store)
        live = live_app(store)
        made.append((live, store))
        return store, live, token, client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)

    yield make
    for live, store in reversed(made):
        live.stop()
        store.close()


def read_once(live, token, name, arguments):
    """One read on its own fresh connection, well inside the connector's per-connection rate limit (burst 20); a refusal is text too, and its
    words are scanned. A rate-limit refusal here is a finding, never waited out."""
    try:
        return json.dumps(call_json(live, token, name, arguments))
    except Exception as exc:
        assert "rate limit" not in str(exc).lower(), (
            f"{name}: two reads on a fresh connection must never meet the rate limit"
        )
        return str(exc)


def person_sees_the_plan(page):
    plans = page.get("/api/day").json()["header"]["obstacle_plans"]
    assert {WHEN, WILL} <= {v for plan in plans for v in plan.values()}, (
        f"the person's day header must show the plan: {plans}"
    )


# ---------------------------------------------------------------- keep: a kept plan is a node
SAID = [
    ("I get home late and tired", "cook the two-pan supper from the card on the fridge"),
    ("the fridge is empty", "make eggs and toast and count it as cooked"),
    ("a guest cancels", "keep the table laid and eat on my own"),
]


def said_plans():
    return list(SAID)


def save_plans(sitting, plans=SAID):
    """The person's three plans, saved as the centre goal's `obstacles` through the AI's `save`."""
    return sitting._save(
        {"id": sitting.ids["centre"], "fields": {"obstacles": [{"when": w, "i_will": i} for w, i in plans]}}
    )


def kept_plans(path):
    sitting = Sitting(path)
    sitting.through("centre")
    save_plans(sitting)
    return sitting


def test_the_setup_keeps_the_three_plans_in_one_form_or_the_other(tmp_path):
    """guard: the setup of this test works today and after the build; it says where the plans are, whichever form holds them."""
    sitting = kept_plans(tmp_path / "kept")
    store = sitting.store
    try:
        held = obstacle_nodes(store, store.query("MATCH (g:Goal) WHERE g.role = 'centre' RETURN g.id AS id")[0]["id"])
        if not held:
            text = store.query("MATCH (g:Goal) WHERE g.obstacles_json IS NOT NULL RETURN g.obstacles_json AS j")[0]["j"]
            held = [(p["when"], p["i_will"]) for p in json.loads(text)]
        assert held == said_plans() and len(held) == 3
    finally:
        sitting.close()


def test_a_plan_kept_in_the_setup_is_an_obstacle_node_with_the_persons_words_exactly(tmp_path):
    sitting = kept_plans(tmp_path / "kept")
    store = sitting.store
    try:
        centre = store.query("MATCH (g:Goal) WHERE g.role = 'centre' RETURN g.id AS id")[0]["id"]
        assert obstacle_nodes(store, centre) == said_plans()
        assert store.query("MATCH (g:Goal {id: $id}) RETURN g.obstacles_json AS j", {"id": centre})[0]["j"] is None
        save_plans(sitting)  # the same plans said again: no word changes and no plan appears twice
        assert obstacle_nodes(store, centre) == said_plans()
    finally:
        sitting.close()


def test_an_obstacle_is_no_square_and_no_grid_node(world):
    store, _live, _token, page = world(False)
    person_sees_the_plan(page)
    squares = page.get("/api/grid").text
    assert leaks(squares) == []
    assert store.query("MATCH (n:Node:Obstacle) RETURN count(n) AS n")[0]["n"] == 0


# ---------------------------------------------------------------- the AI never reads one
@pytest.mark.parametrize("reads_why", [False, True])
def test_no_connector_read_tool_returns_an_obstacle_plan(world, reads_why):
    store, live, token, page = world(reads_why)
    person_sees_the_plan(page)
    said = {}
    tools = {t.name: t for t in run_client(live, token, lambda c: c.list_tools())}
    for name in READ_TOOLS:
        props = (tools[name].inputSchema or {}).get("properties", {})
        calls = [{}]
        if "node_id" in props:
            calls = [{"node_id": "g-centre"}, {"node_id": "g-a"}]
        for arguments in calls:
            said[(name, json.dumps(arguments))] = read_once(
                live, connect(store, name=f"Reader {len(said)}")[0], name, arguments
            )  # a fresh connection per read: the rate limit is per connection
    assert {k: leaks(v) for k, v in said.items() if leaks(v)} == {}


@pytest.mark.parametrize("reads_why", [False, True])
def test_the_page_door_called_as_an_agent_returns_no_obstacle_plan(world, reads_why):
    store, _live, _token, page = world(reads_why)
    person_sees_the_plan(page)
    paths = [
        "/api/day",
        "/api/node/g-centre",
        "/api/grid",
        "/api/grid/g-centre",
        "/api/history?node_id=g-centre",
        "/api/graph",
        "/api/audits",
    ]
    found = {p: leaks(page.get(p, headers=AGENT).text) for p in paths}
    assert {p: m for p, m in found.items() if m} == {}
    assert page.get("/api/day", headers=AGENT).json()["header"]["obstacle_plans"] == []


def test_the_command_line_as_an_agent_returns_no_obstacle_plan(tmp_path, capsys, monkeypatch):
    """guard, not marked: the person on the command line reads no plan either (the web reader only), so there is no twin to fail on today.
    It holds before the build and must hold after it, with the plan planted as nodes."""
    path = loaded_path(tmp_path)
    store = mod("store").open_store(str(path))
    plant_nodes(store)
    set_setting(store, "ai_reads_why", False)
    assert obstacle_nodes(store) == [(WHEN, WILL)]
    store.close()
    monkeypatch.delenv("INTENDORA_URL", raising=False)
    monkeypatch.setenv("INTENDORA_AGENT", "helper")
    agent = run(capsys, "today", "--store", path, "--json")
    assert agent.code == 0 and leaks(agent.text) == [] and json.loads(agent.out)["header"]["obstacle_plans"] == []


def test_the_paste_prompt_is_the_persons_alone_and_never_carries_an_obstacle_plan(world):
    store, _live, _token, page = world(False)
    person_sees_the_plan(page)
    body = {"idempotency_key": new_key()}
    as_agent = page.post("/api/ops/read_paste_prompt", json=body, headers={**AGENT, "Origin": ORIGIN})
    assert as_agent.status_code != 200 and leaks(as_agent.text) == []
    as_person = page.post(
        "/api/ops/read_paste_prompt", json={**body, "idempotency_key": new_key()}, headers={"Origin": ORIGIN}
    )
    assert as_person.status_code == 200 and leaks(as_person.text) == [], (
        "the prompt lists drafts, never a kept Obstacle node"
    )


# ---------------------------------------------------------------- the migration, schema 3 to 4
def store_at_3(tmp_path, demo, plans, name="store"):
    path = make_store(tmp_path / name, demo, version=3)
    s = mod("store").open_store(str(path))
    try:
        s.query(
            "MATCH (o:Obstacle) DETACH DELETE o"
        )  # a store at schema 3 holds the plans as text only; the demo loaded now makes nodes
        s.query(
            "MATCH (g:Goal) WHERE g.role = 'centre' SET g.obstacles_json = $j",
            {"j": plans if isinstance(plans, str) else json.dumps(plans)},
        )
    finally:
        s.close()
    return path


def centre_of(store):
    return store.query("MATCH (g:Goal) WHERE g.role = 'centre' RETURN g.id AS id")[0]["id"]


PLANS = [{"when": WHEN, "i_will": WILL}, {"when": "MKON-when-2", "i_will": "MKON-iwill-2"}]


@pytest.fixture
def listening(monkeypatch):
    monkeypatch.setattr(mod("web.app").uvicorn, "run", lambda *_a, **_k: None)


def test_a_schema_3_store_moves_to_4_with_the_same_words_and_a_backup_first(listening, tmp_path, demo, capsys):
    assert mod("model").SCHEMA_VERSION == 5
    path = store_at_3(tmp_path, demo, PLANS)
    code, out = serve(capsys, "--store", path)
    assert code == 0, out
    assert any(n.endswith("before-migration-3-to-5") for n in __import__("os").listdir(path.parent / "backups")), (
        "the backup is taken before"
    )
    s = mod("store").open_store(str(path), read_only=True)
    try:
        assert obstacle_nodes(s, centre_of(s)) == [(p["when"], p["i_will"]) for p in PLANS]
        assert s.query("MATCH (g:Goal {id: $id}) RETURN g.obstacles_json AS j", {"id": centre_of(s)})[0]["j"] is None
    finally:
        s.close()


def test_the_migration_run_twice_creates_nothing_the_second_time(tmp_path, demo):
    path = store_at_3(tmp_path, demo, PLANS)
    s = mod("store").open_store(str(path))
    try:
        schema = mod("schema")
        schema.ensure(s)
        first = obstacle_nodes(s, centre_of(s))
        s.query("MATCH (m:Meta {key:'schema'}) SET m.version = 3")
        schema.ensure(s)  # run again over a store that already holds the nodes
        assert obstacle_nodes(s, centre_of(s)) == first == [(p["when"], p["i_will"]) for p in PLANS]
    finally:
        s.close()


def test_damaged_obstacle_text_is_skipped_with_a_log_line_and_the_rest_still_moves(tmp_path, demo, caplog):
    path = store_at_3(tmp_path, demo, "{broken")
    s = mod("store").open_store(str(path))
    try:
        with caplog.at_level(logging.ERROR, logger="intendora.errors"):
            mod("schema").ensure(s)
        assert obstacle_nodes(s, centre_of(s)) == []
        assert any("obstacles_json" in r.getMessage() and centre_of(s) in r.getMessage() for r in caplog.records)
        assert (
            s.query("MATCH (g:Goal {id: $id}) RETURN g.obstacles_json AS j", {"id": centre_of(s)})[0]["j"] == "{broken"
        ), "the text is left in place"
        assert s.query("MATCH (m:Meta {key:'schema'}) RETURN m.version AS v")[0]["v"] == 5
    finally:
        s.close()


# ---------------------------------------------------------------- undo puts the plans back as nodes
OLD_PLANS = [
    {"when": "MKON-when-old", "i_will": "MKON-iwill-old"},
    {"when": "MKON-when-old-2", "i_will": "MKON-iwill-old-2"},
]


def record_plan_change(store, goal, before, after):
    """An undoable event (op `edit_node`) on a goal carrying its plans before and after, as the event of a change to them is recorded. Returns its id."""

    def write(tx):
        ctx = mod("ops.context").context_for(tx.query, "person", "web", now=CLOCK_MON)
        event = mod("ops.events").append_event(tx, ctx, "edit_node", node_id=goal, before=before, after=after)
        return event["id"]

    return store.transaction(write)


def undo(store, event_id):
    out = mod("ops.record").reverse_event(
        store, {"event_id": event_id, "idempotency_key": new_key()}, actor="person", via="web", now=CLOCK_MON
    )
    assert out["ok"] is True, out


def test_a_changed_plan_is_put_back_by_undo_as_obstacle_nodes_with_the_same_words(tmp_path):
    store = loaded_store(tmp_path / "s")
    try:
        store.transaction(lambda tx: mod("ops.obstacles").put_plans(tx, "g-centre", OLD_PLANS))
        new = [{"when": WHEN, "i_will": WILL}]
        event = record_plan_change(store, "g-centre", {"obstacles": OLD_PLANS}, {"obstacles": new})
        store.transaction(lambda tx: mod("ops.obstacles").put_plans(tx, "g-centre", new))
        assert obstacle_nodes(store) == [(WHEN, WILL)]
        undo(store, event)
        assert obstacle_nodes(store) == [(p["when"], p["i_will"]) for p in OLD_PLANS]
        assert store.query("MATCH (g:Goal {id: 'g-centre'}) RETURN g.obstacles_json AS j")[0]["j"] is None
    finally:
        store.close()


def test_undo_is_refused_when_the_plans_changed_again_since(tmp_path):
    store = loaded_store(tmp_path / "s")
    try:
        store.transaction(lambda tx: mod("ops.obstacles").put_plans(tx, "g-centre", OLD_PLANS))
        new = [{"when": WHEN, "i_will": WILL}]
        event = record_plan_change(store, "g-centre", {"obstacles": OLD_PLANS}, {"obstacles": new})
        # the plans stand as they were, not as the event left them
        with pytest.raises(mod("ops").Refused):
            undo(store, event)
        assert obstacle_nodes(store) == [(p["when"], p["i_will"]) for p in OLD_PLANS]
    finally:
        store.close()


def test_an_event_recorded_before_the_migration_is_undone_into_nodes_not_the_old_text(tmp_path, demo):
    old, current = [{"when": "MKON-when-old", "i_will": "MKON-iwill-old"}], PLANS
    path = store_at_3(tmp_path, demo, current)
    store = mod("store").open_store(str(path))
    try:
        centre = centre_of(store)
        event = record_plan_change(
            store, centre, {"obstacles_json": json.dumps(old)}, {"obstacles_json": json.dumps(current)}
        )
        mod("schema").ensure(store)  # schema 3 to 4: the text becomes nodes
        assert obstacle_nodes(store, centre) == [(p["when"], p["i_will"]) for p in current]
        undo(store, event)
        assert obstacle_nodes(store, centre) == [(p["when"], p["i_will"]) for p in old]
        assert store.query("MATCH (g:Goal {id: $id}) RETURN g.obstacles_json AS j", {"id": centre})[0]["j"] is None
    finally:
        store.close()
