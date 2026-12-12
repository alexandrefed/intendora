"""`intendora start --public-url URL [--public-port N]` (slice S4). Written by the tester; the builder never edits tests/.

Each check runs the real command in a child process with INTENDORA_HOME in a temporary folder. Nothing here is a real address: the public
name is `pair.example.org`, which nothing resolves; the checks talk to the second loopback port the command prints, and put the public
name in the Host header the way a tunnel would.

The lines the command prints, pinned literally (spec section "The door", contract of slice S4):

    Public address for cloud AIs: <url>/mcp
    Point your tunnel at http://127.0.0.1:<public port> (only the connector and its sign-in answer there).
    Name the connector Intendora.
    When your AI app opens the sign-in page, a one-time code appears here.

and the refusal: exit 2 with the rule `a_public_url_is_https_and_a_host` on an address that is not https (other than 127.0.0.1 or
localhost), or that has a path, a query or a fragment. `state_dir` is `<home>/signin-store` (`signin-demo-store` with `--demo`).
"""

import hashlib
import json
import pathlib
import re
import socket
import time
from urllib.parse import parse_qs, urlsplit

import httpx2 as httpx
import pytest
from support_onecmd import INIT, MCP_HEADERS, Running, free_port, run
from support_signin import CHALLENGE, CHATGPT, SHOWN, VERIFIER, input_value

URL = "https://pair.example.org"
HOST = "pair.example.org"
# One ceiling for every wait: a wait returns as soon as its condition holds, so a generous one costs nothing when the machine is calm.
CEILING = 60
RULE = "a_public_url_is_https_and_a_host"
LINES = (
    f"Public address for cloud AIs: {URL}/mcp",
    "Name the connector Intendora.",
    "When your AI app opens the sign-in page, a one-time code appears here.",
)
TUNNEL = re.compile(
    r"^Point your tunnel at http://127\.0\.0\.1:(\d+) \(only the connector and its sign-in answer there\)\.$"
)
PAGE = re.compile(r"^Page: http://127\.0\.0\.1:(\d+)/$")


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


def listening(r, port, end):
    """The lines are printed before the sockets accept (as the page's are), so wait until the public port accepts a connection."""
    while time.time() < end:
        with socket.socket() as probe:
            probe.settimeout(1)
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                return port
        if r.proc.poll() is not None:
            raise AssertionError(f"it stopped (exit {r.proc.returncode}) before listening:\n{r.text}")
        time.sleep(0.1)
    raise AssertionError(f"the public port {port} never accepted a connection:\n{r.text}")


def mcp_status_slow(port):
    return httpx.post(f"http://127.0.0.1:{port}/mcp", json=INIT, headers=MCP_HEADERS, timeout=CEILING).status_code


def wait_for_lines(r, timeout=CEILING):
    """The public port the tunnel line names, once the four lines are all printed."""
    end = time.time() + timeout
    while time.time() < end:
        found = [m.group(1) for line in r.lines if (m := TUNNEL.match(line))]
        if found and all(line in r.lines for line in LINES):
            return listening(r, int(found[0]), end)
        if r.proc.poll() is not None:
            raise AssertionError(f"it stopped (exit {r.proc.returncode}) before printing the lines:\n{r.text}")
        time.sleep(0.1)
    raise AssertionError(f"the four lines were not printed within {timeout} s:\n{r.text}")


def local_port(r):
    return int(next(m.group(1) for line in r.lines if (m := PAGE.match(line))))


TIMELINE = []  # (step, seconds, outcome) of every request `on_public` made in this test, printed when a test fails


def on_public(port, method, path, **kw):
    """A request to the public port with the public name in the Host header, as a tunnel forwards it (60 s, and timed)."""
    headers = {"Host": HOST, **kw.pop("headers", {})}
    began = time.time()
    outcome = "no answer"
    try:
        answer = httpx.request(
            method, f"http://127.0.0.1:{port}{path}", headers=headers, timeout=CEILING, follow_redirects=False, **kw
        )
        outcome = answer.status_code
        return answer
    except httpx.HTTPError as e:
        outcome = type(e).__name__
        raise
    finally:
        TIMELINE.append((f"{method} {path}", round(time.time() - began, 2), outcome))


