"""One command runs everything: `intendora` / `intendora start` / `start --demo` / `connect claude-code`.

Each check runs the real command in a child process with INTENDORA_HOME in a temporary folder.
The browser is stood in for by the BROWSER variable (Python's webbrowser module honours it): a small script that
writes the address it was given to a file.
"""

import os
import pathlib
import re
import socket
import stat

import httpx2 as httpx
import pytest
from support_onecmd import Running, free_port, mcp_status, run

CLAUDE_LINE = re.compile(
    r'^claude mcp add --transport http intendora http://127\.0\.0\.1:(\d+)/mcp --header "Authorization: Bearer (\S+)"$'
)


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


def test_no_subcommand_starts_intendora_in_home_store(tmp_path, started):
    r = started(tmp_path, "--no-browser")
    port = r.wait_for_page()
    health = httpx.get(f"http://127.0.0.1:{port}/api/health").json()
    assert health["ok"] is True and health["store"] == "store"
    assert (tmp_path / "store").exists()
    assert r.interrupt() == 0


def test_start_is_the_same_as_no_subcommand(tmp_path, started):
    r = started(tmp_path, "start", "--no-browser")
    port = r.wait_for_page()
    assert httpx.get(f"http://127.0.0.1:{port}/api/health").json()["store"] == "store"
    assert r.interrupt() == 0


def test_a_command_that_needs_arguments_is_still_refused_without_them(tmp_path):
    # must-allow twin: the default command does not swallow the others
    assert run(tmp_path, "check").returncode == 2
    ok = run(tmp_path, "check", str(pathlib.Path(__file__).parent.parent / "fixtures" / "ohtani-grid.json"))
    assert ok.returncode == 0


def test_the_first_run_says_the_store_is_new_and_empty_and_the_second_reuses_it(tmp_path, started):
    first = started(tmp_path, "start", "--no-browser")
    first.wait_for_page()
    assert any(re.search(r"\bnew\b", ln, re.I) and re.search(r"\bempty\b", ln, re.I) for ln in first.lines), first.text
    assert first.interrupt() == 0
    made = run(tmp_path, "connect", "claude-code")
    token = CLAUDE_LINE.match(made.stdout.strip()).group(2)
    inode = (tmp_path / "store").stat().st_ino

    second = started(tmp_path, "start", "--no-browser")
    port = second.wait_for_page()
    assert not any(re.search(r"\bnew\b", ln, re.I) and re.search(r"\bempty\b", ln, re.I) for ln in second.lines)
    assert (tmp_path / "store").stat().st_ino == inode  # not recreated
    assert mcp_status(port, token) != 401  # what the first run made is still there
    assert second.interrupt() == 0


def test_it_prints_the_page_address_and_how_to_connect_an_ai(tmp_path, started):
    r = started(tmp_path, "--no-browser")
    port = r.wait_for_page()
    assert f"http://127.0.0.1:{port}/" in r.text
    assert "intendora connect claude-code" in r.text
    assert f"http://127.0.0.1:{port}/mcp" in r.text
    r.interrupt()


def test_the_default_port_is_8771(tmp_path):
    out = run(tmp_path, "start", "--help").stdout
    assert "8771" in out and "--no-browser" in out and "--demo" in out


def test_a_taken_port_moves_to_the_next_free_one_and_says_which(tmp_path, started):
    taken = free_port()
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", taken))
        s.listen()
        r = started(tmp_path, "start", "--no-browser", "--port", str(taken))
        port = r.wait_for_page()
        assert port != taken and port > taken
        assert f"http://127.0.0.1:{port}/" in r.text
        assert str(taken) in r.text  # it says the first one was busy
        r.interrupt()


def test_a_free_port_is_used_as_asked(tmp_path, started):
    # must-allow twin of the taken-port case
    want = free_port()
    r = started(tmp_path, "start", "--no-browser", "--port", str(want))
    assert r.wait_for_page() == want
    r.interrupt()


def _fake_browser(tmp_path):
    seen = tmp_path / "browser-saw.txt"
    script = tmp_path / "fake-browser.sh"
    script.write_text(f'#!/bin/sh\necho "$1" >> "{seen}"\n')
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return script, seen


def test_it_opens_the_browser_once_on_the_page_address(tmp_path, started):
    script, seen = _fake_browser(tmp_path)
    home = tmp_path / "home"
    r = started(home, "start", BROWSER=f"{script} %s")
    port = r.wait_for_page()
    for _ in range(50):
        if seen.exists() and seen.read_text().strip():
            break
        __import__("time").sleep(0.1)
    assert seen.read_text().split() == [f"http://127.0.0.1:{port}/"]
    r.interrupt()


def test_no_browser_opens_nothing(tmp_path, started):
    script, seen = _fake_browser(tmp_path)
    r = started(tmp_path / "home", "start", "--no-browser", BROWSER=f"{script} %s")
    r.wait_for_page()
    __import__("time").sleep(1)
    assert not seen.exists()
    r.interrupt()


def test_the_connector_refuses_a_call_without_a_key_while_the_service_runs(tmp_path, started):
    r = started(tmp_path, "--no-browser")
    port = r.wait_for_page()
    assert mcp_status(port) == 401
    r.interrupt()


def test_ctrl_c_stops_it_with_exit_0(tmp_path, started):
    r = started(tmp_path, "--no-browser")
    r.wait_for_page()
    assert r.interrupt() == 0


def test_demo_serves_the_demo_chart_from_its_own_store_and_leaves_the_persons_alone(tmp_path, started):
    r = started(tmp_path, "start", "--demo", "--no-browser")
    port = r.wait_for_page()
    assert httpx.get(f"http://127.0.0.1:{port}/api/health").json()["store"] == "demo-store"
    assert (tmp_path / "demo-store").exists()
    assert not (tmp_path / "store").exists()  # the person's own store is untouched
    assert r.interrupt() == 0


def test_without_demo_there_is_no_demo_store(tmp_path, started):
    # must-allow twin
    r = started(tmp_path, "start", "--no-browser")
    r.wait_for_page()
    assert (tmp_path / "store").exists() and not (tmp_path / "demo-store").exists()
    r.interrupt()


def test_connect_claude_code_prints_exactly_one_line_to_paste_and_the_token_works(tmp_path, started):
    out = run(tmp_path, "connect", "claude-code")
    assert out.returncode == 0, out.stderr
    lines = out.stdout.strip().splitlines()
    assert len(lines) == 1, out.stdout
    m = CLAUDE_LINE.match(lines[0])
    assert m, lines[0]
    assert m.group(1) == "8771"
    token = m.group(2)
    assert (tmp_path / "store").exists()

    r = started(tmp_path, "start", "--no-browser", "--port", str(free_port()))
    port = r.wait_for_page()
    assert mcp_status(port) == 401  # must-refuse beside the allow
    assert mcp_status(port, token) != 401
    assert mcp_status(port, token + "x") == 401
    r.interrupt()


def test_connect_claude_code_port_overrides_the_port_in_the_line(tmp_path):
    out = run(tmp_path, "connect", "claude-code", "--port", "9123")
    m = CLAUDE_LINE.match(out.stdout.strip())
    assert m and m.group(1) == "9123", out.stdout + out.stderr


def test_the_token_is_never_written_to_a_file(tmp_path):
    out = run(tmp_path, "connect", "claude-code")
    token = CLAUDE_LINE.match(out.stdout.strip()).group(2)
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert token.encode() not in path.read_bytes(), f"the token is in {path}"
    assert token in out.stdout
    assert os.listdir(tmp_path)  # the store exists, so the scan looked at something
