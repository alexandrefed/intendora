"""Follow-ups of slice 1, findings 1 and 2 of the review (the slice 1 review): the two that come before the owner's Mac test.

Finding 1, dead key: with ngrok the tunnel is started first and Intendora's own start waits for ngrok's "started tunnel" line (as it already
does for Tailscale). So the start's lines (the store line, "Page: ...") come ONCE, AFTER the tunnel's verdict: after K1, K2, the hidden prompt
and K6 when the key was refused, never before them, and never at all when the run ends without a tunnel (a refusal twice, 105, 108, no
terminal). Pinned through the fake start (support_share.START_SRC), which records every call it gets and prints those lines.

Finding 2, Control-C: at each question (the consent, K6, the hidden key prompt, `ngrok domain:`, CC_CONSENT, CC_REPLACE, NEED_NODE) Control-C
exits 130 with one line "Stopped. Nothing was changed." (the plan's constant STOPPED, section 8), no traceback, the terminal's echo back
on, and nothing changed: no file, no backup, no key kept, no token left live in the store (a token is made only after the last yes).

Every refusal sits beside the allowed case that proves the run is not refused as a whole: a live key still goes through with one set of lines,
an answered question still writes, a Control-C at a running tunnel still exits 0 with no "Stopped" line.
"""

import json
import stat

import pytest
from support_connect_followups import (
    ADDRESS_PREFIX,
    PAGE_LINE,
    STOPPED,
    STORE_LINE,
    assert_stopped,
    connections,
    control_c,
    dead_account,
    dead_saved_setup,
    in_order_once,
)
from support_guide import (
    NEW_KEY,
    OLD_KEY,
    app_file,
    guide_world,
    squash,
    template_regex,
    tree,
    wait_for_http_calls,
    word,
)
from support_share import DOMAIN, TOKEN, alive, calls, files_holding, wait_until

TWO_SERVERS = {"theme": "dark", "mcpServers": {"files": {"command": "uvx", "args": ["files-server"]}}}
FILE_APPS = ["claude-desktop", "cursor", "gemini-cli"]


@pytest.fixture
def world(tmp_path):
    with guide_world(tmp_path) as w:
        yield w


def start_calls(w):
    return calls(w.start_folder, "start")


def nothing_of_the_start_was_said(text):
    flat = squash(text)
    return STORE_LINE not in flat and PAGE_LINE not in flat


def k6_asked(t):
    pattern = template_regex("K6", path=1, backup=1)
    assert t.read_until(pattern, 25), f"no K6 question:\n{t.text}"


def walk_to_the_prompt(t):
    t.asked(word("K1"))
    t.asked(word("K2"))
    t.asked(word("K3"))
    assert t.wait_for_echo_off(), "the new key would be echoed"


def consent_asked(t):
    assert t.read_until(template_regex("W_CONSENT", path=1, backup=1), 25), f"no consent question:\n{t.text}"


# ================================================================ finding 1: the start's lines come once, after the tunnel's verdict


@pytest.mark.parametrize("where", ["account", "saved"])
def test_a_dead_key_does_not_start_intendora_until_the_new_key_works_and_the_starts_lines_come_once_after_the_verdict(
    world, where
):
    if where == "account":
        dead_account(world)
    else:
        dead_saved_setup(world)
    t = world.terminal("connect", "chatgpt")
    walk_to_the_prompt(t)
    assert start_calls(world) == [], "Intendora was started while ngrok had only refused"
    assert nothing_of_the_start_was_said(t.text), f"the start's lines came before the verdict:\n{t.text}"
    t.send(NEW_KEY)
    if where == "account":
        k6_asked(t)
        assert start_calls(world) == [], "Intendora was started before the key was kept"
        t.send("")
    t.asked(ADDRESS_PREFIX)
    in_order_once(t.text, word("K1"), word("K2"), word("K3"), STORE_LINE, PAGE_LINE, ADDRESS_PREFIX)
    assert len(start_calls(world)) == 1, "Intendora was started more than once"
    assert t.interrupt() == 0


