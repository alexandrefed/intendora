"""Statements of the FOLLOWS link: what comes next, from the next node to the one it follows (written only by ops/follows.py)."""

LIVE_FOLLOWS_OF = "MATCH (n:Node {id: $id})-[r:FOLLOWS]->(p:Node) WHERE r.ended_at IS NULL RETURN p.id AS to_id, properties(r) AS link"
ENDED_FOLLOWS_BETWEEN = (
    "MATCH (n:Node {id: $id})-[r:FOLLOWS]->(p:Node {id: $to}) WHERE r.ended_at IS NOT NULL "
    "RETURN properties(r) AS link ORDER BY r.ended_at DESC LIMIT 1"
)
UPDATE_FOLLOWS_BY_ID = "MATCH (:Node)-[r:FOLLOWS {id: $id}]->(:Node) SET r = $props RETURN count(r) AS n"
LIVE_FOLLOWS = "MATCH (a:Node)-[r:FOLLOWS]->(b:Node) WHERE r.ended_at IS NULL RETURN a.id AS from_id, b.id AS to_id"
NODES_WITH_PREDECESSOR_ID = (
    "MATCH (n:Node) WHERE n.predecessor_id IS NOT NULL "
    "RETURN n.id AS id, n.predecessor_id AS predecessor_id, properties(n) AS props ORDER BY n.id"
)
REMOVE_PREDECESSOR_ID = "MATCH (n:Node {id: $id}) REMOVE n.predecessor_id RETURN count(n) AS n"
REPLACED_BEFORE_ON_NODE = "MATCH (e:Event {kind: 'replaced'})-[:ON]->(n:Node {id: $id}) RETURN e.before_json AS before_json ORDER BY e.seq DESC"
