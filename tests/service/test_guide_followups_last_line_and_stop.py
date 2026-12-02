"""Slice 2 review follow-ups 1, 2, 4 and 5 (review 2026-12-01-slice-2-review.md): what the person reads last, and what a stop says.

Every check runs the real command on a pseudo-terminal with the stubs as the whole PATH (support_guide_first_run.guided); the Tailscale
app seam INTENDORA_TAILSCALE_APP_BINARY points at a file that does not exist, so no real tailscale, ngrok, claude or app config is reached.
Each refusal sits next to an allowed twin: `intendora start` keeps its own lines, a real No still says "you chose No", a Control-C at a
question with nothing written still says STOPPED.

Contracts chosen where the plan is silent ("derived" unless the review names it):
  1  a remembered local start of a desktop or IDE app never prints "To connect an AI, run `intendora connect ..." (derived: the guide
     already connected it); NOW_SEND for the first remembered app is printed once.
  2  after the guide connected an app, NOW_SEND is printed once, after "The connector for AIs listens at", and only KEEP_OPEN may follow it
     (plan section 1 and the first-run test order them NOW_SEND then KEEP_OPEN); "Control-C" is explained exactly once from the Page line
     on (derived: KEEP_OPEN is the one sentence, the "Press Control-C to stop" line of `start` is not printed a second time).
  4  VS Code through the guide, and an app on the Windows side (WSL here), never say "you chose No": nothing was asked. A new constant of
     guide_words whose text holds "does not write this file" is printed in the block with the path (its name is the builder's; the
     review proposes "{path}: Intendora does not write this file; what to add is above").
  5  the rule is a truth rule, pinned so both fixes pass: whenever share.json exists on exit, STOPPED ("Nothing was changed") is not
     printed and the "What Intendora changed" block names share.json. Preferred fix (derived from plan section 1, "nothing is written
     before the last yes"): the domain is saved only after "started tunnel", so share.json does not exist yet and STOPPED stays true.
     The test accepts either, and fails the sentence that is false.
"""

import json

import pytest
from support_guide import NEW_KEY, OLD_KEY, app_file, in_order, squash, template_regex, word
from support_guide_first_run import (
    consent,
    go,
    guided,
    page_port,
    read_connection,
    write_connection,
)
from support_guide_followups import (
    NOT_WRITTEN_FRAGMENT,
    OLD_CONNECT_LINE,
    after_page,
    control_c_count,
    find_constant,
    first_local_run,
    in_order_once,
    lines_after,
    stopped_is_true,
)
from support_onecmd import free_port
from support_share import DOMAIN

CONNECTOR_LINE = "The connector for AIs listens at"
CONTROL_C_LINE = "Press Control-C to stop"


@pytest.fixture
def world(tmp_path):
    with guided(tmp_path, ngrok=False, tailscale=False) as w:
        yield w


# ---------------------------------------------------------------- 1: the second start gives the old instructions


@pytest.mark.parametrize("app, label", [("cursor", "Cursor"), ("claude-desktop", "Claude Desktop")])
def test_finding_1_a_remembered_start_never_tells_a_connected_app_to_run_connect_claude_code(world, app, label):
    write_connection(world, apps=[app])
    t = world.terminal()
    page_port(t)
    t.asked(CONNECTOR_LINE)
    t.drain()
    assert OLD_CONNECT_LINE not in t.text, "the first start's instructions came again on the second start"
    assert "intendora connect claude-code" not in squash(t.text)
    assert in_order_once(t.text, CONNECTOR_LINE, word("NOW_SEND", app=label))
    assert lines_after(t.text, word("NOW_SEND", app=label)) in ([], [squash(word("KEEP_OPEN"))])
    assert t.interrupt() == 0


def test_finding_1_twin_plain_start_keeps_its_own_connect_line_so_the_check_can_see_it(world):
    t = world.terminal("start", "--port", str(free_port()), "--no-browser")
    t.asked(OLD_CONNECT_LINE)
    assert t.interrupt() == 0


# ---------------------------------------------------------------- 2: NOW_SEND last, Control-C once