@pytest.mark.parametrize("where", ["account", "saved"])
def test_a_live_key_prints_the_starts_lines_once_in_front_of_the_address_and_starts_intendora_once(world, where):
    # the allowed twin: no refusal, so no verdict to wait for beyond "started tunnel"
    if where == "account":
        dead_account(world, good_token=OLD_KEY)
    else:
        dead_saved_setup(world, good_token=TOKEN)
    t = world.terminal("connect", "chatgpt")
    t.asked(ADDRESS_PREFIX)
    in_order_once(t.text, STORE_LINE, PAGE_LINE, ADDRESS_PREFIX)
    assert len(start_calls(world)) == 1
    assert word("K1") not in squash(t.text)
    assert t.interrupt() == 0


def test_the_tailscale_route_prints_the_starts_lines_once_too(world):
    # the route that already starts the tunnel first: the same single set of lines
    t = world.terminal("connect", "chatgpt", "--tailscale")
    t.asked(ADDRESS_PREFIX)
    in_order_once(t.text, STORE_LINE, PAGE_LINE, ADDRESS_PREFIX)
    assert len(start_calls(world)) == 1
    assert t.interrupt() == 0


def test_a_tunnel_that_never_says_it_started_never_gets_intendora_started(world):
    dead_saved_setup(world, good_token=TOKEN, ngrok_mode="never_started")
    t = world.terminal("connect", "chatgpt", "--ngrok")
    assert wait_for_http_calls(world), "ngrok was never started"
    # a bounded wait for something that must not come, not a pause
    assert not wait_until(lambda: start_calls(world), 3), "Intendora was started before ngrok said `started tunnel`"
    assert nothing_of_the_start_was_said(t.text), t.text
    t.close()


def test_a_refusal_that_takes_a_while_starts_nothing_while_it_is_awaited(world):
    dead_account(world, slow_refusal=True)
    t = world.terminal("connect", "chatgpt")
    assert wait_until(lambda: (world.bin / "ngrok.waiting").exists(), 25), "the stub never reached its wait"
    assert not wait_until(lambda: start_calls(world), 3), "Intendora was started while ngrok had not answered"
    assert nothing_of_the_start_was_said(t.text), t.text
    (world.bin / "gate").write_text("open")
    walk_to_the_prompt(t)
    t.send(NEW_KEY)
    k6_asked(t)
    t.send("")
    t.asked(ADDRESS_PREFIX)
    in_order_once(t.text, word("K1"), STORE_LINE, PAGE_LINE, ADDRESS_PREFIX)
    assert t.interrupt() == 0


def test_without_a_terminal_a_dead_key_starts_nothing_and_says_none_of_the_starts_lines(world):
    dead_account(world)
    out = world.plain("connect", "chatgpt")
    assert out.returncode == 2, out.stderr
    assert start_calls(world) == [], "Intendora was started for a run that could not go on"
    assert nothing_of_the_start_was_said(out.stdout + out.stderr), out.stdout + out.stderr


def test_without_a_terminal_a_live_key_still_prints_the_starts_lines_once(world):
    dead_account(world, good_token=OLD_KEY)
    s = world.share("connect", "chatgpt")
    assert s.wait_for(ADDRESS_PREFIX, 25), s.text
    in_order_once(s.text, STORE_LINE, PAGE_LINE, ADDRESS_PREFIX)
    assert s.interrupt() == 0


@pytest.mark.parametrize("where", ["account", "saved"])
def test_a_key_refused_twice_starts_intendora_never_and_prints_none_of_its_lines(world, where):
    bad = "none" + "-" + "will" + "-" + "match"
    dead_account(world, good_token=bad) if where == "account" else dead_saved_setup(world, good_token=bad)
    t = world.terminal("connect", "chatgpt")
    walk_to_the_prompt(t)
    t.send(NEW_KEY)
    if where == "account":
        k6_asked(t)
        t.send("")
    t.asked(word("K4"))
    assert t.finish() == 2, t.text
    assert start_calls(world) == [], "Intendora was started for a tunnel that never opened"
    assert nothing_of_the_start_was_said(t.text), t.text


