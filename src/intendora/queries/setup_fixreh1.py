"""The Cypher of the handles after a Keep: the goal a setup handle (`new:4.1.1`) was kept as."""

GOAL_BY_SETUP_HANDLE = "MATCH (g:Goal) WHERE g.setup_handle = $handle RETURN g.id AS id ORDER BY g.id"
