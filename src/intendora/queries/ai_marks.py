"""The Cypher of ai marks: one file per subject (folded from ai_tag_0016, step9_marked_title).

Each block below keeps the words of the file it came from; no statement changed.
"""

# ---- `ai_suggested` on a node that came from an AI (decision 0016): set when a confirmed proposal or a kept part an AI saved makes it, read by the reward arc.
SET_AI_SUGGESTED = "MATCH (n:Node {id: $id}) SET n.ai_suggested = true RETURN n.id AS id"
AI_SUGGESTED_OF = "MATCH (n:Node {id: $id}) RETURN n.ai_suggested AS tagged"

# ---- Statements of the marked-title step: the events an AI reported, with the title of the node each is on (on today's grid or off it).
# MARKED_THROUGH_AI (queries/__init__.py, its text is pinned) plus the node's title, so the page can name a square that is not on today's grid
MARKED_THROUGH_AI_TITLED = (
    "MATCH (e:Event)-[:ON]->(x:Node) "
    "WHERE e.via STARTS WITH 'ai:' AND e.seq > $seen AND NOT EXISTS { MATCH (e)<-[:REVERSES]-(:Event) } "  # an event nothing reverses
    "RETURN e.id AS event_id, x.id AS node_id, x.title AS title, e.via AS via, e.at AS at, e.seq AS seq, e.kind AS kind, "
    "e.actor AS actor ORDER BY e.seq"
)
