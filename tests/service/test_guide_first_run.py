"""Slice 2 (plan sections 1, 3 and 8): `intendora` with no arguments, on a terminal, asks where it runs and which AI, then takes path L, W or D.

Every check runs the real command in a child process on a pseudo-terminal (support_guide.GuideTerminal), with a throwaway HOME and
INTENDORA_HOME and a PATH that is only the stub folder (support_guide.py, support_guide_first_run.py), so no real `claude`, `npx`, `ngrok`
or `tailscale` is reached. Each refusal sits next to the allowed case that proves it is not a refusal of everything.

Needs slice 1 as well, so a test that writes an app's config also fails for slice 1's missing pieces: the words module `guide_words`, and
what `connect` does (the consent line, the backup, the entry). Where that is so the docstring says "(slice 1 behaviour)". A failure that
belongs to slice 2 alone: no question is asked, no `connection.json`, no remembered port.

Contracts chosen where the plan is silent (the builder reads them here):
  - the menus are numbered lines "  N. <label>" followed by PICK_PROMPT; a test finds a line by its constant, never by a number;
  - "Return alone" picks the default the prompt names; a wrong answer prints PICK_AGAIN and asks the same question again;
  - Control-C or end of input (Ctrl-D) at any question prints STOPPED and exits 130 with nothing written, not even the data folder's store;
  - the token is made only after the last yes, so a stop at the consent changes nothing under HOME or INTENDORA_HOME;
  - "What Intendora changed" is printed before the closing "send: Set up my Intendora" line, and after CHANGED_HEAD come only the lines of
    what was written in this run (CHANGED_DATA only when the data folder did not exist before the run);
  - a No to the write ends the guide with exit 0, prints W_DECLINED and the block with CHANGED_NOTHING, and connects nothing;
  - path L Claude Desktop without `npx` asks NEED_NODE: n prints NEED_NODE_NO and exits 0 with nothing written, y goes to the web route;
  - path D prints DEMO_CHOSEN and serves the demo; it remembers nothing;
  - at place 2 or 3 the list of AIs is the remote one (no FOUND_MARK); what follows is slice 4a's (`guide.remote_route`), so a check stops there.
"""

import json
import re

import pytest
from support_guide import APP_LABELS, RESTART_WORD, app_file, entry_of, in_order, squash, tree, word
from support_guide_first_run import (
    DEFAULT_PORT,
    SOON,
    SSH_VALUE,
    again_count,
    choose,
    connection_file,
    consent,
    found_in,
    go,
    guided,
    held,
    interrupt_and_finish,
    labels_of,
    mode_of,
    page_port,
    port_of,
    put_config,
    read_connection,
    same_trees,
    snapshot,
    wait_for_again,
    wait_for_connection,
    wait_for_menu,
)
from support_guide_followups import control_c_count, lines_after
from support_onecmd import mcp_status
from support_share import CODE_LINE, TS_NAME, files_holding

BASE = f"https://{TS_NAME}"
ADDRESS = f"Add a connector named Intendora in your AI app with this address: {BASE}/mcp"
CONNECTED = "Connected: ChatGPT (chatgpt.com). Disconnect it any time on the page, under Connected AIs."
TWO_SERVERS = {"mcpServers": {"files": {"command": "uvx", "args": ["files-server"]}}}
INSTALL_LINES = ("brew install ngrok", "winget install ngrok.ngrok", "ngrok.com/download")
REMOTE_LABELS = [
    "APP_CHATGPT",
    "APP_CLAUDE_ANY",
    "APP_CLAUDE_CODE_REMOTE",
    "APP_CLAUDE_DESKTOP_REMOTE",
    "APP_IDE_REMOTE",
    "APP_OTHER_WEB",
    "APP_NONE",
]
LOCAL_ONLY = ["APP_CLAUDE_DESKTOP", "APP_CLAUDE_CODE", "APP_CURSOR", "APP_CLAUDE_WEB"]


@pytest.fixture
def world(tmp_path):
    with guided(tmp_path, ngrok=False, tailscale=False) as w:
        yield w


def steps_in(text, name, url=BASE):
    """True when the steps constant is printed with the address filled; the plan leaves open whether `{url}` carries `/mcp`."""
    flat = squash(text)
    return squash(word(name, url=url)) in flat or squash(word(name, url=f"{url}/mcp")) in flat


def cursor_run(w):
    """The whole path L for Cursor with Return at the consent; returns the terminal at NOW_SEND and the served port."""
    t = w.terminal()
    go(t, "PLACE_HERE", "APP_CURSOR")
    consent(t, "cursor", existing=False)
    t.send("")
    port = page_port(t)
    t.asked(word("NOW_SEND", app="Cursor"))
    return t, port


