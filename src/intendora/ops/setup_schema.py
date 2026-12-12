"""What a setup node needs, checked from the one table `model.SCHEMA`.

`parse` turns the person's words into stored values, `problems` checks a create or an update, `has` says whether a node holds a field.
A node dict is the stored node, with its link's `reason` and `position` merged in by the caller.
"""

import re
import unicodedata
from pathlib import Path

from intendora import model as m
from intendora.content import shapes
from intendora.queries import ID_TAKEN

# Fields the setup accepts that `model.SCHEMA` may not hold yet (the model's own row wins when it does).
LASTING_WORDS = ("lasting pillar", "finishing pillar")  # true, false: what the person is shown and may say
ICONS_FILE = Path(__file__).resolve().parents[1] / "web" / "static" / "js" / "icons.js"
_NOT_FOR_A_PILLAR = {
    "repeat",
    "arrow-fat-line-right",
    "list-numbers",
    "flag-pennant",
    "target",
    "moon",
    "plus",
    "hourglass-medium",
    "check",
}  # the kinds' and the states' own icons: the picker on the page never offers them either


def goal_icon_names():
    """The icon names a pillar may take: the app's own list (the page's `icons.js`), without the kinds' and the states' own."""
    names = re.findall(r"^  '([a-z0-9-]+)': ", ICONS_FILE.read_text(encoding="utf-8"), re.M)
    return tuple(n for n in names if n not in _NOT_FOR_A_PILLAR)


_WHOLE_WORDS = m.Field(
    "title_original",
    "text",
    "the person's whole words for it, exactly as said, when the title is a short form of them",
    not_yet_known=False,
)
EXTRA_FIELDS = {
    "Goal": (
        m.Field("lasting", "bool", "whether a pillar is kept up for good (a lasting pillar) or has a finish line (a finishing pillar)", not_yet_known=False),
        m.Field("finish_line_now", "text", "where the person says the main goal's finish line stands today; the day is kept with it", not_yet_known=False),
        _WHOLE_WORDS,
        m.Field("icon", "choice", "the icon that fits a pillar, one name from the app's own list; the main goal keeps the target", goal_icon_names(), not_yet_known=False),
    ),
    "Milestone": (m.Field("daily_target", "number", "how many of its steps the person does each day, 1 or more"), _WHOLE_WORDS),
    "Step": (_WHOLE_WORDS,),
    "Quest": (_WHOLE_WORDS,),
    "Habit": (
        m.Field("how_often_said", "text", "the person's own sentence for how often, kept as they said it", not_yet_known=False),
        m.Field("days_said", "text", "the person's own sentence for the days, kept as they said it", not_yet_known=False),
        _WHOLE_WORDS,
    ),
    "Settings": (
        m.Field("path_kept_on", "date", "the day the person kept the path the setup took, or chose another", not_yet_known=False),
        m.Field("grid_chosen_on", "text", "the day the person chose to go to their grid rather than break down another pillar", not_yet_known=False),
        m.Field("reviews_offered", "choice", "whether the person wants the weekly review and the monthly revision added to their grid: yes or no; the two Habits are made only after a yes", ("yes", "no"), not_yet_known=False),
        m.Field("rhythm_offer_declined_on", "date", "the day the person said no to changing the days a week to the days they came", not_yet_known=False),
        m.Field("sitting_length", "choice", "how long the person wants this sitting to be", ("short_start", "about_an_hour", "as_long_as_it_takes"), not_yet_known=False),
    ),
}  # fmt: skip
_FORMS = {
    "date": " Write a day as 2027-08-31 or a month as 2027-08.",
    "weekdays": f" Use daily, or the days of the week: {', '.join(m.WEEKDAYS)}, or a number of times a week such as 2 a week.",
    "square": " Use a number from 1 to 8 or a name such as top left.",
    "number": " Use a whole number, 0 or more.",
}


def fields_of(node_type):
    """The fields a setup save of this type accepts: the model's table, then the setup's own extras the table does not hold."""
    own = m.SCHEMA[node_type].fields
    return (*own, *(f for f in EXTRA_FIELDS.get(node_type, ()) if f.name not in {o.name for o in own}))


def _problem(field, reason, question, person=None):
    """`reason` and `question` are for an AI; `person` is the sentence the page shows the person when it differs from `reason`."""
    return {"field": field, "reason": reason, "question": question, **({"person": person} if person else {})}


def _ask(field):
    return f"Ask for {field.words}."


# The least and, for some, the greatest whole number a field accepts; any other number field takes 0 or more.
_NUMBER_LIMITS = {"daily_target": (1, None), "picked": (1, None), "days_a_week": (1, 7)}
_WEEK_COUNT = re.compile(r"^(?:(weekly|once a week|twice a week)|(\d+)(?: times?)? a week)$")
_WEEK_WORDS = {"weekly": 1, "once a week": 1, "twice a week": 2}


def _number(name, value):
    """A whole number as the field takes it: `3` said as words is 3; a step's size is one of the sizes offered."""
    value = int(value) if isinstance(value, str) and value.strip().isdigit() else value
    if not isinstance(value, int) or isinstance(value, bool):
        return None
    if name == "minutes":
        return value if value in m.STEP_MINUTES else None
    least, most = _NUMBER_LIMITS.get(name, (0, None))
    return value if value >= least and (most is None or value <= most) else None


def _daily_time(value):
    """`daily_time` given as a whole number of minutes is stored as HH:MM; words stay as said."""
    minutes = int(value) if isinstance(value, str) and value.strip().isdigit() else value
    if isinstance(minutes, int) and not isinstance(minutes, bool) and 1 <= minutes <= 1439:
        return f"{minutes // 60:02d}:{minutes % 60:02d}"
    return value.strip() if isinstance(value, str) and value.strip() else None


def _days(value):
    """The days of the week as words or a list: `daily`, a list of weekday names, or `{"per_week": n}` for a number of times a week."""
    if isinstance(value, list) and len(value) == 1 and isinstance(value[0], str):
        value = value[0]  # a single tile of the page: Daily, or Once a week
    if isinstance(value, str) and (counted := _WEEK_COUNT.match(value.strip().lower())):
        times = _WEEK_WORDS.get(counted.group(1)) or int(counted.group(2))
        return {"per_week": times} if 1 <= times <= 7 else None
    days = re.split(r"\s*(?:,|\band\b)\s*", value.strip().lower()) if isinstance(value, str) else value
    if isinstance(days, list) and "daily" in [str(d).lower() for d in days]:
        return "daily"  # the tile Daily with other days picked: every day
    if (
        isinstance(days, list)
        and days
        and all(isinstance(d, str) and d.lower() in m.WEEKDAYS + ("daily",) for d in days)
    ):
        return "daily" if days == ["daily"] else [d.lower() for d in days]
    return None


def _parse_one(field, value, paths=()):
    """The stored form of one field, or None when the words do not fit."""
    if field.name == "daily_time":
        return _daily_time(value)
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
        return _number(field.name, value)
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
    return _days(value)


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
            problems.append(
                _problem(
                    name, f"That is not {field.words}.{hint}", _ask(field), f"That does not fit this question.{hint}"
                )
            )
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
