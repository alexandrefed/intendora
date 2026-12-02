"""`intendora share` with no flag picks its own tunnel.

Order: Intendora's own saved ngrok setup (it matters from the second run on: a returning user keeps the same address), else for a new
user the person's Tailscale, else the ngrok account already on the computer when it makes sense, else the easiest ngrok first run.

Every check runs the real command in a child process with stub `tailscale` and `ngrok` programs (see support_share_auto.py for
what the stubs print and how a scenario is set). The fake start is the one from support_share.py. Each refusing case sits next to
the allowed case that proves the refusal is not a refusal of everything.
"""

import contextlib
import json
import re

import pytest
from support_share import (
    DOMAIN,
    TOKEN,
    Share,
    Terminal,
    alive,
    calls,
    flag_value,
    main_call,
    make_start,
    run_share,
    share_env,
    stop_leftovers,
    wait_until,
)
from support_share_auto import CFG_TOKEN, FUNNEL_LINK, TS_NAME, make_auto_bin, set_scenario

# ---------------------------------------------------------------- the words the person reads (the owner vetoes these)
SAY_NGROK_SAVED = "Using ngrok (the setup Intendora saved)"
SAY_TAILSCALE = "Using your Tailscale (Funnel): the address stays the same every time"
SAY_NGROK_OWN = "Using your ngrok account; Intendora gets its own address on it"
SAY_EASIEST = (
    "No Tailscale or ngrok is set up yet. ngrok is the easiest stable option: "
    "a free account gives you one address that never changes."
)
SAY_ALREADY_TAILSCALE = "Already use Tailscale? Start it and run it again."
SAY_FUNNEL_OFF = (
    "Tailscale Funnel is not switched on for your tailnet yet. Open this link once, switch it on, then run it again:"
)
SAY_PORT_BUSY = (
    "Tailscale already serves something on port 443 of this computer, so Funnel is not used: it would replace it."
)
SAY_TAILSCALE_NOT_READY = "Tailscale is not running or not signed in. Start it and sign in, then run it again."
SAY_NGROK_BUSY = (
    "Your ngrok account is already in use by another program (the free plan allows one at a time). "
    "Stop it, or use Tailscale: intendora connect --tailscale"
)
SAY_DOMAIN_BUSY = "That ngrok address is already in use by another tunnel. Stop it, or use Tailscale."
AUTHTOKEN_PROMPT = "ngrok authtoken (not shown): "
DOMAIN_PROMPT = "ngrok domain: "
AUTHTOKEN_LINK = "dashboard.ngrok.com/get-started/your-authtoken"

CONNECTOR = r"Add a connector named Intendora in your AI app with this address: (https://\S+/mcp)\s*$"
STOP_LINE = "Press Control-C to stop (the Control key, also on a Mac)."


@pytest.fixture(autouse=True)
def short_waits(monkeypatch):
    """A line that never comes is a failure after 25 seconds, not 60: there are many refusing cases here."""
    read_until, wait_for = Terminal.read_until, Share.wait_for
    monkeypatch.setattr(Terminal, "read_until", lambda self, pattern, timeout=25: read_until(self, pattern, timeout))
    monkeypatch.setattr(Share, "wait_for", lambda self, pattern, timeout=25: wait_for(self, pattern, timeout))


@pytest.fixture
def world(tmp_path):
    """A home, the stub folder (both stubs, Tailscale ready, no ngrok config), the fake start; every process is ended at the end."""
    home = tmp_path / "home"
    home.mkdir()
    bin_folder = make_auto_bin(tmp_path)
    start_folder, start_command = make_start(tmp_path)
    started = []

    class World:
        pass

    w = World()
    w.home, w.bin, w.start_folder, w.start_command, w.tmp = home, bin_folder, start_folder, start_command, tmp_path
    w.env = lambda **more: share_env(home, bin_folder, start_command, **more)
    w.scenario = lambda **kw: set_scenario(bin_folder, tmp_path, **kw)
    w.share = lambda *args: started.append(Share(w.env(), *args)) or started[-1]
    w.terminal = lambda *args: started.append(Terminal(w.env(), *args)) or started[-1]
    try:
        yield w
    finally:
        for s in started:
            with contextlib.suppress(Exception):  # go on to the next one
                s.kill() if hasattr(s, "kill") else s.close()
        stop_leftovers(bin_folder, start_folder)


def saved_setup(w):
    path = w.home / "share.json"
    path.write_text(json.dumps({"ngrok_authtoken": TOKEN, "ngrok_domain": DOMAIN}))
    path.chmod(0o600)


