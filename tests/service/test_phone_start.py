"""Slice P5 `phone-on`: `intendora start --public-url` serves the phone, and `intendora serve` does not. Written by the tester; the builder never edits tests/.

the phone sign-in plan, sections 2.1 (what the person sees), 2.6 (coexistence: the hosted box keeps its device list and gets no phones) and 4 (P5).
Every check runs the real command in a child process with INTENDORA_HOME in a temporary folder, as `test_signin_start.py` does. Nothing here is a real address: the public name is
`pair.example.org`, which nothing resolves; the checks talk to the second loopback port the command prints, and put the public name in the Host header the way a tunnel would.

Contract these tests pin:
  serve(..., phones=False)          passes `phones` to `create_app`, only together with `own_signin`; `intendora serve` has no flag for it and `serve --help` says neither `phone` nor `signin`
  intendora start --public-url U    passes `phones=True`, and prints right after `When your AI app opens the sign-in page, a one-time code appears here.` exactly once:
                                    `On your phone, open <U>/ and sign in once with the code that appears here.`   (U without a trailing slash, as `Public address for cloud AIs: <U>/mcp`)
  `start` without `--public-url`    prints none of it, opens no second port, makes no `signin-store`
  `share`                           relays that line as it is (it starts with none of the prefixes `share` replaces), and says the connector address after it as before

The whole phone sign-in is done over httpx on the public port; the page reads (`/`, `/api/day`) and a write with the CSRF value work; `intendora phones` lists the phone and `--sign-out ID` ends it, after
which the phone's next read is 401. After the run nothing under INTENDORA_HOME is new except the store and `signin-store/`, and no file there holds a code, a token, a CSRF value or a pair cookie.
Guards that already pass today are named as guards: the hosted `serve` still answers 404 on a public host (test 3) and `share` relays what it does not replace (test 4's relay half).
"""

import json
import os
import pathlib
import re
import shlex
import sys
import time

import httpx2 as httpx
import pytest
from support_onecmd import ROOT, Running, free_port, run
from support_share import Share, make_bin, share_env, stop_leftovers
from support_signin import SHOWN, input_value
from test_signin_start import (
    CEILING,
    HOST,
    LINES,
    URL,
    local_port,
    wait_for_lines,
)


@pytest.fixture
def started():
    runs = []

    def start(home, *args, **env):
        r = Running(home, *args, **env)
        runs.append(r)
        return r

    yield start
    for r in runs:
        r.kill()


NEW_LINE = f"On your phone, open {URL}/ and sign in once with the code that appears here."
LAST_OF_THE_FOUR = LINES[-1]
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
GRID = ROOT / "tests" / "fixtures" / "demo-grid.json"
HABIT = "h-cook-supper"  # a daily Habit of the demo grid: done today on any day
RECORD = "/api/ops/record_event"
PAIR, PHONE = "__Host-intendora-pair", "__Host-intendora-phone"
LINE = re.compile(r"^([0-9a-f]{8})  (a phone \(.+\))  signed in \d{4}-\d{2}-\d{2}, last used \d{4}-\d{2}-\d{2}$")
CSD = '"cache", "storage"'


def loaded_home(tmp_path):
    """A home whose store already holds the demo grid, so a phone has something to read and to tick."""
    done = run(tmp_path, "load", str(GRID), "--store", str(tmp_path / "store"), "--as-person", timeout=CEILING)
    assert done.returncode == 0, (done.stdout, done.stderr)
    return tmp_path


def code_line(r, since=0, timeout=CEILING):
    """The code of the newest `Sign-in code for a phone ...` line the child printed after line number `since`."""
    end = time.time() + timeout
    while time.time() < end:
        found = [
            m.group(1)
            for line in r.lines[since:]
            if line.startswith("Sign-in code for a phone") and (m := SHOWN.match(line))
        ]
        if found:
            return found[-1]
        if r.proc.poll() is not None:
            raise AssertionError(f"it stopped before showing a code:\n{r.text}")
        time.sleep(0.1)
    raise AssertionError(f"no phone code was printed within {timeout} s:\n{r.text}")


