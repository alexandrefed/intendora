"""Slice 2a: the layer, an agent's load, the day a load stamps, the command line, append_event.

Written by the tester; the builder never edits tests/. Names the tests expect (also in the tester's report):
    intendora.ops.context.Ctx(actor, via, settings, now=None, connection=None) with .clock(), .day(at), .today()
    intendora.ops.context.context_for(query, actor, via, now=None, connection=None): `query` is a callable such as
        `store.query` or `tx.query`; an empty store gives {"time_zone": "UTC", "day_start": "04:00"}
    intendora.ops.nodes.put_node(...): a placement_reason with no placement_reason_source is refused with
        `a_placement_reason_needs_its_source`; intendora.ops.nodes.check_live_goals(tx) raises Refused `live_is_only_for_a_related_goal`
    intendora.loader.load_grid(store, data, now=None, retire_missing=False, actor="person"): actor is `person` or
        `agent:<name>`; anything else raises ValueError. The file's sources are read as AD-18 and AD-20 say.
    intendora.ops.events.append_event(tx, ctx, op, *, node_id, ..., idempotency_key, time_slot, note, evidence, day,
        recorded_late, about_day, outcome, reverses, acknowledges)
    `intendora load FILE --store DIR [--agent NAME]` and the INTENDORA_AGENT variable.
Each must-refuse sits beside a must-allow twin.
"""

import json
import os
import pathlib
import subprocess
import sys
from datetime import date, datetime, timezone

import pytest
import relate
from conftest import BUILD, DEMO, mini_grid, mod

from intendora.ops.context import Ctx

ONLY_PERSON = "only_the_person_makes_a_reason_theirs"
NEEDS_SOURCE = "a_placement_reason_needs_its_source"
LIVE = "live_is_only_for_a_related_goal"
BAD_NAME = "an_agent_name_is_lowercase_letters_digits_and_dashes"
ORCH = "agent:orchestrator"
SUGGESTED = "suggested:agent:orchestrator"
SUCCESSOR = "m-dinner-party-2"
NOW = datetime(2026, 11, 24, 3, 30, tzinfo=timezone.utc)  # 03:30 in Lisbon, 04:30 in Paris
LISBON = {"time_zone": "Europe/Lisbon", "day_start": "04:00"}


# ---------------------------------------------------------------- helpers
@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "store"))
    yield s
    s.close()


def q(store, cypher, **params):
    return store.query(cypher, params)


def one(store, cypher, **params):
    rows = q(store, cypher, **params)
    assert len(rows) == 1, rows
    return rows[0]


def count(store, match):
    return one(store, f"MATCH {match} RETURN count(*) AS c")["c"]


def load(store, data, **kw):
    return mod("loader").load_grid(store, data, **kw)


def snapshot(store):
    seq = q(store, "MATCH (m:Meta {key:'schema'}) RETURN m.seq AS s")
    return {
        "nodes": count(store, "(n:Node)"),
        "links": count(store, "()-[r]->() WHERE type(r) IN ['SUPPORTS','REQUIRES','BLOCKS','STEP_OF']"),
        "events": count(store, "(e:Event)"),
        "seq": (seq[0]["s"] if seq else 0) or 0,
    }


def link_sources(store):
    rows = q(store, "MATCH (a:Node)-[r]->(b:Node) WHERE type(r) IN ['SUPPORTS','REQUIRES','BLOCKS'] "
                    "RETURN a.id AS f, b.id AS t, type(r) AS ty, r.reason_source AS s")  # fmt: skip
    return {(r["ty"], r["f"], r["t"]): r["s"] for r in rows}


def placement(store, node_id):
    return one(store, "MATCH (n:Node {id:$id}) RETURN n.placement_reason_source AS s", id=node_id)["s"]


def events_after(store, seq):
    return q(store, "MATCH (e:Event) WHERE e.seq > $s RETURN e.seq AS seq, e.kind AS kind, e.actor AS actor, "
                    "e.via AS via, e.op AS op, toString(e.day) AS day ORDER BY e.seq", s=seq)  # fmt: skip