@pytest.mark.parametrize("app", ["cursor", "claude-desktop", "claude-code"])
def test_finding_2_on_the_first_local_run_the_send_line_ends_the_screen_and_control_c_is_explained_once(world, app):
    t, port, label = first_local_run(world, app)
    now_send = word("NOW_SEND", app=label)
    assert in_order_once(t.text, f"Page: http://127.0.0.1:{port}/", CONNECTOR_LINE, now_send, word("KEEP_OPEN"))
    assert lines_after(t.text, now_send) == [squash(word("KEEP_OPEN"))], "something is printed after the send line"
    assert control_c_count(t.text) == 1, f"Control-C explained {control_c_count(t.text)} times:\n{after_page(t.text)}"
    assert CONTROL_C_LINE not in squash(t.text), "the start's own stop line came on top of KEEP_OPEN"
    assert OLD_CONNECT_LINE not in t.text
    assert t.interrupt() == 0


def test_finding_2_twin_a_plain_start_still_explains_control_c_once_with_its_own_line(world):
    t = world.terminal("start", "--port", str(free_port()), "--no-browser")
    t.asked(CONTROL_C_LINE)
    t.drain()
    assert control_c_count(t.text) == 1
    assert t.interrupt() == 0


# ---------------------------------------------------------------- 4: "you chose No" when nothing was asked


def not_written_name():
    name = find_constant(NOT_WRITTEN_FRAGMENT)
    assert name, f"guide_words has no constant saying {NOT_WRITTEN_FRAGMENT!r}"
    return name


def test_finding_4_vs_code_through_the_guide_says_intendora_does_not_write_the_file_never_you_chose_no(world):
    t = world.terminal()
    go(t, "PLACE_HERE", "APP_VSCODE")
    page_port(t)
    t.asked(word("NOW_SEND", app="VS Code"))
    t.drain()
    assert "you chose No" not in squash(t.text), "nothing was asked, yet the person is told they said No"
    name = not_written_name()
    assert t.read_until(template_regex(name, path=1), 5), f"{name} is not printed:\n{t.text}"
    assert in_order(t.text, word("W_VSCODE"), word("CHANGED_HEAD"))
    assert squash(t.text).find(squash(word("CHANGED_HEAD"))) < squash(t.text).find(
        squash(word("NOW_SEND", app="VS Code"))
    )
    assert read_connection(world)["apps"] == []
    assert t.interrupt() == 0


def test_finding_4_an_app_on_the_windows_side_through_the_guide_never_says_you_chose_no_either(world):
    t = world.terminal_as("linux", WSL_DISTRO_NAME="Ubuntu")
    go(t, "PLACE_HERE", "APP_CLAUDE_DESKTOP")
    page_port(t)
    t.asked(word("CHANGED_HEAD"))
    t.asked(word("NOW_SEND", app="Claude Desktop"))
    t.drain()
    assert "you chose No" not in squash(t.text)
    assert t.read_until(template_regex(not_written_name(), path=1), 5), t.text
    assert t.interrupt() == 0


def test_finding_4_twin_a_real_no_to_a_write_still_says_you_chose_no(world):
    t = world.terminal()
    go(t, "PLACE_HERE", "APP_CURSOR")
    path, _ = consent(t, "cursor", existing=False)
    t.send("n")
    assert t.finish() == 0
    assert not app_file(world.home, "cursor").exists()
    assert in_order(t.text, word("CHANGED_HEAD"), word("CHANGED_NOTHING", path=path))
    assert "you chose No" in squash(t.text)


# ---------------------------------------------------------------- 5: STOPPED while share.json exists


@pytest.fixture
def ngrok_world(tmp_path):
    """ngrok's own account on this computer, its key dead (ERR_NGROK_107), Tailscale not ready, no domain known yet."""
    with guided(tmp_path, tailscale=False) as w:
        w.scenario(ts_state="Stopped", ngrok_config="token", ngrok_mode="token_dead", good_token=NEW_KEY)
        config = w.tmp / "ngrok-config" / "ngrok.yml"
        config.write_text(f'version: "3"\nagent:\n  authtoken: {OLD_KEY}\n')
        w.config_bytes = config.read_bytes()
        w.config = config
        yield w


def walk_to_the_dead_key(w):
    t = w.terminal()
    go(t, "PLACE_HERE", "APP_CHATGPT")
    assert t.read_until(r"ngrok domain", 25), t.text
    t.send(DOMAIN)
    t.asked(word("K1"))
    t.asked(word("K3"))
    assert t.wait_for_echo_off()
    return t