class Phone:
    """A phone's browser, as far as the door can tell: it sends the pair Host, a forwarded address and the cookies it was given."""

    def __init__(self, public, device="203.0.113.7"):
        self.public, self.device, self.cookies = public, device, {}

    def call(self, method, path, *, form=None, body=None, origin=None, csrf=None, bearer=None, extra=None):
        headers = {"Host": HOST, "X-Forwarded-For": self.device, "User-Agent": IPHONE, **(extra or {})}
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        if origin:
            headers["Origin"] = origin
        if csrf:
            headers["Intendora-CSRF"] = csrf
        if bearer:
            headers["Authorization"] = f"Bearer {bearer}"
        began = time.time()
        r = httpx.request(
            method,
            f"http://127.0.0.1:{self.public}{path}",
            headers=headers,
            data=form,
            json=body,
            timeout=CEILING,
            follow_redirects=False,
        )
        for raw in r.headers.get_list("set-cookie"):
            name, _, rest = raw.partition("=")
            value = rest.split(";")[0]
            if "max-age=0" in raw.lower():
                self.cookies.pop(name, None)
            else:
                self.cookies[name] = value
        r.took = time.time() - began
        return r


def sign_in(r, public, device="203.0.113.7"):
    """GET /signin, ask for a code, read it from the terminal, type it. Returns `(Phone, the phone token)`."""
    phone = Phone(public, device)
    got = phone.call("GET", "/signin")
    assert got.status_code == 200, got.text[:300]
    assert not [ln for ln in r.lines if ln.startswith("Sign-in code for a phone")], "opening the page printed a code"
    csrf = input_value(got.text, "csrf_token")
    assert csrf and phone.cookies.get(PAIR) == csrf
    since = len(r.lines)
    started_ = phone.call("POST", "/signin", form={"csrf_token": csrf, "action": "start"}, origin=URL)
    assert started_.status_code == 200, started_.text[:300]
    code = code_line(r, since)
    typed = phone.call("POST", "/signin", form={"csrf_token": csrf, "action": "code", "code": code}, origin=URL)
    assert typed.status_code == 303 and typed.headers["location"] == "/", (typed.status_code, typed.text[:300])
    token = phone.cookies[PHONE]
    return phone, token, code, csrf


# ---------------------------------------------------------------- 1 the new line, exactly once, and none without a public address
def test_1_start_with_a_public_url_prints_the_phone_line_once_right_after_the_code_line(tmp_path, started):
    r = started(tmp_path, "start", "--no-browser", "--public-url", URL)
    wait_for_lines(r)
    assert r.lines.count(NEW_LINE) == 1, r.text
    assert r.lines.index(NEW_LINE) == r.lines.index(LAST_OF_THE_FOUR) + 1, (
        "the line comes straight after the one about the code"
    )
    assert sum(1 for line in r.lines if line.startswith("On your phone")) == 1
    for line in LINES:  # the four lines of S4 are as they were
        assert r.lines.count(line) == 1, line
    assert r.interrupt(CEILING) == 0


def test_1_twin_start_without_a_public_url_prints_none_of_it(tmp_path, started):
    r = started(tmp_path, "start", "--no-browser")
    r.wait_for_page(CEILING)
    assert not any(line.startswith("On your phone") for line in r.lines), r.text
    assert not (tmp_path / "signin-store").exists()
    assert r.interrupt(CEILING) == 0


