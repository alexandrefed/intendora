"""Slice one-message (README): the section "Use it with your AI". Written by the tester; the builder never edits tests/."""

import pathlib
import re

import pytest

README = pathlib.Path(__file__).resolve().parent.parent.parent / "README.md"
APPS = {
    "Claude Code": "intendora connect claude-code",
    "Claude Desktop": "intendora connect claude-desktop",
    "Cursor": "intendora connect cursor",
    "VS Code": "intendora connect vscode",
    "Gemini CLI": "intendora connect gemini-cli",
}


def section():
    text = README.read_text(encoding="utf-8")
    start = re.search(r"^## Use it with your AI\s*$", text, re.MULTILINE)
    assert start, "the README has no section titled 'Use it with your AI'"
    nxt = re.search(r"^## ", text[start.end() :], re.MULTILINE)
    return text, start.start(), text[start.end() : start.end() + nxt.start()] if nxt else text[start.end() :]


def test_the_section_comes_after_start_here_and_before_the_commands():
    text, at, _ = section()
    assert text.index("## Start here") < at < text.index("## Commands")


@pytest.mark.parametrize("app", sorted(APPS))
def test_each_local_app_is_listed_with_its_exact_command(app):
    _, _, body = section()
    assert app in body and f"`{APPS[app]}`" in body, (app, APPS[app])


def test_it_gives_the_one_message():
    _, _, body = section()
    assert "Set up my Intendora" in body


def test_it_sends_the_cloud_apps_to_share_and_names_those_that_cannot_take_a_connector():
    _, _, body = section()
    for cloud in ("Claude on the web", "ChatGPT", "Gemini", "Grok"):
        assert cloud in body, cloud
    assert "intendora share" in body and "(coming)" not in body
    assert (
        re.search(r"cloud apps?[^.\n]*`intendora share`|`intendora share`[^.\n]*cloud", body, re.I | re.S)
        or "ngrok" in body
    )
    assert "ChatGPT Free" in body and "Copilot" in body


def test_the_section_is_not_a_copy_of_nothing_twin():
    """Twin: the section check really fails on a README without it."""
    with pytest.raises(AssertionError):
        text = "# Intendora\n\n## Start here\n\nx\n\n## Commands\n"
        assert re.search(r"^## Use it with your AI\s*$", text, re.MULTILINE), "missing"
