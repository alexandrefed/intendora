"""`intendora connect claude-code` while `intendora start` is running: it goes through the running service.

The line it prints names the running service's real port (no --port needed), its token works on that service's
connector, it exits 0, and the token goes only to the command's stdout.
"""

import re
import socket

import pytest
from support_onecmd import Running, free_port, mcp_status, run

LINE = re.compile(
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


def test_connect_while_the_service_runs_prints_one_line_with_a_working_token_and_exits_0(tmp_path, started):
    r = started(tmp_path, "start", "--no-browser", "--port", str(free_port()))
    port = r.wait_for_page()
    out = run(tmp_path, "connect", "claude-code")
    assert out.returncode == 0, out.stderr
    lines = out.stdout.strip().splitlines()
    assert len(lines) == 1, out.stdout
    m = LINE.match(lines[0])
    assert m, lines[0]
    assert int(m.group(1)) == port
    token = m.group(2)
    assert mcp_status(port) == 401  # must-refuse beside the allow
    assert mcp_status(port, token + "x") == 401
    assert mcp_status(port, token) != 401
    assert r.interrupt() == 0


def test_the_line_names_the_real_port_when_the_first_choice_was_busy(tmp_path, started):
    taken = free_port()
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", taken))
        s.listen()
        r = started(tmp_path, "start", "--no-browser", "--port", str(taken))
        port = r.wait_for_page()
        assert port != taken
        out = run(tmp_path, "connect", "claude-code")
        m = LINE.match(out.stdout.strip())
        assert m, out.stdout + out.stderr
        assert int(m.group(1)) == port
        assert mcp_status(port, m.group(2)) != 401
        r.interrupt()


def test_two_connects_while_it_runs_give_two_working_tokens(tmp_path, started):
    r = started(tmp_path, "start", "--no-browser", "--port", str(free_port()))
    port = r.wait_for_page()
    tokens = []
    for _ in range(2):
        out = run(tmp_path, "connect", "claude-code")
        assert out.returncode == 0, out.stderr
        tokens.append(LINE.match(out.stdout.strip()).group(2))
    assert tokens[0] != tokens[1]
    assert all(mcp_status(port, t) != 401 for t in tokens)
    r.interrupt()


def test_the_token_goes_only_to_the_commands_stdout(tmp_path, started):
    r = started(tmp_path, "start", "--no-browser", "--port", str(free_port()))
    r.wait_for_page()
    out = run(tmp_path, "connect", "claude-code")
    token = LINE.match(out.stdout.strip()).group(2)
    assert token not in out.stderr
    assert token not in r.text  # the service does not print it either
    r.interrupt()
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert token.encode() not in path.read_bytes(), f"the token is in {path}"


def test_with_no_service_running_connect_still_works_directly_on_the_store(tmp_path):
    # must-allow twin
    out = run(tmp_path, "connect", "claude-code")
    assert out.returncode == 0, out.stderr
    m = LINE.match(out.stdout.strip())
    assert m and m.group(1) == "8771"
    assert (tmp_path / "store").exists()