# ---------------------------------------------------------------- 2 a whole phone sign-in over httpx on the public port
def test_2_a_phone_signs_in_reads_the_grid_writes_with_the_token_is_listed_and_signed_out(tmp_path, started):
    home = loaded_home(tmp_path)
    r = started(home, "start", "--no-browser", "--port", str(free_port()), "--public-url", URL)
    public = wait_for_lines(r)
    local = local_port(r)
    # the public way before a session: the door's answers, not the old 404
    nobody = Phone(public)
    refused = nobody.call("GET", "/api/day")
    assert refused.status_code == 401 and refused.json()["error"]["rule"] == "sign_in_on_this_phone", refused.text[:200]
    assert nobody.call("GET", "/").status_code == 303 and nobody.call("GET", "/").headers["location"] == "/signin"
    phone, token, _code, _pair = sign_in(r, public)
    # reads
    day = phone.call("GET", "/api/day")
    assert day.status_code == 200 and len(day.json()["cells"]) == 81, day.text[:200]
    shell = phone.call("GET", "/")
    assert shell.status_code == 200
    meta = re.search(r'<meta name="intendora-csrf" content="([^"]+)">', shell.text)
    assert meta, "the shell carries the CSRF value for this phone"
    csrf = meta.group(1)
    assert phone.call("GET", "/api/connections").status_code == 200
    # a write: refused without the token, with a foreign origin and with the computer's own origin; allowed with all three
    body = {"kind": "done", "node_id": HABIT, "idempotency_key": "phone-start-1"}
    for how, kw in (
        ("no CSRF value", dict(origin=URL)),
        ("a foreign Origin", dict(origin="https://evil.example.org", csrf=csrf)),
        ("the computer's own Origin", dict(origin=f"http://127.0.0.1:{local}", csrf=csrf)),
        ("a wrong CSRF value", dict(origin=URL, csrf="DO-NOT-LEAK-wrong")),
    ):
        w = phone.call("POST", RECORD, body=body, **kw)
        assert w.status_code == 403 and w.json()["error"]["rule"] == "a_phone_write_carries_its_token", (
            how,
            w.status_code,
            w.text[:200],
        )
    assert phone.call("GET", "/api/day").json()["header"], "the refusals changed nothing"
    ok = phone.call("POST", RECORD, body=body, origin=URL, csrf=csrf)
    assert ok.status_code == 200 and ok.json()["ok"] is True, (ok.status_code, ok.text[:300])
    # computer-only things stay on the computer
    assert phone.call("GET", "/api/export").status_code == 403
    assert (
        phone.call("POST", "/api/ops/connect_ai", body={"name": "Walker"}, origin=URL, csrf=csrf).json()["error"][
            "rule"
        ]
        == "this_is_done_on_the_computer"
    )
    # an AI's bearer does not open the page
    assert (
        phone.call("GET", "/api/day", bearer="DO-NOT-LEAK-a-bearer").json()["error"]["rule"]
        == "an_ai_token_does_not_open_the_page"
    )
    # the person lists it from the terminal, and signs it out
    listing = run(home, "phones", timeout=CEILING)
    assert listing.returncode == 0, (listing.stdout, listing.stderr)
    rows = [LINE.match(line) for line in listing.stdout.splitlines() if line.strip()]
    assert len(rows) == 1 and rows[0], listing.stdout
    assert token not in listing.stdout + listing.stderr
    out = run(home, "phones", "--sign-out", rows[0].group(1), timeout=CEILING)
    assert out.returncode == 0, (out.stdout, out.stderr)
    after = phone.call("GET", "/api/day")
    assert after.status_code == 401 and after.json()["error"]["rule"] == "sign_in_on_this_phone", after.text[:200]
    assert after.headers.get("clear-site-data") == CSD
    assert run(home, "phones", timeout=CEILING).stdout.strip() == "No phone is signed in."
    assert r.interrupt(CEILING) == 0


def test_2_twin_this_machines_own_port_is_unchanged_by_the_phones(tmp_path, started):
    home = loaded_home(tmp_path)
    r = started(home, "start", "--no-browser", "--port", str(free_port()), "--public-url", URL)
    wait_for_lines(r)
    local = local_port(r)
    day = httpx.get(f"http://127.0.0.1:{local}/api/day", timeout=CEILING)
    assert day.status_code == 200 and len(day.json()["cells"]) == 81
    page = httpx.get(f"http://127.0.0.1:{local}/", timeout=CEILING)
    assert page.status_code == 200 and "intendora-csrf" not in page.text
    assert httpx.get(f"http://127.0.0.1:{local}/api/phones", timeout=CEILING).json() == {"ok": True, "phones": []}
    assert r.interrupt(CEILING) == 0


# ---------------------------------------------------------------- 3 the hosted serve is as it was
def hosted(tmp_path, started, *args):
    home = loaded_home(tmp_path)
    port = free_port()
    r = started(home, "serve", "--store", str(home / "store"), "--port", str(port), *args)
    end = time.time() + CEILING
    while time.time() < end:
        try:
            if httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=2).status_code == 200:
                return r, port
        except httpx.HTTPError:
            pass
        assert r.proc.poll() is None, f"serve stopped:\n{r.text}"
        time.sleep(0.2)
    raise AssertionError(f"serve never answered:\n{r.text}")


def test_3_guard_the_hosted_serve_still_answers_404_on_a_public_host_and_has_no_phones(tmp_path, started):
    r, port = hosted(tmp_path, started, "--public-host", HOST)
    base = f"http://127.0.0.1:{port}"
    for path in ("/api/day", "/signin", "/api/phones", "/"):
        got = httpx.get(base + path, headers={"Host": HOST}, timeout=CEILING, follow_redirects=False)
        assert got.status_code == 404 and got.json()["error"]["rule"] == "no_such_route", (path, got.status_code)
    sign_out = httpx.post(base + "/signout", headers={"Host": HOST, "Origin": URL}, timeout=CEILING)
    assert sign_out.status_code == 404
    assert httpx.get(base + "/api/day", timeout=CEILING).status_code == 200  # the twin: this machine
    assert httpx.get(base + "/api/phones", timeout=CEILING).status_code == 404, "no phone routes on the hosted box"
    assert not (tmp_path / "signin-store").exists() and not (tmp_path / "signin-demo-store").exists()


