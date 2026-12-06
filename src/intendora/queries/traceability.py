"""The Cypher of the lists of `read_traceability`."""

TRACE_BLOCKING = (
    "MATCH (b:Node)-[r:BLOCKS]->(m:Node:Milestone) WHERE r.ended_at IS NULL AND r.satisfied_at IS NULL "
    "AND m.archived_at IS NULL AND b.archived_at IS NULL "
    "RETURN m.id AS milestone, b.id AS blocker ORDER BY m.id, b.id"
)
TRACE_LINKS = {
    kind: (
        f"MATCH (a:Node)-[r:{kind}]->(b:Node) WHERE r.ended_at IS NULL AND a.archived_at IS NULL AND b.archived_at IS NULL "
        "RETURN a.id AS from_id, b.id AS to_id, r.reason AS reason, r.reason_source AS source ORDER BY a.id, b.id"
    )
    for kind in ("SUPPORTS", "REQUIRES", "BLOCKS")
}
TRACE_DONE_ON_DAY = (
    "MATCH (e:Event {kind: 'done'})-[:ON]->(n:Node) WHERE e.day = $day AND NOT EXISTS { MATCH (e)<-[:REVERSES]-(:Event) } "
    "RETURN DISTINCT n.id AS id ORDER BY n.id"
)
TRACE_WAYS_UP = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node) WHERE r.ended_at IS NULL RETURN c.id AS child, p.id AS parent "
    "UNION ALL MATCH (s:Node)-[r:STEP_OF]->(q:Node) WHERE r.ended_at IS NULL RETURN s.id AS child, q.id AS parent"
)
TRACE_CENTRE = "MATCH (g:Node:Goal {role: 'centre'}) WHERE g.archived_at IS NULL RETURN g.id AS id LIMIT 1"

# the titles of the nodes a traceability answer names, for the page (which shows names, never ids)
TRACE_TITLES = "MATCH (n:Node) WHERE n.id IN $ids RETURN n.id AS id, n.title AS title"

# a link whose node was never asked a reason carries an empty reason with the source `not_asked`: that is not an empty reason to refuse
EMPTY_REASON_LINKS_OF_ASKED = (
    "MATCH (a:Node)-[r:SUPPORTS]->(b:Node) WHERE (a.id = $id OR b.id = $id) AND r.ended_at IS NULL "
    "AND r.reason IS NOT NULL AND trim(r.reason) = '' AND coalesce(r.reason_source, '') <> 'not_asked' RETURN r.id AS id ORDER BY r.id"
)
