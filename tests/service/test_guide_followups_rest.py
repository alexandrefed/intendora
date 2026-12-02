"""Slice 2 review follow-ups 3, 6, 7, 8, 9, 11 and the DEMO_CHOSEN gap (review 2026-12-01-slice-2-review.md).

Every check runs the real command on a pseudo-terminal with the stubs as the whole PATH (support_guide_first_run.guided); the Tailscale
app seam INTENDORA_TAILSCALE_APP_BINARY points at a file that does not exist, so no real tailscale, ngrok, claude or app config is reached.
Each refusal sits next to the allowed case that proves the check is not a refusal of everything.

Contracts chosen where the plan is silent ("derived" unless the review names it). Wording is the owner's to veto: every check below is
pinned by structure (a word that must be there, a word that must not), never by the exact sentence.
  3  Claude Code chosen on a computer with no `claude` on PATH: a line that names `claude` and the PATH; the line to paste carries
     `--scope user` (what the consented path prints) and a token that works on the service the guide then STARTS (same port); the
     print-only path of VS Code is the model: connection.json {apps: [], route: local, port: served}, then NOW_SEND for Claude Code.
     "No second token on the next run" (derived): the next bare run is a remembered start, so it asks no question and prints no
     `Authorization: Bearer` line, hence makes no token.
  6  a remembered web start with nothing new (same route, same port, nothing pending) rewrites nothing and lists no change; with a port
     that differs it still writes and lists CHANGED_CONNECTION (the twin).
  7  a web run stopped before "Connected" ends with one line that holds the app's name and "not connected yet" (the review's
     wording: "ChatGPT is not connected yet; run `intendora` to see the steps again"); a run stopped after Connected prints none.
  8  TS_FUNNEL_NOT_ALLOWED and TS_HTTPS_OFF on an unforced run (the run goes on to ngrok) say ngrok is used this time and never "run it
     again"; the forced `--tailscale` run still stops with exit 2, starts no ngrok and says nothing about this time.
  9  the ngrok warning-page step is printed on the ngrok route only; the steps stay numbered 1..N with no gap on either route.
  11 STOPPED is defined once in guide_words.
  DEMO_CHOSEN names one of the listed AI apps (decision 0018: a person with no AI app must not loop) and still names `intendora`.
"""

import importlib.util
import pathlib
import re

import pytest
from support_guide import in_order, squash, word
from support_guide_first_run import (
    DEFAULT_PORT,
    SOON,
    connection_file,
    go,
    guided,
    page_port,
    read_connection,
    stop,
    ts_scenario,
    wait_for_connection,
    write_connection,
)
from support_onecmd import mcp_status
from support_share import CODE_LINE, DOMAIN, TS_NAME

BASE = f"https://{TS_NAME}"
ADDRESS = f"Add a connector named Intendora in your AI app with this address: {BASE}/mcp"
CONNECTED = "Connected: ChatGPT (chatgpt.com). Disconnect it any time on the page, under Connected AIs."
AI_NAMES = ("ChatGPT", "Claude", "Cursor", "VS Code", "Gemini")


@pytest.fixture
def world(tmp_path):
    with guided(tmp_path, ngrok=False, tailscale=False) as w:
        yield w


# ---------------------------------------------------------------- 3: Claude Code without `claude` on the PATH


def claude_line(text):
    """(url, token) of the `claude mcp add` line printed on the screen, or fails with the screen."""
    found = re.search(
        r"claude mcp add[^\n]*?(http://127\.0\.0\.1:(\d+))/mcp[^\n]*Bearer (itd_[\w-]+)", text.replace("\r", "")
    )
    assert found, f"no `claude mcp add` line with a token:\n{text}"
    return found.group(0), int(found.group(2)), found.group(3)


def test_finding_3_without_claude_on_the_path_it_says_why_prints_the_scoped_line_and_still_starts(tmp_path):
    with guided(tmp_path, claude=False, ngrok=False, tailscale=False) as w:
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_CLAUDE_CODE")
        assert t.read_until(r"claude mcp add", SOON), t.text
        t.drain()
        why = [
            ln for ln in t.text.splitlines() if "claude mcp add" not in ln and re.search(r"(?i)claude.*\bPATH\b", ln)
        ]
        assert why, f"no line saying `claude` is not on the PATH:\n{t.text}"
        line, line_port, token = claude_line(t.text)
        assert "--scope user" in line, "the line does not reach every folder"
        port = page_port(t)
        t.asked(word("NOW_SEND", app="Claude Code"))
        assert line_port == port, "the line names another port than the one served"
        assert mcp_status(port, token) != 401, "the token in the line does not work on the service the guide started"
        assert mcp_status(port, "itd_not-the-one") == 401  # the check can fail
        doc = read_connection(w)
        assert doc["apps"] == [] and doc["pending"] == [] and doc["route"] == "local" and doc["port"] == port
        assert stop(t) == 0

        # the next bare run is a remembered start: no question, no second token (no new line to paste). The first run took the
        # first free port from 8771 up, which every other worker's guide tests take too and may hold by now: the remembered
        # setup is moved to this worker's own port (a remembered start on a port another program holds starts nothing)
        write_connection(w, **{k: v for k, v in doc.items() if k != "port"})
        second = w.terminal()
        page_port(second)
        second.drain()
        assert squash(word("Q_PLACE")) not in squash(second.text) and second.sent == []
        assert "Bearer" not in second.text, "a second token was made and printed"
        assert stop(second) == 0


