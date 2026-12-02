"""The shape of every answer to a session question: one check and one plain description per question.

The table is keyed by question id, never by `kind` alone: two questions of one kind can take different values (5.o1 and 3.8b
carry `choices` yet take objects). A question the table does not name takes the shape of its `kind` (text, date, choice) and
may not carry an `answer_shape` text, because that text describes a value this module has no check for.

`check_value(question, value)` returns nothing or raises `Invalid`. A value that is exactly `{"not_yet_known": true}` is the
marker: accepted where the question's `accepts_not_yet_known` is true, refused with its own rule where it is false. A
past date is a date; the later steps decide whether a past date is allowed.
"""

import datetime
import re

from intendora.ops import Invalid

WRONG = "a_draft_value_has_the_wrong_shape"
NOT_YET = "not_yet_known_is_not_an_answer_here"
TEXT_MAX = 2000
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _wrong(message):
    return Invalid(WRONG, message, "value", "Send a value of the shape the question describes.")


def _is_marker(value):
    return isinstance(value, dict) and value.get("not_yet_known") is True and len(value) == 1


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise _wrong("A text is not blank.")
    if len(value) > TEXT_MAX:
        raise _wrong(f"A text is at most {TEXT_MAX} characters.")


def _date(value):
    if not isinstance(value, str) or not _DATE.fullmatch(value):
        raise _wrong("A date is written year-month-day, like 2027-08-31.")
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        raise _wrong("That day does not exist.") from None


def _whole(value, low, high):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise _wrong(f"A whole number from {low} to {high}.")


def _object(value, required, optional=()):
    if not isinstance(value, dict):
        raise _wrong("An object is expected.")
    missing = [k for k in required if k not in value]
    extra = [k for k in value if k not in required and k not in optional]
    if missing or extra:
        raise _wrong(
            f"The fields are {', '.join(list(required) + list(optional))}; missing {missing}, unexpected {extra}."
        )
    return value


def _list(value, minimum=1):
    if not isinstance(value, list) or len(value) < minimum:
        raise _wrong("A list is expected." if minimum == 0 else "A list with at least one entry is expected.")
    return value


def _choice(question, value):
    if not isinstance(value, str) or value not in (question.get("choices") or ()):
        raise _wrong("One of the choices, word for word.")


# ---- the checks, one per kind of value; each takes (question, value)
def check_text(question, value):  # noqa: ARG001
    _text(value)


def check_date(question, value):  # noqa: ARG001
    _date(value)


def check_choice(question, value):
    _choice(question, value)


def check_when_i_will(question, value):  # noqa: ARG001
    _text_fields(_object(value, ("when", "i_will")), ("when", "i_will"))


def check_habit_replaced(question, value):  # noqa: ARG001
    _text_fields(_object(value, ("habit", "replaced_by")), ("habit", "replaced_by"))


def _text_fields(value, names):
    for name in names:
        _text(value[name])


def check_date_choice(question, value):
    if isinstance(value, dict) and value.get("choice") == "Change my date":
        _object(value, ("choice", "target_date"))
        _date(value["target_date"])
    else:
        _object(value, ("choice",))
    _choice(question, value["choice"])


def check_handle_list(question, value):  # noqa: ARG001
    for item in _list(value, 0):
        _text(item)


def check_ranked_titles(question, value):  # noqa: ARG001
    for item in _list(value):
        entry = _object(item, ("item",)) if isinstance(item, dict) and "item" in item else _object(item, ("title",))
        _text(next(iter(entry.values())))


def check_position_map(question, value):  # noqa: ARG001
    if not isinstance(value, dict):
        raise _wrong("One map from a handle to a position is expected.")
    for handle, position in value.items():
        _text(handle)
        _whole(position, 1, 8)
    if len(set(value.values())) != len(value):
        raise _wrong("At most one goal to a position.")


def check_inside(question, value):  # noqa: ARG001
    for entry in _list(value):
        _object(entry, ("item", "inside"))
        _text(entry["item"])
        _text(entry["inside"])
        if entry["item"] == entry["inside"]:
            raise Invalid(
                "an_inside_goal_names_a_related_goal",
                "A related goal cannot sit inside itself.",
                "value",
                "Name another related goal for `inside`.",
            )


