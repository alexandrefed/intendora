"""`intendora start`: the port it reports is the port it holds. Written by the tester; the builder never edits tests/.

The race: `start` probes ports from `--port` upward (`cli._first_free_port` binds and releases each candidate), reports the first free one, and binds it later, when `serve` starts uvicorn. Another
program can take the port in the gap, and today `start` then dies with "Address already in use" after it already said `Page: http://127.0.0.1:<port>/`. Two `start`s launched together do the same to each other.

What these tests pin (the fix may be either: bind at choose time and keep the socket, or move to the next free port when the real bind fails; both satisfy every test):
  * whatever port `start` prints on its `Page:` line is the port the service answers on, and is what `<home>/service-port` holds (`connect` finds the service there);
  * a port that was busy when the probe let go of it is never reported: either it was held from the probe on (nobody could take it) or `start` says `Port <p> is busy, so Intendora uses port <q>.` for it;
  * the same for the public port of `--public-url`: the port the `Point your tunnel at` line names is the one that answers the connector;
  * two `start`s launched together, on the same `--port`, both come up, on different ports, each answering on the port it reports, and both stop with 0.

The honest seam, in the same process: the gap is the moment the probe's socket is closed. A wrapper of `socket.socket.close` (armed by the test, for the Nth probe socket of this run: an IPv4 stream socket
bound to this machine's loopback, never connected: the probe's; the service's own sockets are closed only when it stops) opens a LISTENING socket on that very port the instant it is released: another program taking the port. It does not name `_first_free_port`, so a fix that
renames or removes the probe is still exercised; a fix that keeps the probe's socket open simply never meets the occupier (its own `bind` of the occupier fails and the test says so). `uvicorn.Server.run` is wrapped to
keep the server so the test can stop it. Everything is hermetic: INTENDORA_HOME and HOME are temporary, `--no-browser`, nothing leaves the machine.
"""

import io
import pathlib
import re
import socket
import sys
import threading
import time

import httpx2 as httpx
import pytest
from support_onecmd import Running, free_port

HOST = "pair.example.org"
URL = f"https://{HOST}"
PAGE = re.compile(r"^Page: http://127\.0\.0\.1:(\d+)/$")
TUNNEL = re.compile(
    r"^Point your tunnel at http://127\.0\.0\.1:(\d+) \(only the connector and its sign-in answer there\)\.$"
)
CEILING = 60


class Gap:
    """Everything the in-process `start` leaves for the test: its output, its exit, its servers and the occupiers."""

    def __init__(self):
        self.output = io.StringIO()
        self.errors = io.StringIO()
        self.servers, self.occupiers, self.outcome = [], [], {}
        self.closes_seen, self.taken_port, self.occupy_nth, self.window = 0, None, 1, (0, 0)

    @property
    def lines(self):
        return self.output.getvalue().splitlines()

    def port_of(self, pattern):
        found = [int(m.group(1)) for line in self.lines if (m := pattern.match(line))]
        return found[0] if found else None