def funnel_runs(w):
    """The calls that run a Funnel (`funnel <port>`), not the ones that only ask its status."""
    return [c for c in calls(w.bin, "tailscale") if c["argv"][:1] == ["funnel"] and "status" not in c["argv"]]


def ngrok_http(w):
    return wait_until(lambda: main_call(w.bin, "ngrok", "http"), timeout=25)


def ngrok_http_now(w):
    return main_call(w.bin, "ngrok", "http")


def start_calls(w):
    return calls(w.start_folder, "start")


def nothing_started(w):
    assert start_calls(w) == [], "Intendora was started although share stopped"
    assert funnel_runs(w) == [], "a Funnel was started although share stopped"
    assert ngrok_http_now(w) is None, "ngrok was started although share stopped"


def up(s):
    assert s.wait_for(CONNECTOR), f"share never printed the connector address:\n{s.text}"


RENAMED = (
    "`intendora share` is now part of `intendora connect`."  # said first on stderr once `share` is the hidden alias
)


def first_line(text):
    """The first line the person is told about the way chosen: the renaming notice of the alias does not count."""
    lines = [ln for ln in text.replace("\r", "").lstrip().splitlines() if ln.strip() != RENAMED]
    return lines[0]


def no_secret_anywhere(w, text):
    for secret in (TOKEN, CFG_TOKEN):
        assert secret not in text, "a token was printed"
    for call in start_calls(w):
        assert not any(CFG_TOKEN in a or TOKEN in a for a in call["argv"]), "a token is on Intendora's command line"
        assert call["env"]["NGROK_AUTHTOKEN"] is None


# ---------------------------------------------------------------- 1: Intendora's own ngrok setup wins
def test_a_saved_ngrok_setup_is_used_even_when_tailscale_is_ready_and_it_says_so_first(world):
    saved_setup(world)
    s = world.share()
    up(s)
    assert first_line(s.text).startswith(SAY_NGROK_SAVED), s.text
    assert TOKEN not in " ".join(ngrok_http(world)["argv"]), "the token is on ngrok's command line"
    assert funnel_runs(world) == [], "Funnel was started although Intendora has its own ngrok setup"
    assert SAY_TAILSCALE not in s.text
    assert s.interrupt() == 0


def test_the_ngrok_variables_count_as_a_setup_of_its_own_and_beat_tailscale(world):
    s = Share(world.env(INTENDORA_NGROK_AUTHTOKEN=TOKEN, INTENDORA_NGROK_DOMAIN=DOMAIN))
    try:
        up(s)
        assert first_line(s.text).startswith(SAY_NGROK_SAVED), s.text
        assert funnel_runs(world) == []
        assert flag_value(ngrok_http(world)["argv"], "--url") == DOMAIN
    finally:
        s.kill()


# ---------------------------------------------------------------- 2: a ready Tailscale is used
def test_a_ready_tailscale_is_used_on_443_and_it_says_so_first(world):
    s = world.share()
    up(s)
    assert first_line(s.text).startswith(SAY_TAILSCALE), s.text
    start = wait_until(lambda: start_calls(world))[0]["argv"]
    assert flag_value(start, "--public-url") == f"https://{TS_NAME}", "the address is not the plain https name on 443"
    port = flag_value(start, "--public-port")
    run = wait_until(lambda: funnel_runs(world))[0]
    assert run["argv"][-1] == port
    https = flag_value(run["argv"], "--https")
    assert https in (None, "443"), f"Funnel was asked for {https}, cloud AIs need 443"
    assert ngrok_http_now(world) is None, "ngrok was started although Tailscale was chosen"
    assert re.search(re.escape(f"https://{TS_NAME}/mcp"), s.text)
    pid, start_pid = run["pid"], start_calls(world)[0]["pid"]
    assert s.interrupt() == 0
    assert wait_until(lambda: not alive(pid) and not alive(start_pid))


def test_funnel_that_listens_on_8443_only_leaves_443_free_so_it_is_used(world):
    world.scenario(funnel="on8443")
    s = world.share()
    up(s)
    assert first_line(s.text).startswith(SAY_TAILSCALE), s.text
    assert wait_until(lambda: funnel_runs(world))
    assert s.interrupt() == 0


