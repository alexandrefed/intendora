"""The rules of the layer, in plain words, for an AI that is about to write (architecture 8.2 `read_rules`).

`constraints` is what the store says it enforces NOW (`SHOW CONSTRAINTS`), each with a sentence made from what it tests, so a rule
added later is listed without a change here. `rules` are the layer's own refusals, by their ids. `done_is_an_event` says where a
Done lives. A read only.
"""

# The layer's own rules by the ids a refusal carries. Plain words; nothing here is Cypher.
RULES = {
    "a_position_is_1_to_8": "A position on a grid is a whole number from 1 to 8.",
    "a_parent_has_at_most_eight_positioned_children": "A parent has room for eight children on its grid, no more.",
    "one_node_per_position_under_a_parent": "Under one parent, each position holds one node.",
    "one_step_per_place_in_a_quest": "In one Quest, each place in the order holds one Step.",
    "a_link_needs_a_reason": "Every link says why, in words.",
    "a_reason_cannot_be_empty": "A reason is never left empty. A link whose reason is not known yet says so in words.",
    "that_link_is_not_allowed_between_these_types": "A link joins only the kinds of node the grid allows: a Goal supports a Goal; a Milestone, Quest, Step or Habit supports a Goal or a Milestone.",
    "a_habit_cannot_be_a_blocker": "A Habit is never done, so it cannot block or be required.",
    "only_the_person_makes_a_reason_theirs": "A reason counts as the person's words only when the person wrote it.",
    "a_milestone_needs_a_date": "A Milestone has a target date.",
    "a_milestone_needs_a_test_of_done": "A Milestone says how the person will know it is done.",
    "a_habit_needs_a_daily_target": "A Habit has a daily target.",
    "a_node_must_be_linked_to_something": "Every node supports something, so it has a way up to the centre Goal.",
    "there_is_exactly_one_centre": "There is exactly one centre Goal.",
    "the_centre_is_never_ongoing": "The centre Goal is never an ongoing Goal.",
    "an_ongoing_goal_is_never_confirmed": "A Goal marked ongoing has no end to confirm.",
    "a_node_is_confirmed_once": "A Goal or Milestone is confirmed once.",
    "a_step_is_done_once": "A Step is done once; undo the Done to change it.",
    "a_resting_square_needs_plan_for_today_or_do_it_anyway": "A square that is resting today takes a Done only after it is planned for today, or done anyway.",
    "a_quest_takes_its_steps_in_order": "The Steps of a Quest are taken in order.",
    "a_write_names_its_door": "Every write says which door it came through: the page, the command line or an agent.",
    "a_command_is_recorded_once": "A command carries a key, and the same key is never recorded twice.",
    "this_connection_is_read_only": "A connection that may only read cannot write.",
    "done_is_an_event": "A Done is an event on a square; no field says that something is done.",
}

DONE_QUERY = (
    "MATCH (e:Event {kind: 'done'})-[:ON]->(n:Node) WHERE NOT EXISTS { MATCH (e)<-[:REVERSES]-(:Event) } "
    "RETURN n.id AS node, e.day AS day, e.actor AS actor ORDER BY e.seq DESC LIMIT 20"
)
DONE_TEXT = (
    "A Done is an event, not a field: each one is an event of kind done on a Habit, Step or Quest, and an undo is another "
    "event that reverses it. To find what was done, read the events; this query lists the latest twenty Dones that nobody undid."
)

_KINDS = {
    "NODE_PROPERTY_EXISTENCE": "Every {things} has a {props}.",
    "RELATIONSHIP_PROPERTY_EXISTENCE": "Every {things} has a {props}.",
    "NODE_PROPERTY_UNIQUENESS": "No two {things} share the same {props}.",
    "RELATIONSHIP_PROPERTY_UNIQUENESS": "No two {things} share the same {props}.",
    "NODE_PROPERTY_TYPE": "The {props} of a {things} is a {kind}.",
    "RELATIONSHIP_PROPERTY_TYPE": "The {props} of a {things} is a {kind}.",
}
_TYPE_WORDS = {"STRING": "piece of text", "DATE": "date", "ZONED DATETIME": "date and time with its zone"}


def _words(text):
    return str(text).replace("_", " ")


def _sentence(row):
    labels = list(row.get("labelsOrTypes") or [])
    things = " or ".join(
        _words(label).lower() + (" link" if row.get("entityType") == "RELATIONSHIP" else "") for label in labels
    )
    props = " and ".join(_words(p) for p in row.get("properties") or [])
    kind = _TYPE_WORDS.get(str(row.get("propertyType")), _words(row.get("propertyType") or "value").lower())
    template = _KINDS.get(str(row.get("type")), "The store enforces a rule on the {props} of a {things}.")
    return template.format(things=things or "record", props=props or "field", kind=kind)


def read_rules(store):
    """`{constraints, rules, done_is_an_event}`; the constraints are read from the store at this moment."""
    constraints = [
        {"name": row["name"], "columns": list(row["properties"]), "text": _sentence(row)}
        for row in sorted(store.query("SHOW CONSTRAINTS"), key=lambda r: r["name"])
    ]
    return {
        "constraints": constraints,
        "rules": [{"id": rule_id, "text": text} for rule_id, text in sorted(RULES.items())],
        "done_is_an_event": {"text": DONE_TEXT, "query": DONE_QUERY},
    }
