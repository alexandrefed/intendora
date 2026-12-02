"""The Cypher of setup: one file per subject (folded from setup_5apos, setup_fixreh1, setup_fixreh3, step12_later_park, step13_full_block).

Each block below keeps the words of the file it came from; no statement changed.
"""

# ---- The Cypher of slice 5a-position: what the setup position and the parts' `needs` look at in the store.
RELATED_GOALS_OF_THE_CENTRE = (
    "MATCH (g:Goal)-[r:SUPPORTS]->(c:Goal {centre: true}) WHERE r.ended_at IS NULL AND g.archived_at IS NULL "
    "RETURN g.id AS id, properties(g) AS props, r.rank AS rank, r.leverage AS leverage ORDER BY r.rank, g.id"
)
HABITS_UNDER_A_GOAL = (
    "MATCH (h:Habit)-[r:SUPPORTS]->(g:Node {id: $id}) WHERE r.ended_at IS NULL RETURN h.id AS id ORDER BY r.rank, h.id"
)
ALL_HABITS = "MATCH (h:Habit) WHERE h.archived_at IS NULL RETURN h.id AS id ORDER BY h.id"
# the person's own Habits: the weekly review and monthly revision Habits (a `role`) are the app's, never asked of in a setup part
PERSON_HABITS = "MATCH (h:Habit) WHERE h.archived_at IS NULL AND h.role IS NULL RETURN h.id AS id ORDER BY h.id"

# ---- The Cypher of the handles after a Keep: the goal a setup handle (`new:4.1.1`) was kept as.
GOAL_BY_SETUP_HANDLE = "MATCH (g:Goal) WHERE g.setup_handle = $handle RETURN g.id AS id ORDER BY g.id"

# ---- The Cypher of fix-rehearsal-3 (and the setup-events read of fix-rehearsal-2): the links whose empty reason is a fault, and the Settings events of the setup.
SETTINGS_SETUP_EVENTS = (
    "MATCH (e:Event)-[:ON]->(:Settings {key: 'settings'}) WHERE e.op IN ['open_session', 'keep_session', 'skip_session'] "
    "RETURN e.day AS day, e.before_json AS before_json, e.after_json AS after_json ORDER BY e.seq"
)

# a link whose node was never asked a reason carries an empty reason with the source `not_asked`: that is not an empty reason to refuse
EMPTY_REASON_LINKS_OF_ASKED = (
    "MATCH (a:Node)-[r:SUPPORTS]->(b:Node) WHERE (a.id = $id OR b.id = $id) AND r.ended_at IS NULL "
    "AND r.reason IS NOT NULL AND trim(r.reason) = '' AND coalesce(r.reason_source, '') <> 'not_asked' RETURN r.id AS id ORDER BY r.id"
)

# the completion test of 8.3 with the same exception: a link whose node was never asked a reason is not a link without one
LINKS_WITHOUT_REASON_ASKED = (
    "MATCH ()-[r:SUPPORTS]->() WHERE r.ended_at IS NULL AND (r.reason IS NULL OR trim(r.reason) = '') "
    "AND coalesce(r.reason_source, '') <> 'not_asked' RETURN count(r) AS n"
)

# ---- Statements of the later-park step: the ideas set aside with `Not now, later` (UX 00-setup-overview; script L.0).
# the numbers already given to the ideas of one scope, so the next one can be one past the highest
LATER_IDEA_ITEMS_OF_SCOPE = "MATCH (d:Draft {question: 'L.0', scope: $scope}) RETURN d.item AS item"

# ---- Statements of node full-block: who holds a position under a goal (a swap sends that one to wait).
HOLDER_OF_POSITION_FULL_BLOCK = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node {id: $parent}) WHERE r.ended_at IS NULL AND r.position = $position "
    "RETURN c.id AS id, properties(r) AS link"
)
