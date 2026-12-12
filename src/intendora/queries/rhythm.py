"""Statements of the day's rhythm: the stored size of Steps and the live pillars of the main goal."""

STEP_MINUTES = "MATCH (s:Node:Step) WHERE s.id IN $ids RETURN s.id AS id, s.minutes AS minutes"
LIVE_PILLARS = (
    "MATCH (g:Node:Goal {role: 'pillar'})-[r:SUPPORTS]->(c:Node:Goal {role: 'centre'}) "
    "WHERE r.ended_at IS NULL AND coalesce(r.waiting, false) = false AND g.archived_at IS NULL AND c.archived_at IS NULL "
    "AND coalesce(g.live, true) = true AND coalesce(g.status, '') <> 'achieved' "
    "RETURN g.id AS id, g.title AS title ORDER BY r.position, g.id"
)
