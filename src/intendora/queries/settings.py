"""The Cypher of settings: one file per subject (folded from reads_5a1, step10_10f).

Each block below keeps the words of the file it came from; no statement changed.
"""

# ---- The Cypher of what the rest of Settings reads.
LIVE_HABITS_FOR_SETTINGS = "MATCH (h:Node:Habit) WHERE h.archived_at IS NULL AND h.role IS NULL RETURN h.id AS id, h.title AS title ORDER BY h.title, h.id"
WEEKLY_REVIEW_DAYS = (
    "MATCH (h:Node:Habit) WHERE h.role = 'weekly_review' AND h.archived_at IS NULL RETURN h.schedule_weekdays AS days"
)
