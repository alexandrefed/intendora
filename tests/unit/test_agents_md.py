"""Newcomer docs N1: AGENTS.md can be followed by an agent without a terminal, and Claude Code finds it.

Facts, not sentences: the commands AGENTS.md gives are real commands, it says what an agent must never do, and CLAUDE.md points to it.
"""

import argparse
import pathlib
import re

import pytest

from intendora.cli.parser import build_parser

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
AGENTS = ROOT / "AGENTS.md"
CLAUDE = ROOT / "CLAUDE.md"


def agents():
    return AGENTS.read_text(encoding="utf-8")


def named_commands():
    """Every backticked `intendora <word> ...` in AGENTS.md, as the words after `intendora`."""
    found = []
    for span in re.findall(r"`([^`\n]+)`", agents()):
        words = span.split()
        if len(words) >= 2 and words[0] == "intendora" and not words[1].startswith("-"):
            found.append(words[1:])
    return found


def known_subcommands():
    parser = build_parser()
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return set(action.choices)
    raise AssertionError("build_parser() has no subcommands")


@pytest.mark.parametrize(
    "phrase",
    [
        "uv tool install intendora",
        "intendora start --no-browser",
        "intendora connect claude-code --yes",
        "Set up my Intendora",
        "/api/health",
    ],
)
def test_agents_md_names_the_commands_and_words_an_agent_needs(phrase):
    assert phrase in agents(), f"AGENTS.md does not name {phrase!r}"


def test_agents_md_carries_no_version_number_so_a_release_never_leaves_it_stale():
    assert not re.search(r"\bv0\.\d", agents()), re.findall(r"\bv0\.\d\S*", agents())


@pytest.mark.parametrize("phrase", ["the questions print", "typed in the terminal"])
def test_agents_md_never_says_the_old_terminal_things(phrase):
    assert phrase not in agents()


def test_agents_md_says_the_demo_is_never_the_persons_grid_and_the_agent_never_writes_goals():
    text = " ".join(agents().split())
    assert re.search(r"Never use the demo as the person's grid", text), "the demo rule is missing"
    assert re.search(r"Never create goals", text), "the never-write-goals rule is missing"


def test_claude_md_exists_is_short_and_points_to_agents_md_and_contributing_md():
    assert CLAUDE.is_file(), "CLAUDE.md is missing at the repository root"
    text = CLAUDE.read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 5, text
    assert "AGENTS.md" in text and "CONTRIBUTING.md" in text, text


def test_there_are_commands_to_check_and_each_is_one_build_parser_knows():
    """Must-allow: the list is not empty. Must-refuse: an invented command is not known."""
    commands = named_commands()
    assert commands, "no `intendora <command>` found in AGENTS.md: the extraction is broken"
    known = known_subcommands()
    assert "no-such-command" not in known
    unknown = [c for c in commands if c[0] not in known]
    assert unknown == [], f"AGENTS.md names commands the CLI does not have: {unknown}"


def test_every_complete_command_in_agents_md_parses():
    """A command given with all its words must parse. `load` and `done` are named only to be refused, so they take no arguments here."""
    parser = build_parser()
    for words in named_commands():
        if words[0] in {"load", "done"}:
            continue
        try:
            parser.parse_args(words)
        except SystemExit as exit_:  # argparse exits on a bad command
            raise AssertionError(f"`intendora {' '.join(words)}` does not parse (exit {exit_.code})") from exit_


def test_both_files_open_with_the_intent_line_set_up_this_repo_means_install_it_for_use():
    """A person who says "set up this repo" wants to use Intendora, not to develop it."""
    for path in (AGENTS, CLAUDE):
        text = " ".join(path.read_text(encoding="utf-8").split())
        assert "set up" in text.lower() and "uv sync" in text, f"{path.name} lacks the intent line"
        assert re.search(r"unless they ask (you )?to work on the code", text), (
            f"{path.name} lacks the code-work exception"
        )
        assert "CONTRIBUTING.md" in text, f"{path.name} does not send code work to CONTRIBUTING.md"
    assert CLAUDE.read_text(encoding="utf-8").splitlines()[0].startswith("Asked to set up or install this repo?")
    assert agents().splitlines()[2].startswith("When a person asks you to set up or install this repo")


def closing_templates():
    """The two closing templates under section 4: the person chose the agent itself, then a web or phone app."""
    section = re.search(r"## 4\. Your closing message(.*?)## 5\.", agents(), re.S)
    assert section, "AGENTS.md has no section 4"
    blocks = re.findall(r"```\n(.*?)```", section.group(1), re.S)
    assert len(blocks) == 2, f"expected two closing templates under section 4, found {len(blocks)}"
    return blocks


def test_both_closing_templates_carry_the_sentence_to_say_and_no_tunnel_talk():
    for template in closing_templates():
        assert "Set up my Intendora" in template
        assert "127.0.0.1" not in template, "the address is a blank to fill, named by the Page: line"
        for word in ("Funnel", "ngrok", "authtoken", "Tailscale", "domain"):
            assert word not in template, f"the closing message must not explain {word}"


def test_the_agent_itself_template_says_the_setup_starts_in_a_new_chat():
    itself, _app = closing_templates()
    assert "new chat" in itself


def test_the_app_template_gives_the_phone_command_and_names_the_app_blank():
    _itself, app = closing_templates()
    assert "run intendora in your own terminal and choose <" in app
    assert "Claude on the web" in app and "ChatGPT" in app


def test_the_which_ai_question_comes_before_the_connect_commands_and_lists_the_apps():
    text = agents()
    question = text.index("Which AI do you want to do your Intendora setup with?")
    assert question < text.index("intendora connect claude-code --yes")
    assert question < text.index("## 4. Your closing message")
    asked = text[question : text.index("If you cannot take", question)]
    assert "Claude Code, Claude Desktop or Cursor" in asked
    assert "Claude on the web or the Claude app" in asked
    assert "ChatGPT (paid plans only)" in asked
    assert "wait for the answer" in text
    assert "If you cannot take Intendora's connector, say so in one line" in text


def test_agents_md_has_the_plain_words_rule_for_talking_to_the_person():
    text = " ".join(agents().split())
    assert "Use plain words" in text
    assert re.search(r"Never show task ids, tool names, file paths, log text or error text", text)


def flat():
    return " ".join(agents().split())


def test_the_closing_message_is_the_last_message_with_nothing_before_or_after_it():
    """(a) the template is given with the blanks filled; only one line about a failure may be added."""
    text = flat()
    assert re.search(
        r"It is your last message: nothing comes before it in the same turn but your work, and nothing after it", text
    )
    assert "If something failed, add one line saying so, and nothing else" in text


def test_the_plain_words_rule_also_forbids_process_ids_path_and_other_command_names():
    """(b)"""
    text = flat()
    assert "and no other command name" in text
    assert re.search(r"process ids \(PID\) or PATH", text)


def test_the_agent_stops_its_own_background_copy_and_never_asks_the_person_to_by_pid():
    """(c)"""
    text = flat()
    assert re.search(r"stop your own copy yourself, before you give the closing message", text)
    assert "Never ask the person to stop it, and never give them a process id" in text
