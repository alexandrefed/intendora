"""Slice 2 (plan sections 2 and 5): `connection.json` remembers the first run; the next `intendora` starts with no question; `connect` redoes it.

Every check runs the real command in a child process (a pseudo-terminal where the plan says "on a terminal", a pipe where it says "no
terminal"), with the stubs of support_guide.py as the whole PATH. Each refusal sits next to the allowed case that proves it is not a
refusal of everything. A check that writes a config through `connect` also needs slice 1 ("slice 1 behaviour" in its docstring).

Contracts chosen where the plan is silent (the builder reads them here):
  - REMEMBERED is printed with {apps} = the app's name as the menu spells it and {date} = "1 Dec 2026" for `set_up_on` 2026-12-01;
  - a remembered local start serves on exactly the remembered port and rewrites nothing under HOME;
  - a remembered port held by another program ends with REMEMBERED_PORT_TAKEN and exit 2, with nothing started;
  - a remembered port held by Intendora's own service ends with ALREADY_RUNNING_PLAIN and exit 0;
  - a remembered public route runs the engine with no question and does not print the steps of an app that is in `apps`;
  - a run stopped between the address line and "Connected" leaves the app in `pending`; the next run prints REMEMBERED_PENDING and the
    steps again, and the code line of that run; once "Connected" arrives the app is in `apps` and `pending` is empty;
  - `connection.json` that does not parse is treated as absent, and left byte for byte as it was until the final yes;
  - `intendora connect` with no app on a terminal asks Q_PLACE even with `connection.json`, and its answers replace the file;
    `intendora connect <app>` adds the app to `apps` and keeps the others.
"""

import re

import pytest
from support_guide import APP_LABELS, in_order, squash, template_regex, word
from support_guide_first_run import (
    SET_UP_ON_SAID,
    SOON,
    connection_file,
    consent,
    go,
    guided,
    held,
    interrupt_and_finish,
    own_port,
    page_port,
    put_config,
    read_connection,
    snapshot,
    stop,
    wait_for_connection,
    wait_for_menu,
    write_connection,
)
from support_guide_followups import OLD_CONNECT_LINE
from support_share import CODE_LINE, TS_NAME

BASE = f"https://{TS_NAME}"
ADDRESS = f"Add a connector named Intendora in your AI app with this address: {BASE}/mcp"
CONNECTED = "Connected: ChatGPT (chatgpt.com). Disconnect it any time on the page, under Connected AIs."


@pytest.fixture
def world(tmp_path):
    with guided(tmp_path, ngrok=False, tailscale=False) as w:
        yield w


def steps_in(text, name, url=BASE):
    flat = squash(text)
    return squash(word(name, url=url)) in flat or squash(word(name, url=f"{url}/mcp")) in flat


def remembered_said(t, apps="Cursor"):
    return squash(word("REMEMBERED", apps=apps, date=SET_UP_ON_SAID)) in squash(t.text)


# ---------------------------------------------------------------- the next run asks nothing


def test_a_remembered_local_setup_starts_on_the_remembered_port_asks_nothing_and_rewrites_nothing(world):
    put_config(world.home / ".cursor" / "mcp.json", {"mcpServers": {}})
    port = write_connection(world)["port"]
    before = snapshot(world)
    t = world.terminal()
    assert t.read_until(r"Page: http://127\.0\.0\.1:\d+/", SOON), t.text
    assert page_port(t) == port, "it moved to another port, and the app's config names this one"
    assert remembered_said(t)
    assert squash(word("Q_PLACE")) not in squash(t.text) and t.sent == []
    assert read_connection(world)["port"] == port
    # review finding 1 (strengthened): the second start does not give the first start's instructions again
    t.asked("The connector for AIs listens at")
    t.drain()
    assert OLD_CONNECT_LINE not in t.text
    assert stop(t) == 0
    after = snapshot(world)
    assert {k: v for k, v in after.items() if k.startswith(str(world.home))} == {
        k: v for k, v in before.items() if k.startswith(str(world.home))
    }


def test_a_remembered_port_held_by_another_program_is_said_and_nothing_is_started_and_a_free_one_is_served(world):
    port = write_connection(world)["port"]
    with held(port):
        t = world.terminal()
        assert t.finish() == 2
        assert squash(word("REMEMBERED_PORT_TAKEN", port=port, app="Cursor")) in squash(t.text)
        assert "Page: http" not in t.text
        assert squash(word("Q_PLACE")) not in squash(t.text)
    # allowed twin: the same file with the port free serves on it
    again = world.terminal()
    assert page_port(again) == port
    assert stop(again) == 0


