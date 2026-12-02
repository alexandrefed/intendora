"""Slice 1 (plan sections 4 and 8): `intendora connect <web AI>` opens the public address in the same terminal and walks the person through it.

Keys added to `connect`: chatgpt, claude-web, other-web, with the flags --tailscale, --ngrok, --reset and --save; `connect --list` names all
eight. `intendora share` stays as a hidden alias that says it was renamed and then runs the same route. Every check runs the real command in
a child process with the stub `ngrok` and `tailscale` of support_share_auto.py and the fake start of support_share.py (the child's whole
PATH is the stub folder, so no real tunnel is ever reached). Each refusal sits next to the allowed case that proves it is not a refusal of
everything. The checks of the dead ngrok key (ERR_NGROK_107) are in test_connect_dead_ngrok_key.py.

Where the plan is silent, the tests pin: the address line, the steps, the code line, the Connected line and the closing line come in that
order; the steps may print `{url}` with or without `/mcp` in the constant (either is accepted, the printed address is pinned by the address
line); without a terminal nothing is asked.
"""

import json
import re

import pytest
from support_connect_followups import PAGE_LINE, STORE_LINE, in_order_once
from support_guide import funnel_runs, guide_world, ngrok_http_calls, squash, wait_for_http_calls, word
from support_share import CODE_LINE, DOMAIN, TOKEN, TS_NAME, calls, flag_value, wait_until

BASE = f"https://{TS_NAME}"
ADDRESS = f"Add a connector named Intendora in your AI app with this address: {BASE}/mcp"
CONNECTED = "Connected: {ai}. Disconnect it any time on the page, under Connected AIs."
SAY_NGROK_SAVED = "Using ngrok (the setup Intendora saved)"
SAY_TAILSCALE = "Using your Tailscale (Funnel): the address stays the same every time"
SAY_NGROK_BUSY = (
    "Your ngrok account is already in use by another program (the free plan allows one at a time). "
    "Stop it, or use Tailscale: intendora connect --tailscale"
)
CONNECTOR = re.compile(r"Add a connector named Intendora in your AI app with this address: (https://\S+/mcp)")
NGROK_FLOOR = (
    3,
    16,
    0,
)  # --url does not exist below this ngrok (its changelog); the one place the threshold is written in the tests
BELOW_FLOOR = [
    f"{NGROK_FLOOR[0]}.{NGROK_FLOOR[1] - 1}.9",
    "3.9.12",
    "2.3.40",
]  # 3.9.12 is "older" by number, not by text
AT_OR_ABOVE_FLOOR = [".".join(map(str, NGROK_FLOOR)), "3.39.13", "4.0.0"]
INSTALL_LINES = ("brew install ngrok", "winget install ngrok.ngrok", "ngrok.com/download")
EIGHT_KEYS = ["claude-code", "claude-desktop", "cursor", "vscode", "gemini-cli", "chatgpt", "claude-web", "other-web"]


@pytest.fixture
def world(tmp_path):
    with guide_world(tmp_path) as w:
        yield w


def saved_setup(w):
    path = w.data / "share.json"
    path.write_text(json.dumps({"ngrok_authtoken": TOKEN, "ngrok_domain": DOMAIN}))
    path.chmod(0o600)


def steps(name, url=BASE):
    """The constant `name` with the address filled: the plan leaves open whether `{url}` carries `/mcp`, so both are returned."""
    return [word(name, url=url), word(name, url=f"{url}/mcp")]


def assert_in_order(text, *parts):
    """`parts` in order; a part given as a list is a set of accepted spellings (the first one found is taken)."""
    flat = squash(text)
    at = 0
    for part in parts:
        options = part if isinstance(part, list) else [part]
        found = [(flat.find(squash(o), at), o) for o in options if flat.find(squash(o), at) >= 0]
        assert found, f"missing, or out of order: {squash(options[0])[:200]!r}\n--- output ---\n{flat}"
        index, option = min(found)
        at = index + len(squash(option))


# ---------------------------------------------------------------- what the person sees, per web AI


def test_chatgpt_prints_the_address_the_steps_the_code_the_connected_line_and_what_to_send_in_order(world):
    t = world.terminal("connect", "chatgpt")
    t.asked(word("AFTER_CHATGPT"))
    in_order_once(  # follow-up 1: the start's own lines are said once, in front of the address (the first match of a part is not enough)
        t.text,
        SAY_TAILSCALE,
        STORE_LINE,
        PAGE_LINE,
        ADDRESS,
        steps("STEPS_CHATGPT"),
        CODE_LINE,
        CONNECTED.format(ai="ChatGPT (chatgpt.com)"),
        word("AFTER_CHATGPT"),
    )
    assert "send: Set up my Intendora" in t.text  # the product's trigger phrase, typed on purpose
    assert word("STEPS_CLAUDE_WEB", url=BASE).splitlines()[0].strip() not in t.text, (
        "Claude's steps were given for ChatGPT"
    )
    assert t.interrupt() == 0


