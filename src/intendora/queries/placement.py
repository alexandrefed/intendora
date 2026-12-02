"""The Cypher of placement: one file per subject (folded from step10_10a1, step10_10b1).

Each block below keeps the words of the file it came from; no statement changed.
"""

from intendora import model as m

# ---- Statements of step 10a1: a link found by its id, and changed by its id, whatever its type (architecture 8.2, edit_link).
_kinds = ("SUPPORTS", "REQUIRES", "BLOCKS")
LINK_BY_ID_10A1 = {
    t: f"MATCH (a:Node)-[r:{t} {{id: $id}}]->(b:Node) RETURN a.id AS from_id, b.id AS to_id, properties(r) AS props"
    for t in _kinds
    if t in m.LINK_TYPES
}
UPDATE_LINK_BY_ID_10A1 = {
    t: f"MATCH (a:Node)-[r:{t} {{id: $id}}]->(b:Node) SET r = $props RETURN count(r) AS n"
    for t in _kinds
    if t in m.LINK_TYPES
}

# ---- Statements of step 10b1: placing, moving, retiring and archiving, and making goals live (architecture 8.2, Story 9.2).
_kinds = ("SUPPORTS", "REQUIRES", "BLOCKS")
LIVE_LINK_OF_TYPE_10B1 = {
    t: f"MATCH (a:Node {{id: $from_id}})-[r:{t}]->(b:Node {{id: $to_id}}) WHERE r.ended_at IS NULL RETURN r.id AS id"
    for t in _kinds
    if t in m.LINK_TYPES
}
LIVE_LINKS_TOUCHING_10B1 = {
    t: f"MATCH (a:Node)-[r:{t}]->(b:Node) WHERE (a.id = $id OR b.id = $id) AND r.ended_at IS NULL "
    "RETURN a.id AS from_id, b.id AS to_id, properties(r) AS props ORDER BY r.id"
    for t in _kinds
    if t in m.LINK_TYPES
}
LIVE_SUPPORT_CHILDREN_10B1 = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node {id: $id}) WHERE r.ended_at IS NULL AND c.archived_at IS NULL "
    "RETURN count(c) AS n"
)
ARCHIVE_NODE_10B1 = "MATCH (n:Node {id: $id}) SET n.archived_at = $at RETURN count(n) AS n"
SET_LIVE_10B1 = "MATCH (n:Goal {id: $id}) SET n.live = $live RETURN count(n) AS n"
IS_RELATED_GOAL_10B1 = (
    "MATCH (g:Goal {id: $id})-[r:SUPPORTS]->(c:Goal {centre: true}) WHERE r.ended_at IS NULL AND g.archived_at IS NULL "
    "RETURN count(r) AS n"
)
LIVE_RELATED_GOALS_10B1 = (
    "MATCH (g:Goal)-[r:SUPPORTS]->(c:Goal {centre: true}) "
    "WHERE r.ended_at IS NULL AND g.archived_at IS NULL AND coalesce(g.live, true) = true RETURN count(g) AS n"
)

# the record of a grouping (`group_under`): what it moved, so reversing it can put it back
EVENT_AFTER_GROUP = "MATCH (e:Event {id: $id}) RETURN e.after_json AS after_json"
