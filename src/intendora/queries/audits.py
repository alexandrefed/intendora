"""Statements of slice 5b2: the daily question and the audits (Story 4.2; architecture 7.7 "Drift detection", 8.2)."""

SET_DAILY_QUESTION_ASKED_5B2 = (
    "MATCH (s:Settings {key: 'settings'}) SET s.daily_question_last_asked = $day RETURN count(s) AS n"
)
# audits: each one only reads, and returns ids, never the person's words
AUDIT_EMPTY_REASONS_5B2 = (
    "MATCH (a:Node)-[r]->(b:Node) WHERE type(r) IN ['SUPPORTS', 'REQUIRES', 'BLOCKS'] AND r.ended_at IS NULL "
    "AND r.reason IS NOT NULL AND trim(r.reason) = '' AND coalesce(r.reason_source, '') <> 'not_asked' "
    "RETURN a.id AS node_id, r.id AS link_id ORDER BY r.id"
)
AUDIT_PARENT_LIES_5B2 = (
    "MATCH (a:Node)-[r:SUPPORTS]->(b:Node) WHERE r.parent_id IS NOT NULL AND r.parent_id <> b.id "
    "RETURN a.id AS node_id, r.id AS link_id ORDER BY r.id"
)
AUDIT_EVENT_DAYS_5B2 = (
    "MATCH (e:Event) WHERE e.at IS NOT NULL AND e.day IS NOT NULL AND e.recorded_late IS NULL "
    "RETURN e.id AS event_id, e.at AS at, e.day AS day, head([(e)-[:ON]->(n:Node) | n.id]) AS node_id ORDER BY e.seq"
)
AUDIT_ORPHAN_EVENTS_5B2 = "MATCH (e:Event) WHERE NOT (e)-[:ON]->() RETURN e.id AS event_id ORDER BY e.seq"
AUDIT_TITLES_5B2 = "MATCH (n:Node) WHERE n.archived_at IS NULL AND n.title IS NOT NULL RETURN n.id AS node_id, n.title AS title ORDER BY n.id"
