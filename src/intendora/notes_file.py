"""The notes file: what a store holds, as ONE plain Markdown file a person can hand to their AI.

It reads the store the way the Obsidian export does (the nodes, their live links with their reasons) and writes headings and sentences: the main goal with its words,
its date and its finish line, each pillar with its reason and its square, what sits under each pillar with its reasons, dates, smallest versions and cues, the notes the
person made, and the settings the setup asked. No id is written: a person reads it and so does an AI that has never seen the store. Only the person writes it, as for
`intendora export`; it is a copy to read, and nothing reads it back except the setup's AI when the person hands it over.
"""

import datetime

from intendora import model as m
from intendora import queries as q
from intendora.content import shapes
from intendora.ops.setup_dates import date_words

NOT_SAID = "not said yet"
HOW_OFTEN = {"daily": "every day", "once a week": "once a week"}


def _read(store):
    nodes = {}
    for row in store.query(q.ALL_NODES):
        props = row["props"]
        if props.get("archived_at") is not None:
            continue
        kind = next((t for t in m.NODE_TYPES if t in row["labels"]), None)
        nodes[row["id"]] = {**props, "id": row["id"], "type": kind}
    for row in store.query("MATCH (n:Note) RETURN n.id AS id, properties(n) AS props"):
        if row["props"].get("let_go_at") is None:
            nodes.setdefault(row["id"], {**row["props"], "id": row["id"], "type": "Note"})
    ups = {}  # child id -> its live link to the parent: {to, reason, position}
    for row in store.query(q.ALL_LINKS["SUPPORTS"]):
        props = row["props"]
        if props.get("ended_at") is not None or row["from_id"] not in nodes or row["to_id"] not in nodes:
            continue
        ups.setdefault(row["from_id"], []).append({"to": row["to_id"], **props})
    for found in ups.values():
        found.sort(key=lambda link: (99 if link.get("position") is None else link["position"], link["to"]))
    settings = (store.query(q.GET_SETTINGS) or [{"props": {}}])[0]["props"]
    return nodes, ups, settings


def _date(node, key="target_date"):
    value = node.get(key)
    if not value:
        return None
    try:
        return date_words(str(value), node.get("date_precision"))
    except ValueError:
        return str(value)


def _text(value):
    return " ".join(str(value).split()) if value else None


def _line(label, value):
    return f"{label}: {value}" if value else None


def _reason(link):
    reason = _text((link or {}).get("reason"))
    return reason or NOT_SAID


def _slots(habit):
    slots = habit.get("time_slots")
    names = [s.get("name") if isinstance(s, dict) else str(s) for s in (slots or [])]
    return ", ".join(n for n in names if n) or None


def _how_often(habit):
    said = _text(habit.get("how_often_said"))
    if said:
        return said
    days = habit.get("days_said")
    return _text(days) if days else None


def _one(node, link, kind):
    """One thing under a pillar: a bullet with its title, then what the person said about it, one fact to a line."""
    title = _text(node.get("title")) or "(no title yet)"
    when = _date(node) or _date(node, "due_date")
    facts = [
        _line("When", when),
        _line("Smallest version", _text(node.get("minimum"))),
        _line("Result", _text(node.get("result"))),
        _line("Done when", _text(node.get("test_of_done"))),
        _line("Cue", _text(node.get("when_where"))),
        _line("How often", _how_often(node)),
        _line("Time of day", _slots(node)),
        _line("Minutes", node.get("minutes") and f"about {node['minutes']}"),
        _line("In my own words", _text(node.get("title_original"))),
        _line("Why", _reason(link)),
    ]
    lines = [f"- {kind}: {title}"]
    lines += [f"  - {fact}" for fact in facts if fact]
    return lines


KINDS = {"Milestone": "Milestone", "Quest": "Quest", "Step": "Step", "Habit": "Habit"}


def _under(parent_id, nodes, ups, depth=0):
    """The things sitting under `parent_id`, each followed by what sits under it, in position order."""
    kids = [
        n
        for n in nodes.values()
        if n["type"] in KINDS and any(link["to"] == parent_id for link in ups.get(n["id"], ()))
    ]
    kids.sort(
        key=lambda n: (
            next(
                (99 if x.get("position") is None else x["position"] for x in ups[n["id"]] if x["to"] == parent_id), 99
            ),
            n["id"],
        )
    )
    lines = []
    for kid in kids:
        link = next(x for x in ups[kid["id"]] if x["to"] == parent_id)
        block = _one(kid, link, KINDS[kid["type"]])
        lines += [("  " * depth) + row for row in block]
        lines += _under(kid["id"], nodes, ups, depth + 1)
    return lines


