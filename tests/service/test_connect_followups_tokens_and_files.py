"""Follow-ups of slice 1, findings 3 to 7 of the review (the slice 1 review).

Every check runs the real command on a pseudo-terminal (or with no terminal) against a real `intendora start`, with the stub folder of
support_guide.py as the whole PATH and a throwaway HOME. Each refusal sits next to the allowed case that shows it is not a refusal of everything.

Contracts chosen where the review leaves a choice (the builder reads them here):
  3  Claude Desktop's entry (written, or printed on a pipe, or printed for Windows) is
         args = [..., "--header", "Authorization:${AUTH_HEADER}"], env = {..., "AUTH_HEADER": "Bearer <token>"}   (env.PATH stays beside it)
     and the token is in no item of `args`. The entries of Cursor, Gemini CLI and VS Code, and `claude mcp add`'s own arguments, keep the header as they are.
     (Windows and WSL: derived, the review gives the reason "spaces in arguments on Windows".)
  4  after a No at CC_CONSENT or CC_REPLACE on a terminal, the screen says a line of the guide's words, then the command to paste, which carries
     `--scope user` (and so does the line printed after CC_FAILED); with no terminal the printed line is today's, byte for byte (no `--scope`).
  5  when an entry is replaced (a file app's own `intendora` entry, or `claude mcp get intendora` answering 0 before the remove), the token that
     entry held answers 401 on /mcp afterwards and the new one 200; a No leaves the old token live and mints no new one. The stub `claude`
     remembers what `mcp add` was given and prints it on `mcp get` (support_guide.CLAUDE_SRC): a real `claude mcp get` lists the headers too (not confirmed).
  6  `connect cursor` inside WSL prints the block and writes nothing (Windows Cursor reads the Windows profile's .cursor/mcp.json), says so
     with the word Windows; Gemini CLI inside WSL still writes (it runs inside WSL).
  7  ngrok's own file that cannot be written (its folder is read-only here): the person is told the new key is used for this run only, the
     tunnel is tried again with the key in its environment, the run goes on (exit 0 at Control-C, never "Cannot use the store"), nothing is kept.
"""

import json
import re

import pytest
from support_connect_followups import ADDRESS_PREFIX, connections, dead_account
from support_guide import (
    NEW_KEY,
    app_file,
    as_platform,
    entry_of,
    first_json,
    guide_world,
    run_plain,
    squash,
    tree,
    word,
)
from support_onecmd import mcp_status
from support_share import files_holding

FILE_APPS = ["claude-desktop", "cursor", "gemini-cli"]
TWO_SERVERS = {"theme": "dark", "mcpServers": {"files": {"command": "uvx", "args": ["files-server"]}}}
HEADER_ITEM = "Authorization:${AUTH_HEADER}"
FIRST_RUN = {"claude-desktop": "W_CONSENT_NEW", "cursor": "W_CONSENT_NEW", "gemini-cli": "W_CONSENT_NEW"}


@pytest.fixture
def world(tmp_path):
    with guide_world(tmp_path) as w:
        yield w


def doc_of(path):
    return json.loads(path.read_text())


def go_ahead(t):
    assert t.read_until(r"Go ahead\?", 25), f"no question:\n{t.text}"


def connect_and_say_yes(world, app, *flags):
    """`connect <app>` on a terminal answered with Return; the token the app's file holds afterwards."""
    t = world.terminal("connect", app, *flags)
    go_ahead(t)
    t.send("")
    assert t.finish() == 0, t.text
    return entry_of(app, doc_of(app_file(world.home, app)))[1]


def token_of_last_add(world):
    add = next(c for c in reversed(world.claude_calls()) if c[:2] == ["mcp", "add"])
    return add[add.index("--header") + 1].removeprefix("Authorization: Bearer ")