@pytest.mark.parametrize("state", ["NeedsLogin", "Stopped"])
def test_a_tailscale_that_is_not_running_or_not_signed_in_is_not_used(world, state):
    world.scenario(ts_state=state, ngrok_config="token")
    t = world.terminal()
    assert t.read_until(re.escape(DOMAIN_PROMPT)), t.out
    assert funnel_runs(world) == [], "Funnel was started although Tailscale is not ready"
    assert first_line(t.out).startswith(SAY_NGROK_OWN), t.out
    t.send(DOMAIN)
    assert t.read_until(CONNECTOR), t.out
    t.interrupt()


def test_a_tailnet_that_has_not_opted_in_to_funnel_gets_the_link_and_a_plain_message_and_nothing_starts(world):
    world.scenario(funnel="notoptedin", ngrok_config="token")
    out = run_share(world.env())
    text = out.stdout + out.stderr
    assert out.returncode == 2, text
    assert SAY_FUNNEL_OFF in text
    assert FUNNEL_LINK in text
    nothing_started(world)


def test_when_443_already_serves_something_it_says_so_and_does_not_replace_it(world):
    world.scenario(funnel="busy", ngrok_config="token")
    t = world.terminal()
    assert t.read_until(re.escape(DOMAIN_PROMPT)), t.out
    assert SAY_PORT_BUSY in t.out.replace("\r", ""), t.out
    assert funnel_runs(world) == [], "Funnel was started on a machine whose 443 is already served"
    t.send(DOMAIN)
    assert t.read_until(CONNECTOR), t.out
    assert flag_value(ngrok_http(world)["argv"], "--url") == DOMAIN
    t.interrupt()


# ---------------------------------------------------------------- 3: the ngrok account already on the computer
def test_the_ngrok_account_on_the_computer_is_reused_and_only_the_domain_is_asked(world):
    world.scenario(ts_state="Stopped", ngrok_config="token")
    t = world.terminal()
    assert t.read_until(re.escape(DOMAIN_PROMPT)), t.out
    assert first_line(t.out).startswith(SAY_NGROK_OWN), t.out
    assert AUTHTOKEN_PROMPT not in t.out and AUTHTOKEN_LINK not in t.out, "it asked for a token ngrok already has"
    assert SAY_EASIEST not in t.out
    t.send(DOMAIN)
    assert t.read_until(CONNECTOR), t.out
    call = ngrok_http(world)
    assert flag_value(call["argv"], "--url") == DOMAIN
    assert CFG_TOKEN not in " ".join(call["argv"]), "the token is on ngrok's command line"
    assert call["env"]["NGROK_AUTHTOKEN"] in (None, CFG_TOKEN)
    no_secret_anywhere(world, t.out)
    assert main_call(world.bin, "ngrok", "config")["argv"] == ["config", "check"]
    t.interrupt()


def test_the_domain_asked_once_is_remembered_so_the_next_run_asks_nothing(world):
    world.scenario(ts_state="Stopped", ngrok_config="token")
    t = world.terminal()
    assert t.read_until(re.escape(DOMAIN_PROMPT)), t.out
    t.send(DOMAIN)
    assert t.read_until(CONNECTOR), t.out
    t.interrupt()
    before = len([c for c in calls(world.bin, "ngrok") if c["argv"][:1] == ["http"]])
    s = world.share()  # no terminal: it cannot ask
    up(s)
    http = wait_until(lambda: [c for c in calls(world.bin, "ngrok") if c["argv"][:1] == ["http"]][before:])
    assert flag_value(http[0]["argv"], "--url") == DOMAIN
    assert CFG_TOKEN not in s.text
    assert s.interrupt() == 0


def test_an_ngrok_account_domain_asked_without_a_terminal_stops_with_the_setup_message_and_starts_nothing(world):
    world.scenario(ts_state="Stopped", ngrok_config="token")
    out = run_share(world.env())
    text = out.stdout + out.stderr
    assert out.returncode == 2, text
    assert "share_needs_setup" in text
    assert CFG_TOKEN not in text
    nothing_started(world)


@pytest.mark.parametrize("config", ["empty", "none"])
def test_an_ngrok_config_without_an_authtoken_is_not_taken_for_an_account(world, config):
    world.scenario(ts_state="Stopped", ngrok_config=config)
    t = world.terminal()
    assert t.read_until(re.escape(AUTHTOKEN_PROMPT)), f"it did not ask for the authtoken:\n{t.out}"
    assert SAY_NGROK_OWN not in t.out
    assert AUTHTOKEN_LINK in t.out
    t.close()


