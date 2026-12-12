"""The fixed vocabulary of the data model.

Labels, link types and event kinds are written into Cypher text only from these tables, never from file text.
"""

import dataclasses
import re

NODE_TYPES = ("Goal", "Milestone", "Quest", "Step", "Habit", "Note")
LABELS = {t: t for t in NODE_TYPES}  # the file's `type` is looked up here before it reaches a query
LINK_TYPES = ("SUPPORTS", "REQUIRES", "BLOCKS", "STEP_OF", "FOLLOWS")
LINK_TYPES_WITH_REASON = ("SUPPORTS", "REQUIRES", "BLOCKS", "FOLLOWS")
EVENT_KINDS = (
    "done", "skipped", "undone", "planned_today", "not_today", "extra", "acknowledged", "achieved", "reopened", "replaced",
    "delivered", "proposed", "proposal_confirmed", "proposal_rejected", "changed", "reflection", "low_capacity", "guide_edited",
)  # fmt: skip

FORMAT = "intendora-grid/1"
SCHEMA_VERSION = 7
RELATE_DB_VERSION = "1.5.0"  # the database library this program is built for
DEFAULT_DAY_START = "04:00"

ID_FORM = re.compile(r"^[a-z][a-z0-9-]{1,63}$")
ACTOR_FORM = re.compile(r"^(person|agent:[a-z0-9][a-z0-9-]*)$")
AGENT_NAME_FORM = re.compile(r"^[a-z0-9][a-z0-9-]*$")
OWNER_FORM = re.compile(r"^(person|agent:[a-z0-9][a-z0-9_-]*)$")
CLOCK_FORM = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

SPECIAL_ROLES = (
    "centre",
    "pillar",
    "later",
)  # a Goal's `role`: one field, so a goal is never live and set aside at once


def lasting_pillar(props):
    """GR37: a pillar kept up for good has no test of done, no successor, and is never ready or confirmed. A pillar with no `lasting` yet is one.

    The one place every rule reads the kind from: `finishing_pillar` is its other half."""
    return props.get("role") == "pillar" and props.get("lasting") is not False


def finishing_pillar(props):
    """GR37: a pillar with a finish line: it can be confirmed reached, and the next pillar named takes its square."""
    return props.get("role") == "pillar" and props.get("lasting") is False


# Position 1..8 -> reading index 0..8 of a 3x3 block, the centre at 4. Positions run clockwise from the top-left.
READING_INDEX = {1: 0, 2: 1, 3: 2, 4: 5, 5: 8, 6: 7, 7: 6, 8: 3}
CENTRE_CELL = 4

