# ruff: noqa: F811
"""`intendora demo` and `intendora start`: each reports the port it holds, and none serves another process's health (the demo half). Written by the tester; the builder never edits tests/.

`intendora demo` (src/intendora/demo.py, slice 8a1) picks its port with the same `cli._first_free_port` as `start` and binds it later in `app.serve`, so it has the same race: a program that takes the port in the gap, or a
second `start` or `demo` launched at the same moment, ends with "Address already in use" after the demo already said `Page: http://127.0.0.1:<port>/`, or with one command answering for another. The observed failure:
`test_one_command_start::test_no_subcommand_starts_intendora_in_home_store` saw the health answer `store == "demo-store"` where it wanted `"store"`, because a demo server had taken start's port.

What these tests pin, with the same seam as `test_start_port_held.py` (its `gap` fixture, which opens a LISTENING socket on the probe's port the instant the probe releases it; a fix that holds the probe's socket from the probe on is simply
never met by it):
  * the port `demo` prints on its `Page:` line answers `/api/health` with 200 and names the demo store (`store == "demo-store"`): the occupier never answers, so only the real service can pass;
  * when another program did take the probed port, `demo` either moves on and says `Port <p> is busy, so Intendora uses port <q>.`, or stops with a clear error: nonzero exit, the message names the port and says it is busy or in use,
    and it never printed a `Page:` line for the port the other program holds. It never serves the other program's answers and never says it holds what it does not;
  * a demo and a `start` launched together, on the same `--port`, both come up on different ports, and each health answer names its own store (`demo-store`, `store`); the same for two demos with a variable folder each.
"""

import pathlib
import re

import httpx2 as httpx
import pytest
from support_onecmd import Running, free_port
from test_start_port_held import CEILING, PAGE, answers, came_up, gap, wanted_or_said  # noqa: F401

CLEAR = re.compile(r"busy|in use", re.IGNORECASE)


@pytest.fixture
def demo_world(monkeypatch, tmp_path):
    """The in-process demo's variable folder and a fixed day, so the copy is the same every run."""
    monkeypatch.setenv("INTENDORA_DEMO_VAR", str(tmp_path / "var"))
    monkeypatch.setenv("INTENDORA_TODAY", "2026-12-07")
    return tmp_path / "var"


def the_service_is_up_or_stopped_clearly(state, taken):
    """`True` when the demo serves; when it stopped, it must have done so clearly, naming the port the other program holds."""
    if state.servers and state.servers[0].started and state.thread.is_alive():
        return True
    said = state.errors.getvalue() + "\n".join(state.lines)
    assert (
        state.outcome.get("code") not in (0, None)
        or state.outcome.get("exit") not in (0, None)
        or "raised" in state.outcome
    ), state.outcome
    assert taken is not None, f"the demo stopped and nobody had taken a port: {state.outcome}\n{said}"
    assert str(taken) in state.errors.getvalue() and CLEAR.search(state.errors.getvalue()), (
        f"the stop is not clear about port {taken}:\n{said}"
    )
    assert f"Page: http://127.0.0.1:{taken}/" not in state.lines, "it said it holds a port that the other program holds"
    return False


# ---------------------------------------------------------------- 1 the demo's own gap
def test_1_the_port_demo_reports_is_the_port_it_holds_even_when_another_program_takes_the_probed_one(gap, demo_world):  # noqa: ARG001
    wanted = free_port()
    gap.begin(port=wanted, command="demo")
    taken = gap.taken_port
    if not the_service_is_up_or_stopped_clearly(gap, taken):
        return
    reported = gap.port_of(PAGE)
    assert reported is not None, gap.lines
    health = answers(reported)  # the occupier listens and never answers
    assert health.status_code == 200 and health.json()["store"] == "demo-store", health.text[:200]
    if taken is not None:
        assert reported != taken, "it reports the port the other program holds"
        assert f"Port {taken} is busy, so Intendora uses port {reported}." in gap.lines, gap.lines
    else:
        wanted_or_said(gap.lines, wanted, reported)


