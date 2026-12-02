"""Follow-ups of slice 1, the smaller items of finding 8 that need no terminal (the slice 1 review).

  - another server's non-ASCII text is written as it was (UTF-8), not as \\u escapes: the person's own file stays readable
  - two writes in the same second keep two backups: the first one is the file as it was before Intendora touched it, and the backup a
    plan names is the one that write makes (the consent line names it)
  - the list of what a run changed belongs to that run: a second `connect` in one process does not say the first one's changes again
Each refusal sits next to the allowed case (ASCII files still come out as before, a first backup keeps its dated name).
"""

import argparse
import datetime
import json
import re

NOW = datetime.datetime(2026, 12, 1, 9, 5, 7, tzinfo=datetime.UTC)
STAMPED = re.compile(r"\.before-intendora-\d{8}T\d{6}Z$")
SNIPPET = {"mcpServers": {"intendora": {"command": "npx", "args": ["-y", "mcp-remote"]}}}
OTHER = {
    "name": "Zoë",
    "mcpServers": {"notes": {"command": "node", "args": ["café", "日本語", "naïve ✓"], "env": {"A": "é"}}},
}


def appconfig():
    import importlib

    return importlib.import_module("intendora.appconfig")


def test_other_servers_non_ascii_text_is_written_as_it_was_and_not_as_escapes(tmp_path):
    path = tmp_path / "mcp.json"
    path.write_text(json.dumps(OTHER, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    appconfig().write(path, SNIPPET, now=NOW)
    text = path.read_text(encoding="utf-8")
    assert "café" in text and "日本語" in text and "naïve ✓" in text and "Zoë" in text
    assert "\\u" not in text, "the file's own text was rewritten as escapes"
    after = json.loads(text)
    assert after["mcpServers"]["notes"] == OTHER["mcpServers"]["notes"] and after["name"] == "Zoë"
    assert "intendora" in after["mcpServers"]


def test_an_ascii_file_still_comes_out_with_two_space_indent_and_a_final_newline(tmp_path):
    # the allowed twin of the escape rule: nothing else about the written text moves
    path = tmp_path / "mcp.json"
    path.write_text(json.dumps({"mcpServers": {"files": {"command": "uvx"}}}))
    appconfig().write(path, SNIPPET, now=NOW)
    text = path.read_text()
    assert text.endswith("}\n") and text.startswith('{\n  "mcpServers": {\n    "files"')


def test_two_writes_in_the_same_second_keep_two_backups_and_the_first_is_the_original(tmp_path):
    path = tmp_path / "mcp.json"
    original = (json.dumps({"mcpServers": {"files": {"command": "uvx"}}}) + "\n").encode()
    path.write_bytes(original)
    first = appconfig().write(path, SNIPPET, now=NOW)
    after_first = path.read_bytes()
    second = appconfig().write(path, {"mcpServers": {"intendora": {"command": "other"}}}, now=NOW)
    assert first.backup != second.backup, "the second backup has the first one's name"
    assert first.backup.read_bytes() == original, "the first backup was overwritten by the second write"
    assert second.backup.read_bytes() == after_first, "the backup that was named is not a copy of the file as it was"
    assert sorted(p.name for p in tmp_path.iterdir() if ".before-intendora-" in p.name) == sorted(
        [first.backup.name, second.backup.name]
    )
    assert STAMPED.search(first.backup.name), "a first backup keeps its dated name"


def test_a_plan_made_after_a_write_names_a_backup_that_is_not_there_yet(tmp_path):
    path = tmp_path / "mcp.json"
    path.write_text(json.dumps({"mcpServers": {}}) + "\n")
    made = appconfig().write(path, SNIPPET, now=NOW)
    again = appconfig().plan(path, SNIPPET, now=NOW)
    assert again.backup != made.backup and not again.backup.exists(), "the consent line would name a copy that exists"
    other = appconfig().plan(tmp_path / "fresh.json", SNIPPET, now=NOW)
    assert other.backup is None  # the allowed twin: a file that is not there has no backup to name


def test_each_run_says_only_its_own_changes_even_when_two_run_in_one_process(monkeypatch, capsys):
    from intendora import share

    notes = iter(["/a/first.json: to undo, delete it", "/b/second.json: to undo, delete it"])

    def route(_args):
        share._note_change(next(notes))
        return 0

    monkeypatch.setattr(share, "_route", route)
    args = argparse.Namespace(reset=False)
    assert share.connect_web(args) == 0
    first = capsys.readouterr()
    assert share.connect_web(args) == 0
    second = capsys.readouterr()
    assert "/a/first.json" in first.out + first.err
    assert "/b/second.json" in second.out + second.err
    assert "/a/first.json" not in second.out + second.err, "the second run said the first run's change again"
