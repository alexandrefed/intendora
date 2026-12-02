"""The Cypher of confirm: one file per subject (folded from step9_9c, step9_9d, step9_9e).

Each block below keeps the words of the file it came from; no statement changed.
"""

# ---- The Cypher of slice 9c: confirming a Goal or Milestone (architecture 8.2, `confirm_achieved`).
CONFIRM_SET_ACHIEVED = "MATCH (n:Node {id: $id}) SET n.status = 'achieved', n.achieved_at = $at RETURN count(n) AS n"
CONFIRM_SET_ARCHIVED = "MATCH (n:Node {id: $id}) SET n.archived_at = $at RETURN count(n) AS n"
CONFIRM_POSITIONED_LINKS = (
    "MATCH (n:Node {id: $id})-[r:SUPPORTS]->(p:Node) WHERE r.ended_at IS NULL AND r.position IS NOT NULL "
    "RETURN p.id AS parent, properties(r) AS link ORDER BY r.id"
)
CONFIRM_OPEN_CHILDREN = (
    "MATCH (c:Node)-[r:SUPPORTS]->(:Node {id: $id}) WHERE r.ended_at IS NULL AND c.archived_at IS NULL "
    "RETURN c.id AS id, labels(c) AS labels, properties(c) AS props ORDER BY r.position, c.id"
)
CONFIRM_SATISFY = {
    "REQUIRES": (
        "MATCH (a:Node)-[r:REQUIRES]->(b:Node {id: $id}) WHERE r.satisfied_at IS NULL AND r.ended_at IS NULL "
        "SET r.satisfied_at = $at RETURN r.id AS id, a.id AS from_id, b.id AS to_id"
    ),
    "BLOCKS": (
        "MATCH (a:Node {id: $id})-[r:BLOCKS]->(b:Node) WHERE r.satisfied_at IS NULL AND r.ended_at IS NULL "
        "SET r.satisfied_at = $at RETURN r.id AS id, a.id AS from_id, b.id AS to_id"
    ),
}

# ---- The Cypher of slice 9d: what the confirmation sheet reads about one Goal or Milestone (`read_node`).
# The live, not archived supporters of a node, whether or not they hold a position.
CONFIRM_SHEET_CHILDREN = (
    "MATCH (c:Node)-[r:SUPPORTS]->(:Node {id: $id}) WHERE r.ended_at IS NULL AND c.archived_at IS NULL "
    "RETURN c.id AS id, labels(c) AS labels, properties(c) AS props ORDER BY r.position, r.id, c.id"
)
# Which of the given nodes also support another live parent.
CONFIRM_SHEET_OTHER_PARENTS = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node) WHERE c.id IN $ids AND p.id <> $id AND r.ended_at IS NULL "
    "AND p.archived_at IS NULL RETURN DISTINCT c.id AS id"
)
# The effective events on the given nodes, each with the outcome of its acknowledgement (None while it waits).
CONFIRM_SHEET_EVENTS = (
    "MATCH (e:Event)-[:ON]->(s:Node) WHERE s.id IN $ids AND NOT EXISTS { MATCH (e)<-[:REVERSES]-(:Event) } "
    "RETURN s.id AS id, e.id AS eid, e.kind AS kind, e.actor AS actor, e.via AS via, e.day AS day, e.seq AS seq, "
    "e.evidence AS evidence, "
    "head([(e)<-[:ACKNOWLEDGES]-(a:Event) WHERE NOT EXISTS { MATCH (a)<-[:REVERSES]-(:Event) } | a.outcome]) AS ack "
    "ORDER BY e.seq"
)

# ---- Statements of step 9e: undoing or reopening a confirmation (architecture 8.2 `reopen`, 8.4 "What each reversal does").
# the node's `achieved` event that nothing has reversed yet, the newest
ACHIEVED_EVENT_OF_NODE_9E = (
    "MATCH (e:Event {kind: 'achieved'})-[:ON]->(n:Node {id: $id}) WHERE NOT (:Event)-[:REVERSES]->(e) "
    "RETURN e.id AS id ORDER BY e.seq DESC LIMIT 1"
)
# the event that gave a successor its place when a confirmation freed it: on the link the successor holds now
PLACEMENT_EVENT_9E = (
    "MATCH (e:Event {op: 'confirm_achieved', link_id: $link}) WHERE e.seq > $seq AND e.kind IN ['replaced', 'changed'] "
    "RETURN e.id AS id, e.kind AS kind, e.before_json AS before_json, e.after_json AS after_json ORDER BY e.seq LIMIT 1"
)
