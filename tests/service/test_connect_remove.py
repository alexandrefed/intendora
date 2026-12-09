"""`intendora connect <app> --remove` takes out only Intendora's own entry, after a backup; Claude Code is asked to remove it itself."""

import json
import re

import pytest
from support_guide import app_file, guide_world

STAMPED = re.compile(r"\.before-intendora-\d{8}T\d{6}Z")
OTHERS = {"files": {"command": "uvx", "args": ["f"]}, "notes": {"command": "node", "args": ["n.js"]}}
MINE = {"url": "http://127.0.0.1:8765/mcp", "headers": {"Authorization": "Bearer abc"}}


@pytest.fixture
def world(tmp_path):
    with guide_world(tmp_path, ngrok=False, tailscale=False) as w:
        yield w


def put(path, servers):
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {"theme": "dark", "mcpServers": {"files": OTHERS["files"], **servers, "notes": OTHERS["notes"]}}
    text = json.dumps(doc, indent=2) + "\n"
    path.write_text(text)
    return text


@pytest.mark.parametrize("app", ["claude-desktop", "cursor", "gemini-cli"])
def test_remove_drops_only_intendora_and_backs_up_first(world, app):
    target = app_file(world.home, app)
    before = put(target, {"intendora": MINE})
    done = world.plain("connect", app, "--remove")
    assert done.returncode == 0, done.stderr
    after = json.loads(target.read_text())
    assert "intendora" not in after["mcpServers"]
    assert after["theme"] == "dark"
    assert after["mcpServers"] == OTHERS
    backups = [p for p in target.parent.iterdir() if STAMPED.search(p.name)]
    assert len(backups) == 1 and backups[0].read_text() == before
    assert str(backups[0]) in done.stdout


def test_remove_leaves_the_other_entries_byte_identical(world):
    target = app_file(world.home, "cursor")
    put(target, {"intendora": MINE})
    world.plain("connect", "cursor", "--remove")
    out = target.read_text()
    for entry in OTHERS.values():
        assert json.dumps(entry, indent=2).replace("\n", "\n    ") in out


def test_remove_without_an_entry_says_so_and_changes_nothing(world):
    target = app_file(world.home, "cursor")
    before = put(target, {})
    done = world.plain("connect", "cursor", "--remove")
    assert done.returncode == 0
    assert target.read_text() == before
    assert [p for p in target.parent.iterdir() if p != target] == []
    assert len(done.stdout.strip().splitlines()) == 1 and "no Intendora entry" in done.stdout


def test_remove_with_no_file_says_so_and_creates_nothing(world):
    target = app_file(world.home, "cursor")
    done = world.plain("connect", "cursor", "--remove")
    assert done.returncode == 0 and "no Intendora entry" in done.stdout
    assert not target.exists()


def test_claude_code_remove_runs_claude_mcp_remove_user_scope(world):
    world.claude_scenario(get_exit=0)
    done = world.plain("connect", "claude-code", "--remove")
    assert done.returncode == 0, done.stderr
    assert world.claude_calls() == [
        ["mcp", "get", "intendora"],
        ["mcp", "remove", "intendora", "--scope", "user"],
    ]


def test_claude_code_without_the_server_says_so_and_removes_nothing(world):
    world.claude_scenario(get_exit=1)
    done = world.plain("connect", "claude-code", "--remove")
    assert done.returncode == 0 and "no Intendora entry" in done.stdout
    assert world.claude_calls() == [["mcp", "get", "intendora"]]
