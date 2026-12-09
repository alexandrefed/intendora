"""The constraints, the index and the schema version. The only module that runs DDL.

Every statement is `IF NOT EXISTS`, so running them again is quiet. The constraint name is the instruction a
person reads when the database refuses a write, so each is a plain-English sentence.
Goal `test_of_done` is never NOT NULL: a pillar has none.
"""

import json
import logging
import re
from datetime import date

import intendora
from intendora import content
from intendora import model as m
from intendora import queries as q
from intendora.ops import follows, guide_graph, obstacles
from intendora.ops.context import context_for
from intendora.ops.events import append_event, to_json
from intendora.queries import guide as guide_queries
from intendora.queries import research as research_queries

NODE = "(n:Node)"
DROPPED = (
    "a_milestone_needs_a_test_of_done", "a_milestone_needs_a_date", "a_habit_needs_a_minimum",
    "one_draft_per_question_item", "there_is_one_setup_run", "a_starting_group_has_one_key", "one_successor_per_node",
)  # fmt: skip
SETUP_TYPES = ("Goal", "Milestone", "Step", "Habit", "Note")
DDL = [
    f"CREATE CONSTRAINT a_node_needs_a_unique_id IF NOT EXISTS FOR {NODE} REQUIRE n.id IS UNIQUE",
    f"CREATE CONSTRAINT a_node_needs_a_title IF NOT EXISTS FOR {NODE} REQUIRE n.title IS NOT NULL",
    f"CREATE CONSTRAINT a_title_is_text IF NOT EXISTS FOR {NODE} REQUIRE n.title IS :: STRING",
    *(f"DROP CONSTRAINT {name} IF EXISTS" for name in DROPPED),  # the rule moved into setup_schema
    *(
        f"CREATE CONSTRAINT a_{t.lower()}_has_one_id IF NOT EXISTS FOR (n:{t}) REQUIRE n.id IS UNIQUE"
        for t in SETUP_TYPES
    ),
    "CREATE CONSTRAINT a_note_needs_its_words IF NOT EXISTS FOR (n:Note) REQUIRE n.title IS NOT NULL",
    "CREATE CONSTRAINT a_square_is_a_number IF NOT EXISTS FOR ()-[r:SUPPORTS]-() REQUIRE r.position IS :: INTEGER",
    "MATCH (n:Goal) WHERE n.role IS NULL SET n.role = CASE WHEN n.centre = true THEN 'centre' ELSE 'pillar' END RETURN count(n) AS n",  # goals of an older store take the role they had
    "MATCH (n:Goal) WHERE n.centre IS NOT NULL SET n.centre = null RETURN count(n) AS n",  # the role is the one fact of the main goal
    "CREATE CONSTRAINT a_goal_needs_a_role IF NOT EXISTS FOR (n:Goal) REQUIRE n.role IS NOT NULL",
    "CREATE CONSTRAINT a_quest_needs_a_result IF NOT EXISTS FOR (n:Quest) REQUIRE n.result IS NOT NULL",
    "CREATE CONSTRAINT a_node_has_one_successor IF NOT EXISTS FOR ()-[r:FOLLOWS]-() REQUIRE r.after_id IS UNIQUE",
    "CREATE CONSTRAINT a_node_follows_one_node IF NOT EXISTS FOR ()-[r:FOLLOWS]-() REQUIRE r.follower_id IS UNIQUE",
    "CREATE CONSTRAINT what_comes_next_needs_a_reason IF NOT EXISTS FOR ()-[r:FOLLOWS]-() REQUIRE r.reason IS NOT NULL",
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
    "CREATE CONSTRAINT a_proposal_has_one_id IF NOT EXISTS FOR (p:Proposal) REQUIRE p.id IS UNIQUE",
    "CREATE CONSTRAINT a_connection_has_one_id IF NOT EXISTS FOR (c:Connection) REQUIRE c.id IS UNIQUE",
    "CREATE CONSTRAINT a_token_is_used_once IF NOT EXISTS FOR (c:Connection) REQUIRE c.token_hash IS UNIQUE",
    "CREATE CONSTRAINT an_obstacle_has_one_id IF NOT EXISTS FOR (o:Obstacle) REQUIRE o.id IS UNIQUE",
    "CREATE INDEX event_day IF NOT EXISTS FOR (e:Event) ON (e.day)",
    *guide_queries.GUIDE_CONSTRAINTS.values(),
    *research_queries.RESEARCH_CONSTRAINTS.values(),
]

META = "MERGE (m:Meta {key: 'schema'}) ON CREATE SET m.version = $version, m.seq = 0 RETURN m.version AS version"


class StoreTooNew(Exception):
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


def migrate_pillars(tx):
    """GR32: the roles `ring` and `basic` become `pillar`; a pillar's test of done and date go to a note in the same words; `ongoing` goes; the guide is replaced, each note keeping its question."""
    from intendora.ops import setup_save

    ctx = context_for(tx.query, "system", "migration")
    tx.query("MATCH (n:Goal) WHERE n.role IN ['ring', 'basic'] SET n.role = 'pillar' RETURN count(n) AS n")
    for row in tx.query(
        "MATCH (n:Goal {role: 'pillar'}) WHERE n.test_of_done IS NOT NULL OR n.target_date IS NOT NULL RETURN properties(n) AS props ORDER BY n.id"
    ):
        setup_save.pillar_words_to_note(tx, ctx, row["props"])
    tx.query("MATCH (n:Goal) WHERE n.ongoing IS NOT NULL REMOVE n.ongoing RETURN count(n) AS n")
    _proposals_to_pillars(tx, ctx)
    guide_graph.replace(tx, content.packaged_script(), ctx, "Guide replaced by the pillars update (schema 5)")