def test_claude_web_prints_its_own_steps_and_its_own_closing_line(world):
    t = world.terminal("connect", "claude-web", START_STUB_AI="Claude (claude.ai)")
    t.asked(word("AFTER_CLAUDE_WEB"))
    in_order_once(
        t.text,
        STORE_LINE,
        PAGE_LINE,
        ADDRESS,
        steps("STEPS_CLAUDE_WEB"),
        CODE_LINE,
        CONNECTED.format(ai="Claude (claude.ai)"),
        word("AFTER_CLAUDE_WEB"),
    )
    assert "send: Set up my Intendora" in t.text
    # must-refuse beside the allow: ChatGPT's own words are not here
    assert word("STEPS_CHATGPT", url=BASE).splitlines()[0].strip() not in t.text
    assert word("AFTER_CHATGPT") not in squash(t.text)
    assert t.interrupt() == 0


def test_another_web_ai_gets_the_general_steps(world):
    t = world.terminal("connect", "other-web", START_STUB_AI="Gemini (gemini.google.com)")
    t.asked(word("AFTER_OTHER_WEB"))
    assert_in_order(
        t.text,
        ADDRESS,
        steps("STEPS_OTHER_WEB"),
        CODE_LINE,
        CONNECTED.format(ai="Gemini (gemini.google.com)"),
        word("AFTER_OTHER_WEB"),
    )
    assert word("AFTER_CHATGPT") not in squash(t.text) and word("AFTER_CLAUDE_WEB") not in squash(t.text)
    assert t.interrupt() == 0


def numbered_steps(text):
    """The step lines printed between the address line and the sign-in code, without their numbers (the numbers follow the lines kept)."""
    flat = text.replace("\r", "")
    start = flat.index("Add a connector named Intendora")
    block = flat[flat.index("\n", start) + 1 : flat.index(CODE_LINE, start)]
    return [re.sub(r"^\d+\.\s+", "", line.strip()) for line in block.splitlines() if line.strip()]


@pytest.mark.parametrize("app, after", [("chatgpt", "AFTER_CHATGPT"), ("claude-web", "AFTER_CLAUDE_WEB")])
def test_the_steps_are_the_same_whichever_tunnel_carries_them_except_the_ngrok_warning_page_step(tmp_path, app, after):
    # Pinned change (slice 2 review finding 9): the ngrok warning-page step is printed on the ngrok route only. Before, the steps were
    # identical on both routes. Everything else must still be identical, and the steps stay numbered 1..N on both.
    with guide_world(tmp_path) as w:
        saved_setup(w)
        ngrok = w.terminal("connect", app, "--ngrok")
        ngrok.asked(word(after))
        ngrok_text = ngrok.text
        assert ngrok.interrupt() == 0
        tailscale = w.terminal("connect", app, "--tailscale")
        tailscale.asked(word(after))
        tailscale_text = tailscale.text
        assert tailscale.interrupt() == 0
    on_ngrok = [line.replace(f"https://{DOMAIN}", "<url>") for line in numbered_steps(ngrok_text)]
    on_tailscale = [line.replace(BASE, "<url>") for line in numbered_steps(tailscale_text)]
    warning = [line for line in on_ngrok if "warning page" in line]
    assert len(warning) == 1, f"the ngrok route must have its warning-page step once: {on_ngrok}"
    assert not [line for line in on_tailscale if "warning page" in line or "ngrok" in line.lower()], on_tailscale
    assert [line for line in on_ngrok if line != warning[0]] == on_tailscale, (
        "the other steps differ between the routes"
    )
    for text in (ngrok_text, tailscale_text):
        numbers = [
            int(m.group(1))
            for m in re.finditer(r"^\s+(\d+)\. ", text.replace("\r", "")[text.index("Add a connector") :], re.M)
        ]
        assert numbers == list(range(1, len(numbers) + 1)), f"the steps have a gap: {numbers}"
    assert_in_order(ngrok_text, f"with this address: https://{DOMAIN}/mcp", CODE_LINE, word(after))
    assert_in_order(tailscale_text, f"with this address: {BASE}/mcp", CODE_LINE, word(after))


# ---------------------------------------------------------------- the flags


def test_ngrok_flag_with_a_saved_setup_uses_ngrok_although_tailscale_is_ready(world):
    saved_setup(world)
    t = world.terminal("connect", "chatgpt", "--ngrok")
    t.asked("Add a connector named Intendora in your AI app")
    assert wait_for_http_calls(world), "ngrok was never started"
    assert flag_value(ngrok_http_calls(world)[0]["argv"], "--url") == DOMAIN
    assert funnel_runs(world) == [], "Funnel was started although ngrok was asked for"
    assert SAY_NGROK_SAVED in t.text and TOKEN not in t.text
    assert t.interrupt() == 0


