"""Three security fixes before release 0.2.0 (security review of 1 Dec 2026, issues 1, 2 and 5).

Every check runs the real command in a child process, with a throwaway HOME and INTENDORA_HOME and a PATH that is only the stub folder
(a stub `npx`; never the real npx, claude, tailscale or ngrok). The Tailscale app binary is pointed at a path that does not exist in this
process and in every child.

1  mcp-remote is pinned. Every Claude Desktop entry Intendora writes or prints names exactly `mcp-remote@0.16.6` (never the bare name, never
   another version): the local entry written to the file, the block printed with no terminal, the Windows and WSL block (`cmd /c npx ...`),
   and slice 4a's `connect claude-desktop --to <address>` entry (written, and printed for Windows). Cursor and Gemini CLI entries do not
   go through npx and stay as they are (the allowed twin of each refusal).
2  The data folder is 0700 (derived: the review says "the data folder made 0700 at start"). After `start` on a fresh INTENDORA_HOME, with
   the process umask 0o022, the folder is 0o700 (also `start --demo`, and `connect` when it makes the folder for a token: the places
   cli.py creates it). An existing folder at 0o755 is tightened to 0o700 at start, the folder only: what is inside keeps its own mode.
   `intendora demo` is not covered: it keeps its demo copy in its own var folder, not the data folder (derived).
3  A token never lands in a readable file (derived: min(mode, 0o600), read as `mode & 0o600`). `connect <app> --yes` rewriting an existing
   app config at 0o644 ends with the file at 0o600; one already at 0o600 stays at 0o600; the dated backup keeps the original's mode when
   it is no looser than 0o600, else is 0o600. No file under HOME that holds the new token is group- or world-readable afterwards.

Red reasons today: the entries carry the bare `mcp-remote` (cli.py:915 and :946); the data folder is made with the default umask (cli.py
:640 and :779); appconfig.write keeps the mode of the file it rewrites (appconfig.py `mode = stat.S_IMODE(...)`) and `shutil.copy2` keeps the
backup's.
"""

import contextlib
import json
import os
import stat
import sys

import pytest
from support_guide import app_file, as_platform, entry_of, first_json, guide_world, run_plain
from support_guide_first_run import put_config
from support_onecmd import free_port
from support_server_routes import ADDRESS_SEAM, remote, scene, standing
from support_share import files_holding

# The version the review pins (2026-12-01-security-review.md, issue 1: the newest mcp-remote older than two weeks, 11 Nov 2026).
MCP_REMOTE_PIN = "0.16.6"
PIN_ARG = f"mcp-remote@{MCP_REMOTE_PIN}"
ADDR = "https://x.example.org"
NO_TAILSCALE_APP = "/nonexistent/intendora-tests/no-tailscale-app"


@pytest.fixture(autouse=True)
def never_the_real_tailscale(monkeypatch):
    monkeypatch.setenv("INTENDORA_TAILSCALE_APP_BINARY", NO_TAILSCALE_APP)


@pytest.fixture
def world(tmp_path):
    with guide_world(tmp_path) as w:
        yield w


@pytest.fixture
def umask_022():
    old = os.umask(0o022)
    try:
        yield
    finally:
        os.umask(old)


