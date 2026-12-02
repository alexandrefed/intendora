"""The Cypher of history: one file per subject (folded from reads_5a3, step5_chain_order).

Each block below keeps the words of the file it came from; no statement changed.
"""

# ---- The Cypher of slice 5a3: the chain up to the centre Goal and the history of a node or a day (architecture 8.2).
CHAIN_CENTRE = (
    "MATCH (g:Goal {centre: true}) WHERE g.archived_at IS NULL RETURN g.id AS id, properties(g) AS props LIMIT 1"
)

_EVENT_COLUMNS = (
    "e.id AS id, e.seq AS seq, e.kind AS kind, e.op AS op, e.actor AS actor, e.via AS via, e.day AS day, e.at AS at, "
    "e.time_slot AS time_slot, e.note AS note, e.evidence AS evidence"
)
_NODE_OF_EVENT = "head([(e)-[:ON]->(n:Node) | n.id]) AS node_id, head([(e)-[:ON]->(n:Node) | n.title]) AS title"
HISTORY = {
    "node": (
        f"MATCH (e:Event)-[:ON]->(n:Node {{id: $node}}) RETURN {_EVENT_COLUMNS}, n.id AS node_id, n.title AS title "
        "ORDER BY e.seq DESC"
    ),
    "node_day": (
        f"MATCH (e:Event)-[:ON]->(n:Node {{id: $node}}) WHERE e.day = $day RETURN {_EVENT_COLUMNS}, "
        "n.id AS node_id, n.title AS title ORDER BY e.seq DESC"
    ),
    "day": f"MATCH (e:Event) WHERE e.day = $day RETURN {_EVENT_COLUMNS}, {_NODE_OF_EVENT} ORDER BY e.seq DESC",
    "all": f"MATCH (e:Event) RETURN {_EVENT_COLUMNS}, {_NODE_OF_EVENT} ORDER BY e.seq DESC",
}

# ---- Statements of the chain-order step: the way up from a node, with each link's place so a path can be judged (architecture 8.2 `goal_chain`).
CHAIN_UP_PLACED = (
    "MATCH (c:Node {id: $id})-[r:SUPPORTS]->(p:Node) WHERE r.ended_at IS NULL AND p.archived_at IS NULL "
    "RETURN p.id AS parent, p.title AS title, r.reason AS reason, r.reason_source AS reason_source, "
    "r.id AS link_id, r.position AS position, coalesce(r.waiting, false) AS waiting, "
    "any(l IN labels(p) WHERE l IN ['Milestone', 'Quest']) AS through ORDER BY r.rank, r.id"
)
