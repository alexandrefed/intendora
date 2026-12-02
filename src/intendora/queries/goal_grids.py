"""The Cypher of goal grids: one file per subject (folded from day_7d, step9_not_broken_down).

Each block below keeps the words of the file it came from; no statement changed.
"""

# ---- Statements of step 7d: which Goals on the day offer their goal grid.
# The Goals among `$ids` at least one of whose positioned children has positioned children of its own.
# Positioned is a live link holding a position and not waiting for one.
GOALS_WITH_GRANDCHILD = (
    "MATCH (g:Goal)<-[r1:SUPPORTS]-(m:Node)<-[r2:SUPPORTS]-(x:Node) "
    "WHERE r1.ended_at IS NULL AND r1.position IS NOT NULL AND coalesce(r1.waiting, false) = false "
    "AND r2.ended_at IS NULL AND r2.position IS NOT NULL AND coalesce(r2.waiting, false) = false "
    "AND g.archived_at IS NULL AND m.archived_at IS NULL AND x.archived_at IS NULL "
    "AND g.id IN $ids "
    "RETURN DISTINCT g.id AS id"
)

# ---- Statements of the not-broken-down step: which Goals have something under them (EXPERIENCE.md, `Live Goal not yet broken down`).
# the Goals with a Milestone or a Step under them: a live link from a node that is not archived. A Habit placed in the block does not count.
GOALS_BROKEN_DOWN = (
    "MATCH (c:Node)-[r:SUPPORTS]->(g:Goal) "
    "WHERE r.ended_at IS NULL AND c.archived_at IS NULL AND (c:Milestone OR c:Step) "
    "RETURN DISTINCT g.id AS id"
)