def windows_env(w):
    local = w.tmp / "localappdata"
    (local / "Packages" / "Claude_pzs8sxrjxfjjc" / "LocalCache" / "Roaming" / "Claude").mkdir(parents=True)
    return {"APPDATA": str(w.tmp / "roaming"), "LOCALAPPDATA": str(local)}


def assert_token_only_in_the_environment(mine, token_from):
    """The entry's args hold the header's name and the variable, never the token; the environment holds `Bearer <token>`."""
    assert "AUTH_HEADER" in mine.get("env", {}), f"the token is not in the entry's environment: {mine}"
    token = mine["env"]["AUTH_HEADER"].removeprefix("Bearer ")
    assert mine["env"]["AUTH_HEADER"] == f"Bearer {token}" and re.fullmatch(r"itd_[\w-]+", token), mine["env"]
    assert mine["args"][mine["args"].index("--header") + 1] == HEADER_ITEM, mine["args"]
    assert not any(token in a for a in mine["args"]), "the token is in an argument: a process listing shows it"
    assert token_from(token)
    return token


# ================================================================ finding 3: Claude Desktop's token is not in a process listing


def test_claude_desktops_written_entry_keeps_the_token_out_of_its_arguments_and_in_its_environment(world):
    port = world.service()
    token = connect_and_say_yes(world, "claude-desktop")
    target = app_file(world.home, "claude-desktop")
    mine = doc_of(target)["mcpServers"]["intendora"]
    assert_token_only_in_the_environment(mine, lambda t: mcp_status(port, t) == 200)
    assert mine["env"]["PATH"] == f"{world.bin}:/usr/bin:/bin", "the PATH an app started from the Dock needs is gone"
    assert mine["args"][:2] == ["-y", "mcp-remote@0.16.6"] and "--allow-http" in mine["args"]
    assert target.read_text().count(token) == 1, "the token must be in the file once, in the environment"
    assert mcp_status(port) == 401 and mcp_status(port, token + "x") == 401


@pytest.mark.parametrize("app", ["cursor", "gemini-cli"])
def test_the_other_apps_keep_their_authorization_header_as_it_was(world, app):
    # the allowed twin: only Claude Desktop's entry moves the token out of its arguments
    port = world.service()
    connect_and_say_yes(world, app)
    mine = doc_of(app_file(world.home, app))["mcpServers"]["intendora"]
    token = mine["headers"]["Authorization"].removeprefix("Bearer ")
    assert mine["headers"]["Authorization"] == f"Bearer {token}" and mcp_status(port, token) == 200
    assert "env" not in mine and "AUTH_HEADER" not in json.dumps(mine)


def test_the_block_printed_without_a_terminal_keeps_the_token_out_of_its_arguments_and_off_stderr(world):
    port = world.service()
    out = world.plain("connect", "claude-desktop")
    assert out.returncode == 0, out.stderr
    mine = json.loads(out.stdout)["mcpServers"]["intendora"]
    token = assert_token_only_in_the_environment(mine, lambda t: mcp_status(port, t) == 200)
    assert mine["env"]["PATH"] == f"{world.bin}:/usr/bin:/bin" and mine["command"] == str(world.bin / "npx")
    assert token not in out.stderr
    assert out.stdout.count(token) == 1


def test_without_node_the_printed_block_still_keeps_the_token_in_the_environment(tmp_path):
    with guide_world(tmp_path, npx=False, ngrok=False, tailscale=False) as w:
        w.service()
        mine = json.loads(w.plain("connect", "claude-desktop").stdout)["mcpServers"]["intendora"]
        assert mine["command"] == "npx"
        assert "AUTH_HEADER" in mine.get("env", {}), f"the token is not in the entry's environment: {mine}"
        token = mine["env"]["AUTH_HEADER"].removeprefix("Bearer ")
        assert mine["env"] == {"AUTH_HEADER": f"Bearer {token}"} and HEADER_ITEM in mine["args"]
        assert not any(token in a for a in mine["args"])


