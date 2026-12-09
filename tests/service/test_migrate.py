"""Slice 2a: schema version 2, the migration of placement sources (Appendix C, B6), and the draft key constraint.

Written by the tester; the builder never edits tests/. Names the tests expect:
    intendora.model.SCHEMA_VERSION == 2
    intendora.schema.MIGRATIONS: a dict {2: migrate_placement_reason_source}; each missing version runs in its own
        transaction, which also sets `Meta.version`. The tests call a replacement with the transaction as its first
        argument (`fn(tx, ...)`) and need nothing else about its signature.
    intendora.schema.ensure(store) runs the missing migrations after the DDL. Its one event per node it changes is
        kind `changed`, actor `system`, via `migration`, op `migrate_placement_reason_source` (choice 3).
The source a node gets: `suggested:agent:<name>` when the highest-seq event on the node whose after_json carries the
node's own placement_reason has actor `agent:<name>`, `person` otherwise (B6).
"""

import json
from datetime import UTC, datetime

import pytest
import relate

from conftest import mod

SUCCESSOR = "m-dinner-party-2"
OP = "migrate_placement_reason_source"
AT = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)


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


def version(store):
    return one(store, "MATCH (m:Meta {key:'schema'}) RETURN m.version AS v")["v"]


def seq(store):
    return one(store, "MATCH (m:Meta {key:'schema'}) RETURN m.seq AS s")["s"]


def source(store, node_id=SUCCESSOR):
    return one(store, "MATCH (n:Node {id:$id}) RETURN n.placement_reason_source AS s", id=node_id)["s"]


def events_after(store, s):
    return q(store, "MATCH (e:Event) WHERE e.seq > $s AND e.kind <> 'guide_edited' OPTIONAL MATCH (e)-[:ON]->(n) RETURN e.seq AS seq, e.kind AS kind, "
                    "e.actor AS actor, e.via AS via, e.op AS op, n.id AS node_id, toString(e.day) AS day ORDER BY e.seq", s=s)  # fmt: skip


@pytest.fixture
def old_store(store, demo):
    """The demo, loaded as the person, then made to look like a version 1 store whose waiting successor has no source."""
    mod("loader").load_grid(store, demo)
    q(store, "MATCH (m:Meta {key:'schema'}) SET m.version = 1")
    q(store, "MATCH (n:Node {id:$id}) REMOVE n.placement_reason_source", id=SUCCESSOR)
    return store


def reason(store):
    return one(store, "MATCH (n:Node {id:$id}) RETURN n.placement_reason AS r", id=SUCCESSOR)["r"]


def plant(store, event_id, actor, text):
    """An event on the successor, the next in order, whose after_json carries `text` as its placement_reason."""
    n = seq(store) + 1
    q(store, "MATCH (n:Node {id:$id}), (m:Meta {key:'schema'}) SET m.seq = $n "
             "CREATE (e:Event {id:$eid, seq:$n, kind:'changed', op:'edit_node', at:$at, day:date($day), actor:$actor, "
             "via:'ai:c-1', idempotency_key:$key, after_json:$after}) CREATE (e)-[:ON]->(n)",
      id=SUCCESSOR, eid=event_id, n=n, at=AT, day="2026-11-20", actor=actor, key=f"planted-{event_id}",
      after=json.dumps({"placement_reason": text}))  # fmt: skip


# ---------------------------------------------------------------- the version itself
def test_the_schema_version_is_7():
    assert mod("model").SCHEMA_VERSION == 7  # schema 7 (what comes next is a FOLLOWS link, GR52)
    assert sorted(mod("schema").MIGRATIONS) == [2, 3, 4, 5, 6, 7]  # one table of functions, one entry for this version


def test_a_new_store_is_created_at_the_current_version_and_runs_no_migration(store, monkeypatch):
    ran = []
    monkeypatch.setitem(mod("schema").MIGRATIONS, 2, lambda *a, **k: ran.append(a))  # noqa: ARG005
    mod("schema").ensure(store)
    assert version(store) == 7 and ran == []
    assert count(store, "(e:Event)") == 0


def test_a_store_made_by_a_newer_program_is_still_refused(store):
    mod("schema").ensure(store)
    q(store, "MATCH (m:Meta {key:'schema'}) SET m.version = 8")
    with pytest.raises(mod("schema").StoreTooNew):
        mod("schema").ensure(store)
    assert version(store) == 8


# ---------------------------------------------------------------- a version 1 store gets its sources when opened
def test_a_store_with_a_reason_and_no_source_gets_person_when_the_events_say_the_person(old_store):
    before = seq(old_store)
    assert source(old_store) is None and reason(old_store)
    mod("schema").ensure(old_store)
    assert source(old_store) == "person"
    assert version(old_store) == 7
    new = events_after(old_store, before)
    assert len(new) == 1 and seq(old_store) == before + 2  # the one change, and the guide event of schema 5
    assert (new[0]["kind"], new[0]["actor"], new[0]["via"], new[0]["op"], new[0]["node_id"]) == (
        "changed", "system", "migration", OP, SUCCESSOR)  # fmt: skip
    assert new[0]["day"] is not None
    assert count(old_store, "(n:Node) WHERE n.placement_reason_source IS NOT NULL") == 1  # only the one node changed


