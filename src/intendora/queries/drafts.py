"""The Cypher of drafts: one file per subject (folded from drafts_5c, step14_14a, step7_setup_drafts_2).

Each block below keeps the words of the file it came from; no statement changed.
"""

# ---- The Cypher of slice 5c: the `:Draft` record of one answer, and the one check the completion of the setup needs (architecture 8.3).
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
COUNT_OPEN_DRAFTS = "MATCH (d:Draft {session: $session, scope: $scope, status: 'open'}) RETURN count(d) AS n"
OPEN_DRAFT_COUNTS = (
    "MATCH (d:Draft) WHERE d.status = 'open' RETURN d.session AS session, d.scope AS scope, count(d) AS n"
)
DELETE_DRAFTS = "MATCH (d:Draft) WHERE d.key IN $keys DETACH DELETE d RETURN count(d) AS n"

# the completion test of 8.3: a live link with no reason (a missing reason counts as none; `Not yet known` is a reason)
LINKS_WITHOUT_REASON = (
    "MATCH ()-[r:SUPPORTS]->() WHERE r.ended_at IS NULL AND (r.reason IS NULL OR trim(r.reason) = '') "
    "RETURN count(r) AS n"
)

# ---- Statements of step 14a: what the person has written so far, for the prompt of a pasted proposal (architecture 8.2 `read_paste_prompt`).
PERSON_DRAFTS_OF_SESSION_SCOPE_14A = (
    "MATCH (d:Draft {session: $session, scope: $scope}) WHERE d.written_by = 'person' AND d.rev >= 1 "
    "AND d.status <> 'skipped' RETURN d.question AS question, d.item AS item, d.value_json AS value_json "
    "ORDER BY d.question, d.item"
)

# ---- Statements of the setup-drafts-2 step: the second link of a node to the nearest Milestone (Story 7.6) and withdrawing a draft item.
# the numbers of the Milestones named at 5.3 for one goal: the highest is the nearest
MILESTONE_ITEMS_OF_SCOPE = "MATCH (d:Draft {question: '5.3', scope: $scope}) RETURN d.item AS item"