def check_milestone(question, value):  # noqa: ARG001
    _object(value, ("title", "test_of_done", "target_date"))
    for name, check in (("title", _text), ("test_of_done", _text), ("target_date", _date)):
        if not _is_marker(value[name]):  # the nearest is only refused later, when the person says `That is all`
            check(value[name])


def check_step(question, value):  # noqa: ARG001
    """The first Step: `{title|item, position}`, or, when the eight places are full, `{title|item, waiting: true}` (it waits for a place)
    or `{title|item, position, swap: true}` (it takes that place and the Step there waits). A flag is exactly `true` when present."""
    if not isinstance(value, dict):
        raise _wrong("An object is expected.")
    name = "item" if "item" in value else "title"
    flags = [flag for flag in ("waiting", "swap") if flag in value]
    for flag in flags:
        if value[flag] is not True:
            raise _wrong(f"`{flag}` is `true` when it is there.")
    if flags == ["waiting"]:
        _object(value, (name, "waiting"))
    elif flags == ["swap"]:
        _object(value, (name, "position", "swap"))
        _whole(value["position"], 1, 8)
    elif flags:
        raise _wrong("The first Step either waits for a place or swaps with one, not both.")
    else:
        _object(value, (name, "position"))
        _whole(value["position"], 1, 8)
    _text(value[name])


def check_quest(question, value):  # noqa: ARG001
    _object(value, ("title", "result", "steps"))
    _text_fields(value, ("title", "result"))
    for step in _list(value["steps"]):
        _text(step)


def check_dated_items(question, value):  # noqa: ARG001
    for entry in _list(value):
        _object(entry, ("item", "due_date"))
        _text(entry["item"])
        _date(entry["due_date"])


def check_habit_target(question, value):  # noqa: ARG001
    _object(value, ("daily_target", "mode", "time_slots"))
    _whole(value["daily_target"], 0, 1_000_000)
    if value["mode"] not in ("count", "time_slots"):
        raise _wrong("`mode` is `count` or `time_slots`.")
    slots = _list(value["time_slots"], 1 if value["mode"] == "time_slots" else 0)
    for slot in slots:
        _text(slot)


def check_schedule(question, value):  # noqa: ARG001
    kind = value.get("kind") if isinstance(value, dict) else None
    if kind == "daily":
        _object(value, ("kind",))
    elif kind == "weekdays":
        _object(value, ("kind", "weekdays"))
        for day in _list(value["weekdays"]):
            if day not in WEEKDAYS:
                raise _wrong("A weekday is its lowercase English name.")
    elif kind == "monthly":
        _object(value, ("kind", "nth", "weekday"))
        if isinstance(value["nth"], bool) or value["nth"] not in (1, 2, 3, 4, -1):
            raise _wrong("`nth` is 1 to 4, or -1 for the last.")
        if value["weekday"] not in WEEKDAYS:
            raise _wrong("A weekday is its lowercase English name.")
    else:
        raise _wrong("`kind` is `daily`, `weekdays` or `monthly`.")


def check_worst_day(question, value):  # noqa: ARG001
    _object(value, ("ticked", "note"))
    for handle in _list(value["ticked"], 0):
        _text(handle)
    if value["note"] is not None:
        _text(value["note"])


def _ticked(question, value):
    for item in _list(value, 0):
        if not isinstance(item, str) or item not in (question.get("choices") or ()):
            raise _wrong("A list of the choices ticked, each word for word.")
    if len(set(value)) != len(value):
        raise _wrong("A choice is ticked once.")


def check_tick_list(question, value):
    _ticked(question, value)


def check_handles_crossed_out(question, value):  # noqa: ARG001
    for item in _list(value, 0):
        _text(item)


def _text_or_marker(value):
    if not _is_marker(value):
        _text(value)


def check_start_with(question, value):  # noqa: ARG001
    _object(value, ("item", "because"))
    _text(value["item"])
    _text_or_marker(value["because"])


def check_another_goal(question, value):
    if isinstance(value, dict) and "choice" in value:
        _object(value, ("choice",))
        _choice(question, value["choice"])
    else:
        _object(value, ("item",))
        _text(value["item"])


