"""`intendora share`: one command that starts Intendora in own sign-in mode and a tunnel to it.

Every check runs the real command in a child process. The tunnel programs are stubs on a PATH that holds nothing
else (see support_share.py for the stub interface, the environment variables and the seam that replaces `start`).
Checks marked S4 need `intendora start --public-url` from the sign-in door slice; the others use the fake start.
"""

import json
import re
import socket
import stat

import httpx2 as httpx
import pytest
from support_share import (
    CODE_LINE,
    DOMAIN,
    TOKEN,
    TS_NAME,
    Share,
    Terminal,
    alive,
    calls,
    files_holding,
    flag_value,
    main_call,
    make_bin,
    make_start,
    run_share,
    share_env,
    stop_leftovers,
    stopped,
    wait_until,
)

CONNECTOR = re.compile(r"Add a connector named Intendora in your AI app with this address: (https://\S+/mcp)\s*$")
STOP_LINE = "Press Control-C to stop (the Control key, also on a Mac)."


@pytest.fixture
def world(tmp_path):
    """A home, the stub folder, the fake start and the stub-recording folders; processes started here are stopped at the end."""
    home = tmp_path / "home"
    home.mkdir()
    bin_folder = make_bin(tmp_path, tailscale=True)
    start_folder, start_command = make_start(tmp_path)
    started = []

    class World:
        pass

    w = World()
    w.home, w.bin, w.start_folder, w.start_command, w.tmp = home, bin_folder, start_folder, start_command, tmp_path
    w.env = lambda **more: share_env(home, bin_folder, start_command, **more)
    w.share = lambda *args, **more: started.append(Share(w.env(**more), *args)) or started[-1]
    w.terminal = lambda *args, **more: started.append(Terminal(w.env(**more), *args)) or started[-1]
    try:
        yield w
    finally:  # unconditional: every process is ended even when one of them refuses, and the recorded stubs last
        for s in started:
            try:  # noqa: SIM105
                s.kill() if hasattr(s, "kill") else s.close()
            except BaseException:
                pass
        stop_leftovers(bin_folder, start_folder)


def ngrok_call(w, wait=True):
    """The recorded `ngrok http` call; waits for the stub to have recorded itself (a loaded machine starts it late)."""
    if not wait:
        return main_call(w.bin, "ngrok", "http")
    return wait_until(lambda: main_call(w.bin, "ngrok", "http"))


def start_call(w, wait=True):
    def first():
        found = calls(w.start_folder, "start")
        return found[0] if found else None

    return wait_until(first) if wait else first()


def saved_setup(w, token=TOKEN, domain=DOMAIN):
    path = w.home / "share.json"
    path.write_text(json.dumps({"ngrok_authtoken": token, "ngrok_domain": domain}))
    path.chmod(0o600)
    return path


def up(s):
    """Wait until share has told the person the connector address."""
    assert s.wait_for(CONNECTOR.pattern), f"share never printed the connector address:\n{s.text}"


# ---------------------------------------------------------------- the command exists
def test_share_is_a_command_with_its_own_help_and_flags(tmp_path):
    out = run_share(share_env(tmp_path, tmp_path), "--help")
    assert out.returncode == 0, out.stderr
    for flag in ("--reset", "--save", "--tailscale"):
        assert flag in out.stdout, f"`share --help` does not name {flag}:\n{out.stdout}"


# ---------------------------------------------------------------- 2: finding ngrok (must refuse first, then allow)
def test_without_ngrok_it_says_how_to_install_it_and_exits_2_and_starts_nothing(world):
    world.bin.joinpath("ngrok").unlink()
    saved_setup(world)
    out = run_share(world.env())
    text = out.stdout + out.stderr
    assert out.returncode == 2, text
    assert "ngrok" in text
    for how in ("brew install ngrok", "ngrok.com/download", "winget"):
        assert how in text, f"the install help lacks {how}:\n{text}"
    assert start_call(world, wait=False) is None, "it started Intendora although there is no ngrok to share through"
    assert TOKEN not in text


def test_with_ngrok_present_the_same_setup_goes_on_to_start_both(world):
    saved_setup(world)
    s = world.share()
    up(s)
    assert start_call(world) is not None and ngrok_call(world) is not None
    s.interrupt()


