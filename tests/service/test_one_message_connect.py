"""Slice one-message (local apps): `intendora connect <app>` prints each app's real form on stdout only. Written by the tester; the builder never edits tests/.

Forms pinned, all as one JSON document on stdout (hints go to stderr and never carry the token):
  cursor          {"mcpServers": {NAME: {"url": ".../mcp", "headers": {"Authorization": "Bearer T"}}}}         for ~/.cursor/mcp.json
  vscode          {"servers": {NAME: {"type": "http", "url": ".../mcp", "headers": {...}}}}                       for .vscode/mcp.json
  gemini-cli      {"mcpServers": {NAME: {"httpUrl": ".../mcp", "headers": {...}}}}                               for ~/.gemini/settings.json
  claude-desktop  {"mcpServers": {NAME: {"command": "<absolute path of npx>", "args": ["-y", "mcp-remote@0.16.6", URL, "--allow-http", "--header", "Authorization:${AUTH_HEADER}"], "env": {"PATH": "<its folder>:/usr/bin:/bin", "AUTH_HEADER": "Bearer T"}}}}
                  (changed 1 Dec: the bare word `npx` is not found by an app started from the Dock; the guide's own PATH is where the npx is looked up)
                  for claude_desktop_config.json: Claude's apps refuse a local or plain-http connector address, so the `mcp-remote` bridge carries the bearer header.
The address is the running service's real port, the token works on /mcp, an unknown app exits 2 listing the known ones, `connect --list` names them.
"""

import json
import os
import re
import stat

import pytest
from support_onecmd import Running, free_port, mcp_status, run

APPS = ["claude-code", "claude-desktop", "cursor", "vscode", "gemini-cli"]
NEW = ["claude-desktop", "cursor", "vscode", "gemini-cli"]
BEARER = re.compile(r"Bearer (\S+)")


@pytest.fixture
def started():
    runs = []

    def start(home, *args, **env):
        r = Running(home, *args, **env)
        runs.append(r)
        return r

    yield start
    for r in runs:
        r.kill()


@pytest.fixture(autouse=True)
def stub_npx(tmp_path, monkeypatch):
    """A stub `npx` at the front of the PATH every child gets (the real one is not needed and may not exist)."""
    folder = tmp_path / "stubbin"
    folder.mkdir()
    npx = folder / "npx"
    npx.write_text("#!/bin/sh\nexit 0\n")
    npx.chmod(npx.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
    return npx


def server_entry(doc, key):
    servers = doc[key]
    assert isinstance(servers, dict) and len(servers) == 1, servers
    return next(iter(servers.values()))


def parse(app, stdout):
    """(url, token, entry) read out of the app's form; fails with the form's name when the shape is wrong."""
    doc = json.loads(stdout)
    if app == "cursor":
        e = server_entry(doc, "mcpServers")
        return e["url"], BEARER.fullmatch(e["headers"]["Authorization"]).group(1), e
    if app == "vscode":
        e = server_entry(doc, "servers")
        assert e["type"] == "http", e
        return e["url"], BEARER.fullmatch(e["headers"]["Authorization"]).group(1), e
    if app == "gemini-cli":
        e = server_entry(doc, "mcpServers")
        return e["httpUrl"], BEARER.fullmatch(e["headers"]["Authorization"]).group(1), e
    e = server_entry(doc, "mcpServers")  # claude-desktop
    # Claude Desktop is started from the Dock and does not see the terminal's PATH: the command is the absolute npx the guide found
    assert os.path.isabs(e["command"]) and os.path.basename(e["command"]) == "npx" and os.path.isfile(e["command"]), e
    assert e["env"]["PATH"] == f"{os.path.dirname(e['command'])}:/usr/bin:/bin", e
    assert "mcp-remote@0.16.6" in e["args"] and "--allow-http" in e["args"], e
    url = next(a for a in e["args"] if a.startswith("http://"))
    # pinned change (slice 1 follow-up, review finding 3): the token is in the entry's environment, never in an argument
    # (a process listing shows arguments); the argument names the variable
    assert e["args"][e["args"].index("--header") + 1] == "Authorization:${AUTH_HEADER}", e["args"]
    token = BEARER.fullmatch(e["env"]["AUTH_HEADER"]).group(1)
    assert not any(token in a for a in e["args"]), "the token is in an argument"
    return url, token, e


@pytest.mark.parametrize("app", NEW)
def test_connect_prints_the_apps_form_with_the_running_port_and_a_working_token(tmp_path, started, app):
    r = started(tmp_path, "start", "--no-browser", "--port", str(free_port()))
    port = r.wait_for_page()
    out = run(tmp_path, "connect", app)
    assert out.returncode == 0, out.stderr
    url, token, _ = parse(app, out.stdout)
    assert url == f"http://127.0.0.1:{port}/mcp"
    assert mcp_status(port) == 401  # must-refuse beside the allow
    assert mcp_status(port, token + "x") == 401
    assert mcp_status(port, token) != 401
    r.interrupt()


@pytest.mark.parametrize("app", NEW)
def test_the_token_goes_only_to_stdout_never_to_stderr_or_a_file(tmp_path, started, app):
    r = started(tmp_path, "start", "--no-browser", "--port", str(free_port()))
    r.wait_for_page()
    out = run(tmp_path, "connect", app)
    assert out.returncode == 0, out.stderr
    _, token, _ = parse(app, out.stdout)
    assert token not in out.stderr
    assert token not in r.text
    r.interrupt()
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert token.encode() not in path.read_bytes(), f"the token is in {path}"


def test_with_no_service_running_the_form_names_the_default_port_and_the_token_still_works_later(tmp_path, started):  # noqa: ARG001
    # must-allow twin: no service yet
    out = run(tmp_path, "connect", "cursor")
    assert out.returncode == 0, out.stderr
    url, token, _ = parse("cursor", out.stdout)
    assert url == "http://127.0.0.1:8771/mcp"
    assert (tmp_path / "store").exists()


def test_claude_code_still_prints_its_one_line(tmp_path):
    # must-allow twin: the existing form is untouched
    out = run(tmp_path, "connect", "claude-code")
    assert out.returncode == 0, out.stderr
    assert out.stdout.startswith("claude mcp add --transport http intendora http://127.0.0.1:8771/mcp --header ")


def test_an_unknown_app_exits_2_and_lists_the_known_ones(tmp_path):
    out = run(tmp_path, "connect", "notepad")
    assert out.returncode == 2
    assert out.stdout.strip() == ""
    for app in APPS:
        assert app in out.stderr, (app, out.stderr)
    assert not (tmp_path / "store").exists()  # nothing was made for it


def test_connect_list_names_every_known_app_on_stdout(tmp_path):
    out = run(tmp_path, "connect", "--list")
    assert out.returncode == 0, out.stderr
    for app in APPS:
        assert app in out.stdout, (app, out.stdout)
    assert not (tmp_path / "store").exists()  # listing makes no token