def node(d, node_id):
    return next(n for n in d["nodes"] if n["id"] == node_id)


def link_index(d, frm, to, typ="SUPPORTS"):
    return next(i for i, x in enumerate(d["links"]) if x["type"] == typ and x.get("from") == frm and x.get("to") == to)


def refused_class():
    return mod("ops").Refused


def invalid_rules(call):
    with pytest.raises(mod("gridfile").GridFileInvalid) as err:
        call()
    return err.value.problems


def ctx(actor="person", via="loader", now=None, settings=None):
    return Ctx(actor=actor, via=via, settings=settings or LISBON, now=now)


# ================================================================ the day: Ctx and context_for
def test_a_ctx_reads_its_day_from_the_settings_it_holds():
    c = ctx(settings={"time_zone": "Europe/Paris", "day_start": "04:00"}, now=NOW)
    assert c.settings["time_zone"] == "Europe/Paris"
    assert c.clock() == NOW and c.clock().tzinfo is not None
    assert c.day(NOW) == date(2026, 11, 24) and ctx(now=NOW).day(NOW) == date(
        2026, 11, 23
    )  # Paris and Lisbon differ here
    assert c.today() == date(2026, 11, 24)


def test_a_ctx_day_applies_a_pending_change_from_its_settings():
    settings = {**LISBON, "pending_day_start": "05:00", "pending_from_day": date(2026, 11, 26)}
    c = ctx(settings=settings)
    assert c.day(datetime(2026, 11, 26, 4, 30, tzinfo=timezone.utc)) == date(2026, 11, 25)
    assert c.day(datetime(2026, 11, 26, 5, 0, tzinfo=timezone.utc)) == date(2026, 11, 26)


def test_a_ctx_with_no_clock_given_reads_the_service_clock_in_the_stored_zone():
    tokyo = ctx(settings={"time_zone": "Asia/Tokyo", "day_start": "04:00"}).clock()
    utc = ctx(settings={"time_zone": "UTC", "day_start": "04:00"}).clock()
    assert tokyo.utcoffset().total_seconds() == 9 * 3600 and utc.utcoffset().total_seconds() == 0
    assert ctx(settings={"time_zone": "Asia/Tokyo", "day_start": "04:00"}).today() is not None


def test_context_for_an_empty_store_uses_utc_and_four_in_the_morning(store):
    mod("schema").ensure(store)
    assert q(store, "MATCH (s:Settings) RETURN s.key AS k") == []  # really empty
    c = mod("ops.context").context_for(store.query, "person", "web", now=NOW, connection="c-1")
    assert (c.actor, c.via, c.now, c.connection) == ("person", "web", NOW, "c-1")
    assert c.settings["time_zone"] == "UTC" and c.settings["day_start"] == "04:00"
    assert c.day(NOW) == date(2026, 11, 23)  # 03:30 UTC is before the day starts


def test_context_for_reads_the_stored_settings(store):
    load(store, mini_grid())
    c = mod("ops.context").context_for(store.query, "agent:orchestrator", "cli")
    assert c.settings["time_zone"] == "Europe/Lisbon" and c.settings["day_start"] == "04:00"
    assert (c.actor, c.via, c.now, c.connection) == ("agent:orchestrator", "cli", None, None)
    assert c.day(NOW) == date(2026, 11, 23)


def test_context_for_reads_the_stored_settings_inside_a_transaction(store):
    load(store, mini_grid())
    day = store.transaction(lambda tx: mod("ops.context").context_for(tx.query, "person", "web").day(NOW))
    assert day == date(2026, 11, 23)


# ================================================================ the layer
@pytest.fixture
def loaded(store):
    load(store, mini_grid())
    return store


def new_successor(**kw):
    n = {"id": "m-third", "type": "Milestone", "title": "m-third", "test_of_done": "x", "target_date": "2027-03-31",
         "important": False, "urgent": False, "owner": "person", "predecessor_id": "m-next",
         "placement_reason": "It comes after m-next."}  # fmt: skip
    n.update(kw)
    return n