# ---------------------------------------------------------------- the two questions


def test_the_guide_asks_where_it_runs_with_three_places_and_then_which_ai(world):
    t = world.terminal()
    t.asked(word("G_INTRO"))
    items, default = wait_for_menu(t, "Q_PLACE")
    assert in_order(t.text, word("G_INTRO"), word("G_WHERE_HINT"), word("Q_PLACE"))
    assert labels_of(items) == [squash(word("PLACE_HERE")), squash(word("PLACE_SERVER")), squash(word("PLACE_NETWORK"))]
    assert default == 1
    assert squash(word("PICK_PROMPT", default=1)) in squash(t.text)
    t.send("")  # Return alone picks 1
    items, _ = wait_for_menu(t, "Q_APP")
    assert squash(word("APP_CLAUDE_ANY")) not in labels_of(items), "the remote list was shown for place 1"
    assert interrupt_and_finish(t) == 130


def test_with_nothing_found_the_list_is_in_the_base_order_with_chatgpt_first_and_it_says_a_paid_plan_is_needed(
    tmp_path,
):
    with guided(tmp_path, claude=False, npx=False, ngrok=False, tailscale=False) as w:
        t = w.terminal()
        t.asked(word("G_INTRO"))
        choose(t, "Q_PLACE", "PLACE_HERE")
        items, default = wait_for_menu(t, "Q_APP")
        base = [
            "APP_CHATGPT",
            "APP_CLAUDE_WEB",
            "APP_CLAUDE_DESKTOP",
            "APP_CLAUDE_CODE",
            "APP_CURSOR",
            "APP_VSCODE",
            "APP_GEMINI_CLI",
            "APP_OTHER_WEB",
            "APP_NONE",
        ]
        assert labels_of(items) == [squash(word(n)) for n in base]
        assert not any(found_in(items)), "something was marked found on an empty computer"
        assert default == 1
        chatgpt_line = squash(items[0][1])
        assert "paid plans only" in chatgpt_line  # T1 pin change (install lane): the list says it plainly
        assert interrupt_and_finish(t) == 130


def test_what_is_found_goes_to_the_top_with_the_mark_and_the_default_is_the_first_item(world):
    (world.home / ".cursor").mkdir()  # the stub `claude` is on the PATH of this world
    t = world.terminal()
    t.asked(word("G_INTRO"))
    choose(t, "Q_PLACE", "PLACE_HERE")
    items, default = wait_for_menu(t, "Q_APP")
    rest = [
        "APP_CHATGPT",
        "APP_CLAUDE_WEB",
        "APP_CLAUDE_DESKTOP",
        "APP_VSCODE",
        "APP_GEMINI_CLI",
        "APP_OTHER_WEB",
        "APP_NONE",
    ]
    assert labels_of(items) == [
        squash(word("APP_CLAUDE_CODE")),
        squash(word("APP_CURSOR")),
        *[squash(word(n)) for n in rest],
    ]
    assert found_in(items) == [True, True, *[False] * len(rest)]
    assert default == 1
    assert interrupt_and_finish(t) == 130


def test_return_alone_at_both_questions_takes_the_first_item_which_here_is_claude_code_because_its_stub_is_found(world):
    t = world.terminal()
    t.asked(word("G_INTRO"))
    wait_for_menu(t, "Q_PLACE")
    t.send("")
    wait_for_menu(t, "Q_APP")
    t.send("")  # the default: the first item, Claude Code (found)
    t.asked(word("CC_CONSENT"))
    assert interrupt_and_finish(t) == 130


@pytest.mark.parametrize("ssh, pick", [(SSH_VALUE, ""), (None, "2"), (None, "3")])
def test_places_two_and_three_show_the_remote_list_with_no_found_marks_and_write_nothing(world, ssh, pick):
    (world.home / ".cursor").mkdir()  # this computer has apps; the server's list does not mark them
    before = snapshot(world)
    t = world.terminal(**({"SSH_CONNECTION": ssh} if ssh else {}))
    t.asked(word("G_INTRO"))
    items, default = wait_for_menu(t, "Q_PLACE")
    assert default == (2 if ssh else 1)
    assert squash(word("PICK_PROMPT", default=default)) in squash(t.text)
    t.send(pick)
    items, _ = wait_for_menu(t, "Q_APP")
    assert labels_of(items) == [squash(word(n)) for n in REMOTE_LABELS]
    assert not any(found_in(items))
    assert not [n for n in LOCAL_ONLY if squash(word(n)) in labels_of(items)]
    assert interrupt_and_finish(t) == 130
    same_trees(world, before)


