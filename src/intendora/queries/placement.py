"""The Cypher of placement: one file per subject (folded from step10_10a1, step10_10b1).

Each block below keeps the words of the file it came from; no statement changed.
"""

from intendora import model as m

# ---- Statements: a link found by its id, and changed by its id, whatever its type (`edit_link`).
_kinds = ("SUPPORTS", "REQUIRES", "BLOCKS")
LINK_BY_ID = {
    t: f"MATCH (a:Node)-[r:{t} {{id: $id}}]->(b:Node) RETURN a.id AS from_id, b.id AS to_id, properties(r) AS props"
    for t in _kinds
    if t in m.LINK_TYPES
}
UPDATE_LINK_BY_ID = {
    t: f"MATCH (a:Node)-[r:{t} {{id: $id}}]->(b:Node) SET r = $props RETURN count(r) AS n"
    for t in _kinds
    if t in m.LINK_TYPES
}

# ---- Statements: placing, moving, retiring and archiving, and making goals live.
_kinds = ("SUPPORTS", "REQUIRES", "BLOCKS")
LIVE_LINK_OF_TYPE = {
    t: f"MATCH (a:Node {{id: $from_id}})-[r:{t}]->(b:Node {{id: $to_id}}) WHERE r.ended_at IS NULL RETURN r.id AS id"
    for t in _kinds
    if t in m.LINK_TYPES
}
LIVE_LINKS_TOUCHING = {
    t: f"MATCH (a:Node)-[r:{t}]->(b:Node) WHERE (a.id = $id OR b.id = $id) AND r.ended_at IS NULL "
    "RETURN a.id AS from_id, b.id AS to_id, properties(r) AS props ORDER BY r.id"
    for t in _kinds
    if t in m.LINK_TYPES
}
LIVE_SUPPORT_CHILDREN = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node {id: $id}) WHERE r.ended_at IS NULL AND c.archived_at IS NULL "
    "RETURN count(c) AS n"
)
SET_LIVE = "MATCH (n:Node:Goal {id: $id}) SET n.live = $live RETURN count(n) AS n"
IS_RELATED_GOAL = (
    "MATCH (g:Node:Goal {id: $id})-[r:SUPPORTS]->(c:Node:Goal {role: 'centre'}) WHERE r.ended_at IS NULL AND g.archived_at IS NULL "
    "RETURN count(r) AS n"
)
LIVE_RELATED_GOALS = (
    "MATCH (g:Node:Goal)-[r:SUPPORTS]->(c:Node:Goal {role: 'centre'}) "
    "WHERE r.ended_at IS NULL AND g.archived_at IS NULL AND coalesce(g.live, true) = true RETURN count(g) AS n"
)

# the record of a grouping (`group_under`): what it moved, so reversing it can put it back
EVENT_AFTER_GROUP = "MATCH (e:Event {id: $id}) RETURN e.after_json AS after_json"

# who holds a position under a goal (a swap sends that one to wait)
HOLDER_OF_POSITION_FULL_BLOCK = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node {id: $parent}) WHERE r.ended_at IS NULL AND r.position = $position "
    "RETURN c.id AS id, properties(r) AS link"
)
# the goals that support the centre, in rank order
RELATED_GOALS_OF_THE_CENTRE = (
    "MATCH (g:Node:Goal)-[r:SUPPORTS]->(c:Node:Goal {role: 'centre'}) WHERE r.ended_at IS NULL AND g.archived_at IS NULL "
    "RETURN g.id AS id, properties(g) AS props, r.rank AS rank, r.leverage AS leverage ORDER BY r.rank, g.id"
)
