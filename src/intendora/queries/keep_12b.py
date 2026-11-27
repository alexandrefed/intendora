"""The Cypher of slice 12b: what `Keep these answers` reads and the few things it writes besides nodes, links and events."""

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