@pytest.mark.parametrize("mode", ["account_busy", "badtoken"])
def test_a_busy_account_and_a_malformed_key_start_intendora_never(world, mode):
    dead_saved_setup(world, ngrok_mode=mode)
    t = world.terminal("connect", "chatgpt")
    t.finish()
    assert start_calls(world) == [], f"Intendora was started although ngrok said {mode}"
    assert nothing_of_the_start_was_said(t.text), t.text


# ================================================================ finding 2: Control-C at each question


@pytest.mark.parametrize("app", FILE_APPS)
@pytest.mark.parametrize("existing", [True, False])
def test_control_c_at_the_consent_stops_with_one_line_and_leaves_the_files_and_the_store_as_they_were(
    world, app, existing
):
    port = world.service()
    target = app_file(world.home, app)
    if existing:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(TWO_SERVERS, indent=2) + "\n")
        target.chmod(0o644)
    before_tree, before_bytes = tree(world.home), target.read_bytes() if existing else None
    t = world.terminal("connect", app)
    if existing:
        consent_asked(t)
    else:
        assert t.read_until(r"Go ahead\?", 25), t.text
    control_c(t)
    assert_stopped(t)
    assert tree(world.home) == before_tree, "a file or a backup was made"
    if existing:
        assert target.read_bytes() == before_bytes
    assert connections(port) == [], "a token was made before the last yes and left live"


@pytest.mark.parametrize("app", FILE_APPS)
def test_the_same_consent_answered_with_return_still_writes_and_exits_0(world, app):
    # the allowed twin: Control-C is refused as a stop, not the whole question
    port = world.service()
    t = world.terminal("connect", app)
    assert t.read_until(r"Go ahead\?", 25), t.text
    t.send("")
    assert t.finish() == 0, t.text
    assert app_file(world.home, app).exists()
    assert len(connections(port)) == 1
    assert STOPPED not in squash(t.text)


@pytest.mark.parametrize("stage", ["consent", "replace"])
def test_control_c_at_claude_codes_questions_runs_nothing_and_makes_no_token(world, stage):
    port = world.service()
    world.claude_scenario(get_exit=0 if stage == "replace" else 1)
    t = world.terminal("connect", "claude-code")
    t.asked(word("CC_CONSENT"))
    if stage == "replace":
        t.send("")
        t.asked(word("CC_REPLACE"))
    control_c(t)
    assert_stopped(t)
    ran = [c[:2] for c in world.claude_calls() if c[:2] in (["mcp", "add"], ["mcp", "remove"])]
    if stage == "consent":
        assert ran == []
    assert ["mcp", "add"] not in ran, "claude mcp add ran after Control-C"
    assert ["mcp", "remove"] not in ran, "the existing server was removed after Control-C"
    assert connections(port) == [], "a token was made before the last yes and left live"


def test_control_c_at_the_node_question_stops_with_one_line_and_changes_nothing(tmp_path):
    with guide_world(tmp_path, npx=False, ngrok=False, tailscale=False) as w:
        port = w.service()
        before = tree(w.home)
        t = w.terminal("connect", "claude-desktop")
        t.asked(word("NEED_NODE"))
        control_c(t)
        assert_stopped(t)
        assert tree(w.home) == before and connections(port) == []


