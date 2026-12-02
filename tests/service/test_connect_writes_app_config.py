"""Slice 1 (plan section 3): `intendora connect <app>` on a terminal adds Intendora to the app's own config after one yes.

Every check runs the real command in a child process on a pseudo-terminal, against a real `intendora start` (so a token can be tried on
its connector), with a stub folder as the whole PATH (support_guide.py). Every refusal sits next to the allowed case that proves it is
not a refusal of everything.

Contracts chosen where the plan is silent (the builder reads them here):
  - the consent line is W_CONSENT (file there), W_CONSENT_NEW (no file) or, for Claude Desktop, W_QUIT_FIRST and then
    the same W_CONSENT / W_CONSENT_NEW (follow-up 8 dropped the "Done? " form), the path and the backup name filled; the backup named in
    it is the one that is made;
  - "n" at the consent prints W_DECLINED and the block, then the "What Intendora changed" block with CHANGED_NOTHING, exit 0, nothing changed;
  - a write ends with W_DONE, the restart line, then CHANGED_HEAD and CHANGED_APP_FILE (CHANGED_APP_FILE_NEW for a file it created);
  - `connect vscode` on a terminal only prints W_VSCODE and the block: no question, no file;
  - "n" at CC_CONSENT or CC_REPLACE adds and removes nothing in Claude Code; a Claude Code write ends with CHANGED_CLAUDE_CODE;
  - `--yes` writes with no question, on a terminal and on a pipe, and prints what it wrote; without it a pipe prints today's form;
  - Claude Desktop's entry carries the absolute `npx` of the guide's PATH and `env.PATH` = "<its folder>:/usr/bin:/bin";
  - on win32, and on Linux inside WSL (WSL_DISTRO_NAME or /proc/version), `connect claude-desktop` writes nothing and prints the block with
    `cmd /c npx` and both Windows paths; Claude Code is unaffected (the platform is set in the child with `as_platform`);
  - the token never reaches the screen (stdout and stderr share it) after a write, and never a file of INTENDORA_HOME.
"""

import json
import re
import stat

import pytest
from support_guide import (
    APP_LABELS,
    RESTART_WORD,
    app_file,
    entry_of,
    first_json,
    guide_world,
    in_order,
    squash,
    template_regex,
    tree,
    word,
)
from support_onecmd import mcp_status
from support_share import files_holding

STAMPED = re.compile(r"\.before-intendora-\d{8}T\d{6}Z$")
TWO_SERVERS = {
    "theme": "dark",
    "mcpServers": {
        "files": {"command": "uvx", "args": ["files-server"]},
        "notes": {"command": "node", "args": ["n.js"]},
    },
}
FILE_APPS = ["claude-desktop", "cursor", "gemini-cli"]


@pytest.fixture
def world(tmp_path):
    with guide_world(tmp_path, ngrok=False, tailscale=False) as w:
        yield w


def put(path, doc, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + "\n")
    path.chmod(mode)
    return path.read_bytes()


def quit_first_was_said_before_the_question(t, app):
    """Claude Desktop only: the person is asked to quit it completely before the file is written."""
    said = squash(word("W_QUIT_FIRST")) in squash(t.text)
    assert said is (app == "claude-desktop"), (
        f"W_QUIT_FIRST {'missing' if app == 'claude-desktop' else 'given for ' + app}"
    )


def consent(t, app="cursor"):
    """Wait for the question about an existing file; the match carries the path and the backup the line names."""
    name = "W_CONSENT"  # follow-up 8: Claude Desktop is asked the plain question, after W_QUIT_FIRST
    assert t.read_until(template_regex(name, path=1, backup=1), 25), f"no consent question ({name}):\n{t.text}"
    quit_first_was_said_before_the_question(t, app)
    return re.search(template_regex(name, path=1, backup=1), squash(t.text))


def consent_new(t, app="cursor"):
    """The same for a file that is not there yet (Claude Desktop is asked the same plain question)."""
    pattern = template_regex("W_CONSENT_NEW", path=1)
    assert t.read_until(pattern, 25), f"no consent question (W_CONSENT_NEW):\n{t.text}"
    quit_first_was_said_before_the_question(t, app)
    return re.search(pattern, squash(t.text))