def put_node(store, n, existing=None):
    nodes = mod("ops.nodes")
    return store.transaction(lambda tx: nodes.put_node(tx, ctx(), nodes.node_properties(n), n["type"], existing))


def test_a_placement_reason_without_its_source_is_refused_and_nothing_is_written(loaded):
    before = snapshot(loaded)
    with pytest.raises(refused_class()) as err:
        put_node(loaded, new_successor())
    assert err.value.rule == NEEDS_SOURCE and err.value.message.strip()
    assert snapshot(loaded) == before and count(loaded, "(n:Node {id:'m-third'})") == 0


def test_a_placement_reason_with_its_source_is_written(loaded):
    before = snapshot(loaded)
    assert put_node(loaded, new_successor(placement_reason_source="person")) is True
    assert snapshot(loaded)["nodes"] == before["nodes"] + 1
    assert placement(loaded, "m-third") == "person"
    assert one(loaded, "MATCH (n:Node {id:'m-third'}) RETURN n.placement_reason AS r")["r"] == "It comes after m-next."


def test_a_node_with_no_placement_reason_needs_no_source(loaded):
    assert put_node(loaded, new_successor(placement_reason=None, id="m-third")) is True
    assert placement(loaded, "m-third") is None


def run_live_check(store):
    return store.transaction(lambda tx: mod("ops.nodes").check_live_goals(tx))


def test_the_live_check_passes_on_the_unchanged_mini_grid(loaded):
    related = "(g:Goal)-[:SUPPORTS]->(:Goal {id:'g-centre'}) WHERE g.live IS NOT NULL"
    assert count(loaded, related) == 2  # g-a and g-b carry `live`, so the check has something to look at
    run_live_check(loaded)  # does not raise


def test_the_live_check_refuses_a_goal_that_is_not_related_to_the_centre(loaded):
    q(loaded, "MATCH (n:Node {id:'g-x1'}) SET n.live = true")
    before = snapshot(loaded)
    with pytest.raises(refused_class()) as err:
        run_live_check(loaded)
    assert err.value.rule == LIVE and err.value.message.strip()
    assert snapshot(loaded) == before


def test_the_live_check_allows_live_set_to_false_on_a_related_goal(loaded):
    q(loaded, "MATCH (n:Node {id:'g-a'}) SET n.live = false")
    run_live_check(loaded)  # does not raise


# ================================================================ whose words: a file loaded as the person
def test_the_centre_is_not_given_a_live_property(store, demo):
    load(store, demo)
    assert one(store, "MATCH (n:Node {id:'g-kitchen'}) RETURN n.live AS v")["v"] is None  # accepted, ignored there
    assert one(store, "MATCH (n:Node {id:'g-meals'}) RETURN n.live AS v")["v"] is True  # twin: a related Goal keeps it


@pytest.mark.parametrize("actor", ["person", None], ids=["named", "default"])
def test_a_load_as_the_person_stores_a_missing_source_as_person(store, demo, actor):
    load(store, demo, **({} if actor is None else {"actor": actor}))
    sources = link_sources(store)
    assert len(sources) == 16 and set(sources.values()) == {"person"}  # 14 SUPPORTS, 1 REQUIRES, 1 BLOCKS
    assert placement(store, SUCCESSOR) == "person"


def test_a_load_as_the_person_stores_a_written_source_as_written(store, demo):
    demo["links"][link_index(demo, "g-pantry", "g-kitchen")]["reason_source"] = "suggested:agent:helper"
    node(demo, SUCCESSOR)["placement_reason_source"] = "suggested:system"
    load(store, demo)
    assert link_sources(store)[("SUPPORTS", "g-pantry", "g-kitchen")] == "suggested:agent:helper"
    assert placement(store, SUCCESSOR) == "suggested:system"


# ================================================================ whose words: a file loaded by an agent
def test_an_agent_load_stores_a_missing_source_as_suggested_by_that_agent(store, demo):
    load(store, demo, actor=ORCH)
    sources = link_sources(store)
    assert len(sources) == 16 and set(sources.values()) == {SUGGESTED}
    assert placement(store, SUCCESSOR) == SUGGESTED  # the demo's waiting successor, `m-dinner-party-2`


