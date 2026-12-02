"""The Cypher of keep: one file per subject (folded from keep_12b, setup_reopen).

Each block below keeps the words of the file it came from; no statement changed.
"""

# ---- The Cypher of slice 12b: what `Keep these answers` reads and the few things it writes besides nodes, links and events.
KEEP_CENTRE = "MATCH (g:Goal {centre: true}) WHERE g.archived_at IS NULL RETURN properties(g) AS props"
KEEP_EVENTS_SINCE = (
    "MATCH (e:Event) WHERE e.seq > $seq AND e.op = 'keep_session' "
    "RETURN e.id AS id, e.seq AS seq, e.kind AS kind, e.day AS day, e.link_id AS link_id, "
    "head([(e)-[:ON]->(n:Node) | n.id]) AS node_id ORDER BY e.seq"
)
KEEP_SET_CAME_THROUGH = "MATCH (e:Event {id: $id}) SET e.came_through = $names RETURN e.id AS id"
KEEP_SUPPORTS_BETWEEN = (
    "MATCH (a:Node {id: $from_id})-[r:SUPPORTS]->(b:Node {id: $to_id}) RETURN properties(r) AS props"
)
KEEP_USED_POSITIONS = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node {id: $parent}) "
    "WHERE r.ended_at IS NULL AND r.position IS NOT NULL RETURN r.position AS position"
)

# ---- Statements of the reopening of a kept part (architecture 8.3: "A kept session can be reopened; its changes are then ordinary edits").
# the Keeps of the setup, newest first: each event records the command and the answers it consumed
KEEP_EVENTS_REOPEN = (
    "MATCH (e:Event {op: 'keep_session', kind: 'changed'})-[:ON]->(:Settings) "
    "RETURN e.id AS id, e.seq AS seq, e.after_json AS after_json ORDER BY e.seq DESC"
)
# the operation an event came from, and what it recorded
EVENT_OP_REOPEN = "MATCH (e:Event {id: $id}) RETURN e.op AS op, e.after_json AS after_json"
# every event written since a `seq`, whatever wrote it (a write that also moves a Habit lists both its events)
EVENTS_SINCE_ANY_REOPEN = (
    "MATCH (e:Event) WHERE e.seq > $seq "
    "RETURN e.id AS id, e.seq AS seq, e.kind AS kind, e.day AS day, head([(e)-[:ON]->(n:Node) | n.id]) AS node_id ORDER BY e.seq"
)