def doc_of(path):
    return json.loads(path.read_text())


def token_is_nowhere_it_should_not_be(w, t, token, allowed=()):
    assert token not in t.out, "the token was printed on the terminal (stdout or stderr) although it went to the file"
    for hit in files_holding(w.data, token):
        assert hit in allowed, f"the token is in {hit}"


def written_file_and_backups(path):
    return sorted(p for p in path.parent.iterdir() if ".before-intendora-" in p.name)


# ---------------------------------------------------------------- yes: the file is written, the token works


@pytest.mark.parametrize("app", FILE_APPS)
def test_return_alone_creates_the_file_with_a_working_token_and_says_what_it_changed(world, app):
    port = world.service()
    expected = app_file(world.home, app)
    t = world.terminal("connect", app)
    ask = consent_new(t, app)
    assert ask.group("path") == str(expected), "the consent line must name the app's real file"
    assert not expected.exists(), "something is written before the yes"
    t.send("")  # Return alone is yes
    assert t.finish() == 0, t.text
    address, token = entry_of(app, doc_of(expected))
    assert address == f"http://127.0.0.1:{port}/mcp"
    assert mcp_status(port) == 401  # must-refuse beside the allow
    assert mcp_status(port, token + "x") == 401
    assert mcp_status(port, token) == 200
    assert list(doc_of(expected)["mcpServers"]) == ["intendora"] and len(doc_of(expected)) == 1
    in_order(
        t.text,
        word("W_DONE", app=APP_LABELS[app]),
        word(RESTART_WORD[app]),
        word("CHANGED_HEAD"),
        word("CHANGED_APP_FILE_NEW", path=str(expected)),
    )
    token_is_nowhere_it_should_not_be(world, t, token)
    assert stat.S_IMODE(expected.stat().st_mode) == 0o600  # a new file that holds a token


@pytest.mark.parametrize("app", FILE_APPS)
def test_an_existing_file_keeps_both_other_servers_and_gets_a_backup_the_consent_line_named(world, app):
    world.service()
    target = app_file(world.home, app)
    original = put(target, TWO_SERVERS)
    t = world.terminal("connect", app)
    ask = consent(t, app)
    assert ask.group("path") == str(target)
    named_backup = ask.group("backup")
    assert STAMPED.search(named_backup), named_backup
    assert word("W_REPLACES") not in squash(t.text), "it says it replaces an entry that is not there"
    t.send("")
    assert t.finish() == 0, t.text
    after = doc_of(target)
    assert after["theme"] == "dark"
    assert after["mcpServers"]["files"] == TWO_SERVERS["mcpServers"]["files"]
    assert after["mcpServers"]["notes"] == TWO_SERVERS["mcpServers"]["notes"]
    assert "intendora" in after["mcpServers"]
    backups = written_file_and_backups(target)
    assert [str(p) for p in backups] == [named_backup], "the backup the question named is the one made"
    assert backups[0].read_bytes() == original
    assert sorted(p.name for p in target.parent.iterdir() if ".tmp" in p.name or p.name.endswith("~")) == []
    in_order(
        t.text,
        word("W_DONE", app=APP_LABELS[app]),
        word("CHANGED_HEAD"),
        word("CHANGED_APP_FILE", path=str(target), backup=named_backup),
    )


def test_an_existing_intendora_entry_is_replaced_and_the_consent_line_says_so(world):
    world.service()
    target = app_file(world.home, "cursor")
    stale = {"url": "http://127.0.0.1:1/mcp", "headers": {"Authorization": "Bearer stale-token"}}
    put(target, {"mcpServers": {"intendora": stale, "files": TWO_SERVERS["mcpServers"]["files"]}})
    t = world.terminal("connect", "cursor")
    consent(t)
    assert word("W_REPLACES") in squash(t.text), "the consent line does not say it replaces the entry already there"
    t.send("")
    assert t.finish() == 0, t.text
    after = doc_of(target)
    assert "stale-token" not in target.read_text()
    assert after["mcpServers"]["files"] == TWO_SERVERS["mcpServers"]["files"]
    assert after["mcpServers"]["intendora"]["url"].endswith("/mcp") and after["mcpServers"]["intendora"] != stale