def test_finding_3_twin_with_claude_on_the_path_there_is_no_not_on_the_path_line(world):
    t = world.terminal()
    go(t, "PLACE_HERE", "APP_CLAUDE_CODE")
    t.asked(word("CC_CONSENT"))
    t.send("")
    page_port(t)
    t.asked(word("NOW_SEND", app="Claude Code"))
    t.drain()
    assert not [ln for ln in t.text.splitlines() if re.search(r"(?i)claude.*\bPATH\b", ln)]
    assert stop(t) == 0


# ---------------------------------------------------------------- 6: a remembered web start with nothing new


def test_finding_6_a_remembered_web_start_with_nothing_new_writes_nothing_and_lists_no_change(tmp_path):
    with guided(tmp_path, ngrok=False) as w:
        write_connection(w, apps=["chatgpt"], route="public", port=DEFAULT_PORT)
        kept = connection_file(w).stat()
        t = w.terminal()
        t.asked(ADDRESS)
        t.asked(CONNECTED)
        t.drain()
        now = connection_file(w).stat()
        assert (now.st_ino, now.st_mtime_ns) == (kept.st_ino, kept.st_mtime_ns), (
            "connection.json was rewritten for nothing"
        )
        assert squash(word("CHANGED_HEAD")) not in squash(t.text)
        assert squash(word("CHANGED_CONNECTION", path=str(connection_file(w)))) not in squash(t.text)
        t.interrupt()


def test_finding_6_twin_a_remembered_web_start_on_another_port_does_write_and_says_so(tmp_path):
    with guided(tmp_path, ngrok=False) as w:
        write_connection(w, apps=["chatgpt"], route="public", port=DEFAULT_PORT + 1)
        t = w.terminal()
        t.asked(CONNECTED)
        t.drain()
        assert read_connection(w)["port"] == DEFAULT_PORT
        assert in_order(t.text, word("CHANGED_HEAD"), word("CHANGED_CONNECTION", path=str(connection_file(w))))
        t.interrupt()


# ---------------------------------------------------------------- 7: stopped before Connected


def not_connected_line(text, app="ChatGPT"):
    return [ln for ln in text.splitlines() if app in ln and re.search(r"(?i)not connected yet", ln)]


def test_finding_7_a_web_run_stopped_before_connected_ends_by_saying_the_app_is_not_connected_yet(tmp_path):
    with guided(tmp_path, gated=True, ngrok=False) as w:
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_CHATGPT")
        t.asked(CODE_LINE)
        wait_for_connection(w, lambda d: d["pending"] == ["chatgpt"])
        assert t.interrupt() == 0
        t.drain()
        said = not_connected_line(t.text)
        assert said, f"the run ended without saying ChatGPT is not connected yet:\n{t.text}"
        assert squash(t.text).rfind("not connected yet") > squash(t.text).find(squash(CODE_LINE)), (
            "said before the stop"
        )
        assert "intendora" in said[-1], "the line does not say how to see the steps again"


def test_finding_7_twin_a_run_stopped_after_connected_says_nothing_of_the_kind(tmp_path):
    with guided(tmp_path, ngrok=False) as w:
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_CHATGPT")
        t.asked(CONNECTED)
        wait_for_connection(w, lambda d: d["apps"] == ["chatgpt"])
        assert t.interrupt() == 0
        t.drain()
        assert not_connected_line(t.text) == []


# ---------------------------------------------------------------- 8: Tailscale says "run it again" while ngrok goes on


@pytest.fixture(
    params=[("funnel", {"capmap": ["https"]}), ("https", {"cert_domains": []})], ids=["funnel-off", "https-off"]
)
def ngrok_after_tailscale(tmp_path, request):
    """Tailscale is up but cannot carry the address; ngrok has an account, so an unforced run goes on to it."""
    with guided(tmp_path) as w:
        w.scenario(ngrok_config="token")
        ts_scenario(w, **request.param[1])
        yield w, request.param[0]


def tailscale_segment(text):
    """What the screen says between the choice of the AI and the first question of the ngrok route."""
    flat = text.replace("\r", "")
    start = flat.rfind("Return alone picks")
    start = flat.find("\n", start) + 1
    end = flat.find("ngrok domain", start)
    assert end > start, f"no ngrok question after the Tailscale lines:\n{flat}"
    return squash(flat[start:end])


