"""Own sign-in provider tests: helpers shared by `test_signin_provider.py`. Written by the tester; the builder never edits tests/.

The provider is driven the way an AI app drives it, without the HTML page (a later slice): `POST /register`, `GET /authorize`, then the
test calls `provider.issue_code(txn_id)` and `provider.approve(txn_id, code)` itself, reads the code from the lines the provider showed,
and exchanges what the redirect carries at `POST /token`. Everything here is invented; every secret-looking value is made at run time.
Time is a `Clock` the test moves; nothing sleeps.
"""

import asyncio
import base64
import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

from starlette.applications import Starlette
from starlette.testclient import TestClient
from support_public_sign_in import connections

from conftest import mod

HOST = "pair.example.org"
BASE = f"https://{HOST}"
RESOURCE = BASE + "/mcp"
CHATGPT = "https://chatgpt.com/connector_platform_oauth_redirect"
CLAUDE = "https://claude.ai/api/mcp/auth_callback"
LOOPBACK = "http://127.0.0.1:53111/callback"
VERIFIER = "v" * 20 + "-verifier-" + "0123456789" * 3
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()
SHOWN = re.compile(
    r"^Sign-in code for .*: ([A-HJKMNP-TV-Z2-9]{4}-[A-HJKMNP-TV-Z2-9]{4}) \(works once, for 10 minutes\)$"
)
HOUR = 3600


