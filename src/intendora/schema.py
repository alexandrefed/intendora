"""The constraints, the index and the schema version (architecture 7.7 and 7.8). The only module that runs DDL.

Every statement is `IF NOT EXISTS`, so running them again is quiet. The constraint name is the instruction a
person reads when the database refuses a write, so each is a plain-English sentence.
Goal `test_of_done` is never NOT NULL: an ongoing related Goal has none.
"""

import json

import intendora
from intendora import model as m
from intendora import queries as q
from intendora.ops.context import context_for
from intendora.ops.events import append_event

NODE = "(n:Node)"
DDL = [
    f"CREATE CONSTRAINT a_node_needs_a_unique_id IF NOT EXISTS FOR {NODE} REQUIRE n.id IS UNIQUE",
    f"CREATE CONSTRAINT a_node_needs_a_title IF NOT EXISTS FOR {NODE} REQUIRE n.title IS NOT NULL",
    f"CREATE CONSTRAINT a_title_is_text IF NOT EXISTS FOR {NODE} REQUIRE n.title IS :: STRING",
    "CREATE CONSTRAINT a_milestone_needs_a_test_of_done IF NOT EXISTS FOR (n:Milestone) REQUIRE n.test_of_done IS NOT NULL",
    "CREATE CONSTRAINT a_milestone_needs_a_date IF NOT EXISTS FOR (n:Milestone) REQUIRE n.target_date IS NOT NULL",
    "CREATE CONSTRAINT a_habit_needs_a_minimum IF NOT EXISTS FOR (n:Habit) REQUIRE n.minimum IS NOT NULL",
    "CREATE CONSTRAINT a_quest_needs_a_result IF NOT EXISTS FOR (n:Quest) REQUIRE n.result IS NOT NULL",
    f"CREATE CONSTRAINT one_successor_per_node IF NOT EXISTS FOR {NODE} REQUIRE n.predecessor_id IS UNIQUE",
    "CREATE CONSTRAINT a_link_needs_a_reason IF NOT EXISTS FOR ()-[r:SUPPORTS]-() REQUIRE r.reason IS NOT NULL",
    "CREATE CONSTRAINT a_requirement_needs_a_reason IF NOT EXISTS FOR ()-[r:REQUIRES]-() REQUIRE r.reason IS NOT NULL",
    "CREATE CONSTRAINT a_block_needs_a_reason IF NOT EXISTS FOR ()-[r:BLOCKS]-() REQUIRE r.reason IS NOT NULL",
    "CREATE CONSTRAINT one_node_per_position_under_a_parent IF NOT EXISTS "
    "FOR ()-[r:SUPPORTS]-() REQUIRE (r.parent_id, r.position) IS UNIQUE",
    "CREATE CONSTRAINT one_step_per_place_in_a_quest IF NOT EXISTS "
    "FOR ()-[r:STEP_OF]-() REQUIRE (r.quest_id, r.pos) IS UNIQUE",
    "CREATE CONSTRAINT an_event_needs_a_unique_id IF NOT EXISTS FOR (e:Event) REQUIRE e.id IS UNIQUE",
    "CREATE CONSTRAINT an_event_has_one_place_in_order IF NOT EXISTS FOR (e:Event) REQUIRE e.seq IS UNIQUE",
    "CREATE CONSTRAINT a_command_is_recorded_once IF NOT EXISTS FOR (e:Event) REQUIRE e.idempotency_key IS UNIQUE",
    "CREATE CONSTRAINT an_event_time_is_zoned IF NOT EXISTS FOR (e:Event) REQUIRE e.at IS :: ZONED DATETIME",
    "CREATE CONSTRAINT an_event_day_is_a_date IF NOT EXISTS FOR (e:Event) REQUIRE e.day IS :: DATE",
    "CREATE CONSTRAINT an_event_needs_a_kind IF NOT EXISTS FOR (e:Event) REQUIRE e.kind IS NOT NULL",
    "CREATE CONSTRAINT an_event_needs_an_actor IF NOT EXISTS FOR (e:Event) REQUIRE e.actor IS NOT NULL",
    "CREATE CONSTRAINT there_is_one_settings_record IF NOT EXISTS FOR (s:Settings) REQUIRE s.key IS UNIQUE",
    "CREATE CONSTRAINT there_is_one_meta_record IF NOT EXISTS FOR (m:Meta) REQUIRE m.key IS UNIQUE",
    "CREATE CONSTRAINT one_draft_per_question_item IF NOT EXISTS FOR (d:Draft) REQUIRE d.key IS UNIQUE",
    "CREATE CONSTRAINT a_proposal_has_one_id IF NOT EXISTS FOR (p:Proposal) REQUIRE p.id IS UNIQUE",
    "CREATE CONSTRAINT a_connection_has_one_id IF NOT EXISTS FOR (c:Connection) REQUIRE c.id IS UNIQUE",
    "CREATE CONSTRAINT a_token_is_used_once IF NOT EXISTS FOR (c:Connection) REQUIRE c.token_hash IS UNIQUE",
    "CREATE INDEX event_day IF NOT EXISTS FOR (e:Event) ON (e.day)",
]

META = "MERGE (m:Meta {key: 'schema'}) ON CREATE SET m.version = $version, m.seq = 0 RETURN m.version AS version"


class StoreTooNew(Exception):  # noqa: N818
    """The store was made by a newer Intendora than this one."""


def migrate_placement_reason_source(tx):
    """B6: every waiting successor's reason gets its source: the agent that wrote it, otherwise the person."""
    ctx = context_for(tx.query, "system", "migration")
    for row in tx.query(q.NODES_WITH_REASON_BUT_NO_SOURCE):
        source = "person"
        for event in tx.query(
            q.EVENTS_ON_NODE, {"id": row["id"]}
        ):  # newest first: the latest one that wrote it decides
            if _carries(event["after_json"], row["reason"]):
                if event["actor"].startswith("agent:"):
                    source = f"suggested:{event['actor']}"
                break
        if row["reason"] == m.NOT_YET_KNOWN:
            source = "not_yet_known"
        tx.query(q.SET_PLACEMENT_SOURCE, {"id": row["id"], "source": source})
        append_event(
            tx,
            ctx,
            "migrate_placement_reason_source",
            node_id=row["id"],
            before={},
            after={"placement_reason_source": source},
        )


def _carries(after_json, reason):
    try:
        return json.loads(after_json or "null").get("placement_reason") == reason
    except (ValueError, AttributeError):
        return False


MIGRATIONS = {2: migrate_placement_reason_source}


def ensure(store):
    """Create the constraints, the index and the Meta record when missing, and bring an older store up to date.

    Each missing version runs in its own transaction, which also sets `Meta.version`: a migration that fails leaves
    the store at the version before it.
    """
    stored = store.query(q.GET_META)
    old = stored[0]["version"] if stored else None
    if old is not None and old > m.SCHEMA_VERSION:
        raise StoreTooNew("This store was made by a newer Intendora. Update the app.")
    for statement in DDL:
        store.query(statement)
    store.query(META, {"version": m.SCHEMA_VERSION})
    for version in sorted(v for v in MIGRATIONS if old is not None and old < v <= m.SCHEMA_VERSION):
        store.transaction(lambda tx, v=version: (MIGRATIONS[v](tx), tx.query(q.SET_META_VERSION, {"version": v})))
    store.query(q.SET_APP_VERSION, {"app_version": intendora.__version__})
