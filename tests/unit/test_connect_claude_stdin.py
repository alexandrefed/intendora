import subprocess

from intendora.cli import connect


def test_every_claude_command_the_guide_runs_gets_no_terminal_input(monkeypatch):
    seen = []

    def fake_run(cmd, **kw):
        seen.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(connect.subprocess, "run", fake_run)
    connect._claude("claude", "mcp", "remove", "intendora", "--scope", "user")
    connect._claude_code_add("claude", "http://x", "tok")
    assert [c[0][2] for c in seen] == ["remove", "add"]
    assert all(kw.get("stdin") is subprocess.DEVNULL for _, kw in seen)