def test_an_agent_load_is_recorded_as_the_agent_through_the_loader(store, demo):  # derived: AD-7, the loader row
    load(store, demo, actor=ORCH)
    rows = q(store, "MATCH (e:Event) RETURN DISTINCT e.actor AS actor, e.via AS via")
    assert rows == [{"actor": ORCH, "via": "loader"}]
    assert {r["c"] for r in q(store, "MATCH (n:Node) RETURN n.created_by AS c")} == {ORCH}


def test_the_text_not_yet_known_is_stored_as_not_yet_known_by_an_agent_and_by_the_person(tmp_path, demo):
    pantry = link_index(demo, "g-pantry", "g-kitchen")
    demo["links"][pantry]["reason"] = "Not yet known"
    node(demo, SUCCESSOR)["placement_reason"] = "Not yet known"
    for actor in ("person", ORCH):
        s = mod("store").open_store(str(tmp_path / actor.replace(":", "-")))
        try:
            load(s, demo, actor=actor)
            assert link_sources(s)[("SUPPORTS", "g-pantry", "g-kitchen")] == "not_yet_known"
            assert placement(s, SUCCESSOR) == "not_yet_known"
        finally:
            s.close()


def test_a_source_the_agent_names_for_itself_or_for_the_setup_is_accepted(store, demo):  # choice 17
    demo["links"][link_index(demo, "g-pantry", "g-kitchen")]["reason_source"] = "suggested:system"
    demo["links"][link_index(demo, "g-meals", "g-kitchen")]["reason_source"] = SUGGESTED
    node(demo, SUCCESSOR)["placement_reason_source"] = "suggested:agent:other"
    load(store, demo, actor=ORCH)
    sources = link_sources(store)
    assert sources[("SUPPORTS", "g-pantry", "g-kitchen")] == "suggested:system"
    assert sources[("SUPPORTS", "g-meals", "g-kitchen")] == SUGGESTED
    assert placement(store, SUCCESSOR) == "suggested:agent:other"


# ---- person on a link
def test_an_agent_cannot_write_person_on_a_new_link(store, mini):
    load(store, mini, actor=ORCH)
    before = snapshot(store)
    mini["links"].append(
        {"type": "REQUIRES", "from": "g-b", "to": "g-a", "reason": "b needs a.", "reason_source": "person"}
    )
    problems = invalid_rules(lambda: load(store, mini, actor=ORCH))
    assert any(
        p["rule"] == ONLY_PERSON and p["path"].startswith(f"links[{len(mini['links']) - 1}]") for p in problems
    ), problems
    assert snapshot(store) == before


def test_the_same_new_link_is_accepted_when_the_agent_does_not_claim_to_be_the_person(store, mini):
    load(store, mini, actor=ORCH)
    before = snapshot(store)
    mini["links"].append({"type": "REQUIRES", "from": "g-b", "to": "g-a", "reason": "b needs a."})
    assert load(store, mini, actor=ORCH).changed is True
    assert snapshot(store)["links"] == before["links"] + 1
    assert link_sources(store)[("REQUIRES", "g-b", "g-a")] == SUGGESTED


def test_an_agent_cannot_write_person_on_a_link_whose_stored_source_is_not_person(store, mini):
    load(store, mini, actor=ORCH)
    before = snapshot(store)
    mini["links"][link_index(mini, "g-a", "g-centre")]["reason_source"] = "person"
    problems = invalid_rules(lambda: load(store, mini, actor=ORCH))
    assert any(p["rule"] == ONLY_PERSON for p in problems), problems
    assert snapshot(store) == before
    assert link_sources(store)[("SUPPORTS", "g-a", "g-centre")] == SUGGESTED
    mini["links"][link_index(mini, "g-a", "g-centre")]["reason_source"] = (
        SUGGESTED  # twin: saying so again is a quiet no-op
    )
    assert load(store, mini, actor=ORCH).events == 0


