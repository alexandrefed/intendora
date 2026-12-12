"""Graph setup, lane 2: the three tools of the connector (1.4, section 3 step 5). Written by the tester (g-tester); the builder never edits it.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_g_tools.py

Derived: the tools are read from `intendora.mcp.load_tools` (the loader the pstack check itself uses) and called as `tool.run(store, caller, **arguments)`, caller = `{connection, actor, via}`.
The 21 tools of the other families are listed here because they exist on forgejo/setup/f5 and must stay exactly as they are; the five setup tools of f5 are the ones that go.
"""

import json
import os
import pathlib
import random
import re
import subprocess

import pytest
from support_g_world import (
    QUESTION_ID,
    READ_SETUP_DESCRIPTION,
    Person,
    ai_only_words_of,
    answer_next,
    leaks_in,
    person_words_of,
)

from conftest import ROOT, mod

OTHER_FAMILIES = {
    "read_day", "read_settings", "read_node", "read_grid", "attach_research", "goal_chain", "read_history", "read_reflections", "read_rules",
    "read_traceability", "record_event", "reverse_last", "read_daily_question", "note_daily_question_asked", "set_low_capacity", "read_audits",
    "propose", "apply_with_yes", "read_proposals", "read_method_guide", "edit_guide",
}  # fmt: skip
OLD_SETUP_TOOLS = {"read_session_script", "save_draft", "set_path", "open_session", "skip_session"}
NEW = {"read_setup", "read_setup_questions", "save", "remove"}
PSTACK = pathlib.Path(
    os.environ.get("INTENDORA_PSTACK_CHECKS", "pstack_checks.py")
)  # the private planning repo holds it; the public repo has none, so the test then skips


def tools():
    return {t.name: t for t in mod("mcp").load_tools("intendora.mcp")}


def call(world, name, **arguments):
    return tools()[name].run(world.store, world.caller("ai"), **arguments)


# ---------------------------------------------------------------- which tools exist
def test_the_setup_family_is_exactly_read_setup_save_and_remove_and_the_other_families_are_untouched():
    names = set(tools())
    assert names & OLD_SETUP_TOOLS == set(), f"old setup tools still served: {names & OLD_SETUP_TOOLS}"
    assert names >= NEW, f"missing tools: {NEW - names}"
    assert names == OTHER_FAMILIES | NEW, (
        f"unexpected: {names - OTHER_FAMILIES - NEW}; gone: {(OTHER_FAMILIES | NEW) - names}"
    )


def test_the_person_only_operations_are_no_tools():
    names = set(tools())
    assert {"keep_session", "keep"}.isdisjoint(names), "Keep is the person's: an AI has no tool for it"
    assert not any("centre" in n or "path" in n or "draft" in n for n in names - OTHER_FAMILIES)


# ---------------------------------------------------------------- annotations and the text of each
@pytest.mark.parametrize("name", sorted(NEW))
def test_each_new_tool_has_the_annotations_the_connector_rules_ask_for(name):
    tool = tools()[name]
    a = tool.annotations or {}
    assert (a.get("title") or tool.title).strip(), "a title"
    assert a.get("destructiveHint") is False
    assert a.get("openWorldHint") is False
    assert isinstance(a.get("idempotentHint"), bool)
    assert a.get("readOnlyHint") is (name in ("read_setup", "read_setup_questions"))
    assert tool.writes is (name not in ("read_setup", "read_setup_questions"))


def test_the_three_descriptions_are_the_designs_words_and_nothing_judges_an_answer():
    expected = {
        "read_setup": READ_SETUP_DESCRIPTION,
        "save": "Saves one goal, Milestone, step, Habit or note in the person's setup, or with items several in one go: all of them or none. Without an id it creates one; with an id it changes that one.",
        "remove": "Removes a thing the person no longer wants, while the setup is going on.",
    }
    for name, text in expected.items():
        tool = tools()[name]
        assert (tool.run.__doc__ or tool.title).strip().startswith(text), name
    judging = re.compile(r"\b(enough|interpret|classify|judge|decide whether)\b", re.I)
    for name in NEW:
        tool = tools()[name]
        texts = [
            tool.run.__doc__ or tool.title,
            *(p.get("description", "") for p in (tool.parameters or {}).get("properties", {}).values()),
        ]
        for text in texts:
            assert not judging.search(text), f"{name}: a description that says how to judge an answer: {text!r}"


