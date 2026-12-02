"""Helpers of the checks for the follow-ups of slice 1 ("connect does the work"); the review is the slice 1 review.

in_order_once   the stricter `in_order`: each part is found after the one before it AND appears exactly once in the whole text
control_c       a person's Control-C: the terminal itself turns the character into SIGINT for the program that reads the prompt
assert_stopped  what Control-C at a prompt must look like: exit 130, one line, no traceback, the terminal's echo given back
connections     the AIs the running service lists (a token minted and not revoked is a connection that is there)
dead_account    ngrok's own file holds a key ngrok refuses; dead_saved_setup does the same for Intendora's share.json
"""

import json
import os
import termios

import httpx2 as httpx
from support_guide import NEW_KEY, OLD_KEY, squash
from support_share import DOMAIN, TOKEN

STOPPED = "Stopped. Nothing was changed."  # the plan's section 8 gives this line to the constant STOPPED
STORE_LINE = "Intendora starts with a store in"  # the first line of the fake start (support_share.START_SRC)
PAGE_LINE = "Page: http://127.0.0.1:8771/"
ADDRESS_PREFIX = "Add a connector named Intendora in your AI app with this address"
CONFIG_V3 = 'version: "3"\nagent:\n  authtoken: {key}\n  log: stdout\n  region: eu\n'


def in_order_once(text, *parts):
    """Each of `parts` is found after the one before it, and appears exactly once in the whole text.

    A part given as a list is a set of accepted spellings: the first one found is taken, and the one found must appear once.
    """
    flat, at = squash(text), 0
    for part in parts:
        options = part if isinstance(part, list) else [part]
        found = [(flat.find(squash(o), at), o) for o in options if flat.find(squash(o), at) >= 0]
        assert found, f"missing, or out of order: {squash(options[0])[:160]!r}\n--- output ---\n{flat}"
        index, option = min(found)
        seen = flat.count(squash(option))
        assert seen == 1, f"said {seen} times, not once: {squash(option)[:160]!r}\n--- output ---\n{flat}"
        at = index + len(squash(option))
    return True


def control_c(t):
    """Type Control-C on the terminal: the line discipline sends SIGINT to the program in the foreground, as a person's keyboard does."""
    os.write(t.master, b"\x03")


def assert_stopped(t):
    """Control-C at a prompt: exit 130, the one line, no Python traceback, and the terminal's echo back on."""
    code = t.finish()
    assert code == 130, f"exit {code}, not 130:\n{t.text}"
    flat = squash(t.text)
    assert flat.count(STOPPED) == 1, f"the line {STOPPED!r} must be said once:\n{t.text}"
    assert "Traceback" not in t.text and "KeyboardInterrupt" not in t.text, f"a traceback reached the person:\n{t.text}"
    assert termios.tcgetattr(t.master)[3] & termios.ECHO, "the terminal was left without echo"


def connections(port):
    """The names of the AIs the service at `port` lists (the person on the command line may list them)."""
    r = httpx.get(f"http://127.0.0.1:{port}/api/connections", headers={"Intendora-Client": "cli"}, timeout=5)
    assert r.status_code == 200, r.text
    return [c["name"] for c in r.json()["connections"]]


def dead_account(w, good_token=NEW_KEY, ngrok_mode="token_dead", slow_refusal=False, mode=0o640):
    """ngrok's own file holds OLD_KEY (dead); the domain is known to Intendora; Tailscale is not ready."""
    w.scenario(
        ts_state="Stopped",
        ngrok_config="token",
        ngrok_mode=ngrok_mode,
        good_token=good_token,
        slow_refusal=slow_refusal,
    )
    path = w.tmp / "ngrok-config" / "ngrok.yml"
    path.write_text(CONFIG_V3.format(key=OLD_KEY))
    path.chmod(mode)
    (w.data / "share.json").write_text(json.dumps({"ngrok_domain": DOMAIN}))
    return path


def dead_saved_setup(w, good_token=NEW_KEY, ngrok_mode="token_dead"):
    """Intendora's own share.json holds TOKEN (dead) and the domain."""
    w.scenario(ts_state="Stopped", ngrok_mode=ngrok_mode, good_token=good_token)
    path = w.data / "share.json"
    path.write_text(json.dumps({"ngrok_authtoken": TOKEN, "ngrok_domain": DOMAIN}))
    path.chmod(0o600)
    return path


__all__ = [n for n in dir() if not n.startswith("_")]
