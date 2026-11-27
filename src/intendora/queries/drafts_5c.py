"""The Cypher of slice 5c: the `:Draft` record of one answer, and the one check the completion of the setup needs (architecture 8.3)."""

GET_DRAFT = "MATCH (d:Draft {key: $key}) RETURN properties(d) AS props"
GET_DRAFTS_OF_QUESTION_ITEM = (
    "MATCH (d:Draft {question: $question, item: $item}) RETURN properties(d) AS props ORDER BY d.key"
)
CREATE_DRAFT = "CREATE (d:Draft) SET d = $props RETURN d.key AS key"
UPDATE_DRAFT = "MATCH (d:Draft {key: $key}) SET d += $props RETURN d.key AS key"
SET_DRAFT_STATUS = "MATCH (d:Draft {key: $key}) SET d.status = $status RETURN d.key AS key"
LIST_DRAFTS_OF_SESSION_SCOPE = (
    "MATCH (d:Draft {session: $session, scope: $scope}) RETURN properties(d) AS props ORDER BY d.key"
)
COUNT_OPEN_DRAFTS = (
    "MATCH (d:Draft {session: $session, scope: $scope, status: 'open'}) RETURN count(d) AS n"
)
OPEN_DRAFT_COUNTS = (
    "MATCH (d:Draft) WHERE d.status = 'open' RETURN d.session AS session, d.scope AS scope, count(d) AS n"
)
DELETE_DRAFTS = "MATCH (d:Draft) WHERE d.key IN $keys DETACH DELETE d RETURN count(d) AS n"

# the completion test of 8.3: a live link with no reason (a missing reason counts as none; `Not yet known` is a reason)
LINKS_WITHOUT_REASON = (
    "MATCH ()-[r:SUPPORTS]->() WHERE r.ended_at IS NULL AND (r.reason IS NULL OR trim(r.reason) = '') "
    "RETURN count(r) AS n"
)
