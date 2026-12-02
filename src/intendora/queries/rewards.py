"""Statements of step 7e: the Dones that matter, what they earned, and the nearest Milestone of a square (decision 0010, points 3 and 4).

A Done that matters carries `"matters": true` and its `reward` in its event's `after_json` (the way `record_event` writes it), so
nothing else is stored: undoing the Done takes the reward out of every count.
"""

_MATTERS = "e.after_json CONTAINS '\"matters\": true' AND NOT EXISTS { MATCH (e)<-[:REVERSES]-(:Event) }"
REWARD_PREVIOUS = (
    f"MATCH (e:Event {{kind: 'done'}}) WHERE {_MATTERS} "
    "RETURN e.seq AS seq, e.day AS day, e.after_json AS after_json ORDER BY e.seq DESC LIMIT 1"
)
REWARD_ALL = (  # every kept Done that mattered, oldest first: the lines shown, for the 180-day guard, min_seen and the arcs (decision 0016)
    f"MATCH (e:Event {{kind: 'done'}}) WHERE {_MATTERS} "
    "RETURN e.seq AS seq, e.day AS day, e.after_json AS after_json ORDER BY e.seq"
)
REWARD_TODAY = (
    f"MATCH (e:Event {{kind: 'done'}}) WHERE e.day = $day AND {_MATTERS} "
    "RETURN e.seq AS seq, e.after_json AS after_json ORDER BY e.seq"
)
REWARD_ANY_TODAY = f"MATCH (e:Event {{kind: 'done'}}) WHERE e.day = $day AND {_MATTERS} RETURN e.id AS id LIMIT 1"
REWARD_RANK_FIRST = (
    "MATCH (n:Node {id: $id})-[r:SUPPORTS]->(p:Node) WHERE r.ended_at IS NULL AND r.rank IS NOT NULL AND p.archived_at IS NULL "
    "OPTIONAL MATCH (s:Node)-[r2:SUPPORTS]->(p) WHERE r2.ended_at IS NULL AND r2.rank IS NOT NULL AND r2.rank < r.rank AND s.archived_at IS NULL "
    "RETURN p.id AS parent, labels(p) AS labels, count(s) AS better"
)
REWARD_UP = (
    "MATCH (c:Node {id: $id})-[r:SUPPORTS]->(p:Node) WHERE r.ended_at IS NULL AND p.archived_at IS NULL "
    "RETURN p.id AS id, labels(p) AS labels, p.title AS title ORDER BY r.rank, p.id"
)
REWARD_ANY_IMPORTANT = "MATCH (n:Node) WHERE n.important = true AND n.archived_at IS NULL RETURN count(n) AS n"
