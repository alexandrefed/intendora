"""`intendora connect --check` prints what Intendora detects on this machine, one line per item, and changes nothing.

The machine is simulated with a stub folder as the whole PATH (support_guide.py): the stubs stand in for Tailscale, ngrok,
Claude Code and npx, and HOME and INTENDORA_HOME are folders of the test.
"""

import json
import re

import pytest
from support_guide import guide_world, tree
from support_share_auto import TS_NAME

ITEMS = (
    "AI apps",
    "Node",
    "npx",
    "Tailscale",
    "Tailscale Funnel",
    "Tailscale HTTPS",
    "Tailscale operator",
    "ngrok version",
    "ngrok account",
    "Reverse proxy",
    "Service manager",
    "Linger",
    "Remembered connection",
    "Apps pending",
)
VERDICT = re.compile(r"^(?P<item>[^:]+): (?P<verdict>found|not found|not checked)\b(?P<rest>.*)$")


@pytest.fixture
def world(tmp_path):
    with guide_world(tmp_path, npx=True, claude=True, ngrok=True, tailscale=True) as w:
        yield w


def table(result):
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    found = {}
    for line in lines:
        m = VERDICT.match(line)
        assert m, f"not an item line: {line!r}"
        found[m["item"]] = (m["verdict"], m["rest"].strip())
    return lines, found


def everything_under(*folders):
    return {str(f): tree(f) for f in folders}


def test_it_prints_one_line_per_item_each_saying_found_not_found_or_not_checked(world):
    world.scenario(ngrok_config="token")
    (world.data / "connection.json").write_text(
        json.dumps(
            {
                "place": "here",
                "route": "local",
                "port": 8771,
                "set_up_on": "2026-12-01",
                "apps": ["claude-code"],
                "pending": ["chatgpt"],
            }
        )
    )
    r = world.plain("connect", "--check")
    assert r.returncode == 0, r.stderr
    lines, found = table(r)
    assert [item for item in found] == list(ITEMS)
    assert len(lines) == len(ITEMS)
    assert found["AI apps"][0] == "found" and "Claude Code" in found["AI apps"][1]
    assert found["npx"][0] == "found" and "npx" in found["npx"][1]
    assert found["Node"][0] == "not found"
    assert found["Tailscale"][0] == "found" and TS_NAME in found["Tailscale"][1]
    assert found["Tailscale Funnel"][0] == "not checked"  # the stub's status does not say what Funnel may do
    assert found["ngrok version"][0] == "found" and "3.39.13" in found["ngrok version"][1]
    assert found["ngrok account"][0] == "found"
    assert found["Reverse proxy"][0] == "not found"
    assert found["Remembered connection"][0] == "found"
    assert found["Apps pending"][0] == "found" and "ChatGPT" in found["Apps pending"][1]


def test_with_nothing_installed_every_item_is_not_found_or_not_checked(tmp_path):
    with guide_world(tmp_path, npx=False, claude=False, ngrok=False, tailscale=False) as w:
        r = w.plain("connect", "--check")
        assert r.returncode == 0, r.stderr
        _, found = table(r)
        assert list(found) == list(ITEMS)
        assert found["AI apps"][0] == "not found"
        for item in ("npx", "Tailscale", "ngrok version", "ngrok account", "Remembered connection", "Apps pending"):
            assert found[item][0] == "not found", item
        for item in ("Tailscale Funnel", "Tailscale HTTPS", "Tailscale operator"):
            assert found[item][0] == "not checked", item


def test_it_writes_nothing_under_the_home_or_the_state_folder(world):
    world.scenario(ngrok_config="token")
    (world.home / ".claude.json").write_text('{"mcpServers": {}}\n')
    (world.data / "connection.json").write_text("not json")
    before = everything_under(world.home, world.data)
    contents = {p: p.read_bytes() for p in (world.home / ".claude.json", world.data / "connection.json")}
    assert world.plain("connect", "--check").returncode == 0
    assert everything_under(world.home, world.data) == before
    assert {p: p.read_bytes() for p in contents} == contents
    assert world.claude_calls() == []  # Claude Code's own `mcp` commands were not run


def test_it_does_not_create_the_state_folder_when_there_is_none(world):
    world.data.rmdir()
    assert world.plain("connect", "--check").returncode == 0
    assert not world.data.exists()


def test_help_lists_the_option(world):
    r = world.plain("connect", "--help")
    assert r.returncode == 0
    assert "--check" in r.stdout
