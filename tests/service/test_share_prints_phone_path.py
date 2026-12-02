"""`intendora share` tells the person how to use Intendora on their phone. Written by the tester; the builder never edits tests/.

The flow, as the code does it today
-----------------------------------
1. The person runs `intendora share` (ngrok, or `--tailscale`). It starts `intendora start --public-url <url>`, which turns on own sign-in mode
   AND the phone path (cli.py passes `phones=True` whenever `--public-url` is given), so the phone path is on whenever share runs.
2. On the phone the person opens the share address root (`<url>/`, no path). A phone that is not signed in is sent to `/signin`
   (signin/phone_page.py), which shows a button "Show a code on my computer".
3. Pressing it makes the COMPUTER show a one-time code in the terminal where share runs (`Sign-in code ...`, works once, 10 minutes). Nothing
   prints a code before a phone asks for one, and `intendora phones` only lists or signs out phones, it never shows a code.
4. The person types that code into the phone page once; the phone then holds a long-lived cookie (web/phone_reach.py decides what it may reach).
5. The phone can then be added to the home screen (PWA: manifest.webmanifest, sw.js).

What is wrong today
-------------------
The real `start` prints "On your phone, open <url>/ and sign in once with the code that appears here." and share relays it, but share prints
"Add a connector ..." and "Press Control-C ..." as soon as it sees the `Page:` line, so the phone line comes AFTER the Control-C line, among the
sign-in lines, and it never mentions the home screen. These checks use the real `start` (as test_phone_start.py test 4 does) because the fake
start of support_share.py prints no phone line; the tunnels are the stub ngrok and stub tailscale, never the real ones.

Contract pinned
---------------
share prints, between the connector line and the Control-C line, exactly one line starting "On your phone", equal to PHONE_LINE with the share
address filled in; the connector line and the Control-C line stay as they are, once each, in that order; the phone line holds no token and no code.
Because share now says this line itself, the old relay line of start is replaced: test_phone_start.py test 4 expects the OLD wording and must be
changed with this step (it is not touched here).
"""

import json
import re
import shlex
import sys

import pytest
from support_onecmd import ROOT
from support_share import DOMAIN, TOKEN, TS_NAME, Share, make_bin, share_env, stop_leftovers, wait_until

# The wording, in one place, for the owner to veto. {url} is the share address without a trailing slash.
PHONE_LINE = (
    "On your phone, open {url}/ and sign in with the code this terminal shows; then add it to your home screen."
)
CONNECTOR = re.compile(r"^Add a connector named Intendora in your AI app with this address: (https://\S+)/mcp\s*$")
STOP_LINE = "Press Control-C to stop (the Control key, also on a Mac)."
CODE_SHAPE = re.compile(r"\b[A-Z0-9]{4}-[A-Z0-9]{4}\b")
CEILING = 60


def run_real_share(tmp_path, *args):
    """share with the real start, stub tunnels; returns (Share, the share address). The first run waits until the connector line is out."""
    home = tmp_path / "home"
    home.mkdir()
    bin_folder = make_bin(tmp_path, ngrok=True, tailscale=True)
    if "--tailscale" in args:
        url = f"https://{TS_NAME}"
    else:
        url = f"https://{DOMAIN}"
        (home / "share.json").write_text(json.dumps({"ngrok_authtoken": TOKEN, "ngrok_domain": DOMAIN}))
        (home / "share.json").chmod(0o600)
    env = share_env(home, bin_folder, shlex.join([sys.executable, "-m", "intendora.cli", "start"]))
    env["PYTHONPATH"] = str(ROOT / "src")
    return Share(env, *args), url, bin_folder


@pytest.fixture(params=[(), ("--tailscale",)], ids=["ngrok", "tailscale"])
def out(request, tmp_path):
    s, url, bin_folder = run_real_share(tmp_path, *request.param)
    try:
        assert s.wait_for(CONNECTOR.pattern, timeout=CEILING), f"share never printed the connector line:\n{s.text}"
        assert s.wait_for(re.escape(STOP_LINE), timeout=CEILING), f"share never printed the stop line:\n{s.text}"
        # the real start prints its phone line last of its own lines; wait for a phone line (old or new) so the run is whole
        assert s.wait_for(r"^On your phone", timeout=CEILING), f"no phone line at all:\n{s.text}"
        assert s.interrupt(CEILING) == 0
        wait_until(lambda: s.proc.poll() is not None)
        yield s, url
    finally:
        s.kill()
        stop_leftovers(bin_folder)


def index_of(lines, test):
    return next(i for i, ln in enumerate(lines) if test(ln))


# ---------------------------------------------------------------- must allow: what is there stays as it is
def test_the_connector_line_and_the_stop_line_stay_once_each_in_that_order(out):
    s, url = out
    connectors = [ln for ln in s.lines if CONNECTOR.search(ln)]
    assert len(connectors) == 1, s.text
    assert CONNECTOR.search(connectors[0]).group(1) == url
    assert s.lines.count(STOP_LINE) == 1, s.text
    assert index_of(s.lines, CONNECTOR.search) < s.lines.index(STOP_LINE)


# ---------------------------------------------------------------- must refuse: not the old place, not twice, not a secret
def test_exactly_one_phone_line_and_it_is_the_agreed_wording(out):
    s, url = out
    phone = [ln for ln in s.lines if ln.startswith("On your phone")]
    assert phone == [PHONE_LINE.format(url=url)], f"the phone lines are:\n{phone}\nwhole output:\n{s.text}"


def test_the_phone_line_sits_between_the_connector_line_and_the_stop_line(out):
    s, url = out
    phone = index_of(s.lines, lambda ln: ln.startswith("On your phone"))
    connector = index_of(s.lines, CONNECTOR.search)
    stop = s.lines.index(STOP_LINE)
    assert connector < phone < stop, f"order is connector {connector}, phone {phone}, stop {stop}:\n{s.text}"


def test_the_phone_line_carries_no_token_and_no_code_and_no_path_to_a_secret(out):
    s, url = out
    phone = next(ln for ln in s.lines if ln.startswith("On your phone"))
    assert TOKEN not in phone and "tok_" not in phone
    assert not CODE_SHAPE.search(phone), f"a code-shaped text is in the phone line: {phone}"
    assert TOKEN not in s.text


def test_no_sign_in_code_is_printed_before_a_phone_asks_for_one(out):
    s, url = out
    assert not any(ln.startswith("Sign-in code") for ln in s.lines), s.text