def test_an_agent_may_repeat_person_on_a_link_whose_stored_source_is_already_person(store, mini):
    load(store, mini)  # as the person: every source is `person`
    before = snapshot(store)
    mini["links"][link_index(mini, "g-a", "g-centre")]["reason_source"] = "person"
    result = load(store, mini, actor=ORCH)
    assert result.events == 0 and result.changed is False
    assert snapshot(store) == before
    assert link_sources(store)[("SUPPORTS", "g-a", "g-centre")] == "person"


def test_an_agent_reloading_a_file_with_no_sources_leaves_the_persons_sources_alone(store, mini):  # derived
    load(store, mini)
    before = snapshot(store)
    assert load(store, mini, actor=ORCH).events == 0
    assert snapshot(store) == before and set(link_sources(store).values()) == {"person"}


def test_an_agent_that_rewrites_a_persons_reason_does_not_keep_the_persons_name_on_it(store, mini):  # derived
    load(store, mini)
    before = snapshot(store)
    mini["links"][link_index(mini, "g-a", "g-centre")]["reason"] = "A reason the agent wrote."
    assert load(store, mini, actor=ORCH).events == 1
    assert snapshot(store)["events"] == before["events"] + 1
    assert link_sources(store)[("SUPPORTS", "g-a", "g-centre")] == SUGGESTED
    assert link_sources(store)[("SUPPORTS", "g-b", "g-centre")] == "person"  # twin: the others are untouched


# ---- person on a placement reason (the same pair)
def test_an_agent_cannot_write_person_on_a_new_placement_reason(store, demo):
    node(demo, SUCCESSOR)["placement_reason_source"] = "person"
    before = snapshot(store)
    problems = invalid_rules(lambda: load(store, demo, actor=ORCH))
    assert any(p["rule"] == ONLY_PERSON for p in problems), problems
    assert snapshot(store) == before and before["nodes"] == 0


def test_the_same_placement_reason_is_accepted_when_the_agent_names_itself(store, demo):
    node(demo, SUCCESSOR)["placement_reason_source"] = SUGGESTED
    load(store, demo, actor=ORCH)
    assert placement(store, SUCCESSOR) == SUGGESTED


def test_an_agent_cannot_write_person_on_a_placement_reason_whose_stored_source_is_not_person(store, demo):
    load(store, demo, actor=ORCH)
    before = snapshot(store)
    node(demo, SUCCESSOR)["placement_reason_source"] = "person"
    problems = invalid_rules(lambda: load(store, demo, actor=ORCH))
    assert any(p["rule"] == ONLY_PERSON for p in problems), problems
    assert snapshot(store) == before and placement(store, SUCCESSOR) == SUGGESTED


def test_an_agent_may_repeat_person_on_a_placement_reason_already_stored_as_person(store, demo):
    load(store, demo)
    before = snapshot(store)
    node(demo, SUCCESSOR)["placement_reason_source"] = "person"
    result = load(store, demo, actor=ORCH)
    assert result.events == 0 and result.changed is False
    assert snapshot(store) == before and placement(store, SUCCESSOR) == "person"


def test_an_agent_reloading_a_file_with_no_placement_source_leaves_the_persons_alone(store, demo):  # derived
    load(store, demo)
    assert load(store, demo, actor=ORCH).events == 0
    assert placement(store, SUCCESSOR) == "person"


# ---- who may load at all
@pytest.mark.parametrize("actor", ["robot", "system", "agent:", "agent:Bad Name", "agent:UPPER", "person ", ""])
def test_an_actor_that_is_neither_the_person_nor_a_named_agent_raises_value_error(store, demo, actor):
    with pytest.raises(ValueError):
        load(store, demo, actor=actor)
    assert count(store, "(n:Node)") == 0 and count(store, "(e:Event)") == 0


@pytest.mark.parametrize("actor", ["person", "agent:orchestrator", "agent:a1-b2"])
def test_the_person_and_a_named_agent_may_load(store, demo, actor):
    assert load(store, demo, actor=actor).events == 36
    assert count(store, "(e:Event)") == 36