@pytest.mark.parametrize(("platform", "extra"), [("win32", {}), ("linux", {"WSL_DISTRO_NAME": "Ubuntu"})])
def test_the_block_printed_for_windows_and_wsl_keeps_the_token_out_of_its_arguments(world, platform, extra):
    port = world.service()
    t = world.terminal_as(platform, "connect", "claude-desktop", **windows_env(world), **extra)
    assert t.finish() == 0, t.text
    mine = first_json(t.text)["mcpServers"]["intendora"]
    assert mine["command"] == "cmd" and mine["args"][:3] == ["/c", "npx", "-y"], mine
    token = assert_token_only_in_the_environment(mine, lambda tok: mcp_status(port, tok) == 200)
    assert t.text.count(token) == 1


def test_claude_codes_own_command_keeps_the_header_in_its_arguments(world):
    # the allowed twin of the rule: `claude mcp add` is about three seconds of exposure and stays as it is
    port = world.service()
    t = world.terminal("connect", "claude-code")
    t.asked(word("CC_CONSENT"))
    t.send("")
    assert t.finish() == 0, t.text
    token = token_of_last_add(world)
    assert mcp_status(port, token) == 200


# ================================================================ finding 4: a No to Claude Code says what to do, and keeps its scope

STAMP_WORDS = ("CC_CONSENT", "CC_REPLACE")


def guide_constants():
    import importlib

    module = importlib.import_module("intendora.guide_words")
    return {n: v for n, v in vars(module).items() if n.isupper() and isinstance(v, str)}


def pattern_of(value):
    """A pattern for a constant with its {placeholders} filled by anything."""
    pieces = re.split(r"\{[a-z_]+\}", squash(value))
    return r".+?".join(re.escape(p) for p in pieces)


def the_guides_line_stands_before_the_command(text, question_words):
    """Between the last question the person answered and the command line there is one of the guide's own lines."""
    flat = squash(text)
    command = flat.index("claude mcp add --transport")
    asked = max(flat.rfind(squash(word(q))) + len(squash(word(q))) for q in question_words if squash(word(q)) in flat)
    between = flat[asked:command]
    others = {n: v for n, v in guide_constants().items() if n not in STAMP_WORDS and len(squash(v)) >= 15}
    found = [n for n, v in others.items() if re.search(pattern_of(v), between)]
    assert found, f"no line of the guide's words between the question and the command; between them:\n{between!r}"
    return found


def command_line(text):
    flat = squash(text)
    return re.search(r'claude mcp add --transport http .*?Authorization: Bearer \S+"', flat).group(0)


@pytest.mark.parametrize("stage", ["consent", "replace"])
def test_a_no_to_claude_code_says_a_line_of_the_guides_words_then_a_command_with_the_scope_the_question_named(
    world, stage
):
    world.service()
    world.claude_scenario(get_exit=0 if stage == "replace" else 1)
    t = world.terminal("connect", "claude-code")
    t.asked(word("CC_CONSENT"))
    if stage == "replace":
        t.send("")
        t.asked(word("CC_REPLACE"))
    t.send("n")
    assert t.finish() == 0, t.text
    the_guides_line_stands_before_the_command(t.text, STAMP_WORDS)
    assert " --scope user " in command_line(t.text) + " ", (
        f"the command contradicts `for every folder`: {command_line(t.text)}"
    )
    assert [c[:2] for c in world.claude_calls() if c[:2] in (["mcp", "add"], ["mcp", "remove"])] == []
    assert word("W_DONE", app="Claude Code") not in squash(t.text)


def test_the_line_printed_after_a_failed_add_also_carries_the_scope(world):
    world.service()
    world.claude_scenario(add_exit=1, add_stderr="boom: no such scope")
    t = world.terminal("connect", "claude-code")
    t.asked(word("CC_CONSENT"))
    t.send("")
    assert t.finish() == 1, t.text
    assert squash(word("CC_FAILED", reason="boom: no such scope")) in squash(t.text)
    assert " --scope user " in command_line(t.text) + " "


