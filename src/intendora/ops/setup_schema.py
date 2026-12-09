"""What a setup node needs, checked from the one table `model.SCHEMA`.

`parse` turns the person's words into stored values, `problems` checks a create or an update, `has` says whether a node holds a field.
A node dict is the stored node, with its link's `reason` and `position` merged in by the caller.
"""

import re
import unicodedata

from intendora import model as m
from intendora.content import shapes
from intendora.queries import ID_TAKEN

# Fields the setup accepts that `model.SCHEMA` may not hold yet (the model's own row wins when it does).
LASTING_WORDS = ("lasting pillar", "finishing pillar")  # true, false: what the person is shown and may say
EXTRA_FIELDS = {
    "Goal": (
        m.Field("lasting", "bool", "whether a pillar is kept up for good (a lasting pillar) or has a finish line (a finishing pillar)", not_yet_known=False),
    ),
    "Milestone": (m.Field("daily_target", "number", "how many of its steps the person does each day, 1 or more"),),
    "Settings": (
        m.Field("path_kept_on", "date", "the day the person kept the path the setup took, or chose another", not_yet_known=False),
        m.Field("grid_chosen_on", "text", "the day the person chose to go to their grid rather than break down another pillar", not_yet_known=False),
    ),
}  # fmt: skip
_FORMS = {
    "date": " Write a day as 2027-08-31 or a month as 2027-08.",
    "weekdays": f" Use daily, or the days of the week: {', '.join(m.WEEKDAYS)}.",
    "square": " Use a number from 1 to 8 or a name such as top left.",
    "number": " Use a whole number, 0 or more.",
}


def fields_of(node_type):
    """The fields a setup save of this type accepts: the model's table, then the setup's own extras the table does not hold."""
    own = m.SCHEMA[node_type].fields
    return (*own, *(f for f in EXTRA_FIELDS.get(node_type, ()) if f.name not in {o.name for o in own}))


def _problem(field, reason, question):
    return {"field": field, "reason": reason, "question": question}


def _ask(field):
    return f"Ask for {field.words}."


def _parse_one(field, value, paths=()):
    """The stored form of one field, or None when the words do not fit."""
    if field.kind in ("text", "ref"):
        return value.strip() if isinstance(value, str) and value.strip() else None
    if field.kind == "date":
        return shapes.date_text(value)
    if field.kind == "bool":  # true or false, or the two plain names the person is shown
        said = str(value).strip().lower()
        return (
            value
            if isinstance(value, bool)
            else {"true": True, "false": False}.get(said, {LASTING_WORDS[0]: True, LASTING_WORDS[1]: False}.get(said))
        )
    if field.kind == "number":
        value = int(value) if isinstance(value, str) and value.strip().isdigit() else value  # `3` said as words is 3
        least = 1 if field.name == "daily_target" else 0
        return value if isinstance(value, int) and not isinstance(value, bool) and value >= least else None
    if field.kind == "choice":
        if (
            field.name == "path"
        ):  # the guide's plain names stand for the four keys; the answer is mapped back here, once
            said = str(value).strip().lower()
            return next((p["key"] for p in paths if said in (p["name"].lower(), p["key"])), None)
        word = str(value).strip().lower().replace(" ", "_")
        return word if word in field.choices else None
    if field.kind == "square":
        return shapes.position_number(value)
    if field.kind == "plans":  # obstacle plans: each a `when` and an `i_will`, both in the person's words
        ok = (
            isinstance(value, list)
            and value
            and all(isinstance(p, dict) and p.get("when") and p.get("i_will") for p in value)
        )
        return [{"when": str(p["when"]).strip(), "i_will": str(p["i_will"]).strip()} for p in value] if ok else None
    if field.kind == "list":
        if not isinstance(value, list):
            return None
        value = [str(v).strip().lower().replace(" ", "_") if field.choices else v for v in value]
        return value if not field.choices or all(v in field.choices for v in value) else None
    days = (
        re.split(r"\s*(?:,|\band\b)\s*", value.strip().lower()) if isinstance(value, str) else value
    )  # weekdays, as words or a list
    if (
        isinstance(days, list)
        and days
        and all(isinstance(d, str) and d.lower() in m.WEEKDAYS + ("daily",) for d in days)
    ):
        return "daily" if days == ["daily"] else [d.lower() for d in days]
    return None


def _choice_words(field, paths=()):
    """A field's choices as the person says them: spaces for underscores, the guide's own names for the path."""
    if field.name == "path":
        return [p["name"] for p in paths]
    return [c.replace("_", " ") for c in field.choices]