def test_tailscale_flag_uses_funnel_although_a_ngrok_setup_is_saved(world):
    # the allowed twin of the test above: the other flag takes the other tunnel
    saved_setup(world)
    t = world.terminal("connect", "chatgpt", "--tailscale")
    t.asked(ADDRESS)
    assert wait_until(lambda: funnel_runs(world))
    assert ngrok_http_calls(world) == []
    assert SAY_TAILSCALE in t.text
    assert t.interrupt() == 0


def test_a_ngrok_account_that_is_busy_gets_the_reworded_line_naming_connect_and_no_key_prompt(world):
    saved_setup(world)
    world.scenario(ngrok_mode="account_busy")
    t = world.terminal("connect", "chatgpt")
    t.asked(SAY_NGROK_BUSY)
    assert t.finish() == 2, t.text
    assert word("K3") not in squash(t.text) and word("K1") not in squash(t.text), "a busy account is not a dead key"
    assert "intendora share" not in t.text
    assert funnel_runs(world) == [], "it moved to Tailscale on its own"


def test_a_malformed_key_still_gets_the_reset_advice_naming_connect(world):
    # the allowed twin of the busy line: 105 is a different problem and gets different words
    saved_setup(world)
    world.scenario(ngrok_mode="badtoken")
    t = world.terminal("connect", "chatgpt")
    t.asked("intendora connect --reset")
    t.finish()
    assert SAY_NGROK_BUSY not in t.text and word("K1") not in squash(t.text)
    assert "intendora share" not in t.text
    assert TOKEN not in t.text


def test_reset_forgets_the_saved_setup_and_touches_neither_tunnel(world):
    saved_setup(world)
    out = world.plain("connect", "--reset")
    assert out.returncode == 0, out.stderr
    assert "Forgot the saved ngrok setup." in out.stdout
    assert not (world.data / "share.json").exists()
    assert world.calls("ngrok") == [] and world.calls("tailscale") == []
    again = world.plain("connect", "--reset")  # the allowed twin: nothing saved is not an error
    assert again.returncode == 0 and "No ngrok setup was saved." in again.stdout


# ---------------------------------------------------------------- without a terminal


def test_without_a_terminal_and_without_a_setup_it_exits_2_with_the_setup_message_and_runs_nothing(tmp_path):
    with guide_world(tmp_path, tailscale=False) as w:
        out = w.plain("connect", "chatgpt")
        assert out.returncode == 2, out.stdout + out.stderr
        assert "share_needs_setup" in out.stderr
        assert "INTENDORA_NGROK_AUTHTOKEN" in out.stderr and "INTENDORA_NGROK_DOMAIN" in out.stderr
        assert ngrok_http_calls(w) == [] and calls(w.start_folder, "start") == []


def test_without_a_terminal_the_environment_is_a_setup(tmp_path):
    # the allowed twin: the same command with the two variables set goes on
    with guide_world(tmp_path, tailscale=False) as w:
        s = w.share("connect", "chatgpt", INTENDORA_NGROK_AUTHTOKEN=TOKEN, INTENDORA_NGROK_DOMAIN=DOMAIN)
        assert s.wait_for(CONNECTOR.pattern, 25), s.text
        assert flag_value(ngrok_http_calls(w)[0]["argv"], "--url") == DOMAIN
        assert TOKEN not in s.text
        assert s.interrupt() == 0


def test_without_a_terminal_a_ready_tailscale_is_used(world):
    s = world.share("connect", "chatgpt")
    assert s.wait_for(CONNECTOR.pattern, 25), s.text
    assert wait_until(lambda: funnel_runs(world))
    assert s.interrupt() == 0


def test_a_domain_example_in_the_refusal_is_a_dev_domain_not_an_app_domain(tmp_path):
    with guide_world(tmp_path, tailscale=False) as w:
        out = w.plain("connect", "chatgpt", INTENDORA_NGROK_AUTHTOKEN=TOKEN, INTENDORA_NGROK_DOMAIN="https://nope/")
        assert out.returncode == 2, out.stderr
        assert "ngrok-free.dev" in out.stderr and "ngrok-free.app" not in out.stderr, out.stderr
        assert ngrok_http_calls(w) == []


# ---------------------------------------------------------------- the first run's words (N1 to N4)


