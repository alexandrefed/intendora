"""A reward line that names a weekday or a time of day comes only on that weekday or in those hours: the line is chosen for the day the Done is recorded for (the person's day), never on another."""

import json
import re
from pathlib import Path

DAYS = {
    "monday": "mon",
    "tuesday": "tue",
    "wednesday": "wed",
    "thursday": "thu",
    "friday": "fri",
    "saturday": "sat",
    "sunday": "sun",
}
DAY_WORDS = re.compile(r"\b(" + "|".join(DAYS) + r")\b", re.I)
TIME_WORDS = re.compile(r"\b(morning|morning's|afternoon|evening|lunch|dawn|midnight|night|wee hours)\b", re.I)
# a quoted joke that sends a thing to a later day does not say which day it is today
FUTURE_JOKES = {"apoc_17"}
FILE = Path(__file__).resolve().parents[2] / "src" / "intendora" / "content" / "reward_lines.json"


def every_line():
    data = json.loads(FILE.read_text(encoding="utf-8"))
    out = []

    def walk(x):
        if isinstance(x, dict):
            if isinstance(x.get("text"), str) and isinstance(x.get("id"), str):
                out.append(x)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(data)
    return out


def test_a_line_that_names_a_weekday_carries_that_weekday():
    bad = []
    for e in every_line():
        named = {DAYS[w.lower()] for w in DAY_WORDS.findall(e["text"])}
        if named and e["id"] not in FUTURE_JOKES and e.get("weekday") not in named:
            bad.append((e["id"], e["text"][:60], e.get("weekday")))
    assert not bad, bad


def test_a_line_that_names_a_time_of_day_carries_its_hours():
    bad = [(e["id"], e["text"][:60]) for e in every_line() if TIME_WORDS.search(e["text"]) and not e.get("time_window")]
    # the special late-night and early-morning lines take their hours from the chooser's own table
    own = {"late_02", "late_03", "late_07", "late_08", "early_04"}
    assert not [b for b in bad if b[0] not in own], bad