def check_still_possible_change(question, value):
    _object(value, ("choice",), ("reason", "target_date"))
    _choice(question, value["choice"])
    if value.get("reason") is not None:
        _text(value["reason"])
    moving = value["choice"] == question["choices"][0]
    if moving != ("target_date" in value and value["target_date"] is not None):
        raise _wrong("A new `target_date` is given with `Move the date`, and only then.")
    if moving:
        _date(value["target_date"])


def check_ring_change(question, value):  # noqa: ARG001
    leave, add, change = "Leave it", "Add one", "Change one"
    choice = value.get("choice") if isinstance(value, dict) else None
    if choice == leave:
        _object(value, ("choice",))
    elif choice == add:
        _object(value, ("choice", "title"), ("position",))
        _text(value["title"])
        if value.get("position") is not None:
            _whole(value["position"], 1, 8)
    elif choice == change:
        _object(value, ("choice", "item"), ("title", "remove"))
        _text(value["item"])
        titled, removed = "title" in value, "remove" in value
        if titled == removed:
            raise _wrong("Change one carries a new `title`, or `remove`: true, not both and not neither.")
        if titled:
            _text(value["title"])
        elif value["remove"] is not True:
            raise _wrong("`remove` is true.")
    else:
        raise _wrong("`choice` is `Change one`, `Add one` or `Leave it`.")


def _handle_or_none(value):
    if value is not None:
        _text(value)


def check_move_most_and_swap(question, value):  # noqa: ARG001
    _object(value, ("moved_most", "make_live", "park", "reason"))
    for name in ("moved_most", "make_live", "park"):
        _handle_or_none(value[name])
    _handle_or_none(value["reason"])
    if (value["make_live"] is None) != (value["park"] is None):
        raise _wrong("`make_live` and `park` are given together, or both are null.")


def _d_tick(q):
    return {"type": "list", "of": "choice", "choices": list(q["choices"])}


# ---- the table: question id -> (check, description). A description is a function of the question.
def _d_text(q):  # noqa: ARG001
    return {"type": "text", "max_characters": TEXT_MAX}


def _d_date(q):  # noqa: ARG001
    return {"type": "date", "format": "YYYY-MM-DD"}


def _d_choice(q):
    return {"type": "choice", "choices": list(q["choices"])}


def _d_object(fields):
    return lambda q: {"type": "object", "fields": dict(fields)}  # noqa: ARG005


def _d_list(of):
    return lambda q: {"type": "list", "of": of}  # noqa: ARG005


_T, _D = {"type": "text"}, {"type": "date", "format": "YYYY-MM-DD"}
_MS = {"title": _T, "test_of_done": _T, "target_date": _D}