# ---------------------------------------------------------------- 1: the setup (must refuse first, then allow)
def test_with_no_setup_and_no_terminal_it_exits_2_naming_the_variables_and_runs_nothing(world):
    world.bin.joinpath("tailscale").unlink()  # no ready Tailscale: with one, share would use it and ask for nothing
    out = run_share(world.env())
    text = out.stdout + out.stderr
    assert out.returncode == 2, text
    assert "INTENDORA_NGROK_AUTHTOKEN" in text and "INTENDORA_NGROK_DOMAIN" in text
    assert start_call(world, wait=False) is None and ngrok_call(world, wait=False) is None
    assert not (world.home / "share.json").exists()


@pytest.mark.parametrize(
    "bad", ["https://quiet-otter-17.ngrok-free.app/", "quiet otter.ngrok-free.app", "quiet-otter-17.ngrok-free.app/mcp"]
)
def test_a_domain_that_is_not_a_bare_host_name_is_refused_with_exit_2(world, bad):
    out = run_share(world.env(INTENDORA_NGROK_AUTHTOKEN=TOKEN, INTENDORA_NGROK_DOMAIN=bad))
    text = out.stdout + out.stderr
    assert out.returncode == 2, text
    assert "ngrok_domain" in text, f"the refusal does not name the rule `ngrok_domain`:\n{text}"
    assert start_call(world, wait=False) is None and ngrok_call(world, wait=False) is None
    assert TOKEN not in text


def test_environment_setup_is_used_and_not_saved(world):
    s = world.share(INTENDORA_NGROK_AUTHTOKEN=TOKEN, INTENDORA_NGROK_DOMAIN=DOMAIN)
    up(s)
    assert ngrok_call(world)["env"]["NGROK_AUTHTOKEN"] == TOKEN
    assert flag_value(ngrok_call(world)["argv"], "--url") == DOMAIN
    assert not (world.home / "share.json").exists(), "the setup was saved without --save"
    s.interrupt()


def test_save_writes_share_json_with_mode_0600_and_only_there(world):
    s = world.share("--save", INTENDORA_NGROK_AUTHTOKEN=TOKEN, INTENDORA_NGROK_DOMAIN=DOMAIN)
    up(s)
    path = world.home / "share.json"
    assert json.loads(path.read_text()) == {"ngrok_authtoken": TOKEN, "ngrok_domain": DOMAIN}
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    s.interrupt()
    assert files_holding(world.home, TOKEN) == [str(path)], "the token is on disk somewhere besides share.json"
    assert TOKEN not in s.text, "the token was printed"


def test_a_saved_setup_is_used_without_asking(world):
    saved_setup(world)
    s = world.share()
    up(s)
    assert ngrok_call(world)["env"]["NGROK_AUTHTOKEN"] == TOKEN
    assert flag_value(ngrok_call(world)["argv"], "--url") == DOMAIN
    assert f"https://{DOMAIN}/mcp" in s.text
    s.interrupt()


def test_reset_forgets_the_setup_and_starts_nothing(world):
    path = saved_setup(world)
    out = run_share(world.env(), "--reset")
    assert out.returncode == 0, out.stdout + out.stderr
    assert not path.exists()
    assert start_call(world, wait=False) is None and ngrok_call(world, wait=False) is None
    assert TOKEN not in out.stdout + out.stderr


def test_reset_with_nothing_saved_is_not_an_error(world):
    out = run_share(world.env(), "--reset")
    assert out.returncode == 0, out.stdout + out.stderr


def test_first_run_on_a_terminal_asks_without_echoing_the_token_and_saves_it(world):
    world.bin.joinpath("tailscale").unlink()  # no ready Tailscale: with one, share would use it and ask for nothing
    t = world.terminal()
    assert t.read_until(r"dashboard\.ngrok\.com/get-started/your-authtoken"), t.out
    # The domain line is a SEPARATE write after the authtoken line: matching the first does not mean the second has been read yet (a loaded machine splits
    # them across reads), so it is waited for like every other line, never asserted on whatever has arrived so far.
    assert t.read_until(r"dashboard\.ngrok\.com/domains"), f"the prompt does not say where to get the domain:\n{t.out}"
    # Each answer is written only after its own prompt is on the screen; the token only once the terminal is not echoing.
    assert t.read_until(r"ngrok authtoken \(not shown\): "), t.out
    assert t.wait_for_echo_off(), f"the terminal still echoes while the token is asked for:\n{t.out}"
    t.send(TOKEN)
    assert t.read_until(r"ngrok domain: "), t.out
    t.send(DOMAIN)
    assert t.read_until(r"Add a connector named Intendora in your AI app with this address: https://\S+/mcp"), t.out
    assert TOKEN not in t.out, "the token was echoed or printed on the terminal"
    path = world.home / "share.json"
    assert json.loads(path.read_text()) == {"ngrok_authtoken": TOKEN, "ngrok_domain": DOMAIN}
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert ngrok_call(world)["env"]["NGROK_AUTHTOKEN"] == TOKEN
    t.interrupt()


