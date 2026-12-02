"""The Cypher of settings: one file per subject (folded from reads_5a1, step10_10f).

Each block below keeps the words of the file it came from; no statement changed.
"""

# ---- The Cypher of slice 5a1: the one Settings record, as the connector's `read_settings` reads it (architecture 8.2).
READ_SETTINGS = "MATCH (s:Settings {key: 'settings'}) RETURN properties(s) AS props"

# ---- The Cypher of slice 10f: what the rest of Settings reads.
LIVE_HABITS_FOR_SETTINGS = "MATCH (h:Habit) WHERE h.archived_at IS NULL AND h.role IS NULL RETURN h.id AS id, h.title AS title ORDER BY h.title, h.id"
WEEKLY_REVIEW_DAYS = (
    "MATCH (h:Habit) WHERE h.role = 'weekly_review' AND h.archived_at IS NULL RETURN h.schedule_weekdays AS days"
)