def test_gemini_keeps_its_theme_and_the_entry_has_its_own_form(world):
    port = world.service()
    target = app_file(world.home, "gemini-cli")
    put(target, {"theme": "GitHub", "selectedAuthType": "oauth-personal"})
    t = world.terminal("connect", "gemini-cli")
    consent(t)
    t.send("")
    assert t.finish() == 0, t.text
    after = doc_of(target)
    assert after["theme"] == "GitHub" and after["selectedAuthType"] == "oauth-personal"
    mine = after["mcpServers"]["intendora"]
    assert mine["httpUrl"] == f"http://127.0.0.1:{port}/mcp"
    assert mcp_status(port, mine["headers"]["Authorization"].removeprefix("Bearer ")) == 200


@pytest.mark.parametrize(("before", "after"), [(0o640, 0o600), (0o600, 0o600), (0o400, 0o400)])
def test_the_files_mode_is_never_looser_than_0600_once_it_holds_a_token(world, before, after):
    # pinned change (security review of 1 Dec 2026, issue 5): the mode is no longer kept as it was; it ends at `mode & 0o600`
    world.service()
    target = app_file(world.home, "cursor")
    put(target, TWO_SERVERS, mode=before)
    t = world.terminal("connect", "cursor")
    consent(t)
    t.send("")
    assert t.finish() == 0, t.text
    assert stat.S_IMODE(target.stat().st_mode) == after


# ---------------------------------------------------------------- Claude Desktop: its entry, and quitting it first


def test_claude_desktops_entry_runs_the_absolute_npx_the_guide_found_with_a_path_that_starts_at_its_folder(world):
    world.service()
    target = app_file(world.home, "claude-desktop")
    t = world.terminal("connect", "claude-desktop")
    consent_new(t, "claude-desktop")
    t.send("")
    assert t.finish() == 0, t.text
    mine = doc_of(target)["mcpServers"]["intendora"]
    npx = world.bin / "npx"  # the only npx on the guide's PATH: the stub
    assert mine["command"] == str(npx) and npx.is_file(), (
        "the command must be the absolute path of the npx found, never the bare word"
    )
    assert mine["env"]["PATH"] == f"{world.bin}:/usr/bin:/bin", (
        "an app started from the Dock must find node next to that npx"
    )
    assert mine["args"][:2] == ["-y", "mcp-remote@0.16.6"] and "--allow-http" in mine["args"]


def test_claude_desktop_asks_to_quit_it_first_and_the_other_apps_do_not(world):
    # the allowed twin of the quit-first line: Cursor is asked only the plain question
    world.service()
    desktop = world.terminal("connect", "claude-desktop")
    consent_new(desktop, "claude-desktop")
    flat = squash(desktop.text)
    assert 0 <= flat.find(squash(word("W_QUIT_FIRST"))) < flat.find("Go ahead?"), (
        "the quit-first line must come before the question"
    )
    desktop.send("n")
    desktop.finish()
    cursor = world.terminal("connect", "cursor")
    consent_new(cursor, "cursor")
    assert squash(word("W_QUIT_FIRST")) not in squash(cursor.text)
    cursor.send("n")
    cursor.finish()


# ---------------------------------------------------------------- no: nothing is written, the block is printed


@pytest.mark.parametrize("app", FILE_APPS)
def test_no_leaves_the_file_unchanged_prints_the_block_with_the_path_and_says_nothing_was_changed(world, app):
    world.service()
    target = app_file(world.home, app)
    original = put(target, TWO_SERVERS)
    before = tree(world.home)
    t = world.terminal("connect", app)
    consent(t, app)
    t.send("n")
    assert t.finish() == 0, t.text
    assert target.read_bytes() == original
    assert tree(world.home) == before, "something was written although the answer was no"
    declined = word("W_DECLINED", path=str(target), app=APP_LABELS[app])
    assert declined in squash(t.text)
    assert "intendora" in first_json(t.text)["mcpServers"]
    in_order(t.text, declined, word("CHANGED_HEAD"), word("CHANGED_NOTHING", path=str(target)))
    assert word("W_DONE", app=APP_LABELS[app]) not in squash(t.text), "it says Done after a No"