def _square(link):
    position = (link or {}).get("position")
    return shapes.POSITION_NAMES[position - 1] if isinstance(position, int) and 1 <= position <= 8 else None


def _list_words(value, nodes):
    """A setting that holds ids (the worst-day list) as the titles of what they name."""
    if isinstance(value, (list, tuple)):
        names = [_text((nodes.get(str(v)) or {}).get("title")) or _text(v) for v in value]
        return ", ".join(n for n in names if n) or None
    return _text(value)


def _settings_lines(settings, nodes):
    rows = [
        ("Time for this on an ordinary day", _text(settings.get("daily_time"))),
        ("Weekly review day", _text(settings.get("review_weekday"))),
        ("Worst-day list", _list_words(settings.get("worst_day"), nodes)),
        ("What I do on a worst day, in my words", _text(settings.get("worst_day_note"))),
        ("Hours I feel sharpest", _text(settings.get("sharpest_hours"))),
        ("Where and when I look at the grid", _text(settings.get("grid_time_and_place"))),
        ("My morning sentence", _text(settings.get("morning_sentence"))),
        ("Time zone", _text(settings.get("time_zone"))),
        ("My day starts at", _text(settings.get("day_start"))),
    ]
    return [f"- {label}: {value}" for label, value in rows if value]


def notes_markdown(store, *, today=None):
    """The notes file as text. `today` is the date written at its top (default: today)."""
    nodes, ups, settings = _read(store)
    day = today or datetime.date.today()
    centre = next((n for n in nodes.values() if n["type"] == "Goal" and n.get("role") == "centre"), None)
    out = [
        "# What I have said about my goals",
        "",
        f"Written from my Intendora on {date_words(day.isoformat())}. Everything below is in my own words; "
        f'where I have not said something yet, it says "{NOT_SAID}".',
        "",
        "## My main goal",
        "",
    ]
    if centre is None:
        out += ["I have not said my main goal yet.", ""]
    else:
        out += [f"**{_text(centre.get('title')) or '(no words yet)'}**", ""]
        facts = [
            _line("In my own words", _text(centre.get("told_as"))),
            _line("It is reached when", _text(centre.get("test_of_done"))),
            _line("By", _date(centre)),
        ]
        out += [f"- {fact}" for fact in facts if fact]
        out += [""]
    pillars = [n for n in nodes.values() if n["type"] == "Goal" and n.get("role") == "pillar"]
    pillars.sort(
        key=lambda n: (
            (99 if (ups.get(n["id"]) or [{}])[0].get("position") is None else ups[n["id"]][0]["position"]),
            n["id"],
        )
    )
    out += ["## My pillars", ""]
    if not pillars:
        out += ["I have not said any pillar yet.", ""]
    for pillar in pillars:
        link = (ups.get(pillar["id"]) or [None])[0]
        out += [f"### {_text(pillar.get('title')) or '(no words yet)'}", ""]
        kind = "kept up for good" if m.lasting_pillar(pillar) else "has a finish line"
        facts = [
            _line("Kind", kind),
            _line("Square around the main goal", _square(link)),
            _line("Why it helps the main goal", _reason(link)),
            _line("It is reached when", _text(pillar.get("test_of_done"))),
            _line("By", _date(pillar)),
            _line("In my own words", _text(pillar.get("title_original"))),
        ]
        out += [f"- {fact}" for fact in facts if fact]
        under = _under(pillar["id"], nodes, ups)
        if under:
            out += ["", "Under it:", ""] + under
        out += [""]
    waiting = [n for n in nodes.values() if n["type"] == "Goal" and n.get("role") == "later"]
    if waiting:
        out += ["## Goals set aside for later", ""]
        out += [f"- {_text(n.get('title')) or '(no words yet)'}" for n in waiting]
        out += [""]
    notes = [n for n in nodes.values() if n["type"] == "Note"]
    if notes:
        out += ["## Other things I said", ""]
        out += [f"- {_text(n.get('title') or n.get('text'))}" for n in notes]
        out += [""]
    rows = _settings_lines(settings, nodes)
    if rows:
        out += ["## How I want it to run", ""] + rows + [""]
    return "\n".join(out).rstrip() + "\n"
