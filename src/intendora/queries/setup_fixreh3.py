"""The Cypher of fix-rehearsal-3 (and the setup-events read of fix-rehearsal-2): the links whose empty reason is a fault, and the Settings events of the setup."""

SETTINGS_SETUP_EVENTS = (
    "MATCH (e:Event)-[:ON]->(:Settings {key: 'settings'}) WHERE e.op IN ['open_session', 'keep_session', 'skip_session'] "
    "RETURN e.day AS day, e.before_json AS before_json, e.after_json AS after_json ORDER BY e.seq"
)

# a link whose node was never asked a reason carries an empty reason with the source `not_asked`: that is not an empty reason to refuse
EMPTY_REASON_LINKS_OF_ASKED = (
    "MATCH (a:Node)-[r:SUPPORTS]->(b:Node) WHERE (a.id = $id OR b.id = $id) AND r.ended_at IS NULL "
    "AND r.reason IS NOT NULL AND trim(r.reason) = '' AND coalesce(r.reason_source, '') <> 'not_asked' RETURN r.id AS id ORDER BY r.id"
)

# the completion test of 8.3 with the same exception: a link whose node was never asked a reason is not a link without one
LINKS_WITHOUT_REASON_ASKED = (
    "MATCH ()-[r:SUPPORTS]->() WHERE r.ended_at IS NULL AND (r.reason IS NULL OR trim(r.reason) = '') "
    "AND coalesce(r.reason_source, '') <> 'not_asked' RETURN count(r) AS n"
)