def test_no_on_a_missing_file_creates_nothing(world):
    world.service()
    before = tree(world.home)
    t = world.terminal("connect", "cursor")
    consent_new(t)
    t.send("n")
    assert t.finish() == 0, t.text
    assert tree(world.home) == before
    in_order(t.text, word("CHANGED_HEAD"), word("CHANGED_NOTHING", path=str(app_file(world.home, "cursor"))))


# ---------------------------------------------------------------- a file that is not plain JSON is left alone


def test_a_file_with_comments_is_not_touched_and_the_block_is_printed_instead(world):
    world.service()
    target = app_file(world.home, "cursor")
    target.parent.mkdir(parents=True)
    target.write_text('{\n  // my servers\n  "mcpServers": {}\n}\n')
    before = tree(world.home)
    t = world.terminal("connect", "cursor")
    t.asked(word("W_NOT_JSON", path=str(target), app="Cursor"))
    assert t.finish() == 0, t.text
    assert target.read_text() == '{\n  // my servers\n  "mcpServers": {}\n}\n'
    assert tree(world.home) == before, "a backup or a temporary file was made although nothing was written"
    assert "intendora" in first_json(t.text)["mcpServers"]
    assert "Go ahead?" not in t.text, "it asked although it will not write"


# ---------------------------------------------------------------- Claude Desktop needs Node.js (npx)


def test_without_node_claude_desktop_asks_about_the_public_address_and_no_writes_nothing(tmp_path):
    with guide_world(tmp_path, npx=False, ngrok=False, tailscale=False) as w:
        w.service()
        before = tree(w.home)
        t = w.terminal("connect", "claude-desktop")
        t.asked(word("NEED_NODE"))
        t.send("n")
        t.asked(word("NEED_NODE_NO"))
        t.finish()
        assert tree(w.home) == before, "a file was written although Node.js is missing and the answer was no"


def test_without_node_cursor_and_gemini_are_asked_nothing_about_node(tmp_path):
    # the allowed twin: only Claude Desktop needs npx
    with guide_world(tmp_path, npx=False, ngrok=False, tailscale=False) as w:
        w.service()
        t = w.terminal("connect", "cursor")
        consent_new(t)
        assert word("NEED_NODE") not in squash(t.text)
        t.send("")
        assert t.finish() == 0, t.text
        assert app_file(w.home, "cursor").exists()


# ---------------------------------------------------------------- Windows and WSL: printed, never written


def windows_paths_in(text, appdata, local):
    """Both files are named: the roaming one and the Microsoft Store one (with the folder found, or its pattern)."""
    flat = squash(text)
    roaming = rf"(?:%APPDATA%|{re.escape(appdata)})[\\/]+Claude[\\/]+claude_desktop_config\.json"
    store = rf"(?:%LOCALAPPDATA%|{re.escape(local)})[\\/]+Packages[\\/]+Claude_\S*[\\/]+LocalCache[\\/]+Roaming[\\/]+Claude[\\/]+claude_desktop_config\.json"
    assert re.search(roaming, flat), f"the Claude Desktop file under APPDATA is not named:\n{flat}"
    assert re.search(store, flat), f"the Microsoft Store file is not named:\n{flat}"


def windows_world_env(w):
    local = w.tmp / "localappdata"
    (local / "Packages" / "Claude_pzs8sxrjxfjjc" / "LocalCache" / "Roaming" / "Claude").mkdir(parents=True)
    return {"APPDATA": str(w.tmp / "roaming"), "LOCALAPPDATA": str(local)}


