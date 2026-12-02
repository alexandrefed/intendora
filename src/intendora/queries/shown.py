"""Statements of step 15n: what the app showed once, recorded on the Settings or on a node (architecture AD-21, 8.2 note_shown)."""

NOTE_SHOWN_SETTING = {
    prop: f"MATCH (s:Settings {{key: 'settings'}}) SET s.{prop} = $value RETURN count(s) AS n"
    for prop in ("morning_strip_shown_day", "low_capacity_suggestion_shown_day", "revisit_at_first_monthly")
}
NOTE_SHOWN_NODE = {
    prop: f"MATCH (n:Node {{id: $id}}) SET n.{prop} = $value RETURN count(n) AS n"
    for prop in ("date_question_for", "date_review_listed_for")
}