def mode_of(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def doc_of(path):
    return json.loads(path.read_text())


def windows_env(w):
    local = w.tmp / "localappdata"
    (local / "Packages" / "Claude_pzs8sxrjxfjjc" / "LocalCache" / "Roaming" / "Claude").mkdir(parents=True)
    return {"APPDATA": str(w.tmp / "roaming"), "LOCALAPPDATA": str(local)}


def assert_pinned(entry):
    """The one npx package of the entry is exactly the pinned one, and the rest of the line is still there."""
    named = [a for a in entry["args"] if a.startswith("mcp-remote")]
    assert named == [PIN_ARG], f"mcp-remote is not pinned to {MCP_REMOTE_PIN}: {entry['args']}"
    assert "-y" in entry["args"] and any(a.endswith("/mcp") for a in entry["args"]), entry["args"]


# ================================================================ 1: mcp-remote pinned


def test_the_claude_desktop_file_intendora_writes_names_the_pinned_mcp_remote(world):
    world.service()
    done = world.plain("connect", "claude-desktop", "--yes")
    assert done.returncode == 0, done.stdout + done.stderr
    mine = doc_of(app_file(world.home, "claude-desktop"))["mcpServers"]["intendora"]
    assert_pinned(mine)
    assert "--allow-http" in mine["args"] and "Authorization:${AUTH_HEADER}" in mine["args"]  # the rest is as it was


def test_the_block_printed_without_a_terminal_names_the_pinned_mcp_remote(world):
    world.service()
    out = world.plain("connect", "claude-desktop")
    assert out.returncode == 0, out.stderr
    assert_pinned(json.loads(out.stdout)["mcpServers"]["intendora"])


@pytest.mark.parametrize(("platform", "extra"), [("win32", {}), ("linux", {"WSL_DISTRO_NAME": "Ubuntu"})])
def test_the_windows_and_wsl_block_with_cmd_names_the_pinned_mcp_remote(world, platform, extra):
    world.service()
    t = world.terminal_as(platform, "connect", "claude-desktop", **windows_env(world), **extra)
    assert t.finish() == 0, t.text
    mine = first_json(t.text)["mcpServers"]["intendora"]
    assert mine["command"] == "cmd" and mine["args"][:3] == ["/c", "npx", "-y"], mine
    assert_pinned(mine)


@pytest.mark.parametrize("app", ["cursor", "gemini-cli"])
def test_the_apps_that_do_not_use_npx_carry_no_mcp_remote_at_all(world, app):
    # the allowed twin: the pin is not put into entries that never ran mcp-remote
    world.service()
    done = world.plain("connect", app, "--yes")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "mcp-remote" not in app_file(world.home, app).read_text()


@pytest.fixture
def to_world(tmp_path):
    with remote(tmp_path, ngrok=False, tailscale=False) as w:
        scene(w)
        yield w


def test_the_remote_entry_written_by_connect_to_names_the_pinned_mcp_remote(to_world):
    with standing(answers=True) as stand:
        done = to_world.plain("connect", "claude-desktop", "--to", ADDR, "--yes", **{ADDRESS_SEAM: stand.base})
    assert done.returncode == 0, done.stdout + done.stderr
    mine = doc_of(app_file(to_world.home, "claude-desktop"))["mcpServers"]["intendora"]
    assert_pinned(mine)
    assert mine["args"][-1] == f"{ADDR}/mcp", mine["args"]


def test_the_remote_block_printed_for_windows_names_the_pinned_mcp_remote(to_world):
    env = to_world.env(APPDATA=str(to_world.tmp / "roaming"), LOCALAPPDATA=str(to_world.tmp / "local"))
    with standing(answers=True) as stand:
        env[ADDRESS_SEAM] = stand.base
        done = run_plain(env, argv=as_platform("win32", "connect", "claude-desktop", "--to", ADDR, "--yes"))
    assert done.returncode == 0, done.stdout + done.stderr
    mine = first_json(done.stdout + done.stderr)["mcpServers"]["intendora"]
    assert mine["command"] == "cmd" and mine["args"][:3] == ["/c", "npx", "-y"], mine
    assert_pinned(mine)


# ================================================================ 2: the data folder is 0700


def start_in(w, folder, *more):
    """A real `intendora start` with `folder` as INTENDORA_HOME; returns the running process (stopped by the world's end)."""
    from support_onecmd import Running

    run = Running(
        folder,
        "start",
        "--no-browser",
        "--port",
        str(free_port()),
        *more,
        HOME=str(w.home),
        PATH=str(w.bin),
        INTENDORA_TAILSCALE_APP_BINARY=NO_TAILSCALE_APP,
    )
    try:
        run.wait_for_page()
    except BaseException:
        run.kill()
        raise
    return run


@contextlib.contextmanager
def started(w, folder, *more):
    run = start_in(w, folder, *more)
    try:
        yield run
    finally:
        run.kill()


@pytest.mark.usefixtures("umask_022")
def test_start_on_a_fresh_data_folder_makes_it_0700_even_with_umask_022(world):
    fresh = world.tmp / "fresh-data"
    assert not fresh.exists()
    with started(world, fresh):
        assert mode_of(fresh) == 0o700, oct(mode_of(fresh))


@pytest.mark.usefixtures("umask_022")
def test_start_demo_on_a_fresh_data_folder_makes_it_0700_even_with_umask_022(world):
    fresh = world.tmp / "fresh-demo-data"
    with started(world, fresh, "--demo"):
        assert mode_of(fresh) == 0o700, oct(mode_of(fresh))


@pytest.mark.usefixtures("umask_022")
def test_connect_that_makes_the_data_folder_for_a_token_makes_it_0700_even_with_umask_022(world):
    fresh = world.tmp / "fresh-connect-data"
    done = world.plain("connect", "cursor", "--yes", INTENDORA_HOME=str(fresh))
    assert done.returncode == 0, done.stdout + done.stderr
    assert fresh.is_dir() and mode_of(fresh) == 0o700, oct(mode_of(fresh))


@pytest.mark.usefixtures("umask_022")
def test_start_tightens_an_existing_0755_data_folder_and_only_that_folder(world):
    folder = world.tmp / "old-data"
    folder.mkdir()
    folder.chmod(0o755)
    keep = folder / "notes-from-before.txt"
    keep.write_text("mine\n")
    keep.chmod(0o644)
    inner = folder / "photos"
    inner.mkdir()
    inner.chmod(0o755)
    with started(world, folder):
        assert mode_of(folder) == 0o700, oct(mode_of(folder))
        assert mode_of(keep) == 0o644 and mode_of(inner) == 0o755, "the tightening must not be recursive"


def test_start_leaves_a_data_folder_that_is_already_0700_at_0700(world):
    # the allowed twin: nothing loosens it, and the page still comes up
    folder = world.tmp / "private-data"
    folder.mkdir()
    folder.chmod(0o700)
    with started(world, folder):
        assert mode_of(folder) == 0o700


# ================================================================ 3: a token never lands in a readable file

TWO_SERVERS = {"theme": "dark", "mcpServers": {"files": {"command": "uvx", "args": ["files-server"]}}}
APPS = ["cursor", "gemini-cli", "claude-desktop"]


def backups_of(path):
    return [p for p in path.parent.iterdir() if ".before-intendora-" in p.name]


def connect_over(world, app, mode):
    """An existing config at `mode`, `connect <app> --yes` against a running service; returns (path, new token)."""
    path = app_file(world.home, app)
    put_config(path, TWO_SERVERS, mode=mode)
    world.service()
    done = world.plain("connect", app, "--yes")
    assert done.returncode == 0, done.stdout + done.stderr
    return path, entry_of(app, doc_of(path))[1]


@pytest.mark.parametrize("app", APPS)
def test_a_config_at_0644_that_gets_a_token_ends_at_0600_and_no_file_holding_it_is_readable_by_others(world, app):
    path, token = connect_over(world, app, 0o644)
    assert mode_of(path) == 0o600, oct(mode_of(path))
    holders = files_holding(world.home, token)
    assert holders, "the token is in no file under HOME: the check looks at nothing"
    for held in holders:
        assert mode_of(held) & 0o077 == 0, f"{held} holds the token and is {oct(mode_of(held))}"
    assert doc_of(path)["mcpServers"]["files"] == TWO_SERVERS["mcpServers"]["files"]  # the rest of the file is kept


@pytest.mark.parametrize("app", APPS)
def test_a_config_already_at_0600_stays_at_0600(world, app):
    path, _ = connect_over(world, app, 0o600)
    assert mode_of(path) == 0o600, oct(mode_of(path))


def test_a_config_at_0400_is_not_loosened(world):
    # derived: min(mode, 0o600) is `mode & 0o600`, so a stricter mode is kept
    path, _ = connect_over(world, "cursor", 0o400)
    assert mode_of(path) == 0o400, oct(mode_of(path))


@pytest.mark.parametrize("original", [0o644, 0o640, 0o666, 0o604])
def test_the_backup_of_a_looser_config_is_0600(world, original):
    path, _ = connect_over(world, "cursor", original)
    backups = backups_of(path)
    assert len(backups) == 1, backups
    assert mode_of(backups[0]) == 0o600, f"original {oct(original)}, backup {oct(mode_of(backups[0]))}"


@pytest.mark.parametrize("original", [0o600, 0o400])
def test_the_backup_of_a_config_no_looser_than_0600_keeps_its_mode(world, original):
    path, _ = connect_over(world, "cursor", original)
    backups = backups_of(path)
    assert len(backups) == 1, backups
    assert mode_of(backups[0]) == original, f"original {oct(original)}, backup {oct(mode_of(backups[0]))}"


def test_a_new_config_file_is_written_at_0600(world):
    # the allowed twin: with no earlier file there is nothing to keep, and the new file is private already
    world.service()
    done = world.plain("connect", "cursor", "--yes")
    assert done.returncode == 0, done.stdout + done.stderr
    assert mode_of(app_file(world.home, "cursor")) == 0o600


# ================================================================ 2b: the service makes the data folder 0700 too (slice 4b)
# In process, with the program that runs `launchctl` and `systemctl` replaced by a stub: nothing real is ever called, and HOME is throwaway.


@pytest.fixture
def service_stubbed(tmp_path, monkeypatch):
    from intendora import service

    calls = []
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(service, "_run", lambda argv: (calls.append(argv), (0, "", ""))[1])
    monkeypatch.setattr(service, "_healthy", lambda *_: True)
    monkeypatch.setattr(sys, "platform", "darwin")
    return service


def install_in(service, folder, monkeypatch):
    monkeypatch.setenv("INTENDORA_HOME", str(folder))
    return service.install("/home/someone/.local/bin/intendora", free_port(), lambda *_: None)


@pytest.mark.usefixtures("umask_022")
def test_installing_the_service_on_a_fresh_data_folder_makes_it_0700_and_its_log_0600(
    tmp_path, monkeypatch, service_stubbed
):
    fresh = tmp_path / "fresh-service-data"
    assert not fresh.exists()
    install_in(service_stubbed, fresh, monkeypatch)
    assert mode_of(fresh) == 0o700, oct(mode_of(fresh))
    assert mode_of(fresh / service_stubbed.LOG_FILE) == 0o600


@pytest.mark.usefixtures("umask_022")
def test_the_private_log_on_a_fresh_data_folder_makes_the_folder_0700_and_the_log_0600(tmp_path, service_stubbed):
    fresh = tmp_path / "fresh-log-data"
    service_stubbed._private_log(fresh)
    assert mode_of(fresh) == 0o700, oct(mode_of(fresh))
    assert mode_of(fresh / service_stubbed.LOG_FILE) == 0o600


@pytest.mark.usefixtures("umask_022")
def test_installing_the_service_on_an_existing_0700_data_folder_leaves_it_0700(tmp_path, monkeypatch, service_stubbed):
    # the allowed twin
    folder = tmp_path / "private-service-data"
    folder.mkdir()
    folder.chmod(0o700)
    install_in(service_stubbed, folder, monkeypatch)
    assert mode_of(folder) == 0o700 and mode_of(folder / service_stubbed.LOG_FILE) == 0o600