@pytest.mark.parametrize(
    ("platform", "extra", "say"),
    [("win32", {}, "W_WINDOWS_PRINT"), ("linux", {"WSL_DISTRO_NAME": "Ubuntu"}, "W_WSL_PRINT")],
)
def test_on_windows_and_in_wsl_claude_desktop_is_printed_with_cmd_and_both_paths_and_never_written(
    world, platform, extra, say
):
    world.service()
    env = {**windows_world_env(world), **extra}
    before = (tree(world.home), tree(world.project))
    t = world.terminal_as(platform, "connect", "claude-desktop", **env)
    assert t.finish() == 0, t.text
    flat = squash(t.text)
    prefix = squash(word(say).split("{appdata_path}")[0])
    assert prefix in flat, f"{say} was not said"
    windows_paths_in(t.text, env["APPDATA"], env["LOCALAPPDATA"])
    mine = first_json(t.text)["mcpServers"]["intendora"]
    assert (
        mine["command"] == "cmd" and mine["args"][:3] == ["/c", "npx", "-y"] and "mcp-remote@0.16.6" in mine["args"]
    ), mine
    assert "Go ahead?" not in t.text and squash(word("NEED_NODE")) not in flat, "it asked although it will not write"
    assert (tree(world.home), tree(world.project)) == before, "a file was written on a platform where it only prints"
    assert not (world.tmp / "roaming").exists()


def test_on_windows_the_store_path_is_still_named_when_no_store_folder_exists(world):
    # the allowed twin of the folder found: a pattern with `Claude_<id>` is printed
    world.service()
    t = world.terminal_as(
        "win32", "connect", "claude-desktop", APPDATA=str(world.tmp / "roaming"), LOCALAPPDATA=str(world.tmp / "nope")
    )
    assert t.finish() == 0, t.text
    windows_paths_in(t.text, str(world.tmp / "roaming"), str(world.tmp / "nope"))


def test_plain_linux_still_writes_claude_desktops_file_the_allowed_twin_of_wsl(world):
    world.service()
    t = world.terminal_as("linux", "connect", "claude-desktop")
    ask = consent_new(t, "claude-desktop")
    linux_file = world.home / ".config" / "Claude" / "claude_desktop_config.json"
    assert ask.group("path") == str(linux_file)
    t.send("")
    assert t.finish() == 0, t.text
    assert linux_file.is_file()


def test_claude_code_is_unaffected_in_wsl(world):
    port = world.service()
    t = world.terminal_as("linux", "connect", "claude-code", WSL_DISTRO_NAME="Ubuntu")
    t.asked(word("CC_CONSENT"))
    t.send("")
    assert t.finish() == 0, t.text
    add = next(c for c in world.claude_calls() if c[:2] == ["mcp", "add"])
    assert add[7] == f"http://127.0.0.1:{port}/mcp"


# ---------------------------------------------------------------- VS Code: print only


def test_vscode_on_a_terminal_prints_its_block_and_writes_no_file_and_asks_nothing(world):
    port = world.service()
    before_home, before_project = tree(world.home), tree(world.project)
    t = world.terminal("connect", "vscode")
    assert t.finish() == 0, t.text
    assert word("W_VSCODE") in squash(t.text)
    mine = first_json(t.text)["servers"]["intendora"]
    assert mine["type"] == "http" and mine["url"] == f"http://127.0.0.1:{port}/mcp"
    assert mcp_status(port, mine["headers"]["Authorization"].removeprefix("Bearer ")) == 200
    assert "Go ahead?" not in t.text
    assert tree(world.home) == before_home and tree(world.project) == before_project, "VS Code's config is print-only"


# ---------------------------------------------------------------- Claude Code: `claude mcp add`, as an argument list


def expected_add(port, token):
    return [
        "mcp",
        "add",
        "--transport",
        "http",
        "--scope",
        "user",
        "intendora",
        f"http://127.0.0.1:{port}/mcp",
        "--header",
        f"Authorization: Bearer {token}",
    ]


def token_in_add(calls):
    add = next(c for c in calls if c[:2] == ["mcp", "add"])
    return add[-1].removeprefix("Authorization: Bearer ")


def test_claude_code_return_alone_asks_get_then_adds_with_every_word_its_own_argument(world):
    port = world.service()
    t = world.terminal("connect", "claude-code")
    t.asked(word("CC_CONSENT"))
    assert world.claude_calls() == [], "claude was run before the yes"
    t.send("")
    assert t.finish() == 0, t.text
    calls = world.claude_calls()
    assert calls[0] == ["mcp", "get", "intendora"]
    token = token_in_add(calls)
    assert calls[1:] == [expected_add(port, token)], calls
    assert mcp_status(port) == 401 and mcp_status(port, token) == 200
    assert word("CC_REPLACE") not in squash(t.text), "it asked to replace a server that is not there"
    in_order(t.text, word(RESTART_WORD["claude-code"]), word("CHANGED_HEAD"), word("CHANGED_CLAUDE_CODE"))
    token_is_nowhere_it_should_not_be(world, t, token)


