"""The Cypher of proposals: one file per subject (folded from sessions_5c4, step14_14b).

Each block below keeps the words of the file it came from; no statement changed.
"""

# ---- The Cypher of slice 5c4: the `:Proposal` record of one suggestion that waits for the person (architecture 7.5, 8.2).
CREATE_PROPOSAL = "CREATE (p:Proposal) SET p = $props RETURN p.id AS id"
GET_PROPOSAL = "MATCH (p:Proposal {id: $id}) RETURN properties(p) AS props"
LIST_PROPOSALS = "MATCH (p:Proposal) RETURN properties(p) AS props ORDER BY p.created_at, p.id"
CREATE_EVENT_ON_PROPOSAL = (
    "MATCH (t:Proposal {id: $target}) CREATE (e:Event) SET e = $props CREATE (e)-[:ON]->(t) RETURN e.seq AS seq"
)
# the person's own words for a question and scope: a draft that holds a value (a suggestion alone has rev 0) and was not skipped
PERSON_DRAFTS_OF_QUESTION_SCOPE = (
    "MATCH (d:Draft {question: $question, scope: $scope}) WHERE d.written_by = 'person' AND d.rev >= 1 "
    "AND d.status <> 'skipped' RETURN count(d) AS n"
)
UPDATE_PROPOSAL = "MATCH (p:Proposal {id: $id}) SET p += $props RETURN p.id AS id"
# the proposals that name this one as something they build on, and are still waiting
PROPOSALS_BUILT_ON = (
    "MATCH (p:Proposal) WHERE $id IN coalesce(p.depends_on, []) AND p.status = 'waiting' RETURN properties(p) AS props"
)

# ---- Statements of step 14b: the proposals of one pasted batch, for the paste's one undo.
PASTE_BATCH_14B = "MATCH (p:Proposal {batch_id: $batch}) RETURN p.id AS id, p.status AS status, p.via AS via"
