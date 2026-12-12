"""One word list (decision 0018, the product owner's review of 1 Dec; setup script 2.0.10). Written by the lead.

"Habit" everywhere a person or the AI reads the setup, never "daily action" (also wrong for a Habit done three times a week); "routine" out of every
text read as prose. The part id `routine` stays as an internal name: in an `id`, in `needs` and `suggested_from`, and written in backticks; the
tool's description gives it in plain words as the Habits of one goal. The guide's section 8 is "The Habits", and every `how` follows its new slug.
"""

import re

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


def test_the_tools_say_habit_and_never_daily_action_or_routine_part(tmp_path):
    """Read through the tool listing a client receives (the description and every argument's), not from the source file."""
    from support_connector_serve import connect, live_app, run_client
    from support_store import blank_store

    store = blank_store(tmp_path / "store")
    token, _ = connect(store, name="Walker")
    live = live_app(store)
    try:
        tools = run_client(live, token, lambda c: c.list_tools())
    finally:
        live.stop()
        store.close()
    said = " ".join(
        [t.description or "" for t in tools]
        + [
            spec.get("description") or ""
            for t in tools
            for spec in ((t.inputSchema or {}).get("properties") or {}).values()
        ]
    )
    assert (
        "Habit" in said and "daily action" not in said.lower()
    )  # the parts are gone; the word for what repeats stays Habit
