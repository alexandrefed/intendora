"""The Cypher of slice 5a-position: what the setup position and the parts' `needs` look at in the store."""

RELATED_GOALS_OF_THE_CENTRE = (
    "MATCH (g:Goal)-[r:SUPPORTS]->(c:Goal {centre: true}) WHERE r.ended_at IS NULL AND g.archived_at IS NULL "
    "RETURN g.id AS id, properties(g) AS props, r.rank AS rank, r.leverage AS leverage ORDER BY r.rank, g.id"
)
HABITS_UNDER_A_GOAL = (
    "MATCH (h:Habit)-[r:SUPPORTS]->(g:Node {id: $id}) WHERE r.ended_at IS NULL RETURN h.id AS id ORDER BY r.rank, h.id"
)
ALL_HABITS = "MATCH (h:Habit) WHERE h.archived_at IS NULL RETURN h.id AS id ORDER BY h.id"