def test_a_remembered_port_held_by_intendoras_own_service_is_said_and_exits_0_without_a_second_service(world):
    running = world.service(own_port())
    write_connection(world, port=running)
    t = world.terminal()
    assert t.finish() == 0
    assert squash(word("ALREADY_RUNNING_PLAIN", port=running)) in squash(t.text)
    assert "Page: http" not in t.text
    assert squash(word("Q_PLACE")) not in squash(t.text)


def test_a_remembered_public_route_runs_the_engine_with_no_question_and_no_steps_for_an_app_that_is_connected(tmp_path):
    with guided(tmp_path, ngrok=False) as w:
        write_connection(w, apps=["chatgpt"], route="public")
        t = w.terminal()
        t.asked(ADDRESS)
        assert squash(word("REMEMBERED", apps="ChatGPT", date=SET_UP_ON_SAID)) in squash(t.text)
        assert t.sent == [] and squash(word("Q_PLACE")) not in squash(t.text)
        assert not steps_in(t.text, "STEPS_CHATGPT"), "the steps were printed again for an app that is connected"
        assert squash(word("REMEMBERED_PENDING", app="ChatGPT")) not in squash(t.text)
        stop(t)


# ---------------------------------------------------------------- an unfinished run is remembered as unfinished


def test_a_run_stopped_before_connected_is_pending_the_next_run_prints_the_steps_again_and_the_third_does_not(tmp_path):
    with guided(tmp_path, gated=True, ngrok=False) as w:
        first = w.terminal()
        go(first, "PLACE_HERE", "APP_CHATGPT")
        first.asked(CODE_LINE)
        wait_for_connection(w, lambda d: d["pending"] == ["chatgpt"])
        stop(first)
        stopped = read_connection(w)
        assert stopped["pending"] == ["chatgpt"] and "chatgpt" not in stopped["apps"], (
            "an unfinished run was remembered as connected"
        )

        second = w.terminal()
        second.asked(word("REMEMBERED_PENDING", app="ChatGPT"))
        said = re.search(template_regex("REMEMBERED", apps=1, date=1), squash(second.text))
        assert said, f"no REMEMBERED line:\n{second.text}"
        assert squash(second.text).find(squash(word("REMEMBERED_PENDING", app="ChatGPT"))) > said.start()
        assert squash(word("Q_PLACE")) not in squash(second.text) and second.sent == []
        second.asked(CODE_LINE)
        assert in_order(second.text, word("REMEMBERED_PENDING", app="ChatGPT"), ADDRESS, CODE_LINE)
        assert steps_in(second.text, "STEPS_CHATGPT")
        assert "chatgpt" not in read_connection(w)["apps"]
        w.open_gate()
        second.asked(CONNECTED)
        done = wait_for_connection(w, lambda d: d["apps"] == ["chatgpt"])
        assert done["pending"] == []
        stop(second)

        kept = connection_file(w).stat()
        third = w.terminal()
        third.asked(ADDRESS)
        third.asked(CONNECTED)
        # review finding 6 (strengthened): nothing new was learned, so nothing is rewritten and no change is listed
        third.drain()
        now = connection_file(w).stat()
        assert (now.st_ino, now.st_mtime_ns) == (kept.st_ino, kept.st_mtime_ns), (
            "connection.json was rewritten for nothing"
        )
        assert squash(word("CHANGED_CONNECTION", path=str(connection_file(w)))) not in squash(third.text)
        assert squash(word("CHANGED_HEAD")) not in squash(third.text)
        assert squash(word("REMEMBERED_PENDING", app="ChatGPT")) not in squash(third.text)
        assert not steps_in(third.text, "STEPS_CHATGPT"), "the steps were printed a third time"
        stop(third)


# ---------------------------------------------------------------- redoing it


def test_connect_with_no_app_on_a_terminal_asks_the_questions_again_and_its_answers_replace_the_file(world):
    write_connection(world, apps=["claude-desktop"])
    t = world.terminal("connect")
    go(t, "PLACE_HERE", "APP_CURSOR")
    consent(t, "cursor", existing=False)
    t.send("")
    page_port(t)
    t.asked(word("NOW_SEND", app="Cursor"))
    assert read_connection(world)["apps"] == ["cursor"], (
        "the answers were added to the old file instead of replacing it"
    )
    assert stop(t) == 0


