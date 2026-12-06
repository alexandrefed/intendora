"""The Cypher of proposals: one file per subject (folded from sessions_5c4, step14_14b).

Each block below keeps the words of the file it came from; no statement changed.
"""

# ---- The Cypher of the `:Proposal` record of one suggestion that waits for the person.
CREATE_PROPOSAL = "CREATE (p:Proposal) SET p = $props RETURN p.id AS id"
GET_PROPOSAL = "MATCH (p:Proposal {id: $id}) RETURN properties(p) AS props"
LIST_PROPOSALS = "MATCH (p:Proposal) RETURN properties(p) AS props ORDER BY p.created_at, p.id"
CREATE_EVENT_ON_PROPOSAL = (
    "MATCH (t:Proposal {id: $target}) CREATE (e:Event) SET e = $props CREATE (e)-[:ON]->(t) RETURN e.seq AS seq"
)
UPDATE_PROPOSAL = "MATCH (p:Proposal {id: $id}) SET p += $props RETURN p.id AS id"