TABLE = {
    "1.d3": (check_text, _d_text),
    "3.1": (check_text, _d_text),
    "3.2": (check_choice, _d_choice),
    "3.5": (check_habit_replaced, _d_object({"habit": _T, "replaced_by": _T})),
    "3.7": (check_when_i_will, _d_object({"when": _T, "i_will": _T})),
    "3.8b": (
        check_date_choice,
        lambda q: {
            "type": "object",
            "fields": {"choice": {"type": "choice", "choices": list(q["choices"])}, "target_date": _D},
        },
    ),
    "4.1": (check_text, _d_text),
    "4.2": (check_ranked_titles, _d_list({"item": "a handle", "title": "a text"})),
    "4.3": (check_text, _d_text),
    "4.4": (check_text, _d_text),
    "4.5": (check_handle_list, _d_list("a handle")),
    "4.6": (check_position_map, lambda q: {"type": "map", "keys": "handles", "values": "whole numbers 1 to 8"}),  # noqa: ARG005
    "4.b1": (check_inside, _d_list({"item": "a handle", "inside": "a handle"})),
    "5.1": (check_text, _d_text),
    "5.2": (check_choice, _d_choice),
    "5.3": (check_milestone, _d_object(_MS)),
    "5.4": (check_text, _d_text),
    "5.6": (
        check_step,
        _d_object(
            {
                "title": _T,
                "item": _T,
                "position": {"type": "whole number", "from": 1, "to": 8},
                "waiting": {"type": "true", "note": "no position: the Step waits for a place"},
                "swap": {"type": "true", "note": "with a position: the Step takes it and the one there waits"},
            }
        ),
    ),
    "5.7": (check_quest, _d_object({"title": _T, "result": _T, "steps": {"type": "list", "of": "text"}})),
    "5.9": (check_dated_items, _d_list({"item": "a handle", "due_date": "a date"})),
    "5.o1": (check_milestone, _d_object(_MS)),
    "5.r": (check_text, _d_text),
    "6.1": (check_ranked_titles, _d_list({"item": "a draft key", "title": "a text"})),
    "6.2": (check_text, _d_text),
    "6.3": (check_text, _d_text),
    "6.4": (check_text, _d_text),
    "6.5a": (
        check_habit_target,
        _d_object(
            {
                "daily_target": {"type": "whole number"},
                "mode": {"type": "choice", "choices": ["count", "time_slots"]},
                "time_slots": {"type": "list", "of": "text"},
            }
        ),
    ),
    "6.5b": (
        check_schedule,
        _d_object(
            {
                "kind": {"type": "choice", "choices": ["daily", "weekdays", "monthly"]},
                "weekdays": {"type": "list", "of": "weekday"},
                "nth": {"type": "whole number"},
                "weekday": {"type": "weekday"},
            }
        ),
    ),
    "6.8": (check_worst_day, _d_object({"ticked": {"type": "list", "of": "handle"}, "note": {"type": "text or null"}})),
    "6.9": (check_choice, _d_choice),
    "6.n1": (check_text, _d_text),
    "6.n2": (check_text, _d_text),
    "6.n3": (check_choice, _d_choice),
    "1.9": (check_tick_list, _d_tick),
    "4.7": (check_start_with, _d_object({"item": {"type": "handle"}, "because": {"type": "text or marker"}})),
    "5.1b": (check_handles_crossed_out, _d_list("a 5.1 handle")),
    "4.11": (
        check_another_goal,
        lambda q: {
            "type": "object",
            "fields": {"item": {"type": "handle"}, "choice": {"type": "choice", "choices": list(q["choices"])}},
            "one_of": ["item", "choice"],
        },
    ),
    "3.9b": (
        check_still_possible_change,
        lambda q: {
            "type": "object",
            "fields": {"choice": {"type": "choice", "choices": list(q["choices"])}, "reason": _T, "target_date": _D},
        },
    ),
    "4.10": (
        check_ring_change,
        lambda q: {
            "type": "object",
            "fields": {
                "choice": {"type": "choice", "choices": list(q["choices"])},
                "item": {"type": "handle"},
                "title": _T,
                "remove": {"type": "true"},
                "position": {"type": "whole number", "from": 1, "to": 8},
            },
        },
    ),
    "4.8": (check_text, _d_text),
    "4.8b": (check_text, _d_text),
    "4.9": (
        check_move_most_and_swap,
        _d_object(
            {
                "moved_most": {"type": "handle"},
                "make_live": {"type": "handle"},
                "park": {"type": "handle"},
                "reason": _T,
            }
        ),
    ),
    "L.0": (check_text, _d_text),
    "L.1": (check_choice, _d_choice),
}
BY_KIND = {
    "text": (check_text, _d_text),
    "sentence_with_blanks": (check_text, _d_text),
    "date": (check_date, _d_date),
    "choice": (check_choice, _d_choice),
}


def entry(question):
    """The `(check, describe)` pair for a question, or None when this module has no check for it."""
    found = TABLE.get(question["id"])
    if found is not None:
        return found
    if question.get("answer_shape"):
        return None
    return BY_KIND.get(question.get("kind"))


def check_value(question, value):
    """Return nothing when `value` is a good answer to `question`; raise `Invalid` otherwise."""
    if _is_marker(value) and question["id"] != "5.3":
        if question.get("accepts_not_yet_known"):
            return
        raise Invalid(
            NOT_YET,
            "This question cannot be left as Not yet known.",
            "value",
            "Write an answer in your own words.",
        )
    if isinstance(value, dict) and "not_yet_known" in value and question["id"] != "5.3":
        raise _wrong('The marker is exactly {"not_yet_known": true}.')
    found = entry(question)
    if found is None:
        raise _wrong(f"No check is known for question {question['id']}.")
    found[0](question, value)
    return


def value_shape(question):
    """A plain description of the value the question takes, for an AI to follow: `type`, and `choices` or `fields`."""
    found = entry(question)
    if found is None:
        return {"type": "unknown"}
    return found[1](question)