def test_a_plain_intendora_with_the_same_file_asks_nothing_so_only_connect_redoes_it(world):
    write_connection(world, apps=["claude-desktop"])
    t = world.terminal()
    assert page_port(t) == read_connection(world)["port"]
    assert squash(word("Q_PLACE")) not in squash(t.text)
    assert stop(t) == 0
    redo = world.terminal("connect")
    wait_for_menu(redo, "Q_PLACE")
    assert interrupt_and_finish(redo) == 130


def test_connect_with_an_app_adds_it_to_the_apps_already_connected(world):
    first = world.terminal()
    go(first, "PLACE_HERE", "APP_CLAUDE_DESKTOP")
    consent(first, "claude-desktop", existing=False)
    first.send("")
    first.asked(word("NOW_SEND", app=APP_LABELS["claude-desktop"]))
    assert stop(first) == 0
    assert read_connection(world)["apps"] == ["claude-desktop"]
    second = world.terminal("connect", "cursor")
    consent(second, "cursor", existing=False)
    second.send("")
    assert second.finish() == 0
    assert sorted(read_connection(world)["apps"]) == ["claude-desktop", "cursor"]


# ---------------------------------------------------------------- a file that does not parse


def test_a_connection_file_that_does_not_parse_means_the_guide_runs_and_it_is_left_alone_until_the_last_yes(world):
    connection_file(world).write_text("{not json")
    before = connection_file(world).read_bytes()
    t = world.terminal()
    go(t, "PLACE_HERE", "APP_CURSOR")
    consent(t, "cursor", existing=False)
    assert interrupt_and_finish(t) == 130
    assert connection_file(world).read_bytes() == before, "the broken file was overwritten before the final yes"
    # allowed twin: the same answers with a yes replace it with a file that parses
    full = world.terminal()
    go(full, "PLACE_HERE", "APP_CURSOR")
    consent(full, "cursor", existing=False)
    full.send("")
    page_port(full)
    full.asked(word("NOW_SEND", app="Cursor"))
    assert read_connection(world)["apps"] == ["cursor"]
    assert stop(full) == 0


# ---------------------------------------------------------------- when the guide does not run


def test_without_a_terminal_or_with_an_argument_today_s_start_runs_and_only_a_bare_intendora_on_a_terminal_remembers(
    world,
):
    port = write_connection(world)["port"]
    # no terminal, no argument: starts as today, with no question and no remembered-start line
    piped = world.share()
    assert piped.wait_for(r"Page: http://127\.0\.0\.1:\d+/", SOON), piped.text
    assert squash(word("REMEMBERED", apps="Cursor", date=SET_UP_ON_SAID)) not in squash(piped.text)
    assert squash(word("Q_PLACE")) not in squash(piped.text)
    assert stop(piped) == 0
    # a terminal with an argument: starts as today
    flagged = world.terminal("--no-browser")
    assert page_port(flagged)
    assert squash(word("REMEMBERED", apps="Cursor", date=SET_UP_ON_SAID)) not in squash(flagged.text)
    assert squash(word("Q_PLACE")) not in squash(flagged.text) and flagged.sent == []
    assert stop(flagged) == 0
    # `start` on a terminal always starts with no question
    started = world.terminal("start", "--no-browser")
    assert page_port(started)
    assert not remembered_said(started) and squash(word("Q_PLACE")) not in squash(started.text)
    assert stop(started) == 0
    # allowed twin: a bare `intendora` on a terminal is the remembered start
    bare = world.terminal()
    assert remembered_said(bare) or bare.wait_for_words(word("REMEMBERED", apps="Cursor", date=SET_UP_ON_SAID)), (
        bare.text
    )
    assert page_port(bare) == port
    assert stop(bare) == 0


def test_without_a_terminal_and_with_no_file_nothing_is_asked_and_with_a_terminal_and_no_file_the_guide_asks(world):
    piped = world.share()
    assert piped.wait_for(r"Page: http://127\.0\.0\.1:\d+/", SOON), piped.text
    assert squash(word("Q_PLACE")) not in squash(piped.text) and squash(word("G_INTRO")) not in squash(piped.text)
    assert stop(piped) == 0
    assert not connection_file(world).exists(), "a start with no terminal remembered something"
    asked = world.terminal()
    asked.asked(word("G_INTRO"))
    wait_for_menu(asked, "Q_PLACE")
    assert interrupt_and_finish(asked) == 130