def test_claude_code_that_has_the_server_asks_to_replace_and_removes_before_it_adds(world):
    port = world.service()
    world.claude_scenario(get_exit=0)
    t = world.terminal("connect", "claude-code")
    t.asked(word("CC_CONSENT"))
    t.send("")
    t.asked(word("CC_REPLACE"))
    t.send("")
    assert t.finish() == 0, t.text
    calls = world.claude_calls()
    assert [c[:2] for c in calls] == [["mcp", "get"], ["mcp", "remove"], ["mcp", "add"]], calls
    assert calls[1] == ["mcp", "remove", "intendora", "--scope", "user"]
    assert calls[2] == expected_add(port, token_in_add(calls))


@pytest.mark.parametrize("stage", ["consent", "replace"])
def test_claude_code_no_adds_and_removes_nothing(world, stage):
    world.service()
    world.claude_scenario(get_exit=0 if stage == "replace" else 1)
    t = world.terminal("connect", "claude-code")
    t.asked(word("CC_CONSENT"))
    if stage == "replace":
        t.send("")
        t.asked(word("CC_REPLACE"))
    t.send("n")
    t.finish()
    assert [c[:2] for c in world.claude_calls() if c[:2] in (["mcp", "add"], ["mcp", "remove"])] == []
    assert word("CHANGED_CLAUDE_CODE") not in squash(t.text), "it says it changed Claude Code after a No"


def test_claude_code_that_fails_gives_its_first_stderr_line_and_todays_line_to_paste(world):
    port = world.service()
    world.claude_scenario(add_exit=1, add_stderr="boom: no such scope\nsecond line")
    t = world.terminal("connect", "claude-code")
    t.asked(word("CC_CONSENT"))
    t.send("")
    t.finish()
    token = token_in_add(world.claude_calls())
    in_order(t.text, word("CC_FAILED", reason="boom: no such scope"))
    assert re.search(  # the scope the consent named may be in the line to paste (follow-up 4)
        rf'claude mcp add --transport http (?:--scope user )?intendora http://127\.0\.0\.1:{port}/mcp --header "Authorization: Bearer {re.escape(token)}"',
        squash(t.text),
    ), t.text
    assert "second line" not in t.text


def test_without_claude_on_the_path_todays_line_is_printed_and_nothing_is_run(tmp_path):
    with guide_world(tmp_path, claude=False, ngrok=False, tailscale=False) as w:
        port = w.service()
        t = w.terminal("connect", "claude-code")
        assert t.finish() == 0, t.text
        assert re.search(
            rf'claude mcp add --transport http intendora http://127\.0\.0\.1:{port}/mcp --header "Authorization: Bearer \S+"',
            t.text,
        ), t.text
        assert w.claude_calls() == []


# ---------------------------------------------------------------- --yes: the same write with no question, on a terminal and on a pipe


@pytest.mark.parametrize("app", FILE_APPS)
def test_yes_on_a_terminal_writes_with_no_question_and_still_says_what_it_wrote(world, app):
    port = world.service()
    t = world.terminal("connect", app, "--yes")
    assert t.finish() == 0, t.text
    assert "Go ahead?" not in t.text, "--yes still asked"
    target = app_file(world.home, app)
    address, token = entry_of(app, doc_of(target))
    assert address == f"http://127.0.0.1:{port}/mcp" and mcp_status(port, token) == 200
    in_order(
        t.text,
        word("W_DONE", app=APP_LABELS[app]),
        word("CHANGED_HEAD"),
        word("CHANGED_APP_FILE_NEW", path=str(target)),
    )
    token_is_nowhere_it_should_not_be(world, t, token)