def timed(test):
    """Run `test`; when it fails, say which step was reached, how long each request took, and what the child printed."""
    import functools

    @functools.wraps(test)
    def wrapper(*args, **kw):
        TIMELINE.clear()
        try:
            return test(*args, **kw)
        except BaseException as e:
            steps = "\n".join(f"  {name}: {seconds} s -> {outcome}" for name, seconds, outcome in TIMELINE)
            raise AssertionError(f"{type(e).__name__}: {e}\nsteps (last is the one that failed):\n{steps}") from e

    return wrapper


# ---------------------------------------------------------------- the printed lines
def test_start_with_a_public_url_prints_the_four_lines_exactly_once_and_listens_on_the_public_port(tmp_path, started):
    r = started(tmp_path, "start", "--no-browser", "--public-url", URL)
    public = wait_for_lines(r)
    local = r.wait_for_page(CEILING)
    assert public != local and public > local, "the public port is the first free port after the local one"
    for line in LINES:
        assert r.lines.count(line) == 1, (line, r.text)
    assert sum(1 for line in r.lines if TUNNEL.match(line)) == 1
    assert r.lines.index(LINES[0]) < next(i for i, line in enumerate(r.lines) if TUNNEL.match(line))
    # the public port really listens, and answers only for the connector
    assert mcp_status_slow(public) == 401
    # since slice P5 the public port also serves a phone: with no session the page is the sign-in door's (401, and `/` goes to `/signin`), never the old 404
    for answer in (
        httpx.get(f"http://127.0.0.1:{public}/api/health", timeout=CEILING),
        on_public(public, "GET", "/api/health"),
    ):
        assert answer.status_code == 401 and answer.json()["error"]["rule"] == "sign_in_on_this_phone", answer.text[
            :200
        ]
    root = on_public(public, "GET", "/")
    assert root.status_code == 303 and root.headers["location"] == "/signin", (root.status_code, root.headers)
    assert on_public(public, "POST", "/mcp", json=INIT, headers=MCP_HEADERS).status_code == 401
    # twin: this machine's own port still answers the page
    assert httpx.get(f"http://127.0.0.1:{local}/api/health", timeout=CEILING).status_code == 200
    assert r.interrupt(CEILING) == 0


def test_an_explicit_public_port_is_the_one_used(tmp_path, started):
    wanted = free_port()
    r = started(tmp_path, "start", "--no-browser", "--public-url", URL, "--public-port", str(wanted))
    assert wait_for_lines(r) == wanted
    assert mcp_status_slow(wanted) == 401
    assert r.interrupt(CEILING) == 0


def test_start_without_a_public_url_prints_none_of_the_four_lines_and_opens_no_second_port(tmp_path, started):
    r = started(tmp_path, "start", "--no-browser")
    r.wait_for_page(CEILING)
    assert not any(line in r.lines or TUNNEL.match(line) for line in LINES for line in (line,)), r.text
    assert not any(TUNNEL.match(line) or line.startswith("Public address for cloud AIs") for line in r.lines)
    assert "Name the connector Intendora." not in r.lines
    assert not (tmp_path / "signin-store").exists(), "no own sign-in without a public address"
    assert r.interrupt(CEILING) == 0


# ---------------------------------------------------------------- the refusals
@pytest.mark.parametrize(
    "bad",
    ["http://pair.example.org", f"{URL}/x", f"{URL}?a=1", f"{URL}#frag"],
    ids=["http", "path", "query", "fragment"],
)
def test_a_public_url_that_is_not_https_and_a_host_exits_2_with_the_rule_and_serves_nothing(tmp_path, bad):
    done = run(tmp_path, "start", "--no-browser", "--public-url", bad, timeout=CEILING)
    assert done.returncode == 2, (done.returncode, done.stdout, done.stderr)
    assert RULE in done.stdout + done.stderr
    assert not (tmp_path / "service-port").exists(), "it started serving before refusing"
    assert not any(line in done.stdout for line in LINES)


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_http_on_loopback_is_allowed_beside_the_refusal_of_other_http_hosts(tmp_path, started, host):
    port = free_port()
    address = f"http://{host}:{port}"
    r = started(tmp_path, "start", "--no-browser", "--public-url", address)
    end = time.time() + CEILING
    while time.time() < end and f"Public address for cloud AIs: {address}/mcp" not in r.lines:
        assert r.proc.poll() is None, f"it stopped (exit {r.proc.returncode}):\n{r.text}"
        time.sleep(0.1)
    assert f"Public address for cloud AIs: {address}/mcp" in r.lines, r.text
    assert RULE not in r.text