def test_the_save_tool_lists_every_schema_field_with_its_words():
    save = tools()["save"]
    schema = mod("model").SCHEMA
    described = json.dumps(save.parameters)
    for node_type, row in schema.items():
        for f in row.fields:
            assert f.name in described, f"{node_type}.{f.name} is not in the save tool's parameters"
            assert f.words in described, f"{node_type}.{f.name}: its words are not in the save tool's parameters"
    props = (save.parameters or {}).get("properties", {})
    assert {"id", "type", "fields", "under"} <= set(props), props.keys()
    assert tools()["remove"].parameters["properties"].keys() >= {"id"}


def test_the_connector_text_is_short_facts():
    text = (ROOT / "src" / "intendora" / "content" / "connector.md").read_text()
    # 2.2.0: was 512 characters. The cap went from 199 to 205 words on 12 Dec: one sentence was added on the owner's word (adapt how you ask; the grid's own rules still hold).
    assert 0 < len(text.split()) <= 205, f"connector.md is {len(text.split())} words; the stance stays at 205 or fewer"


def test_the_setup_prompt_names_read_setup_and_no_old_tool():
    source = (ROOT / "src" / "intendora" / "mcp" / "__init__.py").read_text()
    assert "read_setup" in source
    for old in OLD_SETUP_TOOLS:
        assert old not in source, f"the prompt still names {old}"


@pytest.mark.skipif(
    not PSTACK.is_absolute() or not PSTACK.exists(), reason="the planning repo's pstack_checks.py is not here"
)
def test_the_pstack_tool_words_check_prints_nothing():
    run = subprocess.run(
        ["uv", "run", "python", str(PSTACK), str(ROOT), "--base", "forgejo/setup/f5"],
        cwd=str(ROOT), capture_output=True, text=True, timeout=120,
    )  # fmt: skip
    lines = [line for line in run.stdout.splitlines() if line.startswith("tool-words")]
    assert lines == [], "\n".join(lines)


# ---------------------------------------------------------------- the tools do what the operations do
def test_read_setup_returns_needs_and_save_returns_what_was_stored_in_words(world):
    needs = call(world, "read_setup")
    assert set(needs) >= {"next", "nodes", "finished"} and needs["finished"] is False
    out = call(world, "save", type="Goal", fields={"title": "Pass the bar exam", "role": "centre"})
    saved = out.get("result", out)
    assert saved["node"]["id"] == "pass-the-bar-exam" and saved["saved"].strip()
    assert call(world, "read_setup")["nodes"][0]["id"] == "pass-the-bar-exam"


def test_remove_removes_a_draft_and_an_unknown_id_is_refused_with_candidates(world):
    out = call(world, "save", type="Goal", fields={"title": "Pass the bar exam", "role": "pillar"})
    goal = (out.get("result", out))["node"]["id"]
    op_error = mod("ops").OpError
    with pytest.raises(op_error) as refusal:
        call(world, "remove", id="no-such-id")
    assert goal in [c["id"] for c in refusal.value.detail["candidates"]]
    call(world, "remove", id=goal)
    assert world.state()["nodes"] == []


def test_a_scripted_walk_through_the_tools_leaks_no_code_to_the_ai(world):
    """Every result of read_setup and save along a whole walk: no question id, no handle, no `item`, `scope` or `session` key."""
    rng = random.Random(7)
    person = Person(rng, "one_goal")
    seen = [call(world, "read_setup")]
    for _ in range(40):
        needs = world.needs("ai")
        if needs["finished"]:
            break
        step = answer_next(world, rng, person)
        seen.append(step["out"])
        seen.append(call(world, "read_setup"))
    text = json.dumps(seen, default=str)
    assert not QUESTION_ID.search(text), QUESTION_ID.search(text).group(0)
    for key in ('"item"', '"scope"', '"session"', '"new:'):
        assert key not in text, key
    assert leaks_in("\n".join(person_words_of(seen))) == []
    assert leaks_in("\n".join(ai_only_words_of(seen)), ai_only=True) == []