# ---------------------------------------------------------------- 3: what it starts and what it prints
def test_it_starts_intendora_in_own_sign_in_mode_then_ngrok_on_the_same_public_port(world):
    saved_setup(world)
    s = world.share()
    up(s)
    start = start_call(world)["argv"]
    assert flag_value(start, "--public-url") == f"https://{DOMAIN}"
    port = flag_value(start, "--public-port")
    assert port and port.isdigit() and 1024 <= int(port) <= 65535
    argv = ngrok_call(world)["argv"]
    # the plan adds ngrok's JSON log to every run, so the address can be announced on its "started tunnel" line and not after a fixed wait
    config = [a for a in argv if a.startswith("--config=")]
    assert len(config) == 1, "a key Intendora supplies is run with one private --config"
    rest = [a for a in argv if a not in config]
    assert rest[:2] == ["http", f"--url={DOMAIN}"] and rest[-1] == f"127.0.0.1:{port}"
    assert sorted(rest[2:-1]) == ["--log-format=json", "--log=stdout"], argv
    s.interrupt()


def test_the_token_is_never_on_a_command_line_and_reaches_ngrok_by_environment_only(world):
    saved_setup(world)
    s = world.share()
    up(s)
    for name in ("start", "ngrok"):
        for call in calls(world.start_folder if name == "start" else world.bin, name):
            assert TOKEN not in " ".join(call["argv"]), f"the token is on the {name} command line"
    assert start_call(world)["env"]["NGROK_AUTHTOKEN"] is None, "the token leaked into Intendora's environment"
    assert ngrok_call(world)["env"]["NGROK_AUTHTOKEN"] == TOKEN
    s.interrupt()
    assert TOKEN not in s.text


def test_it_prints_the_page_then_the_connector_address_then_the_code_then_how_to_stop(world):
    saved_setup(world)
    s = world.share()
    up(s)
    assert s.wait_for(re.escape(CODE_LINE)), f"the sign-in code line was not passed through:\n{s.text}"
    lines = s.lines
    page = next(i for i, ln in enumerate(lines) if re.search(r"http://127\.0\.0\.1:\d+/", ln))
    connector = next(i for i, ln in enumerate(lines) if CONNECTOR.search(ln))
    code = next(i for i, ln in enumerate(lines) if CODE_LINE in ln)
    assert CONNECTOR.search(lines[connector]).group(1) == f"https://{DOMAIN}/mcp"
    assert page < connector < code
    assert STOP_LINE in lines[connector:code], (
        "how to stop is not said, exactly, between the connector line and the code line"
    )
    assert sum(CODE_LINE in ln for ln in lines) == 1
    assert lines.count(STOP_LINE) == 1, (
        f"the stop line must appear exactly once (share replaces start's own copy):\n{s.text}"
    )
    assert "Ctrl" + "-C" not in s.text, "the short form is still printed somewhere"
    assert not any("Point your tunnel at" in ln for ln in lines), (
        "share set the tunnel up itself; it must not ask the person to"
    )
    s.interrupt()


# ---------------------------------------------------------------- 4: stopping, and a tunnel that dies
def test_control_c_stops_both_ngrok_and_intendora_and_exits_0(world):
    saved_setup(world)
    s = world.share()
    up(s)
    ngrok_pid, start_pid = ngrok_call(world)["pid"], start_call(world)["pid"]
    assert s.interrupt() == 0, s.text
    assert wait_until(lambda: not alive(ngrok_pid) and not alive(start_pid)), "a child is still running after Control-C"


def test_while_ngrok_runs_share_keeps_running(world):
    saved_setup(world)
    s = world.share()
    up(s)
    assert s.proc.poll() is None
    import time

    time.sleep(1.0)
    assert s.proc.poll() is None
    s.interrupt()


def test_when_ngrok_refuses_the_token_share_stops_intendora_prints_the_reason_and_exits_non_zero(world):
    saved_setup(world)
    s = world.share(STUB_MODE="badtoken")
    code = s.finish()
    assert code not in (0, None), s.text
    assert wait_until(lambda: stopped(world.start_folder, "start")), "Intendora was left running"
    assert "ERR_NGROK_105" in s.text, f"ngrok's reason is not shown:\n{s.text}"
    assert "intendora connect --reset" in s.text, "it does not say what to do"
    assert TOKEN not in s.text