def test_k6_control_c_leaves_ngroks_settings_and_share_json_as_they_were_and_starts_nothing(world):
    path = dead_account(world)
    original, mode = path.read_bytes(), stat.S_IMODE(path.stat().st_mode)
    shared = (world.data / "share.json").read_bytes()
    t = world.terminal("connect", "chatgpt")
    walk_to_the_prompt(t)
    t.send(NEW_KEY)
    k6_asked(t)
    control_c(t)
    assert_stopped(t)
    assert (path.read_bytes(), stat.S_IMODE(path.stat().st_mode)) == (original, mode)
    assert sorted(p.name for p in path.parent.iterdir()) == ["ngrok.yml"], "a backup was made"
    assert (world.data / "share.json").read_bytes() == shared
    assert files_holding(world.data, NEW_KEY) == [] and files_holding(path.parent, NEW_KEY) == []
    assert start_calls(world) == []


@pytest.mark.parametrize("where", ["account", "saved"])
def test_control_c_at_the_hidden_key_prompt_changes_no_file_and_starts_nothing(world, where):
    path = dead_account(world) if where == "account" else dead_saved_setup(world)
    share = world.data / "share.json"
    before = (path.read_bytes(), share.read_bytes())
    t = world.terminal("connect", "chatgpt")
    walk_to_the_prompt(t)
    control_c(t)
    assert_stopped(t)
    assert (path.read_bytes(), share.read_bytes()) == before
    assert start_calls(world) == []
    assert all(not alive(c["pid"]) for c in calls(world.bin, "ngrok") if c["argv"][:1] == ["http"])


def test_the_hidden_key_prompt_answered_still_goes_on(world):
    # the allowed twin of the two checks above
    dead_saved_setup(world)
    t = world.terminal("connect", "chatgpt")
    walk_to_the_prompt(t)
    t.send(NEW_KEY)
    t.asked(ADDRESS_PREFIX)
    assert STOPPED not in squash(t.text)
    assert t.interrupt() == 0


def test_control_c_at_the_first_run_key_prompt_saves_nothing(world):
    world.scenario(ts_state="Stopped")
    t = world.terminal("connect", "chatgpt", "--ngrok")
    assert t.read_until(r"ngrok authtoken \(not shown\)", 25), t.text
    assert t.wait_for_echo_off()
    control_c(t)
    assert_stopped(t)
    assert not (world.data / "share.json").exists()
    assert all(c["argv"][:1] != ["http"] for c in calls(world.bin, "ngrok"))


def test_control_c_at_the_first_run_domain_prompt_saves_nothing(world):
    world.scenario(ts_state="Stopped")
    t = world.terminal("connect", "chatgpt", "--ngrok")
    assert t.wait_for_echo_off()
    t.send(TOKEN)
    assert t.read_until(r"ngrok domain:", 25), t.text
    control_c(t)
    assert_stopped(t)
    assert not (world.data / "share.json").exists(), "a setup was saved although it was never finished"
    assert files_holding(world.data, TOKEN) == []


def test_control_c_at_the_domain_question_of_an_ngrok_account_saves_nothing(world):
    world.scenario(ts_state="Stopped", ngrok_config="token")
    t = world.terminal("connect", "chatgpt")
    assert t.read_until(r"ngrok domain:", 25), t.text
    control_c(t)
    assert_stopped(t)
    assert not (world.data / "share.json").exists()
    assert all(c["argv"][:1] != ["http"] for c in calls(world.bin, "ngrok"))


def test_the_domain_question_answered_still_goes_on(world):
    # the allowed twin
    world.scenario(ts_state="Stopped", ngrok_config="token")
    t = world.terminal("connect", "chatgpt")
    assert t.read_until(r"ngrok domain:", 25), t.text
    t.send(DOMAIN)
    t.asked(ADDRESS_PREFIX)
    assert t.interrupt() == 0


def test_control_c_at_a_running_tunnel_is_still_a_normal_stop_with_exit_0_and_no_stopped_line(world):
    dead_saved_setup(world, good_token=TOKEN)
    t = world.terminal("connect", "chatgpt")
    t.asked(ADDRESS_PREFIX)
    control_c(t)
    assert t.finish() == 0, t.text
    assert STOPPED not in squash(t.text), "Control-C at a running tunnel claimed that nothing was changed"
    assert "Traceback" not in t.text
