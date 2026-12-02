"""Slice 4a (plan section 1b, "`intendora connect <app> --to <address>`"): the app's config for an Intendora that runs somewhere else.

Run on the person's own computer. Every check runs the real command in a child process (a pipe with `--yes`, or a pseudo-terminal where
the consent is the point), with a throwaway HOME and INTENDORA_HOME and a PATH that is only the stub folder. The address "answers" through
a local stand-in (support_server_routes.Stand) reached by the test-only variable INTENDORA_ADDRESS_CHECK_BASE; the stand-in records what it
was asked. Each refusal sits beside the allowed case that proves it is not a refusal of everything.

Red reasons. Needs slice 1 (`intendora.guide_words`, the consent, the backup, the absolute `npx`). What belongs to slice 4a alone: `connect`
has no `--to` today (argparse refuses the option), so nothing is written, no address is checked, no remote entry exists.

Contracts chosen where the plan is silent (the builder reads them here):
  - `--to` entries: Claude Desktop {"command": <absolute npx>, "args": ["-y", "mcp-remote@0.16.6", "<address>/mcp"], "env": {"PATH": "<npx
    folder>:/usr/bin:/bin"}}; Cursor {"url": "<address>/mcp"}; Gemini CLI {"httpUrl": "<address>/mcp"}; VS Code printed only, as
    {"servers": {"intendora": {"type": "http", "url": "<address>/mcp"}}}; Claude Code `claude mcp add --transport http --scope user
    intendora <address>/mcp`; none of them carries a token, a header or `--allow-http`;
  - an address that is not an https bare host is refused with `_public_base`'s own words (cli.py) and exit 2, before anything is written;
  - exit code 2 and nothing written for TO_NO_ANSWER and TO_NOT_TAILNET, and no consent question is asked first;
  - the probe is one GET of `/.well-known/oauth-protected-resource/mcp`; TO_NOT_TAILNET is decided first, so with no Tailscale here the
    address is not probed at all;
  - `--to` makes no token and no store: INTENDORA_HOME holds at most `connection.json` afterwards (and that file holds no secret).
"""

import json
import os
import re

import pytest
from support_guide import APP_LABELS, app_file, as_platform, first_json, run_plain, squash, tree, word
from support_guide_first_run import consent, put_config, snapshot
from support_server_routes import ADDRESS_SEAM, CHECK_PATH, consent_for, remote, scene, standing
from support_share import TS_NAME, files_holding

ADDR = "https://x.example.org"
MCP = f"{ADDR}/mcp"
BASE = f"https://{TS_NAME}"
TWO_SERVERS = {
    "theme": "dark",
    "mcpServers": {
        "files": {"command": "uvx", "args": ["files-server"]},
        "notes": {"command": "node", "args": ["n.js"]},
    },
}
BAD_WORDS = (
    "The public address is https and a host name, with no path, query or fragment, such as https://name.example.org."
)
STAMPED = re.compile(r"\.before-intendora-\d{8}T\d{6}Z$")


@pytest.fixture
def world(tmp_path):
    with remote(tmp_path, ngrok=False, tailscale=False) as w:
        scene(w)
        yield w


def to(w, stand, app, address=ADDR, *more, **env):
    """`intendora connect <app> --to <address> --yes` with no terminal; the address is answered by `stand`."""
    return w.plain("connect", app, "--to", address, "--yes", *more, **{ADDRESS_SEAM: stand.base, **env})


def said(done):
    return squash(done.stdout + done.stderr)


def only_connection_json_in(w):
    names = {p.name for p in (w.data).rglob("*") if p.is_file()}
    assert names <= {"connection.json"}, f"a token or a store was made: {sorted(names)}"


# ---------------------------------------------------------------- the address: https and a bare host, nothing else


@pytest.mark.parametrize(
    "bad", ["http://x.example.org", "https://x.example.org/path", "https://x.example.org?a=1", "x.example.org"]
)
def test_an_address_that_is_not_https_and_a_bare_host_is_refused_with_the_public_address_words_and_writes_nothing(
    world, bad
):
    with standing(answers=True) as stand:
        before = snapshot(world)
        done = to(world, stand, "cursor", bad)
        assert done.returncode == 2, done.stdout + done.stderr
        assert squash(BAD_WORDS) in said(done)
        assert snapshot(world) == before and not app_file(world.home, "cursor").exists()
        ok = to(world, stand, "cursor")  # the allowed twin: a good address is not refused
        assert ok.returncode == 0, ok.stdout + ok.stderr
        assert app_file(world.home, "cursor").exists()


# ---------------------------------------------------------------- the entries: no token, no header, nothing but the address


def read(path):
    return json.loads(path.read_text())


