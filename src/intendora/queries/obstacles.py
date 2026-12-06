"""The Cypher of obstacle plans (ADR 0008): one `(:Obstacle)-[:OBSTACLE_OF]->(:Goal)` for each "When ___, I will ___" line.

An Obstacle is not a `Node`: no query of the grid, the graph or a count matches it. Only these statements name it.
"""

OBSTACLES_OF = (
    "MATCH (o:Obstacle)-[:OBSTACLE_OF]->(:Node:Goal {id: $goal}) "
    "RETURN o.when_words AS `when`, o.i_will_words AS i_will ORDER BY o.position"
)
CREATE_OBSTACLE = (
    "MATCH (g:Node:Goal {id: $goal}) "
    "CREATE (o:Obstacle {id: $id, when_words: $when, i_will_words: $i_will, position: $position})-[:OBSTACLE_OF]->(g) "
    "RETURN o.id AS id"
)
DELETE_OBSTACLES_OF = "MATCH (o:Obstacle)-[:OBSTACLE_OF]->(:Node:Goal {id: $goal}) DETACH DELETE o RETURN count(o) AS n"
GOALS_WITH_PLANS = "MATCH (:Obstacle)-[:OBSTACLE_OF]->(g:Node:Goal) RETURN DISTINCT g.id AS id"
COUNT_OBSTACLES_OF = "MATCH (o:Obstacle)-[:OBSTACLE_OF]->(:Node:Goal {id: $goal}) RETURN count(o) AS n"
GOALS_WITH_OBSTACLE_TEXT = (
    "MATCH (g:Node:Goal) WHERE g.obstacles_json IS NOT NULL RETURN g.id AS id, g.obstacles_json AS text"
)
CLEAR_OBSTACLE_TEXT = "MATCH (g:Node:Goal {id: $goal}) REMOVE g.obstacles_json RETURN g.id AS id"
ALL_OBSTACLES = (
    "MATCH (o:Obstacle)-[:OBSTACLE_OF]->(g:Node:Goal) "
    "RETURN o.id AS id, g.id AS goal, o.when_words AS `when`, o.i_will_words AS i_will, o.position AS position "
    "ORDER BY g.id, o.position"
)
