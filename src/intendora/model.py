"""The fixed vocabulary of the data model (architecture 7.1 to 7.7 and 21).

Labels, link types and event kinds are written into Cypher text only from these tables, never from file text.
"""

import re

NODE_TYPES = ("Goal", "Milestone", "Quest", "Step", "Habit")
LABELS = {t: t for t in NODE_TYPES}  # the file's `type` is looked up here before it reaches a query
LINK_TYPES = ("SUPPORTS", "REQUIRES", "BLOCKS", "STEP_OF")
LINK_TYPES_WITH_REASON = ("SUPPORTS", "REQUIRES", "BLOCKS")
EVENT_KINDS = (
    "done", "skipped", "undone", "planned_today", "extra", "acknowledged", "achieved", "reopened", "replaced",
    "delivered", "proposed", "proposal_confirmed", "proposal_rejected", "changed", "reflection", "low_capacity",
)  # fmt: skip

FORMAT = "intendora-grid/1"
SCHEMA_VERSION = 2
RELATE_DB_VERSION = "1.5.0"  # the database library this program is built for
DEFAULT_DAY_START = "04:00"

ID_FORM = re.compile(r"^[a-z][a-z0-9-]{1,63}$")
ACTOR_FORM = re.compile(r"^(person|agent:[a-z0-9][a-z0-9-]*)$")
AGENT_NAME_FORM = re.compile(r"^[a-z0-9][a-z0-9-]*$")
OWNER_FORM = re.compile(r"^(person|agent:[a-z0-9][a-z0-9_-]*)$")
CLOCK_FORM = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

# SUPPORTS: child type -> the parent types it may support (architecture 7.4)
SUPPORTS_PAIRS = {
    "Goal": ("Goal",),
    "Milestone": ("Goal", "Milestone"),
    "Quest": ("Goal", "Milestone"),
    "Step": ("Goal", "Milestone"),
    "Habit": ("Goal", "Milestone"),
}

# Position 1..8 -> reading index 0..8 of a 3x3 block, the centre at 4. Positions run clockwise from the top-left.
READING_INDEX = {1: 0, 2: 1, 3: 2, 4: 5, 5: 8, 6: 7, 7: 6, 8: 3}
CENTRE_CELL = 4

# What the grid file may carry on a node, beside the keys every node has.
COMMON_KEYS = ("id", "type", "title", "important", "urgent", "owner", "description", "title_original", "image")
TYPE_KEYS = {
    "Goal": (
        "test_of_done", "told_as", "ongoing", "centre", "live", "target_date", "floor", "floor_date", "stretch", "colour", "icon",
        "purposes", "look_back", "obstacles", "predecessor_id", "placement_reason",
        "placement_reason_source",
    ),
    "Milestone": ("test_of_done", "target_date", "floor", "floor_date", "stretch", "predecessor_id", "placement_reason",
                  "placement_reason_source"),
    "Quest": ("result", "daily_target", "due_date"),
    "Step": ("due_date", "decision", "predecessor_id", "placement_reason", "placement_reason_source"),
    "Habit": (
        "minimum", "daily_target", "mode", "time_slots", "schedule", "when_where", "month_result", "role",
    ),
}  # fmt: skip
LINK_KEYS = {
    "SUPPORTS": ("type", "from", "to", "reason", "reason_source", "position", "rank"),
    "REQUIRES": ("type", "from", "to", "reason", "reason_source"),
    "BLOCKS": ("type", "from", "to", "reason", "reason_source"),
    "STEP_OF": ("type", "step", "quest", "pos"),
}
SETTINGS_KEYS = (
    "time_zone", "day_start", "daily_time", "worst_day", "review_weekday", "grid_time_and_place", "morning_sentence",
    "worst_day_note", "agent_company", "sharpest_hours",
)  # fmt: skip
SHARPEST_HOURS = ("morning", "midday", "afternoon", "evening", "it varies")  # 6.7c's choices (excellence brief 5)
# What the connector's `read_settings` may show an AI: the settings the person sees on the page, never a secret, key or token.
AI_SETTINGS_KEYS = (
    *SETTINGS_KEYS,
    "pending_time_zone",
    "pending_day_start",
    "pending_from_day",
    "ai_reads_why",
    "palette",
)
# The questions whose proposals are candidate Habits or Steps for related goals that Session 4 has not kept yet (architecture 8.3).
SESSION_3_CANDIDATE_QUESTIONS = ("3.1", "3.7")
PROPOSAL_STATUSES = ("waiting", "confirmed", "rejected", "depends_on_rejected")
AGENT_COMPANY = ("daily_question", "weekly_review", "nothing")
PURPOSE_KEYS = (
    "for_me_counted", "for_me_uncounted", "for_others_counted", "for_others_uncounted", "sentence_by_date",
    "sentence_for_others", "named_person", "why_more", "price", "price_worth_it", "whose_goal", "my_part",
)  # fmt: skip
PRICE_WORTH_IT = ("yes", "no", "not_sure")
LOOK_BACK_KEYS = (
    "successes", "setbacks", "habits_in_the_way", "closest_done", "likely_story", "reference_case", "help_needed",
)  # fmt: skip
# The names setup script 2 stores beyond the grid file's own keys (the file validator does not carry them yet).
STILL_POSSIBLE_KEYS = ("answer", "change", "reason")
EXTRA_NAMES = (
    "purposes.reasons",
    "links[].leverage",
    "parked_reason",
    "parked_floor",
    "unfinished",
    "moved_most_on",
    *(f"look_back.still_possible.{k}" for k in STILL_POSSIBLE_KEYS),
)
SUCCESS_AREAS = ("mind", "skills", "health", "daily_life")
WHOSE_GOAL = ("mine", "expected")
COLOUR_FORM = re.compile(r"^#[0-9a-fA-F]{6}$")
REASON_SOURCE_FORM = re.compile(r"^(person|not_yet_known|suggested:system|suggested:agent:[a-z0-9][a-z0-9_-]*)$")
NOT_YET_KNOWN = "Not yet known"
NOT_ASKED = "not_asked"  # the source of a link whose node was never asked a reason: its reason is empty and the page shows no reason line
SCHEDULE_KINDS = ("daily", "weekdays", "monthly")
ROLES = ("weekly_review", "monthly_revision")
MODES = ("count", "time_slots")

DATE_KEYS = ("target_date", "floor_date", "due_date")


def purpose_property(key):
    """The stored name of a `purposes` entry (architecture 7.3 and 21): some carry a `purpose_` prefix, some do not."""
    bare = ("sentence_by_date", "sentence_for_others", "named_person", "why_more", "price", "price_worth_it")
    return key if key in bare else f"purpose_{key}"


_NESTED = {"purposes", "look_back", "obstacles", "schedule"}
_FLATTENED = {
    "look_back_json",
    "obstacles_json",
    "schedule_kind",
    "schedule_weekdays",
    "schedule_nth",
    "schedule_weekday",
}
# Properties the loader owns on a node: it may set or remove these and leaves every other property alone.
NODE_FILE_KEYS = frozenset(
    (set(COMMON_KEYS) - {"type"})
    | ({k for keys in TYPE_KEYS.values() for k in keys} - _NESTED)
    | _FLATTENED
    | {purpose_property(k) for k in PURPOSE_KEYS}
)
SETTINGS_FILE_KEYS = frozenset(SETTINGS_KEYS)