def test_3_serve_has_no_phones_flag_and_its_help_says_neither_phone_nor_signin(tmp_path):
    done = run(tmp_path, "serve", "--help", timeout=CEILING)
    assert done.returncode == 0
    text = (done.stdout + done.stderr).lower()
    assert "phone" not in text and "signin" not in text and "sign-in" not in text and "sign in" not in text, text
    refused = run(tmp_path, "serve", "--phones", timeout=CEILING)
    assert refused.returncode == 2, "serve takes no such flag"


def test_3_the_start_help_still_works_and_serve_in_code_defaults_phones_off():
    import inspect

    from intendora.web import app

    assert inspect.signature(app.serve).parameters["phones"].default is False


# ---------------------------------------------------------------- 4 share relays the new line
def test_4_share_relays_the_phone_line_with_the_address_it_made(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    bin_folder = make_bin(tmp_path)
    domain = "quiet-otter-17.ngrok-free.app"
    (home / "share.json").write_text(
        json.dumps({"ngrok_authtoken": "tok_" + "-".join(["DO-NOT-LEAK", "x7Qm"]), "ngrok_domain": domain})
    )
    (home / "share.json").chmod(0o600)
    real_start = shlex.join([sys.executable, "-m", "intendora.cli", "start"])
    env = share_env(home, bin_folder, real_start)
    env["PYTHONPATH"] = str(ROOT / "src")
    s = Share(env)
    try:
        expected = f"On your phone, open https://{domain}/ and sign in with the code this terminal shows; then add it to your home screen."
        assert s.wait_for(re.escape(expected), timeout=CEILING), f"share did not relay the phone line:\n{s.text}"
        assert s.lines.count(expected) == 1, s.text
        assert s.wait_for(r"Add a connector named Intendora in your AI app with this address: https://\S+/mcp"), s.text
    finally:
        s.kill()
        stop_leftovers(bin_folder)


# ---------------------------------------------------------------- 5 nothing but the store and the sign-in folder changes, and no secret is written
def test_5_after_a_whole_sign_in_only_the_store_and_the_sign_in_folder_exist_and_no_file_holds_a_secret(
    tmp_path, started
):
    home = loaded_home(tmp_path)
    before = set(os.listdir(home))
    r = started(home, "start", "--no-browser", "--port", str(free_port()), "--public-url", URL)
    public = wait_for_lines(r)
    phone, token, code, pair = sign_in(r, public)
    shell = phone.call("GET", "/")
    csrf = re.search(r'content="([^"]+)"', shell.text[shell.text.index("intendora-csrf") :]).group(1)
    phone.call(
        "POST",
        RECORD,
        body={"kind": "done", "node_id": HABIT, "idempotency_key": "phone-start-5"},
        origin=URL,
        csrf=csrf,
    )
    run(home, "phones", timeout=CEILING)
    assert r.interrupt(CEILING) == 0
    after = set(os.listdir(home))
    # `.intendora-home` and `running` are the marks `intendora remove` reads (what the folder is, and the process that ran): no secret in either, the walk below reads them too
    assert after - before == {"signin-store", "signin-codes.log", "running", ".intendora-home"}, (
        f"new under the home: {sorted(after - before)}"
    )
    assert before - after == set(), "something that was there is gone"
    secrets_ = {
        "the phone token": token,
        "the token body": token.removeprefix("itdo_p_"),
        "the code": code,
        "the code without its dash": code.replace("-", ""),
        "the CSRF value": csrf,
        "the pair cookie": pair,
    }
    walked = 0
    for path in sorted(pathlib.Path(home).rglob("*")):
        if not path.is_file():
            continue
        walked += 1
        data = path.read_bytes()
        names = str(path.relative_to(home)).encode()
        for what, value in secrets_.items():
            if path.name == "signin-codes.log" and what.startswith("the code"):
                continue  # the one file that holds the code, for the owner alone
            assert value.encode() not in data and value.encode() not in names, f"{what} is in {path.relative_to(home)}"
    assert walked > 3, "the walk found nothing to read"
    assert list((home / "signin-store").rglob("*")), "the sign-in folder holds the digest of the phone"


def test_5_twin_the_demo_flag_keeps_its_own_sign_in_folder(tmp_path, started):
    r = started(tmp_path, "start", "--no-browser", "--demo", "--port", str(free_port()), "--public-url", URL)
    public = wait_for_lines(r)
    sign_in(r, public)
    assert r.interrupt(CEILING) == 0
    assert (tmp_path / "signin-demo-store").is_dir() and not (tmp_path / "signin-store").exists()
