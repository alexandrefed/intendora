"""The Cypher of goal grids: one file per subject (folded from day_7d, step9_not_broken_down).

Each block below keeps the words of the file it came from; no statement changed.
"""

# ---- Statements: which Goals on the day offer their goal grid.
# The Goals among `$ids` at least one of whose positioned children has positioned children of its own.
# Positioned is a live link holding a position and not waiting for one.
GOALS_WITH_GRANDCHILD = (
    "MATCH (g:Node:Goal)<-[r1:SUPPORTS]-(m:Node)<-[r2:SUPPORTS]-(x:Node) "
    "WHERE r1.ended_at IS NULL AND r1.position IS NOT NULL AND coalesce(r1.waiting, false) = false "
    "AND r2.ended_at IS NULL AND r2.position IS NOT NULL AND coalesce(r2.waiting, false) = false "
    "AND g.archived_at IS NULL AND m.archived_at IS NULL AND x.archived_at IS NULL "
    "AND g.id IN $ids "
    "RETURN DISTINCT g.id AS id"
)

# ---- Statements of the not-broken-down step: which Goals have something under them.
# the Goals with a Milestone or a Step under them: a live link from a node that is not archived. A Habit placed in the block does not count.
GOALS_BROKEN_DOWN = (
    "MATCH (c:Node)-[r:SUPPORTS]->(g:Node:Goal) "
    "WHERE r.ended_at IS NULL AND c.archived_at IS NULL AND (c:Milestone OR c:Step) "
    "RETURN DISTINCT g.id AS id"
)

# ---- Statements of the Milestone's square (GR37).
MILESTONE_ITEMS = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node:Milestone) "
    "WHERE p.id IN $ids AND r.ended_at IS NULL AND r.position IS NOT NULL AND c.archived_at IS NULL "
    "RETURN p.id AS milestone, c.id AS child, c.title AS title, labels(c) AS labels, r.position AS position "
    "ORDER BY p.id, r.position, c.id"
)  # GR37: what a Milestone's square works through, in planned order: its Steps and its Quests, by position (a Quest's Steps come from QUEST_STEPS)