def test_without_a_terminal_the_printed_line_is_todays_line_byte_for_byte(world):
    # the allowed twin: a script that reads this line gets the line it always got
    port = world.service()
    out = world.plain("connect", "claude-code")
    assert out.returncode == 0, out.stderr
    assert re.fullmatch(
        rf'claude mcp add --transport http intendora http://127\.0\.0\.1:{port}/mcp --header "Authorization: Bearer itd_[\w-]+"\n',
        out.stdout,
    ), repr(out.stdout)
    assert "--scope" not in out.stdout and "itd_" not in out.stderr


# ================================================================ finding 5: a replaced connection's token stops working


@pytest.mark.parametrize("app", FILE_APPS)
def test_a_replaced_entrys_token_answers_401_and_the_new_one_200(world, app):
    port = world.service()
    old = connect_and_say_yes(world, app)
    assert mcp_status(port, old) == 200
    new = connect_and_say_yes(world, app)
    assert new != old
    assert mcp_status(port, old) == 401, "the replaced entry's token is still live (it may sit in a backup file)"
    assert mcp_status(port, new) == 200
    assert mcp_status(port, new + "x") == 401


def test_replacing_with_yes_on_a_pipe_revokes_the_old_token_too(world):
    port = world.service()
    old = connect_and_say_yes(world, "cursor")
    out = world.plain("connect", "cursor", "--yes")
    assert out.returncode == 0, out.stderr
    new = entry_of("cursor", doc_of(app_file(world.home, "cursor")))[1]
    assert mcp_status(port, old) == 401 and mcp_status(port, new) == 200


def test_connecting_a_second_app_does_not_revoke_the_first_apps_token(world):
    # the allowed twin: only the entry that is replaced loses its token
    port = world.service()
    cursor = connect_and_say_yes(world, "cursor")
    gemini = connect_and_say_yes(world, "gemini-cli")
    assert mcp_status(port, cursor) == 200 and mcp_status(port, gemini) == 200


@pytest.mark.parametrize("app", FILE_APPS)
def test_a_no_to_the_replace_keeps_the_old_token_live_and_makes_no_new_one(world, app):
    port = world.service()
    old = connect_and_say_yes(world, app)
    target = app_file(world.home, app)
    before = target.read_bytes()
    t = world.terminal("connect", app)
    go_ahead(t)
    t.send("n")
    assert t.finish() == 0, t.text
    assert target.read_bytes() == before
    assert mcp_status(port, old) == 200, "a No revoked the token of the entry that is still there"
    assert len(connections(port)) == 1, "a token was made for a connection nobody agreed to"


def test_claude_code_replaced_has_its_old_token_revoked_and_a_no_keeps_it(world):
    port = world.service()
    t = world.terminal("connect", "claude-code")
    t.asked(word("CC_CONSENT"))
    t.send("")
    assert t.finish() == 0, t.text
    old = token_of_last_add(world)
    assert mcp_status(port, old) == 200
    world.claude_scenario(get_exit=0)
    no = world.terminal("connect", "claude-code")
    no.asked(word("CC_CONSENT"))
    no.send("")
    no.asked(word("CC_REPLACE"))
    no.send("n")
    assert no.finish() == 0, no.text
    assert mcp_status(port, old) == 200 and len(connections(port)) == 1, (
        "a No changed the connection that is still there"
    )
    yes = world.terminal("connect", "claude-code")
    yes.asked(word("CC_CONSENT"))
    yes.send("")
    yes.asked(word("CC_REPLACE"))
    yes.send("")
    assert yes.finish() == 0, yes.text
    new = token_of_last_add(world)
    assert new != old and mcp_status(port, new) == 200
    assert mcp_status(port, old) == 401, "the token of the server Claude Code no longer has is still live"


# ================================================================ finding 6: Cursor inside WSL is not written


