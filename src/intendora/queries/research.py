"""The Cypher of research references: a `:ResearchRef` record kept beside a goal, never a `:Node` (so no grid count or audit sees it)."""

RESEARCH_CONSTRAINTS = {
    "a_research_reference_has_one_id": "CREATE CONSTRAINT a_research_reference_has_one_id IF NOT EXISTS FOR (r:ResearchRef) REQUIRE r.id IS UNIQUE",
}
CREATE_RESEARCH_REF = "CREATE (r:ResearchRef) SET r = $props RETURN r.id AS id"
RESEARCH_REFS_OF = "MATCH (r:ResearchRef {node_id: $id}) RETURN properties(r) AS props ORDER BY r.seq DESC"