def test_running_ensure_again_writes_nothing_more(old_store):
    mod("schema").ensure(old_store)
    after = (seq(old_store), count(old_store, "(e:Event)"), version(old_store))
    mod("schema").ensure(old_store)
    assert (seq(old_store), count(old_store, "(e:Event)"), version(old_store)) == after


def test_a_reason_written_by_an_agent_gets_that_agents_suggestion(old_store):
    plant(old_store, "e-planted-1", "agent:test", reason(old_store))
    before = seq(old_store)
    mod("schema").ensure(old_store)
    assert source(old_store) == "suggested:agent:test"
    assert version(old_store) == 7 and len(events_after(old_store, before)) == 1


def test_an_agent_event_that_did_not_carry_this_reason_does_not_count(
    old_store,
):  # derived: "the event that wrote the reason"
    plant(old_store, "e-planted-1", "agent:test", "Some other words the agent wrote.")
    mod("schema").ensure(old_store)
    assert source(old_store) == "person"


def test_the_latest_event_that_wrote_the_reason_decides(old_store):  # derived: the highest seq
    plant(old_store, "e-planted-1", "agent:test", reason(old_store))
    plant(old_store, "e-planted-2", "person", reason(old_store))
    mod("schema").ensure(old_store)
    assert source(old_store) == "person"


def test_a_node_that_already_has_its_source_is_left_alone(old_store):
    q(old_store, "MATCH (n:Node {id:$id}) SET n.placement_reason_source = 'suggested:agent:kept'", id=SUCCESSOR)
    before = seq(old_store)
    mod("schema").ensure(old_store)
    assert source(old_store) == "suggested:agent:kept"
    assert events_after(old_store, before) == [] and version(old_store) == 7


# ---------------------------------------------------------------- a store already at version 2 is not touched
def test_a_store_at_version_2_gets_nothing_written(store, demo):
    mod("loader").load_grid(store, demo)
    assert version(store) == 7
    q(store, "MATCH (n:Node {id:$id}) REMOVE n.placement_reason_source", id=SUCCESSOR)
    before = (seq(store), count(store, "(e:Event)"))
    mod("schema").ensure(store)
    assert (seq(store), count(store, "(e:Event)")) == before
    assert (
        source(store) is None and version(store) == 7
    )  # the migration does not run for a version that is already there


# ---------------------------------------------------------------- a migration that fails changes nothing
def test_a_migration_that_raises_leaves_version_1_and_no_event(old_store, monkeypatch):
    def boom(tx, *args, **kwargs):
        tx.query(
            "MATCH (n:Node {id:'m-dinner-party-2'}) SET n.placement_reason_source = 'person'"
        )  # a write that must roll back
        raise RuntimeError("boom")

    monkeypatch.setitem(mod("schema").MIGRATIONS, 2, boom)
    before = (seq(old_store), count(old_store, "(e:Event)"))
    with pytest.raises(Exception, match="boom"):
        mod("schema").ensure(old_store)
    assert version(old_store) == 1
    assert (seq(old_store), count(old_store, "(e:Event)")) == before
    assert source(old_store) is None  # the write the failing migration made was rolled back


def test_a_replacement_migration_that_works_is_the_one_that_runs_and_sets_the_version(old_store, monkeypatch):
    calls = []

    def fine(tx, *args, **kwargs):
        calls.append(1)
        tx.query("MATCH (n:Node {id:'m-dinner-party-2'}) SET n.placement_reason_source = 'suggested:system'")

    monkeypatch.setitem(mod("schema").MIGRATIONS, 2, fine)
    mod("schema").ensure(old_store)
    assert calls == [1] and version(old_store) == 7 and source(old_store) == "suggested:system"


# ---------------------------------------------------------------- the id of a Goal (the draft key it replaces is gone)
def test_a_second_goal_with_the_same_id_is_refused(store):
    mod("schema").ensure(store)
    q(store, "CREATE (:Node:Goal {id:'x', title:'t', role:'ring'})")
    with pytest.raises(relate.IntegrityError, match="a_goal_has_one_id"):
        q(store, "CREATE (:Node:Goal {id:'x', title:'t', role:'ring'})")
    assert count(store, "(g:Goal)") == 1


def test_a_goal_with_another_id_is_accepted(store):
    mod("schema").ensure(store)
    q(store, "CREATE (:Node:Goal {id:'x', title:'t', role:'ring'})")
    q(store, "CREATE (:Node:Goal {id:'y', title:'t', role:'ring'})")
    assert count(store, "(g:Goal)") == 2