def started_on_own_ports(started, home, *flags):
    """`start --public-url` on two ports chosen by the operating system, retried when the service stops with "Address already in use".

    The command looks for a free port from 8771 upward and binds it later (it probes, then binds): every other copy of the suite, and any real service on the
    machine, scans the same numbers, so on a busy machine two of them pick the same port in the same instant and one stops with exit 2. That is the machine, not
    the sign-in state this test is about: take ports from the system's own range (nobody scans it) and, if one is still taken in the gap, try again, at most four times."""
    last = None
    for _ in range(4):
        local = free_port()
        public = free_port()
        while public == local:
            public = free_port()
        r = started(
            home,
            "start",
            "--no-browser",
            *flags,
            "--public-url",
            URL,
            "--port",
            str(local),
            "--public-port",
            str(public),
        )
        try:
            return r, wait_for_lines(r)
        except AssertionError as e:
            if "Address already in use" not in str(e) and "no_free_port" not in str(e):
                raise
            last = e
            r.kill()
    raise AssertionError(f"four starts in a row met a taken port: {last}")


# ---------------------------------------------------------------- the state folder
@pytest.mark.parametrize(
    ("flags", "kept", "absent"),
    [((), "signin-store", "signin-demo-store"), (("--demo",), "signin-demo-store", "signin-store")],
)
def test_the_sign_in_state_is_kept_beside_the_store_it_belongs_to(tmp_path, started, flags, kept, absent):
    r, public = started_on_own_ports(started, tmp_path, *flags)
    # `wait_for_lines` returns once the public port ACCEPTS a connection, and the sockets accept (into the kernel's backlog) as soon as they are bound, before the
    # server is serving: wait until the service itself answers, so the first request and the Ctrl-C below never meet a server that is still starting.
    r.wait_for_page(CEILING)
    registered = on_public(
        public,
        "POST",
        "/register",
        json={
            "redirect_uris": [CHATGPT],
            "client_name": "E2E",
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
        },
    )
    assert registered.status_code == 201, registered.text
    # polled with a bound that only catches a hang: the folder is looked for until it is there, not read once at the instant the answer arrived
    end = time.time() + CEILING
    while not (tmp_path / kept).is_dir() and time.time() < end:
        time.sleep(0.05)
    assert (tmp_path / kept).is_dir(), r.text
    assert not (tmp_path / absent).exists()
    assert r.interrupt(CEILING) == 0