def _proposals_to_pillars(tx, ctx):
    """A proposal for a goal holds the role the store held: `ring` and `basic` become `pillar`, `ongoing` goes, and a pillar's line and date become a note in the same words."""
    from intendora.ops import setup_save

    for row in tx.query("MATCH (p:Proposal) RETURN p.id AS id, p.payload_json AS payload ORDER BY p.id"):
        try:
            payload = json.loads(row["payload"] or "{}")
        except ValueError:
            continue
        if payload.get("type") != "Goal":
            continue
        after = {k: v for k, v in payload.items() if k != "ongoing"}
        if after.get("role") in ("ring", "basic"):
            after["role"] = "pillar"
        if after.get("role") == "pillar" and (after.get("test_of_done") or after.get("target_date")):
            setup_save.keep_words_as_note(tx, ctx, after)
            for name in ("test_of_done", "target_date", "date_precision"):
                after.pop(name, None)
        if after != payload:
            tx.query(q.UPDATE_PROPOSAL, {"id": row["id"], "props": {"payload_json": to_json(after)}})


_DAY_WORDS = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def migrate_lasting(tx):
    """GR37: each pillar takes `lasting`. A pillar whose finish line 0.3.2 moved into a Note (the Note's text starts with the pillar's title, then ` · `) gets
    that line back as its test of done, and its date when the Note holds one, and is a finishing pillar (`lasting` false); the Note stays. Every other pillar is lasting."""
    tx.query("MATCH (n:Goal {role: 'pillar'}) WHERE n.lasting IS NULL SET n.lasting = true RETURN count(n) AS n")
    for row in tx.query(
        "MATCH (n:Goal {role: 'pillar'}) WHERE n.test_of_done IS NULL AND n.target_date IS NULL RETURN n.id AS id, n.title AS title ORDER BY n.id"
    ):
        for note in tx.query(
            "MATCH (x:Note) WHERE x.title STARTS WITH $prefix RETURN x.title AS title ORDER BY x.id",
            {"prefix": f"{row['title']} \u00b7 "},
        ):
            words = note["title"][len(row["title"]) + 3 :].split(" \u00b7 ")
            day = words.pop() if words and _DAY_WORDS.match(words[-1]) else None
            line = " \u00b7 ".join(words).strip()
            if not line:
                continue  # a note that holds only a date gives no finish line: the pillar stays a lasting one
            props = {"test_of_done": line, "lasting": False}
            if day:
                props["target_date"] = date.fromisoformat(day)
            tx.query("MATCH (n:Goal {id: $id}) SET n += $props RETURN n.id AS id", {"id": row["id"], "props": props})
            break


def _carries(after_json, reason):
    try:
        return json.loads(after_json or "null").get("placement_reason") == reason
    except (ValueError, AttributeError):
        return False


def _words_of_a_placement(tx, node_id, props):
    """The reason and source an already placed follower was given: on the node, else on the `replaced` event that moved it off the node."""
    if props.get("placement_reason"):
        return props["placement_reason"], props.get("placement_reason_source")
    for row in tx.query(q.REPLACED_BEFORE_ON_NODE, {"id": node_id}):
        try:
            before = json.loads(row["before_json"] or "null") or {}
        except ValueError:
            continue
        if before.get("placement_reason"):
            return before["placement_reason"], before.get("placement_reason_source") or "person"
    return None, None


def migrate_follows(tx):
    """GR52: each node's `predecessor_id` property becomes a FOLLOWS link carrying its words (an archived node's link is ended); no events."""
    ctx = context_for(tx.query, "system", "migration")
    for row in tx.query(q.NODES_WITH_PREDECESSOR_ID):
        node_id, predecessor = row["id"], row["predecessor_id"]
        tx.query(q.REMOVE_PREDECESSOR_ID, {"id": node_id})
        if not tx.query(q.NODE_BY_ID, {"id": predecessor}):
            logging.getLogger("intendora.errors").error(
                "a node followed %s, which is not a node: %s", predecessor, node_id
            )
            continue
        words, source = _words_of_a_placement(tx, node_id, row["props"])
        follows.put(tx, ctx, node_id, predecessor, reason=words, source=source)
        if row["props"].get("archived_at") is not None:
            follows.end(tx, ctx, node_id)


MIGRATIONS = {
    2: migrate_placement_reason_source,
    3: guide_graph.migrate_seed,
    4: obstacles.migrate_text_to_nodes,
    5: migrate_pillars,
    6: migrate_lasting,
    7: migrate_follows,
}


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
    guide_graph.seed_if_absent(store)  # a new store, or one that lost its guide, starts from the packaged seed
    guide_graph.reseed_if_older(
        store
    )  # an older guide is replaced while no setup has started, else kept with a warning
    store.query(q.SET_APP_VERSION, {"app_version": intendora.__version__})