# ================================================================ the build fixture, transformed in the test
def build_marked():
    d = json.loads(BUILD.read_text())
    for x in d["links"]:
        if x["type"] in ("SUPPORTS", "REQUIRES", "BLOCKS"):
            x["reason_source"] = SUGGESTED
    for node_id in ("m-arch", "m-stories", "m-done", "m-box"):
        node(d, node_id)["placement_reason_source"] = SUGGESTED
    return d


@pytest.mark.parametrize("actor", ["person", ORCH])
def test_the_build_grid_marked_as_suggested_never_stores_person(tmp_path, actor):
    d = build_marked()
    assert sum(1 for x in d["links"] if "reason_source" in x) == 19
    s = mod("store").open_store(str(tmp_path / "s"))
    try:
        assert load(s, d, actor=actor).events == 47
        sources = list(link_sources(s).values())
        assert len(sources) == 19 and sources.count("person") == 0 and sources.count(SUGGESTED) == 19
        stored = q(
            s, "MATCH (n:Node) WHERE n.placement_reason IS NOT NULL RETURN n.id AS id, n.placement_reason_source AS s"
        )
        assert sorted(r["id"] for r in stored) == ["m-arch", "m-box", "m-done", "m-stories"]
        assert [r["s"] for r in stored] == [SUGGESTED] * 4  # 0 of the 4 nodes is `person`
    finally:
        s.close()


def test_the_build_grid_with_no_sources_is_the_persons_when_the_person_loads_it(store, build):
    load(store, build)  # twin: unmarked, the person's load keeps its old meaning
    assert set(link_sources(store).values()) == {"person"}
    assert {
        r["s"]
        for r in q(store, "MATCH (n:Node) WHERE n.placement_reason IS NOT NULL RETURN n.placement_reason_source AS s")
    } == {"person"}


# ================================================================ which day a load stamps
def test_a_first_load_stamps_the_day_of_the_files_own_settings(store, mini):
    result = load(store, mini, now=NOW)
    days = {r["day"] for r in events_after(store, 0)}
    assert result.events > 0 and days == {"2026-11-23"}  # 03:30 in Lisbon is before the day starts


def test_a_reload_that_changes_the_time_zone_stamps_the_day_of_the_stored_settings_and_stores_the_new_zone(store, mini):
    load(store, mini, now=NOW)
    before = snapshot(store)
    mini["settings"]["time_zone"] = "Europe/Paris"
    result = load(store, mini, now=NOW)
    new = events_after(store, before["seq"])
    assert result.events == 1 and len(new) == 1  # only the Settings change
    assert [r["day"] for r in new] == ["2026-11-23"]  # the new zone would say 24 Nov; the stored one still holds
    assert one(store, "MATCH (s:Settings) RETURN s.time_zone AS z")["z"] == "Europe/Paris"


def test_the_day_moves_on_with_the_clock(store, mini):
    load(store, mini, now=NOW)
    before = snapshot(store)
    mini["nodes"][1]["title"] = "Renamed"
    assert load(store, mini, now=datetime(2026, 11, 24, 4, 30, tzinfo=timezone.utc)).events == 1
    assert [r["day"] for r in events_after(store, before["seq"])] == ["2026-11-24"]


def test_a_load_stamps_the_day_under_a_pending_day_start_stored_in_the_settings(store, mini):
    load(store, mini, now=NOW)
    q(
        store,
        "MATCH (s:Settings {key:'settings'}) SET s.pending_day_start = '05:00', s.pending_from_day = date('2026-11-26')",
    )
    before = snapshot(store)
    mini["nodes"][1]["title"] = "Renamed"
    load(store, mini, now=datetime(2026, 11, 26, 4, 30, tzinfo=timezone.utc))
    assert [r["day"] for r in events_after(store, before["seq"])] == ["2026-11-25"]  # the new 05:00 has not begun
    before = snapshot(store)
    mini["nodes"][1]["title"] = "Renamed again"
    load(store, mini, now=datetime(2026, 11, 26, 5, 30, tzinfo=timezone.utc))
    assert [r["day"] for r in events_after(store, before["seq"])] == ["2026-11-26"]  # twin: after 05:00 it has