def test_yes_on_a_terminal_replaces_an_existing_file_with_its_backup_and_the_other_servers_kept(world):
    world.service()
    target = app_file(world.home, "cursor")
    original = put(target, TWO_SERVERS)
    t = world.terminal("connect", "cursor", "--yes")
    assert t.finish() == 0, t.text
    assert "Go ahead?" not in t.text
    assert (
        doc_of(target)["mcpServers"]["files"] == TWO_SERVERS["mcpServers"]["files"]
        and "intendora" in doc_of(target)["mcpServers"]
    )
    (backup,) = written_file_and_backups(target)
    assert backup.read_bytes() == original
    in_order(t.text, word("CHANGED_HEAD"), word("CHANGED_APP_FILE", path=str(target), backup=str(backup)))


@pytest.mark.parametrize("app", FILE_APPS)
def test_yes_on_a_pipe_writes_the_file_and_without_it_a_pipe_writes_nothing(world, app):
    port = world.service()
    target = app_file(world.home, app)
    before = tree(world.home)
    without = world.plain("connect", app)  # must-refuse beside the allow: today's form, no file
    assert without.returncode == 0, without.stderr
    assert tree(world.home) == before and "Go ahead?" not in without.stdout + without.stderr
    out = world.plain("connect", app, "--yes")
    assert out.returncode == 0, out.stderr
    address, token = entry_of(app, doc_of(target))
    assert address == f"http://127.0.0.1:{port}/mcp" and mcp_status(port, token) == 200
    assert word("W_DONE", app=APP_LABELS[app]) in squash(out.stdout + out.stderr)
    assert word("CHANGED_APP_FILE_NEW", path=str(target)) in squash(out.stdout + out.stderr)
    assert token not in out.stderr


def test_yes_runs_claude_code_with_no_question_and_answers_the_replace_question_too(world):
    port = world.service()
    world.claude_scenario(get_exit=0)
    out = world.plain("connect", "claude-code", "--yes")
    assert out.returncode == 0, out.stderr
    calls = world.claude_calls()
    assert [c[:2] for c in calls] == [["mcp", "get"], ["mcp", "remove"], ["mcp", "add"]], calls
    assert calls[2] == expected_add(port, token_in_add(calls))
    assert word("CC_CONSENT") not in squash(out.stdout + out.stderr) and word("CC_REPLACE") not in squash(
        out.stdout + out.stderr
    )


def test_yes_on_a_terminal_runs_claude_code_with_no_question(world):
    world.service()
    t = world.terminal("connect", "claude-code", "--yes")
    assert t.finish() == 0, t.text
    assert word("CC_CONSENT") not in squash(t.text)
    assert [c[:2] for c in world.claude_calls()] == [["mcp", "get"], ["mcp", "add"]]


# ---------------------------------------------------------------- the token goes nowhere it should not


@pytest.mark.parametrize("app", ["claude-desktop", "cursor"])
def test_the_token_is_only_in_the_apps_file_never_on_stderr_or_in_intendoras_folder(world, app):
    world.service()
    t = world.terminal("connect", app)
    t.send("")  # typed ahead: the consent line reads it
    t.asked(word("W_DONE", app=APP_LABELS[app]))
    assert t.finish() == 0, t.text
    _, token = entry_of(app, doc_of(app_file(world.home, app)))
    token_is_nowhere_it_should_not_be(world, t, token)
    assert files_holding(world.home, token) == [str(app_file(world.home, app))]


# ---------------------------------------------------------------- without a terminal nothing changes


@pytest.mark.parametrize("app", FILE_APPS)
def test_without_a_terminal_the_form_is_printed_and_no_file_is_written(world, app):
    world.service()
    before = tree(world.home)
    out = world.plain("connect", app)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout)["mcpServers"]["intendora"]
    assert "Go ahead?" not in out.stdout + out.stderr
    assert tree(world.home) == before
    _, token = entry_of(app, json.loads(out.stdout))
    assert token not in out.stderr


def test_the_block_printed_without_a_terminal_for_claude_desktop_carries_the_absolute_npx_and_the_path(world):
    # so a person who merges it by hand gets a working entry too
    world.service()
    mine = json.loads(world.plain("connect", "claude-desktop").stdout)["mcpServers"]["intendora"]
    assert mine["command"] == str(world.bin / "npx")
    assert mine["env"]["PATH"] == f"{world.bin}:/usr/bin:/bin"  # beside AUTH_HEADER (follow-up 3)