# ---------------------------------------------------------------- the full sign-in through the public port
def snapshot(home, skip):
    """{relative path: sha256} of every file under `home` except the folders in `skip` and the `service-port` note (`start` removes it on exit)."""
    out = {}
    for path in sorted(pathlib.Path(home).rglob("*")):
        if path.is_file() and path.name != "service-port" and not (set(path.relative_to(home).parts[:1]) & set(skip)):
            out[str(path.relative_to(home))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def wait_for_line(r, pattern, timeout=CEILING):
    end = time.time() + timeout
    while time.time() < end:
        for line in r.lines:
            m = re.match(pattern, line)
            if m:
                return m
        time.sleep(0.05)
    raise AssertionError(f"no line matched {pattern!r}:\n{r.text}")


@timed
def test_a_full_sign_in_through_the_public_port_ends_in_a_connector_that_lists_tools(tmp_path, started):
    r = started(tmp_path, "start", "--no-browser", "--public-url", URL)
    public = wait_for_lines(r)
    r.wait_for_page(CEILING)
    before = snapshot(
        tmp_path, skip=("store", "signin-store", "running", ".intendora-home")
    )  # the marks `intendora remove` reads, written by the start itself
    resource = f"{URL}/mcp"
    origin = {"Origin": URL}

    registered = on_public(
        public,
        "POST",
        "/register",
        json={
            "redirect_uris": [CHATGPT],
            "client_name": "E2E",
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
        },
    )
    assert registered.status_code == 201, registered.text
    client_id = registered.json()["client_id"]
    started_flow = on_public(
        public,
        "GET",
        "/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": CHATGPT,
            "code_challenge": CHALLENGE,
            "code_challenge_method": "S256",
            "state": "state-123",
            "scope": "intendora",
            "resource": resource,
        },
    )
    assert started_flow.status_code == 302, started_flow.text[:300]
    where = urlsplit(started_flow.headers["location"])
    assert where.path == "/consent"
    page = on_public(public, "GET", "/consent", params={"txn_id": parse_qs(where.query)["txn_id"][0]})
    assert page.status_code == 200, page.text[:300]
    # the child's lines reach `r.lines` through a reader thread: poll for the code line, never assume it is already there
    code = SHOWN.match(wait_for_line(r, r"^Sign-in code for E2E \(chatgpt\.com\): .*$").group(0)).group(1)
    cookie = page.headers["set-cookie"].split(";")[0]
    done = on_public(
        public,
        "POST",
        "/consent",
        data={
            "txn_id": input_value(page.text, "txn_id"),
            "csrf_token": input_value(page.text, "csrf_token"),
            "code": code,
            "action": "connect",
        },
        headers={"Cookie": cookie, **origin},
    )
    assert done.status_code == 302, done.text[:300]
    answer = parse_qs(urlsplit(done.headers["location"]).query)
    wait_for_line(r, r"^Connected: E2E \(chatgpt\.com\)\. Disconnect it any time on the page, under Connected AIs\.$")
    tokens = on_public(
        public,
        "POST",
        "/token",
        data={
            "client_id": client_id,
            "grant_type": "authorization_code",
            "code": answer["code"][0],
            "code_verifier": VERIFIER,
            "redirect_uri": CHATGPT,
        },
    )
    assert tokens.status_code == 200, tokens.text
    bearer = {"Authorization": f"Bearer {tokens.json()['access_token']}", **MCP_HEADERS}
    opened = on_public(public, "POST", "/mcp", json=INIT, headers=bearer)
    assert opened.status_code == 200, opened.text[:300]
    session = {"mcp-session-id": opened.headers["mcp-session-id"]} if "mcp-session-id" in opened.headers else {}
    on_public(
        public,
        "POST",
        "/mcp",
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        headers={**bearer, **session},
    )
    listed = on_public(
        public, "POST", "/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, headers={**bearer, **session}
    )
    assert listed.status_code == 200 and "read_setup" in listed.text, listed.text[:300]
    # the token and the code are not the page's to use: an AI's bearer is refused on the page, valid or not
    refused = on_public(public, "GET", "/api/day", headers={"Authorization": bearer["Authorization"]})
    assert refused.status_code == 403 and refused.json()["error"]["rule"] == "an_ai_token_does_not_open_the_page", (
        refused.text[:200]
    )

    assert r.interrupt(CEILING) == 0
    assert (
        snapshot(tmp_path, skip=("store", "signin-store", "signin-codes.log", "running", ".intendora-home")) == before
    ), "something outside the store and signin-store changed"
    assert (tmp_path / "signin-store").is_dir()
    needles = [
        code.encode(),
        code.replace("-", "").encode(),
        tokens.json()["access_token"].encode(),
        answer["code"][0].encode(),
    ]
    for path in pathlib.Path(tmp_path).rglob("*"):
        if path.is_file():
            blob = path.read_bytes()
            for needle in needles:
                if path.name == "signin-codes.log" and needle in needles[:2]:
                    continue  # the one file that holds the code, for the owner alone
                assert needle not in blob, f"a secret of {len(needle)} characters is in {path.relative_to(tmp_path)}"
    assert not any(code in line and not SHOWN.match(line) for line in r.lines), (
        "the code was printed anywhere but its own line"
    )
    assert json.dumps(r.lines).count(tokens.json()["access_token"]) == 0