def test_finding_5_control_c_at_the_hidden_key_prompt_never_says_nothing_was_changed_while_share_json_exists(
    ngrok_world,
):
    t = walk_to_the_dead_key(ngrok_world)
    t.interrupt()
    t.drain()
    assert stopped_is_true(ngrok_world, t)
    assert ngrok_world.config.read_bytes() == ngrok_world.config_bytes, "ngrok's own file was touched"


def test_finding_5_control_c_at_k6_after_the_new_key_never_says_nothing_was_changed_while_share_json_exists(
    ngrok_world,
):
    t = walk_to_the_dead_key(ngrok_world)
    t.send(NEW_KEY)
    assert t.read_until(template_regex("K6", path=1, backup=1), 25), t.text
    t.interrupt()
    t.drain()
    assert stopped_is_true(ngrok_world, t)
    assert ngrok_world.config.read_bytes() == ngrok_world.config_bytes
    assert NEW_KEY not in t.out, "the new key was echoed"


def test_finding_5_twin_control_c_at_the_domain_question_writes_nothing_and_says_stopped(ngrok_world):
    t = ngrok_world.terminal()
    go(t, "PLACE_HERE", "APP_CHATGPT")
    assert t.read_until(r"ngrok domain", 25), t.text
    t.interrupt()
    t.drain()
    assert not (ngrok_world.data / "share.json").exists()
    assert squash(word("STOPPED")) in squash(t.text), "a stop with nothing written must still say so"


# ---------------------------------------------------------------- 5, the strong form (the orchestrator's ruling)


def strong_stop(w, t, code):
    """Before ngrok says "started tunnel" nothing is written: no share.json, ngrok's file as it was, STOPPED said once, exit 130."""
    assert code == 130, f"exit {code}, not 130:\n{t.text}"
    assert not (w.data / "share.json").exists(), "the domain was saved before the tunnel started"
    assert w.config.read_bytes() == w.config_bytes, "ngrok's own file was touched"
    assert squash(t.text).count(squash(word("STOPPED"))) == 1, f"STOPPED is not said exactly once:\n{t.text}"
    assert squash(word("CHANGED_HEAD")) not in squash(t.text), "a changed block for nothing changed"
    assert NEW_KEY not in t.out and OLD_KEY not in t.out


def test_finding_5_strong_control_c_at_the_hidden_key_prompt_leaves_no_share_json_and_says_stopped_once(ngrok_world):
    t = walk_to_the_dead_key(ngrok_world)
    code = t.interrupt()
    t.drain()
    strong_stop(ngrok_world, t, code)


def test_finding_5_strong_control_c_at_k6_leaves_ngroks_file_alone_and_reports_the_kept_domain(ngrok_world):
    # K6 is asked once ngrok has said "started tunnel", so the domain is already kept; the answer to K6 is what is still open
    w = ngrok_world
    t = walk_to_the_dead_key(w)
    t.send(NEW_KEY)
    assert t.read_until(template_regex("K6", path=1, backup=1), 25), t.text
    code = t.interrupt()
    t.drain()
    assert code == 130, f"exit {code}, not 130:\n{t.text}"
    assert w.config.read_bytes() == w.config_bytes, "ngrok's own file was touched"
    assert squash(word("STOPPED")) not in squash(t.text), "it says nothing was changed although the domain was kept"
    assert squash(word("CHANGED_HEAD")) in squash(t.text) and "share.json" in t.text, (
        f"the kept domain is not reported:\n{t.text}"
    )
    assert NEW_KEY not in t.out and OLD_KEY not in t.out
    assert NEW_KEY not in (w.data / "share.json").read_text()


def test_finding_5_strong_twin_a_tunnel_that_started_does_save_the_domain(tmp_path):
    with guided(tmp_path, tailscale=False) as w:
        w.scenario(ts_state="Stopped", ngrok_config="token", ngrok_mode="run")
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_CHATGPT")
        assert t.read_until(r"ngrok domain", 25), t.text
        t.send(DOMAIN)
        t.asked("Add a connector named Intendora")
        assert json.loads((w.data / "share.json").read_text())["ngrok_domain"] == DOMAIN
        t.interrupt()