class Clock:
    """A float clock the test moves."""

    def __init__(self, start=1_800_000_000.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@dataclass
class Rig:
    provider: object
    client: TestClient
    lines: list
    clock: Clock
    state_dir: object
    store: object
    settings: object
    seen: list = field(default_factory=list)  # every response body the helpers saw, for the no-secret check


def build_provider(store, settings):
    return mod("signin.provider").PairingProvider(store, settings)


def make_settings(tmp_path, lines, clock, name="signin", **more):
    return mod("signin").OwnSignin(base_url=BASE, state_dir=tmp_path / name, show=lines.append, clock=clock, **more)


def make_rig(store, tmp_path, clock=None):
    clock = clock or Clock()
    lines = []
    settings = make_settings(tmp_path, lines, clock)
    provider = build_provider(store, settings)
    app = Starlette(routes=provider.get_routes("/mcp"))
    client = TestClient(app, base_url=BASE, follow_redirects=False)
    return Rig(provider, client, lines, clock, settings.state_dir, store, settings)


def restarted(rig):
    """A second provider on the same state folder and store, as after the program was stopped and started again."""
    settings = make_settings(rig.state_dir.parent, rig.lines, rig.clock, name=rig.state_dir.name)
    provider = build_provider(rig.store, settings)
    client = TestClient(Starlette(routes=provider.get_routes("/mcp")), base_url=BASE, follow_redirects=False)
    return Rig(provider, client, rig.lines, rig.clock, rig.state_dir, rig.store, settings)


def run(coro):
    return asyncio.run(coro)


def seen(rig, response):
    rig.seen.append(response.headers.items().__repr__() + response.text)
    return response


# ---------------------------------------------------------------- registering and authorizing
def register_body(redirects=(CHATGPT,), name="test client", method="none", **more):
    return {
        "redirect_uris": list(redirects),
        "client_name": name,
        "token_endpoint_auth_method": method,
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        **more,
    }


def register(rig, redirects=(CHATGPT,), name="test client", method="none", **more):
    return seen(rig, rig.client.post("/register", json=register_body(redirects, name, method, **more)))


def registered(rig, redirects=(CHATGPT,), name="test client", method="none"):
    r = register(rig, redirects, name, method)
    assert r.status_code == 201, r.text
    return r.json()


def authorize_params(client, redirect=CHATGPT, resource=RESOURCE, state="state-123", method="S256", **more):
    params = {
        "response_type": "code",
        "client_id": client["client_id"],
        "redirect_uri": redirect,
        "code_challenge": CHALLENGE,
        "code_challenge_method": method,
        "state": state,
        "scope": "intendora",
    }
    if resource is not None:
        params["resource"] = resource
    params.update(more)
    return params


def authorize(rig, client, **kw):
    return seen(rig, rig.client.get("/authorize", params=authorize_params(client, **kw)))


def query_of(url):
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


def txn_of(response):
    """The sign-in id of a 302 to the sign-in page; fails with the response when the request was not sent there."""
    assert response.status_code == 302, (response.status_code, response.text)
    where = response.headers["location"]
    assert where.startswith(f"{BASE}/consent?txn_id="), where
    return query_of(where)["txn_id"]


def not_sent_on(response):
    """True when the request was refused: a direct 400, or a redirect that carries `error` and no `code`, and never the page."""
    if response.status_code == 400:
        return True
    if response.status_code != 302:
        return False
    where = response.headers["location"]
    return "/consent" not in where and "error" in query_of(where) and "code" not in query_of(where)


def shown_code(rig):
    """The code of the last `Sign-in code` line."""
    found = [m.group(1) for line in rig.lines if (m := SHOWN.match(line))]
    assert found, rig.lines
    return found[-1]


@dataclass
class Paired:
    client: dict
    txn: str
    code: str
    approval: object
    auth_code: str = ""
    state: str = ""
    redirect: str = ""


def sign_in(rig, client, redirect=CHATGPT, state="state-123", **kw):
    """authorize, issue the code, approve with it. Returns `Paired` (the approval may be a refusal when `kw` makes one)."""
    txn = txn_of(authorize(rig, client, redirect=redirect, state=state, **kw))
    status, _ = run_issue(rig, txn)
    assert status == "shown", status
    code = shown_code(rig)
    approval = rig.provider.approve(txn, code)
    done = Paired(client, txn, code, approval)
    if approval.status == "ok":
        q = query_of(approval.redirect)
        done.auth_code, done.state, done.redirect = q["code"], q.get("state", ""), approval.redirect
    return done


def run_issue(rig, txn):
    return rig.provider.issue_code(txn)


def pair(rig, redirects=(CHATGPT,), name="test client", method="none", redirect=None):
    client = registered(rig, redirects, name, method)
    return sign_in(rig, client, redirect=redirect or redirects[0])


# ---------------------------------------------------------------- the token endpoint
def token_form(client, **more):
    form = {"client_id": client["client_id"], **more}
    if client.get("client_secret"):
        form["client_secret"] = client["client_secret"]
    return form


def exchange(rig, paired, verifier=VERIFIER, redirect=None):
    return seen(
        rig,
        rig.client.post(
            "/token",
            data=token_form(
                paired.client,
                grant_type="authorization_code",
                code=paired.auth_code,
                code_verifier=verifier,
                redirect_uri=redirect or CHATGPT,
            ),
        ),
    )


def tokens(rig, paired, redirect=None):
    r = exchange(rig, paired, redirect=redirect)
    assert r.status_code == 200, r.text
    return r.json()


def refresh(rig, client, refresh_token):
    return seen(
        rig,
        rig.client.post("/token", data=token_form(client, grant_type="refresh_token", refresh_token=refresh_token)),
    )


def verify(provider, token):
    return run(provider.verify_token(token))


def error_of(response):
    try:
        return response.json().get("error")
    except ValueError:
        return None


def oauth_connections(store):
    return [c for c in connections(store) if c.get("kind") == "oauth"]


# ---------------------------------------------------------------- what a flow produced
def every_file_bytes(folder):
    return [p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()]


class DebugLogs:
    """Every log record at DEBUG and above from every logger, as one string."""

    def __init__(self):
        self.records = []
        outer = self

        class Handler(logging.Handler):
            def emit(self, record):
                outer.records.append(record)

        self.handler = Handler(level=logging.DEBUG)
        self.attached = []

    def start(self):
        root = logging.getLogger()
        self.old = root.level
        root.addHandler(self.handler)
        root.setLevel(logging.DEBUG)
        for name in list(logging.root.manager.loggerDict):
            logger = logging.getLogger(name)
            if not isinstance(logger, logging.PlaceHolder) and not logger.propagate:
                logger.addHandler(self.handler)
                self.attached.append(logger)
        return self

    def stop(self):
        root = logging.getLogger()
        root.removeHandler(self.handler)
        root.setLevel(self.old)
        for logger in self.attached:
            logger.removeHandler(self.handler)

    def text(self, skip=()):
        """Every record as one string, except those of loggers named by `skip` (a name or a dotted prefix of one)."""
        kept = [r for r in self.records if not any(r.name == n or r.name.startswith(n + ".") for n in skip)]
        return "\n".join(f"{r.getMessage()} {r.args or ''} {r.exc_text or ''}" for r in kept)


def dumps(value):
    return json.dumps(value, sort_keys=True)


# ---------------------------------------------------------------- the sign-in page (slice S3)
# Added by the page tester. The page is driven through the real app (`create_app(..., own_signin=...)`) as the AI app's browser would:
# `/register`, `/authorize`, then `GET` and `POST /consent` with the cookie and the token the page gave.
PAGE_PEER = ("127.0.0.1", 50000)
COOKIE_NAME = "__Host-intendora-signin"
CSP = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'"
EXPIRED = "This sign-in has expired. Start again from your AI app."
SPENT = "That code no longer works. Open the sign-in again from your AI app; a new code will appear in the terminal."
ASKS = "asks to read and save your Intendora answers."


@dataclass
class PageWorld:
    store: object
    app: object
    lines: list
    clock: Clock
    settings: object
    state_dir: object


def page_world(store, tmp_path, base=BASE, **kw):
    """The real app with its own sign-in on at `base`; `lines` is what Intendora showed on the terminal."""
    from support_public_sign_in import door_app

    lines = []
    clock = Clock()
    settings = mod("signin").OwnSignin(base_url=base, state_dir=tmp_path / "signin", show=lines.append, clock=clock)
    kw.setdefault("public_hosts", ())
    app = door_app(store, own_signin=settings, **kw)
    return PageWorld(store, app, lines, clock, settings, settings.state_dir)


def page_client(world, base_url=BASE):
    """A TestClient (use it in a `with`) whose Host is the pair host and whose peer is this machine. Redirects are not followed."""
    return TestClient(world.app, base_url=base_url, client=PAGE_PEER, follow_redirects=False)


def codes_shown(world):
    return [m.group(1) for line in world.lines if (m := SHOWN.match(line))]


def input_value(html_text, name):
    """The `value` of the `<input name=...>` in a page, however its attributes are ordered; None when there is no such field."""
    import html as html_module

    for tag in re.findall(r"<input\b[^>]*>", html_text, flags=re.IGNORECASE):
        if re.search(rf"""\bname=["']?{re.escape(name)}["']?(?=[\s/>])""", tag):
            found = re.search(r"""\bvalue=(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", tag)
            return html_module.unescape(next(g for g in found.groups() if g is not None)) if found else ""
    return None


@dataclass
class SignInPage:
    txn: str
    csrf: str
    cookie: str  # the whole `Cookie` header value, `name=value`
    html: str
    response: object


def read_page(response, txn):
    """The page of a 200 answer as its parts. The cookie is the one `Set-Cookie` set."""
    assert response.status_code == 200, (response.status_code, response.text[:300])
    set_cookie = response.headers.get("set-cookie", "")
    return SignInPage(
        txn=txn,
        csrf=input_value(response.text, "csrf_token") or "",
        cookie=set_cookie.split(";")[0],
        html=response.text,
        response=response,
    )


def start_sign_in(c, name="test client", redirect=CHATGPT, state="state-123", client=None):
    """Register (unless `client` is given) and open `/authorize`. Returns `(client, txn id)`."""
    if client is None:
        r = c.post("/register", json=register_body((redirect,), name))
        assert r.status_code == 201, r.text
        client = r.json()
    return client, txn_of(c.get("/authorize", params=authorize_params(client, redirect=redirect, state=state)))


def open_page(c, txn):
    """GET the sign-in page for `txn` with no cookie jar carried over from an earlier page."""
    c.cookies.clear()
    return c.get("/consent", params={"txn_id": txn})


def submit(c, page, code="", action="connect", csrf=None, cookie=True, origin=BASE):
    """POST the form as a browser would. `csrf` replaces the form's token, `cookie=False` sends none, `origin=None` sends no Origin."""
    c.cookies.clear()
    headers = {}
    if cookie:
        headers["Cookie"] = page.cookie if cookie is True else cookie
    if origin is not None:
        headers["Origin"] = origin
    form = {"txn_id": page.txn, "csrf_token": page.csrf if csrf is None else csrf, "code": code, "action": action}
    return c.post("/consent", data=form, headers=headers)


def newest(world, before):
    """The one code line shown since `before` lines; fails when it is not exactly one."""
    fresh = [m.group(1) for line in world.lines[before:] if (m := SHOWN.match(line))]
    assert len(fresh) == 1, world.lines[before:]
    return fresh[0]


def follow_params(response):
    assert response.status_code == 302, (response.status_code, response.text[:300])
    return query_of(response.headers["location"])


# ---------------------------------------------------------------- the end-to-end sign-in with the MCP SDK's own OAuth client
class MemoryStorage:
    """The SDK client's token storage, kept in memory."""

    def __init__(self):
        self.tokens = None
        self.client_info = None

    async def get_tokens(self):
        return self.tokens

    async def set_tokens(self, tokens):
        self.tokens = tokens

    async def get_client_info(self):
        return self.client_info

    async def set_client_info(self, client_info):
        self.client_info = client_info


def free_port():
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@dataclass
class OwnLive:
    url: str
    world: PageWorld
    server: object
    thread: object

    @property
    def mcp_url(self):
        return self.url + "/mcp"

    def stop(self):
        self.server.should_exit = True
        self.thread.join(timeout=10)


def start_own_live(store, tmp_path):
    """The real app, own sign-in on at its own address, listening on a free loopback port."""
    import threading
    import time

    import uvicorn

    port = free_port()
    world = page_world(store, tmp_path, base=f"http://127.0.0.1:{port}")
    server = uvicorn.Server(uvicorn.Config(world.app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started:
        assert time.time() < deadline and thread.is_alive(), "the test server did not start"
        time.sleep(0.05)
    return OwnLive(f"http://127.0.0.1:{port}", world, server, thread)


def sdk_sign_in(live, name="E2E", redirect="http://127.0.0.1:53999/callback"):
    """Everything the SDK's `OAuthClientProvider` does, ending in a `Client` that has listed the tools.

    The redirect handler is the person: it opens the sign-in page, reads the code from what Intendora showed, types it, and gives the
    answer back. Returns `(storage, tool names, the FastMCP result of read_session_script, the `Client` call results dict)`.
    """
    import httpx2 as httpx
    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport
    from mcp.client.auth import OAuthClientProvider
    from mcp.shared.auth import AuthorizationCodeResult, OAuthClientMetadata

    storage = MemoryStorage()
    answer = {}
    origin = live.url

    async def redirect_handler(authorization_url):
        async with httpx.AsyncClient(follow_redirects=False) as browser:
            first = await browser.get(authorization_url)
            assert first.status_code == 302, (first.status_code, first.text[:300])
            page_url = first.headers["location"]
            assert page_url.startswith(origin + "/consent?txn_id="), page_url
            before = len(codes_shown(live.world))
            page = await browser.get(page_url)
            assert page.status_code == 200, (page.status_code, page.text[:300])
            fresh = codes_shown(live.world)[before:]
            assert len(fresh) == 1, live.world.lines
            done = await browser.post(
                origin + "/consent",
                data={
                    "txn_id": input_value(page.text, "txn_id"),
                    "csrf_token": input_value(page.text, "csrf_token"),
                    "code": fresh[0],
                    "action": "connect",
                },
                headers={"Origin": origin},
            )
            assert done.status_code == 302, (done.status_code, done.text[:300])
            answer.update(query_of(done.headers["location"]))

    async def callback_handler():
        return AuthorizationCodeResult(code=answer["code"], state=answer.get("state"), iss=answer.get("iss"))

    meta = OAuthClientMetadata(
        client_name=name,
        redirect_uris=[redirect],
        grant_types=["authorization_code", "refresh_token"],
        response_types=["code"],
        token_endpoint_auth_method="none",
    )
    provider = OAuthClientProvider(
        server_url=live.mcp_url,
        client_metadata=meta,
        storage=storage,
        redirect_handler=redirect_handler,
        callback_handler=callback_handler,
    )

    async def go():
        async with Client(StreamableHttpTransport(live.mcp_url, auth=provider)) as client:
            tools = [t.name for t in await client.list_tools()]
            read = await client.call_tool("read_session_script", {})
            draft = await client.call_tool(
                "save_draft",
                {
                    "session": "first-day",
                    "question": "8.5",
                    "item": "0",
                    "scope": "centre",
                    "value": "At breakfast, on my phone.",
                },
            )
            return tools, read, draft

    import asyncio

    tools, read, draft = asyncio.run(go())
    return storage, tools, read, draft, answer


# ---------------------------------------------------------------- the phone door (slice P3)
# Added by the P3 tester. The real app with `phones=True`: own sign-in on at `base`, the device gate on with nobody listed (as `start` runs it), a backup folder so
# the local twins of the computer-only refusals can succeed.
def phone_world(store, tmp_path, base=BASE, **kw):
    """`page_world` with `phones=True`; `public_port` and anything else goes to `create_app`."""
    kw.setdefault("person_devices", ())
    kw.setdefault("connector_devices", ())
    kw.setdefault("backup_dir", tmp_path / "backups")
    return page_world(store, tmp_path, base=base, phones=True, **kw)