def test_a_wrong_answer_prints_the_hint_and_asks_again_and_a_right_one_prints_none(world):
    t = world.terminal()
    t.asked(word("G_INTRO"))
    wait_for_menu(t, "Q_PLACE")
    t.send("4")  # three places
    wait_for_again(t, 1)
    t.send("1")
    items, _ = wait_for_menu(t, "Q_APP")
    assert again_count(t) == 1, "the right answer was answered with the hint"
    for count, wrong in enumerate(("0", "x", str(len(items) + 1)), start=2):
        t.send(wrong)
        wait_for_again(t, count)
    t.send(str(len(items)))  # the last line, "None yet", is a valid answer: no further hint
    t.asked(word("DEMO_CHOSEN"))
    assert again_count(t) == 4
    assert t.interrupt() == 0


# ---------------------------------------------------------------- stopping leaves nothing behind


def test_control_c_at_the_second_question_stops_with_nothing_written_and_a_full_run_does_write(world):
    before = snapshot(world)
    t = world.terminal()
    go(t, "PLACE_HERE", "APP_CURSOR")
    consent(t, "cursor", existing=False)
    assert interrupt_and_finish(t) == 130
    assert squash(word("STOPPED")) in squash(t.text)
    assert not connection_file(world).exists()
    same_trees(world, before)
    # allowed twin: the same answers, then a yes, write the file and remember
    t2, _port = cursor_run(world)
    assert app_file(world.home, "cursor").exists() and connection_file(world).exists()
    assert t2.interrupt() == 0


def test_end_of_input_at_the_first_question_is_a_stop_too(world):
    import os

    before = snapshot(world)
    t = world.terminal()
    wait_for_menu(t, "Q_PLACE")
    os.write(t.master, b"\x04")  # Ctrl-D on an empty line
    assert t.finish() == 130
    assert squash(word("STOPPED")) in squash(t.text)
    same_trees(world, before)


def test_a_no_to_the_write_connects_nothing_prints_the_block_with_nothing_written_and_exits_0(world):
    t = world.terminal()
    go(t, "PLACE_HERE", "APP_CURSOR")
    path, _ = consent(t, "cursor", existing=False)
    t.send("n")
    assert t.finish() == 0
    assert not app_file(world.home, "cursor").exists()
    assert in_order(
        t.text, word("W_DECLINED", path=path, app="Cursor"), word("CHANGED_HEAD"), word("CHANGED_NOTHING", path=path)
    )
    assert squash(word("NOW_SEND", app="Cursor")) not in squash(t.text)
    if connection_file(world).exists():
        assert "cursor" not in read_connection(world)["apps"]


# ---------------------------------------------------------------- path L: a local app on this computer


@pytest.mark.parametrize("app", ["cursor", "claude-desktop"])
def test_path_l_writes_the_config_after_the_yes_serves_on_the_port_it_names_and_remembers(world, app):
    label = APP_LABELS[app]
    t = world.terminal()
    go(t, "PLACE_HERE", {"cursor": "APP_CURSOR", "claude-desktop": "APP_CLAUDE_DESKTOP"}[app])
    consent(t, app, existing=False)
    t.send("")
    port = page_port(t)
    t.asked(word("NOW_SEND", app=label))
    t.asked(word("KEEP_OPEN"))
    t.drain()
    # review finding 2 (strengthened): the screen is taken before this test's own probes of the service add lines of theirs
    screen = t.text
    doc = json.loads(app_file(world.home, app).read_text())
    address, token = entry_of(app, doc)
    assert port_of(address) == port, "the config names another port than the one served"
    assert mcp_status(port, token) != 401, "the token the guide wrote does not work on the service it started"
    assert mcp_status(port, "tok_not-the-one") == 401  # the check can fail
    assert in_order(
        t.text, word("W_DONE", app=label), word(RESTART_WORD[app]), word("NOW_SEND", app=label), word("KEEP_OPEN")
    )
    assert in_order(t.text, f"Page: http://127.0.0.1:{port}/", word("NOW_SEND", app=label))
    assert lines_after(screen, word("NOW_SEND", app=label)) == [squash(word("KEEP_OPEN"))]
    assert control_c_count(screen) == 1
    remembered = read_connection(world)
    assert remembered["route"] == "local" and remembered["port"] == port and remembered["place"] == "here"
    assert remembered["apps"] == [app] and remembered["pending"] == [] and remembered["version"] == 1
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", remembered["set_up_on"])
    assert mode_of(connection_file(world)) == 0o600
    assert token not in connection_file(world).read_text(), "a secret is in connection.json"
    assert files_holding(world.data, token) == [], "the token is in Intendora's own folder"
    assert t.interrupt() == 0