# ================================================================ the command line
def run_cli(*args, agent_env=None):
    exe = pathlib.Path(sys.executable).parent / "intendora"
    if not exe.exists():
        pytest.fail(f"console command not installed: {exe}")
    env = {k: v for k, v in os.environ.items() if k != "INTENDORA_AGENT"}
    if agent_env is not None:
        env["INTENDORA_AGENT"] = agent_env
    return subprocess.run([str(exe), *map(str, args)], capture_output=True, text=True, timeout=60, env=env)


def stored_sources(path):
    s = mod("store").open_store(str(path))
    try:
        return set(link_sources(s).values()), placement(s, SUCCESSOR)
    finally:
        s.close()


def test_the_environment_variable_makes_the_load_the_agents(tmp_path):
    r = run_cli("load", DEMO, "--store", tmp_path / "s", agent_env="orchestrator")
    assert r.returncode == 0, r.stdout + r.stderr
    assert stored_sources(tmp_path / "s") == ({SUGGESTED}, SUGGESTED)


def test_the_agent_option_makes_the_load_the_agents(tmp_path):
    r = run_cli("load", DEMO, "--store", tmp_path / "s", "--agent", "orchestrator")
    assert r.returncode == 0, r.stdout + r.stderr
    assert stored_sources(tmp_path / "s") == ({SUGGESTED}, SUGGESTED)


def test_a_load_with_neither_is_the_persons(tmp_path):
    r = run_cli("load", DEMO, "--store", tmp_path / "s")
    assert r.returncode == 0, r.stdout + r.stderr
    assert stored_sources(tmp_path / "s") == ({"person"}, "person")


@pytest.mark.parametrize("name", ["Bad Name", "UPPER"])
def test_a_bad_agent_name_in_the_option_exits_2_naming_the_rule_and_writes_nothing(tmp_path, name):
    r = run_cli("load", DEMO, "--store", tmp_path / "s", "--agent", name)
    assert r.returncode == 2, r.stdout + r.stderr
    assert BAD_NAME in r.stdout + r.stderr and "Traceback" not in r.stderr
    if (tmp_path / "s").exists():
        s = mod("store").open_store(str(tmp_path / "s"))
        try:
            assert count(s, "(n:Node)") == 0 and count(s, "(e:Event)") == 0
        finally:
            s.close()


def test_a_bad_agent_name_in_the_environment_exits_2_naming_the_rule(
    tmp_path,
):  # derived: the same name rule on both doors
    r = run_cli("load", DEMO, "--store", tmp_path / "s", agent_env="Bad Name")
    assert r.returncode == 2, r.stdout + r.stderr
    assert BAD_NAME in r.stdout + r.stderr and "Traceback" not in r.stderr


def test_a_good_agent_name_with_digits_and_dashes_is_accepted(tmp_path):
    r = run_cli("load", DEMO, "--store", tmp_path / "s", "--agent", "seat-2b")
    assert r.returncode == 0, r.stdout + r.stderr
    assert stored_sources(tmp_path / "s") == ({"suggested:agent:seat-2b"}, "suggested:agent:seat-2b")


# ================================================================ append_event with its new arguments
def append(store, c, op, **kw):
    return store.transaction(lambda tx: mod("ops.events").append_event(tx, c, op, **kw))


def event_row(store, event_id):
    return one(store, "MATCH (e:Event {id:$i}) RETURN properties(e) AS p, keys(e) AS k", i=event_id)


