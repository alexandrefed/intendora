"""The Cypher of slice 5b: the `:Connection` record of one connected AI (architecture 7.5)."""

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
