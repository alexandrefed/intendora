"""The Cypher of connections: one file per subject (folded from connections_5b, records_5b1).

Each block below keeps the words of the file it came from; no statement changed.
"""

# ---- The Cypher of slice 5b: the `:Connection` record of one connected AI (architecture 7.5).
CREATE_CONNECTION = "CREATE (c:Connection) SET c = $props RETURN c.id AS id"
GET_CONNECTION = "MATCH (c:Connection {id: $id}) RETURN properties(c) AS props"
GET_CONNECTION_BY_HASH = "MATCH (c:Connection {token_hash: $token_hash}) RETURN properties(c) AS props"
GET_OAUTH_CONNECTION = (
    "MATCH (c:Connection {kind: 'oauth', oauth_client_id: $client_id, oauth_subject: $subject}) "
    "RETURN properties(c) AS props"
)
GET_LIVE_PAIRED_CONNECTION = (
    "MATCH (c:Connection {kind: 'oauth', oauth_client_id: $client_id, oauth_subject: 'pair'}) "
    "WHERE c.revoked_at IS NULL RETURN properties(c) AS props"
)
LIST_CONNECTIONS = "MATCH (c:Connection) RETURN properties(c) AS props ORDER BY c.created_at, c.id"
LIVE_SLUGS = "MATCH (c:Connection) WHERE c.revoked_at IS NULL RETURN c.slug AS slug"
UPDATE_CONNECTION = "MATCH (c:Connection {id: $id}) SET c += $props RETURN c.id AS id"

# ---- Statements of slice 5b1: what one AI connection recorded, and what it reversed (Story 4.2, architecture AD-7).
# The latest change this connection recorded (by `seq`), and whether anything already reverses it.
LATEST_RECORDED_THROUGH_5B1 = (
    "MATCH (e:Event) WHERE e.via = $via AND e.op = 'record_event' "
    "RETURN e.id AS id, e.actor AS actor, e.seq AS seq, EXISTS { MATCH (e)<-[:REVERSES]-(:Event) } AS reversed "
    "ORDER BY e.seq DESC LIMIT 1"
)
# The event a reversal with this key reversed (so a retry of `reverse_last` replays instead of stepping back).
REVERSED_BY_KEY_5B1 = (
    "MATCH (u:Event {idempotency_key: $key})-[:REVERSES]->(e:Event) WHERE u.op = 'reverse_event' "
    "RETURN e.id AS id, e.actor AS actor"
)