def test_with_the_default_port_held_the_config_names_the_port_that_is_served(world):
    with held(DEFAULT_PORT):
        t, port = cursor_run(world)
        doc = json.loads(app_file(world.home, "cursor").read_text())
        address, token = entry_of("cursor", doc)
        assert port_of(address) == port
        assert mcp_status(port, token) != 401
        assert t.interrupt() == 0
    assert read_connection(world)["port"] == port


def test_claude_code_is_connected_by_running_claude_and_remembered(world):
    t = world.terminal()
    go(t, "PLACE_HERE", "APP_CLAUDE_CODE")
    t.asked(word("CC_CONSENT"))
    t.send("")
    port = page_port(t)
    t.asked(word("NOW_SEND", app="Claude Code"))
    adds = [c for c in world.claude_calls() if c[:2] == ["mcp", "add"]]
    assert len(adds) == 1 and "--scope" in adds[0]
    assert in_order(t.text, word("RESTART_CLAUDE_CODE"), word("NOW_SEND", app="Claude Code"))
    assert in_order(t.text, word("CHANGED_HEAD"), word("CHANGED_CLAUDE_CODE"), word("NOW_SEND", app="Claude Code"))
    assert "claude_desktop_config" not in t.text and "mcp.json" not in t.text, "an app's config file was listed"
    assert read_connection(world)["apps"] == ["claude-code"] and read_connection(world)["port"] == port
    assert t.interrupt() == 0


def test_when_intendora_already_runs_from_this_data_folder_it_is_connected_to_that_service_and_no_second_one_starts(
    world,
):
    running = world.service()
    t = world.terminal()
    go(t, "PLACE_HERE", "APP_CURSOR")
    consent(t, "cursor", existing=False)
    t.send("")
    assert t.finish() == 0
    assert squash(word("ALREADY_RUNNING", port=running, app="Cursor")) in squash(t.text)
    assert "Page: http" not in t.text, "a second service was started"
    address, token = entry_of("cursor", json.loads(app_file(world.home, "cursor").read_text()))
    assert port_of(address) == running and mcp_status(running, token) != 401
    assert read_connection(world)["port"] == running


def test_the_changed_block_lists_what_was_written_with_its_undo_and_nothing_else(world):
    put_config(app_file(world.home, "cursor"), TWO_SERVERS)
    t = world.terminal()
    go(t, "PLACE_HERE", "APP_CURSOR")
    path, backup = consent(t, "cursor", existing=True)
    t.send("")
    t.asked(word("NOW_SEND", app="Cursor"))
    assert in_order(
        t.text,
        word("CHANGED_HEAD"),
        word("CHANGED_APP_FILE", path=path, backup=backup),
        word("CHANGED_CONNECTION", path=str(connection_file(world))),
        word("NOW_SEND", app="Cursor"),
    )
    assert any(".before-intendora-" in p.name for p in app_file(world.home, "cursor").parent.iterdir())
    flat = squash(t.text)
    assert squash(word("CHANGED_CLAUDE_CODE")) not in flat, "a line for something that was not written"
    assert squash(word("CHANGED_DATA", path=str(world.data))) not in flat, "the data folder existed before this run"
    assert t.interrupt() == 0


def test_a_data_folder_created_by_the_run_is_listed_in_the_changed_block(world):
    fresh = world.tmp / "fresh-data"
    t = world.terminal(INTENDORA_HOME=str(fresh))
    go(t, "PLACE_HERE", "APP_CURSOR")
    consent(t, "cursor", existing=False)
    t.send("")
    t.asked(word("NOW_SEND", app="Cursor"))
    assert in_order(t.text, word("CHANGED_HEAD"), word("CHANGED_DATA", path=str(fresh)), word("NOW_SEND", app="Cursor"))
    assert (fresh / "connection.json").exists()
    assert t.interrupt() == 0


def test_without_node_claude_desktop_asks_about_the_public_address_and_no_writes_nothing(tmp_path):
    with guided(tmp_path, npx=False, ngrok=False, tailscale=False) as w:
        before = snapshot(w)
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_CLAUDE_DESKTOP")
        t.asked(word("NEED_NODE"))
        t.send("n")
        assert t.finish() == 0
        assert squash(word("NEED_NODE_NO")) in squash(t.text)
        same_trees(w, before)
    # the allowed twin: with Node found the question is never asked (path L runs, tested above)