def test_when_ngrok_exits_on_its_own_later_share_also_stops_intendora_and_exits_non_zero(world):
    saved_setup(world)
    s = world.share(STUB_MODE="exits")
    code = s.finish()
    assert code not in (0, None), s.text
    assert wait_until(lambda: stopped(world.start_folder, "start"))


def test_when_intendora_stops_on_its_own_share_stops_ngrok_and_exits_non_zero(world):
    saved_setup(world)
    s = world.share(START_STUB_MODE="fails")
    code = s.finish()
    assert code not in (0, None), s.text
    ngrok = ngrok_call(world, wait=False)
    if ngrok:
        assert wait_until(lambda: not alive(ngrok["pid"])), "ngrok was left running"
    assert "start_failed" in s.text, f"Intendora's reason is not shown:\n{s.text}"


# ---------------------------------------------------------------- 5: Tailscale Funnel
def test_tailscale_uses_funnel_and_the_ts_net_name_and_needs_no_ngrok_setup(world):
    world.bin.joinpath("ngrok").unlink()
    s = world.share("--tailscale")
    assert s.wait_for(re.escape(f"https://{TS_NAME}/mcp")), s.text
    start = start_call(world)["argv"]
    assert flag_value(start, "--public-url") == f"https://{TS_NAME}", (
        "the name keeps its trailing dot or is not the ts.net name"
    )
    port = flag_value(start, "--public-port")
    # `funnel status` may come first: the call that matters is the one that carries the port.
    funnel = wait_until(
        lambda: next(
            (c for c in calls(world.bin, "tailscale") if c["argv"][:1] == ["funnel"] and c["argv"][-1] == port), None
        )
    )
    assert funnel, calls(world.bin, "tailscale")
    assert main_call(world.bin, "tailscale", "status")["argv"] == ["status", "--json"]
    assert not (world.home / "share.json").exists()
    pid, start_pid = funnel["pid"], start_call(world)["pid"]
    assert s.interrupt() == 0
    assert wait_until(lambda: not alive(pid) and not alive(start_pid))


def test_tailscale_absent_is_one_line_and_exit_2_and_starts_nothing(world):
    world.bin.joinpath("tailscale").unlink()
    out = run_share(world.env(), "--tailscale")
    renamed = (
        "`intendora share` is now part of `intendora connect`."  # the alias's own notice is not part of the reason
    )
    text = "\n".join(ln for ln in (out.stdout + out.stderr).strip().splitlines() if ln != renamed)
    assert out.returncode == 2, text
    assert "tailscale" in text.lower()
    assert len(text.splitlines()) == 1, f"not one line:\n{text}"
    assert start_call(world, wait=False) is None


def test_tailscale_with_funnel_not_enabled_is_exit_2_and_leaves_nothing_running(world):
    s = world.share("--tailscale", STUB_MODE="nofunnel")
    assert s.finish() == 2, s.text
    assert "Funnel" in s.text
    started = start_call(world, wait=False)
    if started:
        assert wait_until(lambda: not alive(started["pid"])), "Intendora was left running"


# ---------------------------------------------------------------- S4: the real start behind share
def test_the_real_start_answers_on_the_public_port_share_gives_it(world):
    """S4: share without the seam runs the real `start --public-url`; the public port serves the connector and the phone sign-in, and answers a request with no session with 401."""
    saved_setup(world)
    env = share_env(world.home, world.bin)  # no fake start
    s = Share(env, "--save")
    try:
        up(s)
        ngrok = ngrok_call(world)
        port = int(ngrok["argv"][-1].rsplit(":", 1)[1])
        assert wait_until(lambda: _listening(port)), f"nothing listens on the public port {port}:\n{s.text}"
        init = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "t", "version": "0"},
            },
        }
        headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        assert httpx.post(f"http://127.0.0.1:{port}/mcp", json=init, headers=headers, timeout=30).status_code == 401
        # with phones on the public port also serves a phone: a request with no session is the sign-in door's answer (401), never the old 404
        refused = httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=30)
        assert refused.status_code == 401 and refused.json()["error"]["rule"] == "sign_in_on_this_phone", refused.text[
            :200
        ]
        page = re.search(r"http://127\.0\.0\.1:(\d+)/", s.text)
        assert page and httpx.get(f"http://127.0.0.1:{page.group(1)}/api/health", timeout=30).status_code == 200
    finally:
        s.interrupt() if s.proc.poll() is None else None
        s.kill()


def _listening(port):
    with socket.socket() as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0