# What the grid file may carry on a node, beside the keys every node has.
COMMON_KEYS = ("id", "type", "title", "important", "urgent", "owner", "description", "title_original", "image")
TYPE_KEYS = {
    "Goal": (
        "test_of_done", "told_as", "lasting", "centre", "live", "target_date", "date_precision", "floor", "floor_date", "stretch", "colour", "icon",
        "purposes", "look_back", "obstacles", "predecessor_id", "placement_reason",
        "placement_reason_source", "role", "whose_goal", "why_theirs", "flags",
        "habits_choice", "habits_asked_on", "goals_chosen_on", "ring_checked_on", "next_step", "review_weekday",
        "finish_line_now", "finish_line_now_on",
    ),
    "Milestone": ("test_of_done", "target_date", "date_precision", "floor", "floor_date", "stretch", "predecessor_id", "placement_reason",
                  "placement_reason_source", "daily_target"),
    "Quest": ("result", "daily_target", "due_date"),
    "Step": ("due_date", "decision", "predecessor_id", "placement_reason", "placement_reason_source", "minutes", "picked",
             "comes_back", "habit_offer_answered"),
    "Habit": (
        "minimum", "daily_target", "mode", "time_slots", "schedule", "when_where", "month_result", "role",
        "how_often_said", "days_said", "evening",
    ),
    "Note": ("title", "let_go_at"),
}  # fmt: skip
LINK_KEYS = {
    "SUPPORTS": ("type", "from", "to", "reason", "reason_source", "reason_words", "position", "rank"),
    "REQUIRES": ("type", "from", "to", "reason", "reason_source"),
    "BLOCKS": ("type", "from", "to", "reason", "reason_source"),
    "STEP_OF": ("type", "step", "quest", "pos"),
}
SETTINGS_KEYS = (
    "time_zone", "day_start", "daily_time", "worst_day", "review_weekday", "grid_time_and_place", "morning_sentence",
    "worst_day_note", "agent_company", "sharpest_hours", "path", "start_goal", "days_a_week", "rhythm_offer_declined_on",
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
# The questions whose proposals are candidate Habits or Steps for related goals that Session 4 has not kept yet.
SESSION_3_CANDIDATE_QUESTIONS = ("3.1", "3.7")
PROPOSAL_STATUSES = ("waiting", "confirmed", "rejected")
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
SCHEDULE_KINDS = ("daily", "weekdays", "weekly", "monthly")
STEP_MINUTES = (5, 15, 30, 60)  # the sizes a step may have
ROLES = ("weekly_review", "monthly_revision")
MODES = ("count", "time_slots")

DATE_KEYS = ("target_date", "floor_date", "due_date")


def purpose_property(key):
    """The stored name of a `purposes` entry: some carry a `purpose_` prefix, some do not."""
    bare = ("sentence_by_date", "sentence_for_others", "named_person", "why_more", "price", "price_worth_it")
    return key if key in bare else f"purpose_{key}"


_NESTED = {"purposes", "look_back", "obstacles", "schedule"}
_FLATTENED = {
    "look_back_json",
    "schedule_kind",
    "schedule_weekdays",
    "schedule_nth",
    "schedule_weekday",
    "schedule_per_week",
}
# Properties the loader owns on a node: it may set or remove these and leaves every other property alone.
NODE_FILE_KEYS = frozenset(
    (set(COMMON_KEYS) - {"type"})
    | ({k for keys in TYPE_KEYS.values() for k in keys} - _NESTED)
    | _FLATTENED
    | {purpose_property(k) for k in PURPOSE_KEYS}
)
SETTINGS_FILE_KEYS = frozenset(SETTINGS_KEYS)


# ---------------------------------------------------------------- the schema table: the one place that says what a node needs
MAIN_GOAL_KEY = "Make this the main goal"  # the page's button and the refusals that point to it
MOVE_KEY = "Move under another pillar"  # the page's key on a Habit's card, the only thing the page moves; refusals name no other
REASON_IS_SAID = "A goal's card has no reason field: the person says a reason in the chat, and the AI saves it with `save` as the answer to the question about that goal."  # w55: what an AI tells the person about changing a kept reason


@dataclasses.dataclass(frozen=True)
class Field:
    name: str  # the stored property
    kind: str  # "text" | "date" | "choice" | "square" | "weekdays" | "number" | "list" | "plans" | "ref" (an id; choices are the types it may name)
    words: str  # what the field holds, in plain words (the tool's parameter text; never how to judge an answer)
    choices: tuple[str, ...] = ()
    not_yet_known: bool = True  # False where the setup needs a real value
    real_to_keep: bool = False  # `Not yet known` may be saved, but the setup still asks for a real value
    appends: bool = False  # a save adds the new words after the stored ones, never over them


@dataclasses.dataclass(frozen=True)
class NodeType:
    name: str
    to_create: tuple[
        str, ...
    ]  # what a create must carry (the store refuses one without them; the tests' world builds its bodies from it)
    under: tuple[
        str, ...
    ]  # the parent types allowed (SUPPORTS_PAIRS reads them); () for a Goal, which takes `role` instead
    fields: tuple[Field, ...]


LOOK_BACK_AREAS = (
    "body", "mind", "learning", "relationships_and_community", "meaning_and_values", "habits_and_environment", "money",
    "luck", "rest", "the_goals_own_craft",
)  # fmt: skip
_TITLE = Field("title", "text", "the node's title, in the person's words", not_yet_known=False)
_IMPORTANT = Field("important", "bool", "whether the person says this matters most")
_URGENT = Field("urgent", "bool", "whether the person says this cannot wait")
SCHEMA = {
    t.name: t
    for t in (
        NodeType(
            "Goal",
            ("title", "role"),
            (),
            (
                _TITLE,
                Field("role", "choice", "what the goal is to the person", SPECIAL_ROLES, not_yet_known=False),
                Field("test_of_done", "text", "how the person will know it is done", not_yet_known=False),
                Field("target_date", "date", "the day or month the goal is to be reached"),
                Field(
                    "predecessor_id", "ref", "the id of the goal or milestone this one follows", ("Goal", "Milestone")
                ),
                Field("told_as", "text", "the goal in the person's own words", appends=True),
                Field("why_theirs", "text", "why this goal is the person's own"),
                Field("whose_goal", "choice", "whose goal it is", WHOSE_GOAL),
                Field(
                    "flags",
                    "list",
                    "what the person said that lightens the questions, in plain words",
                    tuple(
                        (
                            "someone_elses_goal",
                            "not_in_their_hands",
                            "little_time",
                            "tired_of_trying",
                            "no_date_yet",
                            "no_test_yet",
                        )
                    ),
                ),
                # the later parts (lane 5): the stored property is the name; a `look_back_` field is the look back's one answer
                Field("floor", "text", "the least that would still count as a real result by the date"),
                Field("stretch", "text", "a remarkable result by the same date"),
                Field(
                    "look_back_closest_done", "text", "what the person has already done that comes closest to this goal"
                ),
                Field(
                    "look_back_successes_what", "text", "a time the person reached something hard, and what they did"
                ),
                Field("look_back_successes_area", "choice", "what that success leaned on most", LOOK_BACK_AREAS),
                Field(
                    "look_back_setbacks_what_happened",
                    "text",
                    "a time something wanted did not work out, and what happened",
                ),
                Field(
                    "look_back_setbacks_differently", "text", "which parts of that setback were in the person's control"
                ),
                Field(
                    "look_back_habits_in_the_way_habit", "text", "a habit of today that gets in the way of this goal"
                ),
                Field("look_back_likely_story", "text", "the most likely story of why the goal was not reached"),
                Field("look_back_reference_case", "text", "someone who did something like this, and how long it took"),
                Field(
                    "look_back_help_needed",
                    "text",
                    "what help the person will need: information, advice, someone to check in",
                ),
                Field(
                    "look_back_still_possible_answer",
                    "choice",
                    "how possible the goal feels by its date",
                    ("quite_possible", "possible_if_something_changes"),
                ),
                Field(
                    "look_back_still_possible_change",
                    "choice",
                    "what the person would change",
                    ("move_the_date", "take_the_floor_as_the_goal", "keep_it_as_it_is"),
                ),
                Field("sentence_for_others", "text", "what the goal will have done for other people by its date"),
                Field(
                    "purpose_for_others_counted",
                    "text",
                    "who else benefits, and what they will have that they lack now",
                ),
                Field("purpose_for_others_uncounted", "text", "what will change for them that cannot be counted"),
                Field("named_person", "text", "one real person the goal is for"),
                Field("price", "text", "what the person will say no to, to make room for the goal"),
                Field(
                    "price_worth_it", "choice", "whether the person still chooses it knowing the price", PRICE_WORTH_IT
                ),
                Field(
                    "obstacles",
                    "plans",
                    "the obstacle plans, each a when (what happens) and an i_will (what the person will do)",
                ),
                Field("parked_reason", "text", "why the goal waits for now: what the person says no to, so that what"),
                Field("parked_floor", "text", "the least the person keeps up for the goal while it waits"),
                Field(
                    "placement_reason",
                    "text",
                    "how this goal helps the main goal once it takes its predecessor's place",
                ),
                Field(
                    "goals_chosen_on",
                    "date",
                    "the day the person last chose which goals to work on",
                    not_yet_known=False,
                ),
                Field(
                    "ring_checked_on",
                    "date",
                    "the day the person last checked whether the pillars around the main goal still look right",
                    not_yet_known=False,
                ),
                Field(
                    "habits_asked_on",
                    "date",
                    "the day the person last went over the habits after choosing to start with fewer",
                    not_yet_known=False,
                ),
                Field("next_step", "text", "the next step toward the goal"),
                Field(
                    "habits_choice",
                    "choice",
                    "whether the person keeps all the habits or starts with fewer",
                    ("keep_all_of_these", "start_with_fewer"),
                ),
            ),
        ),
        NodeType(
            "Milestone",
            ("title",),
            ("Goal", "Milestone"),
            (
                _TITLE,
                Field("test_of_done", "text", "how the person will know the milestone is reached", not_yet_known=False),
                Field("target_date", "date", "the day or month the milestone is to be reached", real_to_keep=True),
                Field(
                    "predecessor_id", "ref", "the id of the goal or milestone this one follows", ("Goal", "Milestone")
                ),
                _IMPORTANT,
                _URGENT,
            ),
        ),
        NodeType(
            "Step",
            ("title",),
            ("Milestone", "Goal"),
            (
                _TITLE,
                Field(
                    "square",
                    "square",
                    "which of the eight squares around its parent the step takes",
                    real_to_keep=True,
                ),
                Field("due_date", "date", "the day the step is due"),
                Field("decision", "text", "the yes or no the answer to this step lets the person decide"),
                Field("owner", "text", "who the step belongs to, when it is not a square on the grid"),
                Field("minutes", "number", "how many minutes the step takes: 5, 15, 30 or 60"),
                Field("picked", "number", "the place the person gives this step in the order of the day, 1 first"),
                Field("comes_back", "bool", "whether the person said this step comes back"),
                _IMPORTANT,
                _URGENT,
            ),
        ),
        NodeType(
            "Habit",
            ("title",),
            ("Goal",),
            (
                _TITLE,
                Field("minimum", "text", "the smallest version of the habit that still counts", not_yet_known=False),
                Field(
                    "schedule",
                    "weekdays",
                    "the days of the week the habit is done, or daily, or a number of times a week on any day such as 2 a week",
                    real_to_keep=True,
                ),
                Field("when_where", "text", "when and where the habit is done", not_yet_known=False),
                Field("daily_target", "number", "how many times a day the habit is done"),
                Field("month_result", "text", "the result the person expects from the habit within a month"),
                Field("role", "choice", "the review a habit is, when it is one", ROLES),
                Field(
                    "evening",
                    "bool",
                    "whether the habit is done late in the day, so it is marked the next morning for the day before",
                ),
                _IMPORTANT,
                _URGENT,
            ),
        ),
        NodeType(
            "Note",
            ("title",),
            (),  # a note sits under nothing: the words are kept as said
            (Field("title", "text", "what the person said, in their words", not_yet_known=False),),
        ),
        NodeType(
            "Quest",
            ("title",),
            ("Goal", "Milestone"),
            (
                _TITLE,
                Field("result", "text", "the one result the series ends with", not_yet_known=False),
                Field("due_date", "date", "the day the quest is due"),
                _IMPORTANT,
                _URGENT,
            ),
        ),
        NodeType(  # the person's one settings record: updated by `save`, never created
            "Settings",
            (),
            (),
            (
                Field(
                    "review_weekday",
                    "choice",
                    "the day of the week the person looks back over the week; it is not stored: it sets the weekly review Habit",
                    WEEKDAYS,
                    real_to_keep=True,
                ),
                Field(
                    "weekly_review_title",
                    "text",
                    "with the review day: the title of the weekly review Habit in the person's language; it is not stored on the settings",
                ),
                Field(
                    "monthly_revision_title",
                    "text",
                    "with the review day: the title of the monthly revision Habit in the person's language; it is not stored on the settings",
                ),
                Field(
                    "daily_time",
                    "text",
                    "how much time the person can give on an ordinary day, as a number of minutes or in their words",
                ),
                Field("days_a_week", "number", "how many days a week the person means to show up, 1 to 7"),
                Field(
                    "sharpest_hours",
                    "choice",
                    "the hours of the day the person feels sharpest",
                    tuple(h.replace(" ", "_") for h in SHARPEST_HOURS),
                ),
                Field("grid_time_and_place", "text", "when and where the person looks at their grid each day"),
                Field("worst_day", "list", "the habits the person keeps up on their worst day, by id"),
                Field("worst_day_note", "text", "what the person says about their worst day"),
                Field("morning_sentence", "text", "a short sentence the person would like to read each morning"),
                Field(
                    "path", "choice", "the way the setup goes for this person"
                ),  # its choices are the guide's Path nodes
                Field("agent_company", "choice", "which AI agent keeps the person company", AGENT_COMPANY),
                Field("start_goal", "ref", "the goal the person starts with", ("Goal",)),
            ),
        ),
    )
}
# SUPPORTS: child type -> the parent types it may support, read from SCHEMA's `under` (a Goal takes a Goal; a Habit hangs under a Goal only, GR24)
SUPPORTS_PAIRS = {"Goal": ("Goal",), **{t.name: t.under for t in SCHEMA.values() if t.under}}

# A field the setup asks: a file that does not list it leaves the person's answer as it is, instead of clearing it.
SETUP_FIELDS = frozenset(f.name for row in SCHEMA.values() for f in row.fields) - {
    "title",
    "predecessor_id",
    "placement_reason",
}  # the file removes a successor by leaving these out