def parse(node_type, raw, paths=()):
    """The person's words to stored values, by the table's field names: a square is its number 1 to 8, the days are `daily` or a
    list of weekday names, a date is `2027-08-31` or `2027-06`; each field answered `Not yet known` is named in `not_yet_known`.
    `paths` are the guide's Path nodes (`key`, `name`), read from the graph by the caller."""
    known = {f.name: f for f in fields_of(node_type)}
    values, problems, unknown = {}, [], []
    for name, value in raw.items():
        field = known.get(name)
        if field is None:
            problems.append(
                _problem(
                    "answer",  # the name the AI sent is not shown back: the page would print it
                    "Intendora has nothing to keep that answer in.",
                    "Say it again in your own words, as an answer to the question.",
                )
            )
        elif value == m.NOT_YET_KNOWN:
            if field.not_yet_known:
                unknown.append(name)
            else:
                problems.append(_problem(name, "That cannot be left as Not yet known.", _ask(field)))
        elif (stored := _parse_one(field, value, paths)) is None:
            hint = (
                f" One of: {', '.join(_choice_words(field, paths))}."
                if field.choices or field.name == "path"
                else _FORMS.get(field.kind, "")
            )
            problems.append(_problem(name, f"That is not {field.words}.{hint}", _ask(field)))
        else:
            values[name] = stored
    if unknown:
        values["not_yet_known"] = unknown
    return values, problems


def problems(node_type, fields, under, existing, unknown=(), path=None):
    """What a create (`existing` is None) or an update refuses: `fields` are parsed values, `under` is the parent's `{"id", "type"}`
    or None. What a node still lacks is asked by the guide (`setup_needs`), not refused here."""
    row, out = m.SCHEMA[node_type], []
    have = {**(existing or {}), **fields}
    if "lasting" in fields and not (node_type == "Goal" and have.get("role") == "pillar"):
        out.append(
            _problem("lasting", "Only a pillar is a lasting pillar or a finishing pillar.", "Which pillar is it about?")
        )
    if fields.get("lasting") is True and have.get("test_of_done") and node_type == "Goal":
        out.append(
            _problem(
                "lasting",
                "A lasting pillar has no test of done.",
                "Is it a finishing pillar, or is its line a Milestone under it?",
            )
        )
    if (
        node_type == "Goal" and have.get("role") == "centre" and path == "direction_and_dated_line"
    ):  # the dated line is the main goal here
        by_name = {f.name: f for f in row.fields}
        for name in ("target_date", "test_of_done"):
            if name in unknown or (name in have.get("not_yet_known", ()) and name not in fields):
                out.append(_problem(name, f"The dated line needs {by_name[name].words}.", _ask(by_name[name])))
    if (
        m.lasting_pillar(have) and node_type == "Goal"
    ):  # a finishing pillar may carry its test of done; the guide asks what it lacks
        for name in sorted({*fields, *unknown} & {"test_of_done", "target_date"}):
            out.append(
                _problem(
                    name,
                    "A lasting pillar has no test of done or date: the Milestones under it carry the finish lines.",
                    "Save that line as a Milestone under the pillar, with its date."
                    + (" If this is a finishing pillar, save that first." if name == "test_of_done" else ""),
                )
            )
    if (
        existing is None and row.under and under is None and not have.get("predecessor_id")
    ):  # a successor is placed by the day roll
        out.append(
            _problem("under", f"A {node_type} sits under one of: {', '.join(row.under)}.", "Which one is it for?")
        )
    return out


def has(node, name):
    """Whether the node holds the field, under its table name or its stored one (`schedule_kind`, the link's `position`)."""
    stored = {"schedule": "schedule_kind", "square": "position"}.get(name)
    field = (
        next(
            (f for f in fields_of(node.get("type") if node.get("type") in m.SCHEMA else "Goal") if f.name == name), None
        )
        if node.get("type")
        else None
    )
    unknown_is_enough = field is None or (
        field.not_yet_known and not field.real_to_keep
    )  # the setup needs a real value where the table says so
    return any(node.get(k) not in (None, "", []) for k in (name, stored)) or (
        unknown_is_enough and name in node.get("not_yet_known", ())
    )


def new_id(query, title, node_type):
    """The slug of the first title, `-2` when taken; `goal-1` when the title has no letter to make a slug of. It never changes."""
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    base = "-".join(
        re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-").split("-")[:4]
    )  # four words at most: a whole sentence reads as an instruction
    valid = m.ID_FORM.match(base)
    base = base if valid else node_type.lower()
    candidate, n = (base if valid else f"{base}-1"), 1
    while query(ID_TAKEN, {"id": candidate}):
        n += 1
        candidate = f"{base}-{n}"
    return candidate