@pytest.mark.parametrize(
    ("mode", "said"),
    [("account_busy", SAY_NGROK_BUSY), ("domain_online", SAY_DOMAIN_BUSY)],
)
def test_when_ngrok_is_busy_for_another_reason_the_person_gets_a_plain_message_and_nothing_is_killed(world, mode, said):
    world.scenario(ts_state="Stopped", ngrok_config="token", ngrok_mode=mode)
    t = world.terminal()
    assert t.read_until(re.escape(DOMAIN_PROMPT)), t.out
    t.send(DOMAIN)
    assert t.read_until(re.escape(said)), f"the plain message is missing:\n{t.out}"
    assert t.wait_for_exit()
    while (
        True
    ):  # read to the end of what the process wrote: the "What Intendora changed" notice comes after the busy line
        seen = len(t.out)
        t._pump(0.3)
        if len(t.out) == seen:
            break
    plain = t.out.replace("\r", "")
    assert t.proc.returncode == 2, plain
    assert said in " ".join(plain.split()), plain  # the twin of the next line: the busy line is there
    # pinned change (slice 1 follow-up): the notice of what a run changed legitimately ends with `intendora connect --reset`, so the
    # blame is tested by its own text (share.py's constant), not by the word --reset
    assert "If the token or the domain is wrong" not in plain, (
        "it blames the token or domain: the cause is another tunnel"
    )
    assert CFG_TOKEN not in plain
    started = start_calls(world)
    assert all(wait_until(lambda c=c: not alive(c["pid"])) for c in started), "Intendora was left running"
    assert funnel_runs(world) == [], "it moved to Tailscale on its own"


@pytest.mark.parametrize(("mode", "said"), [("account_busy", SAY_NGROK_BUSY), ("domain_online", SAY_DOMAIN_BUSY)])
def test_a_returning_user_gets_the_same_plain_message_and_no_reset_advice(world, mode, said):
    saved_setup(world)
    world.scenario(ngrok_mode=mode)
    out = run_share(world.env())
    text = out.stdout + out.stderr
    assert out.returncode == 2, text
    assert said in text, text
    assert "--reset" not in text
    assert TOKEN not in text
    assert funnel_runs(world) == []


def test_a_wrong_token_still_gets_the_reset_advice_so_the_busy_messages_are_not_given_for_everything(world):
    saved_setup(world)
    world.scenario(ngrok_mode="badtoken")
    out = run_share(world.env())
    text = out.stdout + out.stderr
    assert out.returncode != 0, text
    assert "intendora connect --reset" in text
    assert SAY_NGROK_BUSY not in text and SAY_DOMAIN_BUSY not in text
    assert TOKEN not in text


# ---------------------------------------------------------------- 4: nothing set up: the easiest option, with a way out for Tailscale
def test_with_nothing_set_up_it_says_ngrok_is_the_easiest_and_still_runs_the_first_run(world):
    world.bin.joinpath("tailscale").unlink()
    t = world.terminal()
    assert t.read_until(re.escape(AUTHTOKEN_PROMPT)), t.out
    plain = t.out.replace("\r", "")
    assert SAY_EASIEST in plain and SAY_ALREADY_TAILSCALE in plain, plain
    assert plain.index(SAY_EASIEST) < plain.index(AUTHTOKEN_LINK), "the reason must come before the two dashboard links"
    assert plain.index(SAY_ALREADY_TAILSCALE) < plain.index(AUTHTOKEN_LINK)
    assert "dashboard.ngrok.com/domains" in plain
    assert t.wait_for_echo_off(), "the terminal echoes while the token is asked for"
    t.send(TOKEN)
    assert t.read_until(re.escape(DOMAIN_PROMPT)), t.out
    t.send(DOMAIN)
    assert t.read_until(CONNECTOR), t.out
    assert TOKEN not in t.out
    assert json.loads((world.home / "share.json").read_text()) == {"ngrok_authtoken": TOKEN, "ngrok_domain": DOMAIN}
    call = ngrok_http(world)
    assert call["env"]["NGROK_AUTHTOKEN"] == TOKEN
    assert TOKEN not in " ".join(call["argv"]), "the token is on ngrok's command line"
    t.interrupt()


def test_the_easiest_option_line_is_not_said_when_a_setup_already_exists(world):
    saved_setup(world)
    s = world.share()
    up(s)
    assert SAY_EASIEST not in s.text and SAY_ALREADY_TAILSCALE not in s.text
    assert s.interrupt() == 0


# ---------------------------------------------------------------- 5: flags force a path, no silent fallback
def test_the_ngrok_flag_is_a_flag_with_its_own_help_line(tmp_path):
    out = run_share(share_env(tmp_path, tmp_path), "--help")
    assert out.returncode == 0, out.stderr
    for flag in ("--ngrok", "--tailscale", "--reset"):
        assert flag in out.stdout, f"`share --help` does not name {flag}:\n{out.stdout}"