def test_cursor_gets_a_url_only_entry_keeps_its_other_servers_and_a_backup_and_makes_no_token(world):
    path = app_file(world.home, "cursor")
    original = put_config(path, TWO_SERVERS)
    with standing(answers=True) as stand:
        done = to(world, stand, "cursor")
    assert done.returncode == 0, done.stdout + done.stderr
    doc = read(path)
    assert doc["mcpServers"]["intendora"] == {"url": MCP}
    assert doc["mcpServers"]["files"] == TWO_SERVERS["mcpServers"]["files"] and doc["theme"] == "dark"
    backups = [p for p in path.parent.iterdir() if STAMPED.search(p.name)]
    assert len(backups) == 1 and backups[0].read_bytes() == original
    assert word("W_DONE", app=APP_LABELS["cursor"]) in said(done)
    only_connection_json_in(world)
    assert files_holding(world.home, "Bearer") == [] and "Bearer" not in said(done)


def test_gemini_cli_gets_an_http_url_only_entry(world):
    with standing(answers=True) as stand:
        done = to(world, stand, "gemini-cli")
    assert done.returncode == 0, done.stdout + done.stderr
    assert read(app_file(world.home, "gemini-cli"))["mcpServers"]["intendora"] == {"httpUrl": MCP}
    only_connection_json_in(world)


def test_claude_desktop_gets_the_absolute_npx_and_a_path_that_starts_at_its_folder_with_no_token_and_no_allow_http(
    world,
):
    with standing(answers=True) as stand:
        done = to(world, stand, "claude-desktop")
    assert done.returncode == 0, done.stdout + done.stderr
    mine = read(app_file(world.home, "claude-desktop"))["mcpServers"]["intendora"]
    assert set(mine) == {"command", "args", "env"}, mine
    assert os.path.realpath(mine["command"]) == os.path.realpath(world.bin / "npx") and os.path.isabs(mine["command"])
    assert mine["args"] == ["-y", "mcp-remote@0.16.6", MCP], mine["args"]
    first = mine["env"]["PATH"].split(":")[0]
    assert os.path.realpath(first) == os.path.realpath(world.bin) and mine["env"]["PATH"].endswith(":/usr/bin:/bin")
    only_connection_json_in(world)


def test_claude_code_runs_mcp_add_with_http_user_scope_and_no_header_and_says_how_to_authenticate(world):
    with standing(answers=True) as stand:
        done = to(world, stand, "claude-code")
    assert done.returncode == 0, done.stdout + done.stderr
    adds = [c for c in world.claude_calls() if c[:2] == ["mcp", "add"]]
    assert adds == [["mcp", "add", "--transport", "http", "--scope", "user", "intendora", MCP]], adds
    assert squash(word("TO_CLAUDE_CODE_AUTH")) in said(done)
    assert "Authorization" not in said(done) and "--header" not in " ".join(adds[0])
    only_connection_json_in(world)


def test_without_claude_on_the_path_the_line_is_printed_and_nothing_is_run(tmp_path):
    with remote(tmp_path, claude=False, ngrok=False, tailscale=False) as w, standing(answers=True) as stand:
        scene(w)
        done = to(w, stand, "claude-code")
        assert done.returncode == 0, done.stdout + done.stderr
        assert f"claude mcp add --transport http --scope user intendora {MCP}" in said(done)
        assert w.claude_calls() == []


def test_vscode_is_printed_with_the_servers_block_and_no_file_is_written(world):
    with standing(answers=True) as stand:
        before = (tree(world.home), tree(world.project))
        done = to(world, stand, "vscode")
        assert done.returncode == 0, done.stdout + done.stderr
        assert first_json(done.stdout + done.stderr) == {"servers": {"intendora": {"type": "http", "url": MCP}}}
        assert (tree(world.home), tree(world.project)) == before


def test_on_windows_claude_desktop_is_printed_with_cmd_and_never_written(world):
    env = world.env(APPDATA=str(world.tmp / "roaming"), LOCALAPPDATA=str(world.tmp / "local"))
    with standing(answers=True) as stand:
        env[ADDRESS_SEAM] = stand.base
        before = tree(world.home)
        done = run_plain(env, argv=as_platform("win32", "connect", "claude-desktop", "--to", ADDR, "--yes"))
        assert done.returncode == 0, done.stdout + done.stderr
        mine = first_json(done.stdout + done.stderr)["mcpServers"]["intendora"]
        assert mine["command"] == "cmd" and mine["args"][:3] == ["/c", "npx", "-y"] and MCP in mine["args"], mine
        assert tree(world.home) == before and not (world.tmp / "roaming").exists()