def test_cursor_in_wsl_prints_its_block_and_writes_nothing_and_says_why(world):
    port = world.service()
    before = (tree(world.home), tree(world.project))
    t = world.terminal_as("linux", "connect", "cursor", WSL_DISTRO_NAME="Ubuntu")
    assert t.finish() == 0, t.text
    assert "Go ahead?" not in t.text, "it asked to write a file that Windows' Cursor never reads"
    assert (tree(world.home), tree(world.project)) == before
    mine = first_json(t.text)["mcpServers"]["intendora"]
    assert mine["url"] == f"http://127.0.0.1:{port}/mcp"
    assert mcp_status(port, mine["headers"]["Authorization"].removeprefix("Bearer ")) == 200
    assert "Windows" in squash(t.text), "it does not say why nothing was written"
    assert word("W_DONE", app="Cursor") not in squash(t.text)


def test_cursor_in_wsl_with_yes_on_a_pipe_still_writes_nothing(world):
    world.service()
    before = tree(world.home)
    out = run_plain(
        world.env(WSL_DISTRO_NAME="Ubuntu"), argv=as_platform("linux", "connect", "cursor", "--yes"), cwd=world.project
    )
    assert out.returncode == 0, out.stderr
    assert "intendora" in json.loads(out.stdout)["mcpServers"] and tree(world.home) == before
    assert "Windows" in squash(out.stderr)


def test_gemini_cli_in_wsl_still_writes_its_file_and_cursor_on_plain_linux_does_too(world):
    # the allowed twins: Gemini CLI runs inside WSL, and plain Linux's Cursor reads this home
    world.service()
    gemini = world.terminal_as("linux", "connect", "gemini-cli", WSL_DISTRO_NAME="Ubuntu")
    go_ahead(gemini)
    gemini.send("")
    assert gemini.finish() == 0, gemini.text
    assert app_file(world.home, "gemini-cli").is_file()
    cursor = world.terminal_as("linux", "connect", "cursor")
    go_ahead(cursor)
    cursor.send("")
    assert cursor.finish() == 0, cursor.text
    assert app_file(world.home, "cursor").is_file()


# ================================================================ finding 7: ngrok's own file cannot be written


@pytest.mark.parametrize("writable", [True, False])
def test_ngroks_own_file_that_cannot_be_written_means_the_key_is_used_for_this_run_only(world, writable):
    path = dead_account(world, mode=0o400)
    original = path.read_bytes()
    t = world.terminal("connect", "chatgpt")
    try:
        if not writable:
            path.parent.chmod(0o500)  # nothing can be made or replaced in ngrok's folder
        t.asked(word("K1"))
        t.asked(word("K3"))
        assert t.wait_for_echo_off()
        t.send(NEW_KEY)
        assert t.read_until(r"Go ahead\?", 25), t.text
        t.send("")
        assert t.read_until(rf"Cannot use the store|{ADDRESS_PREFIX}", 25), t.text
        t.asked(ADDRESS_PREFIX)  # a failed write is not a reason to stop the run
        if not writable:
            assert t.read_until(r"for this run only", 25), (
                f"the person is not told the key is for this run only:\n{t.text}"
            )
        flat = squash(t.text)
        assert "Cannot use the store" not in flat, f"the failed write was reported as a store problem:\n{t.text}"
        second = ngrok_http_calls_of(world)[1]
        assert second["env"]["NGROK_AUTHTOKEN"] == NEW_KEY, (
            "the tunnel was not tried again with the key in its environment"
        )
        if writable:
            assert NEW_KEY in path.read_text() and "this run only" not in flat
        else:
            assert path.read_bytes() == original
        assert files_holding(world.data, NEW_KEY) == []
        assert t.interrupt() == 0
    finally:
        path.parent.chmod(0o700)
        if t.proc.poll() is None:
            t.close()


def ngrok_http_calls_of(world):
    return [c for c in world.calls("ngrok") if c["argv"][:1] == ["http"]]
