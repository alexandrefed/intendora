"""The Cypher of keeping a proposal, and of the events written since a `seq`."""

# ---- the squares a parent's live links hold, read by `ops/proposals.py`
KEEP_USED_POSITIONS = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node {id: $parent}) "
    "WHERE r.ended_at IS NULL AND r.position IS NOT NULL RETURN r.position AS position"
)

# ---- every event written since a `seq`, whatever wrote it (a write that also moves a Habit lists both its events)
EVENTS_SINCE_ANY_REOPEN = (
    "MATCH (e:Event) WHERE e.seq > $seq "
    "RETURN e.id AS id, e.seq AS seq, e.kind AS kind, e.day AS day, head([(e)-[:ON]->(n:Node) | n.id]) AS node_id ORDER BY e.seq"
)
