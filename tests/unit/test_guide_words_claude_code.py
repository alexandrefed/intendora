"""Claude Code's last line after `intendora connect`: a new session, and allowing Intendora's tools when it asks."""

from intendora import guide_words as words


def test_the_claude_code_line_names_a_new_session_and_allowing_the_tools():
    line = words.RESTART_CLAUDE_CODE
    assert "new Claude Code session" in line and "allow" in line and "Intendora's tools" in line
    assert words.RESTART["claude-code"] == line


def test_the_other_apps_keep_their_lines():
    assert words.NOW_SEND.format(app="ChatGPT") == "Intendora runs. In ChatGPT, send: Set up my Intendora"


def test_the_offline_line_says_what_to_run():
    from pathlib import Path

    text = (Path(__file__).parents[2] / "src/intendora/web/static/js/api.js").read_text()
    line = next(row for row in text.splitlines() if row.startswith("export const OFFLINE"))
    assert "run intendora there again" in line and "last saved view" in line and "changes wait" in line