def test_1_twin_with_nobody_in_the_gap_the_wanted_port_is_the_demos(gap, demo_world):  # noqa: ARG001
    wanted = free_port()
    gap.begin(port=wanted, occupy_nth=99, command="demo")
    assert gap.servers and gap.servers[0].started, f"{gap.outcome}\n{gap.errors.getvalue()}"
    reported = gap.port_of(PAGE)
    wanted_or_said(gap.lines, wanted, reported)
    assert answers(reported).json()["store"] == "demo-store"


def test_1_twin_a_port_that_is_busy_before_the_demo_is_skipped_and_said(gap, demo_world):  # noqa: ARG001
    import socket

    held = socket.socket()
    held.bind(("127.0.0.1", 0))
    held.listen(5)
    try:
        busy = held.getsockname()[1]
        gap.begin(port=busy, occupy_nth=99, command="demo")
        assert gap.servers and gap.servers[0].started, f"{gap.outcome}\n{gap.errors.getvalue()}"
        reported = gap.port_of(PAGE)
        assert reported and reported != busy
        assert f"Port {busy} is busy, so Intendora uses port {reported}." in gap.lines
        assert answers(reported).json()["store"] == "demo-store"
    finally:
        held.close()


# ---------------------------------------------------------------- 2 a demo and a start together, each with its own store
@pytest.fixture
def mixed(tmp_path):
    runs = []

    def launch(kinds):
        port = free_port()
        launched = []
        for i, kind in enumerate(kinds):
            home = tmp_path / f"home-{i}"
            home.mkdir()
            if kind == "demo":
                r = Running(
                    home,
                    "demo",
                    "--no-browser",
                    "--port",
                    str(port),
                    INTENDORA_DEMO_VAR=str(tmp_path / f"var-{i}"),
                    INTENDORA_TODAY="2026-12-07",
                )
            else:
                r = Running(home, "start", "--no-browser", "--port", str(port))
            runs.append(r)
            launched.append((kind, r))
        return port, launched

    yield launch
    for r in runs:
        r.kill()


def health_of(r):
    port = came_up(r)
    return port, httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=10).json()


@pytest.mark.parametrize("round_", range(4))
def test_2_a_demo_and_a_start_launched_together_each_get_their_own_port_and_answer_for_their_own_store(mixed, round_):  # noqa: ARG001
    _port, launched = mixed(["start", "demo"])
    answered = [(kind, *health_of(r)) for kind, r in launched]
    ports = [port for _kind, port, _h in answered]
    assert len(set(ports)) == 2, answered
    for kind, port, health in answered:
        assert health["store"] == ("demo-store" if kind == "demo" else "store"), (kind, port, health)
    for _kind, r in launched:
        assert r.interrupt(CEILING) == 0, r.text


@pytest.mark.parametrize("round_", range(3))
def test_2_a_demo_launched_first_does_not_take_the_port_of_the_start_behind_it(
    mixed,
    round_,  # noqa: ARG001
):  # the order of the observed failure
    _port, launched = mixed(["demo", "start"])
    answered = [(kind, *health_of(r)) for kind, r in launched]
    assert len({port for _kind, port, _h in answered}) == 2, answered
    for kind, port, health in answered:
        assert health["store"] == ("demo-store" if kind == "demo" else "store"), (kind, port, health)
    for _kind, r in launched:
        assert r.interrupt(CEILING) == 0, r.text


def test_2_two_demos_and_a_start_together_all_come_up_on_three_ports(mixed):
    _port, launched = mixed(["demo", "start", "demo"])
    answered = [(kind, *health_of(r)) for kind, r in launched]
    assert len({port for _kind, port, _h in answered}) == 3, answered
    assert sorted(h["store"] for _k, _p, h in answered) == ["demo-store", "demo-store", "store"]
    for _kind, r in launched:
        assert r.interrupt(CEILING) == 0, r.text


def test_2_a_demo_alone_is_unchanged(mixed, tmp_path):  # the twin
    wanted, launched = mixed(["demo"])
    ((_kind, r),) = launched
    port, health = health_of(r)
    assert health["store"] == "demo-store"
    wanted_or_said(r.lines, wanted, port)
    assert r.interrupt(CEILING) == 0
    assert pathlib.Path(tmp_path / "var-0" / "demo-store").is_dir()