def test_the_first_run_says_every_free_account_already_has_a_dev_domain(tmp_path):
    with guide_world(tmp_path, tailscale=False) as w:
        t = w.terminal("connect", "chatgpt")
        t.asked("ngrok authtoken (not shown):")
        flat = squash(t.text)
        for line in (
            "ChatGPT and the other web AIs need a public address for Intendora. It uses a free ngrok account: one address that never changes.",
            "1. Sign up or sign in: dashboard.ngrok.com/signup",
            "2. Copy your authtoken: dashboard.ngrok.com/get-started/your-authtoken",
            "3. Copy your domain: dashboard.ngrok.com/domains (every free account already has one, such as quiet-otter-17.ngrok-free.dev; you create nothing)",
        ):
            assert squash(line) in flat, f"missing: {line}\n{flat}"
        assert "You need two things" not in flat and "ngrok-free.app" not in flat, (
            "the old sign-up words are still there"
        )
        t.close()


# ---------------------------------------------------------------- `share` folds into `connect`


def test_share_says_it_was_renamed_on_stderr_and_still_does_its_work(world):
    saved_setup(world)
    out = world.plain("share", "--reset")
    assert out.returncode == 0, out.stderr
    assert word("SHARE_RENAMED") in out.stderr and word("SHARE_RENAMED") not in out.stdout
    assert "Forgot the saved ngrok setup." in out.stdout
    assert not (world.data / "share.json").exists()
    # the allowed twin: `connect` does not say it
    assert word("SHARE_RENAMED") not in world.plain("connect", "--reset").stderr


def test_share_runs_the_same_route_as_connect_chatgpt(world):
    s = world.share("share")
    assert s.wait_for(CONNECTOR.pattern, 25), s.text
    assert word("SHARE_RENAMED") in s.text
    assert wait_until(lambda: funnel_runs(world))
    assert s.interrupt() == 0


def test_share_is_not_in_the_help_and_connect_lists_all_eight_keys_and_its_flags(world):
    top = world.plain("--help")
    assert top.returncode == 0, top.stderr
    assert not re.search(r"^\s+share\s+\S", top.stdout, re.MULTILINE), "`share` is still listed in the help"
    assert not re.search(r"\{[^}]*\bshare\b[^}]*\}", top.stdout), (
        "`share` is still in the braces of the usage or of the positional list"
    )
    assert re.search(r"\bconnect\b", top.stdout), "the braces check must be able to see a command that is there"
    assert "a tunnel to it" not in top.stdout
    assert re.search(r"^\s+intendora connect\s+\S", top.stdout, re.MULTILINE), "`connect` is not listed"
    listed = world.plain("connect", "--list")
    assert listed.returncode == 0, listed.stderr
    for key in EIGHT_KEYS:
        assert key in listed.stdout, (key, listed.stdout)
    helped = world.plain("connect", "--help")
    for flag in ("--tailscale", "--ngrok", "--reset", "--save"):
        assert flag in helped.stdout, (flag, helped.stdout)


def test_an_unknown_app_still_exits_2_and_lists_the_known_ones_including_the_web_ones(world):
    out = world.plain("connect", "notepad")
    assert out.returncode == 2 and out.stdout.strip() == ""
    for key in EIGHT_KEYS:
        assert key in out.stderr, (key, out.stderr)


# ---------------------------------------------------------------- ngrok's version: below the floor, update first


def a_ngrok_route(w, route):
    """`saved`: Intendora's own setup; `account`: the ngrok account already on this computer (its domain known)."""
    if route == "saved":
        saved_setup(w)
    else:
        (w.data / "share.json").write_text(json.dumps({"ngrok_domain": DOMAIN}))


@pytest.mark.parametrize("route", ["saved", "account"])
@pytest.mark.parametrize("version", BELOW_FLOOR)
def test_an_ngrok_below_the_floor_gets_the_update_line_with_the_install_lines_exit_2_and_nothing_started(
    world, route, version
):
    a_ngrok_route(world, route)
    world.scenario(ts_state="Stopped", ngrok_config="token" if route == "account" else "none", ngrok_version=version)
    out = world.plain("connect", "chatgpt")
    said = squash(out.stdout + out.stderr)
    assert out.returncode == 2, said
    assert squash(word("NGROK_TOO_OLD", version=version)) in said, said
    for line in INSTALL_LINES:
        assert line in said, (line, said)
    assert ngrok_http_calls(world) == [] and calls(world.start_folder, "start") == [] and funnel_runs(world) == []
    assert TOKEN not in said


@pytest.mark.parametrize("route", ["saved", "account"])
@pytest.mark.parametrize("version", AT_OR_ABOVE_FLOOR)
def test_an_ngrok_at_or_above_the_floor_runs_with_no_update_line(world, route, version):
    # the allowed twin: 3.16.0 itself and everything newer proceed
    a_ngrok_route(world, route)
    world.scenario(ts_state="Stopped", ngrok_config="token" if route == "account" else "none", ngrok_version=version)
    s = world.share("connect", "chatgpt")
    assert s.wait_for(CONNECTOR.pattern, 25), s.text
    assert word("NGROK_TOO_OLD", version=version)[:30] not in s.text
    assert ngrok_http_calls(world)
    assert s.interrupt() == 0
