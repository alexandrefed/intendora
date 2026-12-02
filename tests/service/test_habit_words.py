"""One word list (decision 0018, Alexandre's grilling of 1 Dec; setup script 2.0.10). Written by the lead.

"Habit" everywhere a person or the AI reads the setup, never "daily action" (also wrong for a Habit done three times a week); "routine" out of every
text read as prose. The part id `routine` stays as an internal name: in an `id`, in `needs` and `suggested_from`, and written in backticks; the
tool's description gives it in plain words as the Habits of one goal. The guide's section 8 is "The Habits", and every `how` follows its new slug.
"""

import re
from pathlib import Path

from conftest import mod
from intendora import content

ID_KEYS = {"id", "after", "kept", "method", "how", "status", "names_from_1_5", "source_version"}


def prose(node, key=None):
    """Every string a person or the AI reads, with the internal names written in backticks taken out."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k not in ID_KEYS:
                yield from prose(v, k)
    elif isinstance(node, list):
        for v in node:
            yield from prose(v, key)
    elif isinstance(node, str):
        yield key, re.sub(r"`[^`]*`", "", node)


def test_no_served_string_says_daily_action_or_routine_as_prose():
    found = [(k, s) for k, s in prose(content.load_script()) if re.search(r"daily[ -]action|\broutines?\b", s, re.I)]
    assert found == [], found[:5]  # must-match: every one of them is gone
    assert tuple(map(int, content.load_script()["version"].split("."))) >= (2, 0, 10)
    assert content.check_script(content.load_script()) == []


def test_the_label_of_a_later_run_and_the_titles_say_habits():
    parts = {p["id"]: p for p in content.load_script()["sessions"]}
    assert parts["routine"]["label_later_runs"] == "Habits for [related goal]"
    assert (
        parts["routine"]["title"] == "Its Habits"
        and parts["routine-after-a-week"]["title"] == "Your Habits after a week"
    )


def test_the_guide_says_habits_and_section_8_is_the_habits():
    body = re.sub(r"<!--.*?-->", "", content.guide_body(), flags=re.S)
    assert not re.search(r"daily[ -]action|\broutines?\b", body, re.I)  # must-match
    assert "the-habits" in content.guide_sections() and "the-daily-routine" not in content.guide_sections()
    assert all(
        not h.startswith("the-daily-routine")
        for p in content.load_script()["sessions"]
        for q in p["questions"]
        for h in q.get("how") or []
    )


def test_the_tool_names_the_part_by_its_id_and_says_what_it_is_in_plain_words():
    text = Path(mod("mcp.setup_tools").__file__).read_text(encoding="utf-8")
    assert "routine (the Habits of one goal)" in text