def test_without_node_a_yes_takes_the_public_address_instead(tmp_path):
    with guided(tmp_path, npx=False, ngrok=False) as w:
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_CLAUDE_DESKTOP")
        t.asked(word("NEED_NODE"))
        t.send("y")
        t.asked(ADDRESS)
        assert squash(word("NEED_NODE_NO")) not in squash(t.text)
        assert not app_file(w.home, "claude-desktop").exists()
        t.interrupt()


# ---------------------------------------------------------------- path D


def test_none_yet_opens_the_demo_and_remembers_nothing_touching_nothing_of_the_persons(world):
    t = world.terminal()
    go(t, "PLACE_HERE", "APP_NONE")
    t.asked(word("DEMO_CHOSEN"))
    port = page_port(t)
    import httpx2 as httpx

    assert httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=5).status_code == 200
    assert "the demo" in t.text
    assert not connection_file(world).exists()
    assert not (world.data / "store").exists(), "the person's own store was created for a demo"
    assert tree(world.home) == []
    assert t.interrupt() == 0


# ---------------------------------------------------------------- path W: an AI on the web


def test_path_w_chatgpt_asks_no_tunnel_question_prints_the_steps_and_remembers_pending_until_connected(tmp_path):
    with guided(tmp_path, gated=True, ngrok=False) as w:
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_CHATGPT")
        t.asked(ADDRESS)
        t.asked(CODE_LINE)
        assert steps_in(t.text, "STEPS_CHATGPT")
        assert in_order(t.text, ADDRESS, CODE_LINE)
        # the address is up and the app has not said Connected: the app is pending, not connected (plan section 5)
        mid = wait_for_connection(w, lambda d: d["pending"] == ["chatgpt"])
        assert "chatgpt" not in mid["apps"] and mid["route"] == "public" and mid["place"] == "here"
        assert squash(word("AFTER_CHATGPT")) not in squash(t.text), "the closing line came before Connected"
        w.open_gate()
        t.asked(word("AFTER_CHATGPT"))
        assert in_order(t.text, ADDRESS, CODE_LINE, CONNECTED, word("CHANGED_HEAD"), word("AFTER_CHATGPT"))
        assert squash(word("CHANGED_CONNECTION", path=str(connection_file(w)))) in squash(t.text)
        assert "send: Set up my Intendora" in t.text  # the product's trigger phrase, typed on purpose
        done = wait_for_connection(w, lambda d: d["apps"] == ["chatgpt"])
        assert done["pending"] == [] and done["route"] == "public" and mode_of(connection_file(w)) == 0o600
        assert len(t.sent) == 2, "a third answer (a tunnel question) was needed"
        t.interrupt()


def test_path_w_without_ngrok_or_tailscale_gives_the_install_lines_exits_2_and_remembers_nothing(tmp_path):
    with guided(tmp_path, ngrok=False, tailscale=False) as w:
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_CHATGPT")
        assert t.finish() == 2
        flat = squash(t.text)
        assert all(line in flat for line in INSTALL_LINES)
        assert "intendora share" not in flat, "the old command name is still printed"
        assert connection_file(w).exists(), (
            "T1 pin change (install lane): the AI is remembered as pending so the next run resumes at the ngrok sign-up"
        )


def test_path_w_with_an_ngrok_account_and_no_tailscale_asks_only_for_the_domain(tmp_path):
    with guided(tmp_path, tailscale=False) as w:
        w.scenario(ngrok_config="token")
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_CHATGPT")
        assert t.read_until(r"ngrok domain", SOON), t.text
        t.send("quiet-otter-17.ngrok-free.app")
        t.asked(word("AFTER_CHATGPT"))
        assert t.sent[2:] == ["quiet-otter-17.ngrok-free.app"] and len(t.sent) == 3
        assert "chatgpt" in wait_for_connection(w, lambda d: d["apps"] == ["chatgpt"])["apps"]
        t.interrupt()


def test_claude_web_closes_with_its_own_line_and_is_remembered_under_its_own_key(tmp_path):
    with guided(tmp_path, ngrok=False) as w:
        t = w.terminal(START_STUB_AI="Claude (claude.ai)")
        go(t, "PLACE_HERE", "APP_CLAUDE_WEB")
        t.asked(word("AFTER_CLAUDE_WEB"))
        assert squash(word("AFTER_CHATGPT")) not in squash(t.text)
        assert wait_for_connection(w, lambda d: d["apps"] == ["claude-web"])["pending"] == []
        t.interrupt()


def test_a_web_choice_does_not_write_any_app_config(tmp_path):
    with guided(tmp_path, ngrok=False) as w:
        before = tree(w.home)
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_CHATGPT")
        t.asked(word("AFTER_CHATGPT"))
        assert tree(w.home) == before
        t.interrupt()
