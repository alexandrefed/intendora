"""N6: `intendora demo` says in the terminal that the copy is not kept and how to get a grid of one's own.

The server is replaced by a stand-in that returns at once, as the other demo command tests do with the service; only the printed lines are read.
"""

from conftest import mod

NOT_KEPT = "This is an example on a copy that is not kept. For a grid of your own, run: intendora"


def test_the_demo_command_prints_the_not_kept_line_after_the_page_line(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("INTENDORA_DEMO_VAR", str(tmp_path / "var"))
    monkeypatch.setenv("INTENDORA_TODAY", "2026-12-07")
    monkeypatch.setattr(mod("web.app"), "serve", lambda *_a, **_k: None)
    assert mod("cli").main(["demo", "--no-browser"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert NOT_KEPT in lines
    page = next(i for i, line in enumerate(lines) if line.startswith("Page: "))
    assert lines[page + 1] == NOT_KEPT