def test_append_event_stores_its_new_fields_and_links_what_it_reverses(loaded):
    c = ctx(via="cli", now=NOW)
    first = append(loaded, c, "record_done", kind="done", node_id="h-a", idempotency_key="k-0")
    before = snapshot(loaded)
    got = append(loaded, c, "record_done", kind="done", node_id="h-a", idempotency_key="k-1", time_slot="Morning", note="n",
                 reverses=first["id"])  # fmt: skip
    assert got["kind"] == "done" and got["seq"] == before["seq"] + 1 and got["id"].startswith("e-")
    p = event_row(loaded, got["id"])["p"]
    assert (p["kind"], p["op"], p["idempotency_key"], p["time_slot"], p["note"], p["seq"]) == (
        "done", "record_done", "k-1", "Morning", "n", got["seq"])  # fmt: skip
    assert (p["actor"], p["via"]) == ("person", "cli")
    assert one(loaded, "MATCH (e:Event {id:$i})-[:ON]->(n:Node) RETURN n.id AS id", i=got["id"])["id"] == "h-a"
    assert count(loaded, "(:Event)-[r:REVERSES]->(:Event)") == 1
    assert (
        one(loaded, "MATCH (e:Event {id:$i})-[:REVERSES]->(t:Event) RETURN t.id AS id", i=got["id"])["id"]
        == first["id"]
    )
    assert snapshot(loaded)["events"] == before["events"] + 1


def test_a_second_use_of_a_key_is_refused_by_the_database_and_writes_nothing(loaded):
    c = ctx(via="cli", now=NOW)
    append(loaded, c, "record_done", kind="done", node_id="h-a", idempotency_key="k-1")
    before = snapshot(loaded)
    with pytest.raises((relate.IntegrityError, refused_class())) as err:
        append(loaded, c, "record_done", kind="done", node_id="h-b", idempotency_key="k-1")
    assert "a_command_is_recorded_once" in str(err.value)
    assert snapshot(loaded) == before  # the sequence number did not move either
    append(loaded, c, "record_done", kind="done", node_id="h-b", idempotency_key="k-2")  # twin: another key is accepted
    assert snapshot(loaded)["events"] == before["events"] + 1


def test_without_a_key_one_is_made_and_the_optional_fields_stay_unset(loaded):
    c = ctx(via="cli", now=NOW)
    a = append(loaded, c, "record_done", kind="done", node_id="h-a")
    b = append(loaded, c, "record_done", kind="done", node_id="h-a")
    keys = [event_row(loaded, x["id"])["p"]["idempotency_key"] for x in (a, b)]
    assert all(keys) and keys[0] != keys[1]
    stored = set(event_row(loaded, a["id"])["k"])
    assert not stored & {"time_slot", "note", "evidence", "recorded_late", "about_day", "outcome"}
    assert count(loaded, "(:Event)-[r:REVERSES|ACKNOWLEDGES]->(:Event)") == 0


def test_append_event_stores_the_other_new_fields_under_their_own_names(
    loaded,
):  # derived: the builder brief names them
    c = ctx(via="web", now=NOW)
    work = append(loaded, c, "record_done", kind="done", node_id="h-a", idempotency_key="w-1")
    late = append(loaded, c, "record_done", kind="done", node_id="h-b", idempotency_key="w-2", day=date(2026, 11, 20),
                  recorded_late=True, about_day=date(2026, 11, 19), evidence="a photo")  # fmt: skip
    ack = append(loaded, c, "acknowledge", kind="acknowledged", node_id="h-a", idempotency_key="w-3", outcome="accepted",
                 acknowledges=work["id"])  # fmt: skip
    p = one(loaded, "MATCH (e:Event {id:$i}) RETURN toString(e.day) AS day, e.recorded_late AS late, "
                    "toString(e.about_day) AS about, e.evidence AS evidence", i=late["id"])  # fmt: skip
    assert p == {"day": "2026-11-20", "late": True, "about": "2026-11-19", "evidence": "a photo"}
    assert event_row(loaded, ack["id"])["p"]["outcome"] == "accepted"
    assert count(loaded, "(:Event {id:'%s'})-[r:ACKNOWLEDGES]->(:Event {id:'%s'})" % (ack["id"], work["id"])) == 1
    plain = one(loaded, "MATCH (e:Event {id:$i}) RETURN toString(e.day) AS day", i=work["id"])
    assert (
        plain["day"] == "2026-11-23"
    )  # twin: with no `day` given the service stamps it from the settings and the clock