def test_finding_8_an_unforced_run_that_goes_on_to_ngrok_says_so_and_never_says_run_it_again(ngrok_after_tailscale):
    w, kind = ngrok_after_tailscale
    t = w.terminal()
    go(t, "PLACE_HERE", "APP_CHATGPT")
    assert t.read_until(r"ngrok domain", SOON), t.text
    said = tailscale_segment(t.text)
    assert "Tailscale" in said or "HTTPS" in said, f"the Tailscale lines are gone:\n{said}"
    assert "run it again" not in said.lower(), "told to run it again while the run carries on"
    assert re.search(r"(?i)ngrok.{0,80}this time|this time.{0,80}ngrok", said), (
        f"does not say ngrok is used this time:\n{said}"
    )
    t.send(DOMAIN)
    t.asked("Add a connector named Intendora")  # it did carry on, on ngrok
    assert w.calls("ngrok") and any(c["argv"][:1] == ["http"] for c in w.calls("ngrok"))
    t.interrupt()


def test_finding_8_twin_a_forced_tailscale_run_still_stops_with_exit_2_and_starts_no_ngrok(ngrok_after_tailscale):
    w, kind = ngrok_after_tailscale
    done = w.plain("connect", "chatgpt", "--tailscale")
    said = squash(done.stdout + done.stderr)
    assert done.returncode == 2, said
    assert "this time" not in said.lower(), "a forced run claims it carries on"
    assert not [c for c in w.calls("ngrok") if c["argv"][:1] == ["http"]], "ngrok was started on a forced Tailscale run"
    assert ("login.tailscale.com" in said) if kind == "funnel" else ("HTTPS" in said)


# ---------------------------------------------------------------- 9: the ngrok warning page


def steps_block(text):
    """The numbered steps the screen shows between the address line and the sign-in code line."""
    flat = text.replace("\r", "")
    start = flat.find("Add a connector named Intendora")
    end = flat.find(CODE_LINE, start)
    assert start >= 0 and end > start, f"no steps between the address and the code:\n{flat}"
    return flat[start:end]


def numbers_of(block):
    return [int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\. ", block, re.MULTILINE)]


@pytest.mark.parametrize("menu", ["APP_CHATGPT", "APP_CLAUDE_WEB"])
def test_finding_9_the_tailscale_route_never_mentions_ngrok_s_warning_page_and_keeps_its_steps_in_order(tmp_path, menu):
    with guided(tmp_path, ngrok=False) as w:
        t = w.terminal()
        go(t, "PLACE_HERE", menu)
        t.asked(CODE_LINE)
        block = steps_block(t.text)
        assert "warning page" not in block.lower(), "a Tailscale user is told about ngrok's warning page"
        assert "ngrok" not in block.lower()
        numbers = numbers_of(block)
        assert len(numbers) >= 3 and numbers == list(range(1, len(numbers) + 1)), f"the steps have a gap: {numbers}"
        t.interrupt()


@pytest.mark.parametrize("menu", ["APP_CHATGPT", "APP_CLAUDE_WEB"])
def test_finding_9_twin_the_ngrok_route_keeps_the_warning_page_step_in_order(tmp_path, menu):
    with guided(tmp_path, tailscale=False) as w:
        w.scenario(ngrok_config="token")
        t = w.terminal()
        go(t, "PLACE_HERE", menu)
        assert t.read_until(r"ngrok domain", SOON), t.text
        t.send(DOMAIN)
        t.asked(CODE_LINE)
        block = steps_block(t.text)
        assert "warning page" in block.lower(), "the ngrok route lost its warning-page step"
        numbers = numbers_of(block)
        assert len(numbers) >= 4 and numbers == list(range(1, len(numbers) + 1)), f"the steps have a gap: {numbers}"
        t.interrupt()


# ---------------------------------------------------------------- 11 and the demo line: the words themselves


def test_finding_11_stopped_is_defined_once_in_guide_words():
    source = pathlib.Path(importlib.util.find_spec("intendora.guide_words").origin).read_text()
    assert len(re.findall(r"^STOPPED\s*=", source, re.MULTILINE)) == 1
    assert squash(word("STOPPED")) == "Stopped. Nothing was changed."  # the twin: still there, still the same words


def test_the_demo_line_names_the_ai_apps_a_person_needs_for_their_own_grid_and_still_names_the_command():
    said = word("DEMO_CHOSEN")
    assert any(name in said for name in AI_NAMES), f"DEMO_CHOSEN never says what an own grid needs: {said!r}"
    assert "intendora" in said
    assert "nothing of yours is touched" in said, "the promise that the example touches nothing was dropped"