def test_ngrok_forced_uses_ngrok_although_tailscale_is_ready(world):
    world.scenario(ngrok_config="token")
    t = world.terminal("--ngrok")
    assert t.read_until(re.escape(DOMAIN_PROMPT)), t.out
    t.send(DOMAIN)
    assert t.read_until(CONNECTOR), t.out
    assert ngrok_http(world) is not None
    assert funnel_runs(world) == [] and SAY_TAILSCALE not in t.out
    t.interrupt()


def test_tailscale_forced_uses_funnel_although_intendora_has_an_ngrok_setup(world):
    saved_setup(world)
    s = world.share("--tailscale")
    up(s)
    assert wait_until(lambda: funnel_runs(world))
    assert ngrok_http_now(world) is None
    assert s.interrupt() == 0


def test_ngrok_forced_without_ngrok_says_how_to_install_it_and_does_not_fall_to_tailscale(world):
    world.bin.joinpath("ngrok").unlink()
    out = run_share(world.env(), "--ngrok")
    text = out.stdout + out.stderr
    assert out.returncode == 2, text
    assert "brew install ngrok" in text
    nothing_started(world)


def test_ngrok_forced_that_fails_stops_with_its_reason_and_does_not_fall_to_tailscale(world):
    saved_setup(world)
    world.scenario(ngrok_mode="badtoken")
    out = run_share(world.env(), "--ngrok")
    text = out.stdout + out.stderr
    assert out.returncode != 0, text
    assert "ERR_NGROK_105" in text
    assert TOKEN not in text
    assert funnel_runs(world) == [], "it fell back to Funnel after the forced ngrok failed"


@pytest.mark.parametrize(
    ("scenario", "reason"),
    [
        ({"ts_state": "NeedsLogin"}, SAY_TAILSCALE_NOT_READY),
        ({"funnel": "busy"}, SAY_PORT_BUSY),
        ({"funnel": "notoptedin"}, SAY_FUNNEL_OFF),
    ],
    ids=["not-signed-in", "443-in-use", "not-opted-in"],
)
def test_tailscale_forced_that_cannot_be_used_stops_with_its_reason_and_does_not_fall_to_ngrok(world, scenario, reason):
    saved_setup(world)
    world.scenario(ngrok_config="token", **scenario)
    out = run_share(world.env(), "--tailscale")
    text = out.stdout + out.stderr
    assert out.returncode == 2, text
    assert reason in text, text
    nothing_started(world)


def test_tailscale_forced_that_is_ready_is_the_allowed_twin_of_the_refusals_above(world):
    saved_setup(world)
    world.scenario(ngrok_config="token")
    s = world.share("--tailscale")
    up(s)
    assert wait_until(lambda: funnel_runs(world))
    assert s.interrupt() == 0


def test_reset_is_unchanged_forgets_the_saved_setup_and_touches_neither_tunnel(world):
    saved_setup(world)
    out = run_share(world.env(), "--reset")
    assert out.returncode == 0, out.stderr
    assert "Forgot the saved ngrok setup." in out.stdout
    assert not (world.home / "share.json").exists()
    assert calls(world.bin, "tailscale") == [] and calls(world.bin, "ngrok") == []
    nothing_started(world)
    again = run_share(world.env(), "--reset")
    assert again.returncode == 0 and "No ngrok setup was saved." in again.stdout


# ---------------------------------------------------------------- 6: what share prints once the tunnel is up is the same on every path
@pytest.mark.parametrize("path", ["saved-ngrok", "funnel"])
def test_after_the_tunnel_is_up_the_page_the_connector_and_the_stop_line_come_in_order_on_either_path(world, path):
    if path == "saved-ngrok":
        saved_setup(world)
    s = world.share()
    up(s)
    assert s.wait_for(re.escape(STOP_LINE))
    lines = s.lines
    page = next(i for i, ln in enumerate(lines) if ln.startswith("Page:"))
    connector = next(i for i, ln in enumerate(lines) if re.search(CONNECTOR, ln))
    stop = next(i for i, ln in enumerate(lines) if ln == STOP_LINE)
    assert page < connector < stop, s.text
    assert lines.count(STOP_LINE) == 1, "the stop line is said twice"
    assert not any(ln.startswith(("Public address for cloud AIs", "Point your tunnel at")) for ln in lines)
    no_secret_anywhere(world, s.text)
    assert s.interrupt() == 0
