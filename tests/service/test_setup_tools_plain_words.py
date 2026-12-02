"""Slice fix-rehearsal-4: the setup tools described in plain words. Written by the tester; the builder never edits tests/.

What the rehearsal showed: ChatGPT's safety layer stopped a `save_draft` call because the tool text prescribed outcomes ("allowed", "outcome") and
spoke of numbered sessions the script no longer has. Pinned, through the tool listing a client sees (the run docstring and every argument's description):
  * the four setup tools name no session number (`Session 1`, `1 to 8`, `Session 5`, `Session 7`) and give no order in words aimed at the model's own decisions
    (`allowed`, `classifier`, `must`, `never`, `only`, `outcome`);
  * each still says what it does in plain words: not empty, under 300 characters;
  * (twin) the listing is the real one: the four tools are there, each argument keeps a description, and `read_method_guide` is not part of the slice.
The doubled full stop after a placeholder is the page's, so its test is in tests/browser/test_fix_rehearsal_4_browser.py.
"""

import re

import pytest
from support_connector_serve import connect, live_app, run_client
from support_setup_drafts_and_tools import blank_store

FOUR = ["open_session", "read_session_script", "save_draft", "skip_session"]
NUMBERED = re.compile(r"session\s*\d|\d\s*to\s*\d|sessions?\s+\d", re.IGNORECASE)
INSTRUCTION = re.compile(r"\b(allowed|classifier|must|never|only|outcome)\b", re.IGNORECASE)


@pytest.fixture
def tools(tmp_path):
    store = blank_store(tmp_path / "store")
    token, _ = connect(store, name="Walker")
    live = live_app(store)
    try:
        yield {t.name: t for t in run_client(live, token, lambda c: c.list_tools())}
    finally:
        live.stop()
        store.close()


def texts(tool):
    """(where, text) for the tool's description and each argument's description, as the client receives them."""
    found = [("description", tool.description or "")]
    for arg, spec in ((tool.inputSchema or {}).get("properties") or {}).items():
        found.append((f"argument {arg}", spec.get("description") or ""))
    return found


def test_the_listing_is_the_real_one_with_all_four_tools_and_described_arguments(tools):
    assert set(FOUR) <= set(tools)
    for name in FOUR:
        args = (tools[name].inputSchema or {}).get("properties") or {}
        assert args or name == "read_session_script", name
        assert all(spec.get("description") for spec in args.values()), (
            name,
            [a for a, s in args.items() if not s.get("description")],
        )


@pytest.mark.parametrize("name", FOUR)
def test_a_setup_tool_names_no_session_number(tools, name):
    bad = [(where, m.group(0)) for where, text in texts(tools[name]) for m in NUMBERED.finditer(text)]
    assert bad == [], bad


@pytest.mark.parametrize("name", FOUR)
def test_a_setup_tool_has_no_words_aimed_at_the_models_own_decisions(tools, name):
    bad = [(where, m.group(0)) for where, text in texts(tools[name]) for m in INSTRUCTION.finditer(text)]
    assert bad == [], bad


@pytest.mark.parametrize("name", FOUR)
def test_a_setup_tool_still_says_what_it_does_in_a_few_plain_words(tools, name):
    said = (tools[name].description or "").strip()
    assert said and len(said) < 300, (len(said), said)


def test_the_checks_do_see_the_words_they_forbid():
    """Twin of the two sweeps: each pattern matches the text the rehearsal's tools carried, and passes plain words."""
    shown = "Pass the optional Session 7. Sessions 1 to 8. The allowed outcome; the classifier must never decide, only suggest."
    assert len(NUMBERED.findall(shown)) >= 2 and len(INSTRUCTION.findall(shown)) >= 5
    plain = "Save the person's words for one question of the centre or the ring as a draft."
    assert not NUMBERED.search(plain) and not INSTRUCTION.search(plain)


# ---------------------------------------------------------------- the connector's instructions: three edits of the script owner (both copies, same bytes)
PARTS = ["connector.md", "connector-v2.md"]
CHOICES = (
    "Where a question has choices, offer those choices and no others. Where a question is optional and the person passes, call `save_draft` with `skip: true`; "
    "it is not asked again."
)
LATER = (
    'When the person sets an idea aside for later (`Not now, later`, or "that one later"), save it in their words with `save_draft`, question `L.0`, `item` the next free number; '
    "this works from any part. Say it is kept for later, outside the grid, and go on."
)
AFTER_DAY = (
    "After the first day, say in one sentence that the other questions come at their moment (the next three mornings, the first weekly review) and can be answered sooner "
    "under Setup questions in Intendora or here. Ask whether they want to go on or stop. Set no reminder."
)
OLD_AFTER_DAY = "After the first day, say in one or two sentences"
OLD_DONE = "the first sitting is finished and nothing waits now"


def instructions(name):
    from pathlib import Path

    return (Path(__file__).resolve().parents[2] / "src" / "intendora" / "content" / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", PARTS)
def test_the_instructions_carry_the_choices_the_skip_and_the_idea_for_later(name):
    # one step at a time (30 Nov): the two paragraphs are now three rules of the loop, each said once
    text = instructions(name)
    assert text.count("Offer only a question's own choices.") == 1
    assert "skip: true" in text and "skip_session" in text
    assert "`L.0`" in text and "set aside for later" in text


@pytest.mark.parametrize("name", PARTS)
def test_the_instructions_carry_the_after_the_first_day_paragraph_and_not_the_old_one(name):
    # one step at a time (30 Nov): the first day's question (8.5) carries these words in its own ai_note, so they reach the AI at that step
    from intendora import content

    text = instructions(name)
    (note,) = [
        q.get("ai_note") or ""
        for part in content.load_script()["sessions"]
        for q in part["questions"]
        if q["id"] == "8.5"
    ]
    assert "the other questions come at their moment (the next three mornings, the first weekly review)" in note
    assert "Setup questions" in note and "go on or stop" in note
    assert OLD_AFTER_DAY not in text and "Set no reminder and no date for coming back" not in text
    assert (
        (OLD_DONE in text) is False
    )  # twin: the old done line is gone too (the new one is pinned by test_another_goal_offer_and_connection_name)


def test_the_two_copies_are_the_same_bytes_and_the_served_text_is_under_1700_words():
    from pathlib import Path

    folder = Path(__file__).resolve().parents[2] / "src" / "intendora" / "content"
    assert (folder / "connector.md").read_bytes() == (folder / "connector-v2.md").read_bytes()
    assert len(instructions("connector.md").split()) < 1700


# ---------------------------------------------------------------- an idea set aside is captured from any part
def test_an_idea_for_later_is_saved_from_a_goals_part_and_from_the_centre_part(tmp_path):
    from support_keepv2 import SEED_IDS, seeded
    from support_setup_drafts_and_tools import all_drafts, body
    from support_setup_drafts_and_tools import save as raw_save

    store, who = seeded(tmp_path / "s", "start")
    try:
        hull = SEED_IDS["new:4.1.1"]
        first = body("L.0", "Ask the leisure centre about the pool.", item="1", scope=hull)
        first["session"] = "block"
        second = body("L.0", "Money: what the restoration costs.", item="2", scope="centre")
        second["session"] = "centre"
        raw_save(store, first, who)
        raw_save(store, second, who)
        saved = [d for d in all_drafts(store) if "L.0" in str(d)]
        assert len(saved) == 2, saved
        assert sorted(saved) == sorted([f"{hull}|L.0|1", "centre|L.0|2"]), (
            saved
        )  # one under the goal, one under the centre
    finally:
        store.close()