@pytest.fixture
def gap(monkeypatch, tmp_path):  # noqa: C901
    """`gap` is armed with `run(args..., occupy_nth=1, port=P)`: it runs `cli.main(["start", ...])` in a thread with the probe's gap occupied, and waits until the service is up or the thread ended."""
    import uvicorn

    from intendora import cli

    state = Gap()
    real_close = socket.socket.close
    real_run = uvicorn.Server.run

    def close(self):
        port = None
        try:
            if self.family == socket.AF_INET and self.type == socket.SOCK_STREAM and self.fileno() != -1:
                host, number = self.getsockname()
                lo, hi = state.window
                if host == "127.0.0.1" and lo <= number < hi:
                    try:
                        self.getpeername()
                    except OSError:  # never connected: a probe's socket, not a client's
                        port = number
        except OSError:
            port = None
        real_close(self)
        if port is not None:
            state.closes_seen += 1
            if state.closes_seen == state.occupy_nth and state.taken_port is None:
                other = socket.socket()
                try:
                    other.bind(("127.0.0.1", port))
                    other.listen(5)
                    state.occupiers.append(other)
                    state.taken_port = port  # another program has the port now
                except OSError:
                    real_close(other)  # the port was still held by `start` itself: nobody could take it

    def serve(self, *args, **kw):
        state.servers.append(self)
        return real_run(self, *args, **kw)

    monkeypatch.setattr(socket.socket, "close", close)
    monkeypatch.setattr(uvicorn.Server, "run", serve)
    monkeypatch.setenv("INTENDORA_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("BROWSER", raising=False)
    (tmp_path / "home").mkdir()
    state.home = tmp_path / "home"

    def begin(*args, port, occupy_nth=1, command="start"):
        state.window = (port, port + cli.PORT_TRIES + 2)
        state.occupy_nth = occupy_nth

        def target():
            real_stdout, real_stderr = sys.stdout, sys.stderr
            sys.stdout, sys.stderr = state.output, state.errors
            try:
                state.outcome["code"] = cli.main([command, "--no-browser", "--port", str(port), *args])
            except SystemExit as e:
                state.outcome["exit"] = e.code
            except BaseException as e:  # noqa: BLE001
                state.outcome["raised"] = repr(e)
            finally:
                sys.stdout, sys.stderr = real_stdout, real_stderr

        thread = threading.Thread(target=target, daemon=True)
        state.thread = thread
        thread.start()
        end = time.time() + CEILING
        while time.time() < end:
            if state.servers and state.servers[0].started:
                return state
            if not thread.is_alive():
                return state
            time.sleep(0.05)
        return state

    state.begin = begin
    yield state
    for server in state.servers:
        server.should_exit = True
    if getattr(state, "thread", None) is not None:
        state.thread.join(timeout=20)
    for other in state.occupiers:
        real_close(other)


def up(state):
    """The service is serving; says why not, with what it printed, when it is not."""
    assert state.servers and state.servers[0].started and state.thread.is_alive(), (
        f"start did not come up: {state.outcome}\n" + "\n".join(state.lines)
    )


def wanted_or_said(lines, wanted, reported):
    """The port a command reports is the one the test wanted, or the command SAID that one was busy: another program on a loaded machine can take the free port the test found between that
    moment and the command's own look at it (the test cannot prevent that), and moving on with a clear line is what the command must then do. What never passes: a different port, said nothing about."""
    said = [line for line in lines if line.startswith(f"Port {wanted} is busy, so Intendora uses port ")]
    if reported == wanted:
        assert not said, f"it says port {wanted} is busy and then reports it: {said}"
    else:
        assert said, f"it reports {reported} for a wanted {wanted} and says nothing about {wanted}: {lines}"


def answers(port, path="/api/health", **kw):
    return httpx.get(f"http://127.0.0.1:{port}{path}", timeout=10, **kw)


# ---------------------------------------------------------------- 1 the page port
def test_1_the_port_start_reports_is_the_port_it_holds_even_when_another_program_takes_the_probed_one(gap):
    wanted = free_port()
    gap.begin(port=wanted)
    up(gap)
    reported = gap.port_of(PAGE)
    assert reported is not None, gap.lines
    health = answers(reported)  # the occupier listens and never answers: only the real service can say 200
    assert health.status_code == 200 and health.json()["ok"] is True, health.text[:200]
    assert (gap.home / "service-port").read_text().strip() == str(reported), (
        "`connect` would look for the service on another port"
    )
    if gap.taken_port is not None:  # another program did take the probed port: start must have moved and said so
        assert reported != gap.taken_port, "it reports the port the other program holds"
        assert f"Port {gap.taken_port} is busy, so Intendora uses port {reported}." in gap.lines, gap.lines
    else:  # the probe's port was held by start itself from the probe on: nobody could take it
        wanted_or_said(gap.lines, wanted, reported)


def test_1_twin_a_port_that_is_busy_before_start_is_skipped_and_said(gap):
    held = socket.socket()
    held.bind(("127.0.0.1", 0))
    held.listen(5)
    try:
        busy = held.getsockname()[1]
        gap.begin(port=busy, occupy_nth=99)  # the gap stays empty: this is the old, supported case
        up(gap)
        reported = gap.port_of(PAGE)
        assert reported and reported != busy
        assert f"Port {busy} is busy, so Intendora uses port {reported}." in gap.lines
        assert answers(reported).status_code == 200
        assert (gap.home / "service-port").read_text().strip() == str(reported)
    finally:
        held.close()


def test_1_twin_with_nobody_in_the_gap_the_wanted_port_is_the_one_reported(gap):
    wanted = free_port()
    gap.begin(port=wanted, occupy_nth=99)
    up(gap)
    reported = gap.port_of(PAGE)
    wanted_or_said(gap.lines, wanted, reported)
    assert answers(reported).status_code == 200


# ---------------------------------------------------------------- 2 the public port
def test_2_the_public_port_start_names_is_the_one_that_answers_the_connector_even_when_it_was_taken_in_the_gap(gap):
    wanted = free_port()
    gap.begin("--public-url", URL, port=wanted, occupy_nth=2)  # the second probe socket of the run is the public port's
    up(gap)
    page, tunnel = gap.port_of(PAGE), gap.port_of(TUNNEL)
    assert page and tunnel and page != tunnel, gap.lines
    meta = answers(tunnel, "/.well-known/oauth-authorization-server", headers={"Host": HOST})
    assert meta.status_code == 200, meta.text[:200]  # the occupier would never answer
    assert answers(page).status_code == 200
    if gap.taken_port is not None:
        assert tunnel != gap.taken_port, "it points the tunnel at the port the other program holds"


def test_2_twin_the_page_and_the_public_port_are_two_ports_when_nothing_interferes(gap):
    wanted = free_port()
    gap.begin("--public-url", URL, port=wanted, occupy_nth=99)
    up(gap)
    page = gap.port_of(PAGE)
    wanted_or_said(gap.lines, wanted, page)
    assert gap.port_of(TUNNEL) not in (None, page)


# ---------------------------------------------------------------- 3 two starts launched together
@pytest.fixture
def together(tmp_path):
    runs = []

    def launch(n, *args):
        port = free_port()
        homes = []
        for i in range(n):
            home = tmp_path / f"home-{i}"
            home.mkdir()
            homes.append(home)
        for home in homes:  # launched back to back, before either has finished choosing
            runs.append(Running(home, "start", "--no-browser", "--port", str(port), *args))
        return port, homes, runs[-n:]

    yield launch
    for r in runs:
        r.kill()


def came_up(r, timeout=CEILING):
    """The port a `start` says it serves, once something answers there; fails with what it printed when it stops first."""
    end = time.time() + timeout
    while time.time() < end:
        found = [int(m.group(1)) for line in list(r.lines) if (m := PAGE.match(line))]
        if found:
            try:
                if answers(found[0]).status_code == 200:
                    return found[0]
            except httpx.HTTPError:
                pass
        if r.proc.poll() is not None:
            raise AssertionError(f"a start stopped (exit {r.proc.returncode}) before serving:\n{r.text}")
        time.sleep(0.1)
    raise AssertionError(f"a start never answered within {timeout} s:\n{r.text}")


@pytest.mark.parametrize("round_", range(4))
def test_3_two_starts_launched_together_both_come_up_on_different_ports_each_answering_where_it_says(together, round_):  # noqa: ARG001
    port, homes, runs = together(2)  # four rounds: the race is a matter of milliseconds, one pair can win it by luck
    ports = [came_up(r) for r in runs]
    assert len(set(ports)) == 2, ports
    assert port in ports or all(f"Port {port} is busy, so Intendora uses port " in "\n".join(r.lines) for r in runs), (
        "one of them has the wanted port, or both said it was taken"
    )
    for _r, home, reported in zip(runs, homes, ports, strict=True):
        assert (home / "service-port").read_text().strip() == str(reported), (
            "each home's `connect` finds its own service"
        )
    for r in runs:
        assert r.interrupt(CEILING) == 0, r.text


def test_3_three_starts_together_still_all_come_up(together):  # the twin with more pressure on the same gap
    _port, _homes, runs = together(3)
    ports = [came_up(r) for r in runs]
    assert len(set(ports)) == 3, ports
    for r in runs:
        assert r.interrupt(CEILING) == 0, r.text


def test_3_two_starts_with_a_public_url_together_come_up_with_four_different_ports(together):
    _port, _homes, runs = together(2, "--public-url", URL)
    pages = [came_up(r) for r in runs]
    tunnels = []
    for r in runs:
        end = time.time() + CEILING
        while time.time() < end and not any(TUNNEL.match(line) for line in r.lines):
            time.sleep(0.1)
        tunnels.append(int(next(m.group(1) for line in r.lines if (m := TUNNEL.match(line)))))
    assert len({*pages, *tunnels}) == 4, (pages, tunnels)
    for _r, tunnel in zip(runs, tunnels, strict=True):
        assert answers(tunnel, "/.well-known/oauth-authorization-server", headers={"Host": HOST}).status_code == 200
    for r in runs:
        assert r.interrupt(CEILING) == 0, r.text


def test_3_one_start_alone_is_unchanged(tmp_path):  # the twin: the single start still says nothing about busy ports
    home = tmp_path / "solo"
    home.mkdir()
    wanted = free_port()
    r = Running(home, "start", "--no-browser", "--port", str(wanted))
    try:
        port = came_up(r)
        wanted_or_said(r.lines, wanted, port)
        assert (home / "service-port").read_text().strip() == str(port)
        assert r.interrupt(CEILING) == 0
    finally:
        r.kill()
    assert not pathlib.Path(home / "service-port").exists(), "the note is removed when it stops"
