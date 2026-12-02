"""Statements of what comes next after a Goal or a Milestone (the follow-ups): the later changes that block undoing one."""

LATER_CHANGES_ON_NODES = (
    "MATCH (e:Event)-[:ON]->(n:Node) WHERE n.id IN $ids AND e.seq > $seq AND e.kind <> 'undone' "
    "AND NOT EXISTS { MATCH (:Event)-[:REVERSES]->(e) } RETURN e.id AS id LIMIT 1"
)
COMMAND_OF_KEY_FOLLOWUPS = (
    "MATCH (e:Event {idempotency_key: $key}) RETURN e.op AS op, e.before_json AS before_json LIMIT 1"
)