def test_claude_desktop_without_node_says_need_node_no_and_writes_nothing(tmp_path):
    with remote(tmp_path, npx=False, ngrok=False, tailscale=False) as w, standing(answers=True) as stand:
        scene(w)
        before = snapshot(w)
        done = to(w, stand, "claude-desktop")
        assert squash(word("NEED_NODE_NO")) in said(done), done.stdout + done.stderr
        assert snapshot(w) == before
        ok = to(w, stand, "cursor")  # the allowed twin: only Claude Desktop needs Node.js
        assert ok.returncode == 0 and squash(word("NEED_NODE_NO")) not in said(ok)


# ---------------------------------------------------------------- the consent is asked first and nothing is written before the yes


def test_on_a_terminal_claude_desktop_asks_to_quit_then_names_the_file_and_the_backup_and_writes_only_after_the_yes(
    world,
):
    path = app_file(world.home, "claude-desktop")
    original = put_config(path, TWO_SERVERS)
    with standing(answers=True) as stand:
        no = world.terminal("connect", "claude-desktop", "--to", ADDR, **{ADDRESS_SEAM: stand.base})
        no.asked(word("W_QUIT_FIRST"))
        named, backup = consent_for(no, existing=True)
        assert os.path.realpath(named) == os.path.realpath(path) and STAMPED.search(backup)
        assert path.read_bytes() == original, "written before the answer"
        no.send("n")
        no.finish()
        assert path.read_bytes() == original and not any(STAMPED.search(p.name) for p in path.parent.iterdir())
        yes = world.terminal("connect", "claude-desktop", "--to", ADDR, **{ADDRESS_SEAM: stand.base})
        consent_for(yes, existing=True)
        yes.send("")
        assert yes.finish() == 0, yes.text
        assert read(path)["mcpServers"]["intendora"]["args"][-1] == MCP
        assert read(path)["mcpServers"]["files"] == TWO_SERVERS["mcpServers"]["files"]


# ---------------------------------------------------------------- the checks made from this computer, before any question


def test_an_address_that_does_not_answer_is_said_with_exit_2_no_consent_and_no_file_and_the_allowed_twin_answers(world):
    with standing(answers=False) as stand:
        before = snapshot(world)
        t = world.terminal("connect", "cursor", "--to", ADDR, **{ADDRESS_SEAM: stand.base})
        t.asked(word("TO_NO_ANSWER", address=ADDR))
        assert t.finish() == 2, t.text
        assert "Go ahead?" not in t.text, "the consent was asked about an address that does not answer"
        assert snapshot(world) == before
        assert set(stand.hits) == {CHECK_PATH}, "the well-known path was not what was asked"
        stand.answers = True
        ok = world.terminal("connect", "cursor", "--to", ADDR, **{ADDRESS_SEAM: stand.base})
        consent(ok, "cursor", existing=False)
        ok.send("")
        assert ok.finish() == 0, ok.text
        assert squash(word("TO_NO_ANSWER", address=ADDR)) not in squash(ok.text)


def test_an_address_that_cannot_be_reached_at_all_is_the_same_refusal_with_no_stand_in_in_the_way(world):
    before = snapshot(world)
    done = world.plain("connect", "cursor", "--to", "https://nothing.invalid", "--yes")
    assert done.returncode == 2, done.stdout + done.stderr
    assert squash(word("TO_NO_ANSWER", address="https://nothing.invalid")) in said(done)
    assert snapshot(world) == before


@pytest.mark.parametrize("why", ["absent", "stopped"])
def test_a_tailscale_address_without_tailscale_running_here_is_said_first_and_the_address_is_not_even_asked(
    tmp_path, why
):
    with remote(tmp_path, ngrok=False, tailscale=why != "absent") as w, standing(answers=False) as stand:
        scene(w, ts_state="Stopped")
        before = snapshot(w)
        done = to(w, stand, "cursor", BASE)
        assert done.returncode == 2, done.stdout + done.stderr
        flat = said(done)
        assert squash(word("TO_NOT_TAILNET", address=BASE)) in flat
        assert squash(word("TO_NO_ANSWER", address=BASE)) not in flat, (
            "the request's failure was reported instead of its cause"
        )
        assert stand.hits == [], "the address was asked although this computer is not on Tailscale"
        assert snapshot(w) == before


def test_a_tailscale_address_with_tailscale_running_here_goes_on_and_only_reads_tailscale_status(tmp_path):
    with remote(tmp_path, ngrok=False) as w, standing(answers=True) as stand:
        scene(w)
        done = to(w, stand, "cursor", BASE)
        assert done.returncode == 0, done.stdout + done.stderr
        assert read(app_file(w.home, "cursor"))["mcpServers"]["intendora"] == {"url": f"{BASE}/mcp"}
        ran = [c["argv"] for c in w.calls("tailscale") if c["argv"][:1] not in (["status"], ["version"])]
        assert ran == [], f"--to ran Tailscale for more than a read: {ran}"
        plain = to(w, stand, "gemini-cli")  # a public address needs no Tailscale at all
        assert plain.returncode == 0, plain.stdout + plain.stderr
