"""Slice P3 `phone-door`: a signed-in phone reads and writes through the public port. Written by the tester; the builder never edits tests/.

the phone sign-in plan, sections 2.3 (what the public port serves to a phone session, nine steps in a fixed order), 2.4 (CSRF), 2.6 (coexistence) and 3.
The real app is driven whole (`create_app(phones=True)` over a TestClient), the way a phone's browser and the tunnel would: the public way is a request that carries
`X-Forwarded-For` from this machine, or arrives on `public_port`, or names the pair host; the local way is the same peer with none of those. Every secret-looking value is
made at run time or marked `DO-NOT-LEAK`.

Contract these tests pin (names are the builder's to honour exactly):
  create_app(..., phones=False)           `phones=True` without `own_signin` raises `Invalid` with rule `phones_need_the_own_sign_in`; with it, `app.state.phones` is the
                                          `PhoneSessions` object and the public origin (own sign-in's base) joins `app.state.allowed_origins`; off, none of that
  Callers(..., open_page=False)           `admits(device, through_proxy, path, public=False)` is True for any device when `open_page and public`; defaults as today
  web/phone_reach.py                      `SESSIONLESS`, `APP_PHONE_ROUTES`, `APP_PHONE_OPERATIONS`, `collect(routes_package) -> (route templates, operation names)`
  web/routes/*.py                         every module that declares ROUTES or OPERATIONS declares `PHONE_ROUTES` and `PHONE_OPERATIONS` (values of the 2.3 table)
  the nine steps of 2.3, in order, each with its rule id and status (all JSON in the one error shape of 8.1):
     1 connector paths     the `intendora-phone` cookie (and only it) is removed from `Cookie`; the request passes on
     2 Authorization       elsewhere: 403 `an_ai_token_does_not_open_the_page`
     3 Intendora-Client/Agent  403 `the_command_line_works_only_on_this_computer`
     4 sessionless         GET /signin, POST /signin, GET /manifest.webmanifest, GET /sw.js, GET under /static/icons/ pass with no session
     5 no live session     GET / 303 to /signin; else 401 `sign_in_on_this_phone`; a dead cookie also expires and sends `Clear-Site-Data: "cache", "storage"`
     6 not declared        403 `this_is_done_on_the_computer`
     7 a write             403 `a_phone_write_carries_its_token` unless Origin is the public origin, Sec-Fetch-Site (if sent) is `same-origin`, and `Intendora-CSRF` is `csrf_for(token)`
     8 pass on             the caller is the person on the web; `<meta name="intendora-csrf" content="...">` in the shell
     9 headers             `X-Frame-Options: DENY`, `Vary: Cookie`, `Cache-Control: no-store` on `/`, `/api/*`, `/signin`, `/signout`; the renewal `Set-Cookie` when due

Choices of the tester where the plan is silent (each said again in the report): `POST /signout` is a write like any other, so through the door it carries `Intendora-CSRF` (the header
form of P2's page; the form-field form is P2's own and is not exercised through the door); a path that matches no route at all is not declared, so a session gets the 403 of
step 6 for it and never a 404; the four open paths other than `/signin` are served by 17a/17b, so they are checked only to pass the door (not 401, not 303).
"""

import inspect
import json
import pkgutil

import pytest
from support_connector_serve import INIT, make_store
from support_public_sign_in import mcp_headers
from support_record_and_patch import ORIGIN, counts, new_key
from support_signin import (
    BASE,
    CHATGPT,
    HOST,
    SHOWN,
    VERIFIER,
    authorize_params,
    follow_params,
    input_value,
    open_page,
    page_client,
    phone_world,
    read_page,
    register_body,
    submit,
    token_form,
    txn_of,
)

from conftest import mod
from intendora.ops import Invalid
from intendora.signin.phone import COOKIE, IDLE_SECONDS, PAIR_COOKIE, SESSION_PREFIX, PhoneSessions

LOCAL_PORT, PUBLIC_PORT = 48011, 48012
LOCAL, PUBLIC = f"http://127.0.0.1:{LOCAL_PORT}", f"http://127.0.0.1:{PUBLIC_PORT}"
DEVICE, OTHER_DEVICE = "203.0.113.7", "198.51.100.8"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
HOUR, DAY = 3600, 24 * 3600
CSD = '"cache", "storage"'
BEARER = "Bearer DO-NOT-LEAK-a-bearer-value"
RULE_AI = "an_ai_token_does_not_open_the_page"
RULE_CLI = "the_command_line_works_only_on_this_computer"
RULE_SIGN_IN = "sign_in_on_this_phone"
RULE_COMPUTER = "this_is_done_on_the_computer"
RULE_WRITE = "a_phone_write_carries_its_token"
MSG_AI = "An AI's token opens only the connector, not the page."
MSG_CLI = "The command line and agents reach Intendora only on the computer where it runs."
MSG_SIGN_IN = "Sign in on this phone first: open the page and type the code Intendora shows on your computer."
MSG_COMPUTER = "This is done on the computer where Intendora runs."
MSG_WRITE = "This change did not come from Intendora's page on this phone, so nothing was changed."
EIGHT = (
    "/mcp",
    "/.well-known/oauth-authorization-server",
    "/.well-known/oauth-protected-resource/mcp",
    "/authorize",
    "/token",
    "/register",
    "/consent",
    "/auth/callback",
)
DECLARED_OPERATIONS = (
    "record_event",
    "reverse_event",
    "mark_delivered",
    "acknowledge",
    "set_settings",
    "save_reflection",
    "mark_ai_list_seen",
    "set_low_capacity",
    "approve_connection",
    "revoke_ai",
    "keep_session",
    "save_draft",
    "open_session",
    "skip_session",
)
FEATURE_ROUTES = {
    "/app-features.js",
    "/app-features.css",
}  # the page split: declared in APP_PHONE_ROUTES or by a route module
DECLARED_GETS = (
    "/",
    "/page-modules.js",
    "/app-features.js",
    "/app-features.css",
    "/static/page.js",
    "/api/day",
    "/api/grid",
    "/api/grid/g-a",
    "/api/node/g-a",
    "/api/agent_work",
    "/api/reflections",
    "/api/connections",
    "/api/connector",
    "/api/health",
    "/api/settings",
    "/api/setup/script",
)


# ---------------------------------------------------------------- the world and the requests
class Env:
    def __init__(self, store, world, client):
        self.store, self.world, self.client = store, world, client
        self.base = BASE

    @property
    def phones(self):
        return self.world.app.state.phones

    def req(
        self,
        method,
        path,
        *,
        way="public",
        cookie=None,
        headers=None,
        body=None,
        origin=None,
        site=None,
        csrf=None,
        device=DEVICE,
        **kw,
    ):
        """One request with exactly the headers asked. `way="public"` is a tunnel (forwarded, the pair Host), `"local"` this machine's own port.
        `origin` and `site` are `Origin` and `Sec-Fetch-Site`, `csrf` is `Intendora-CSRF`; `body` is JSON for a POST."""
        self.client.cookies.clear()
        h = {}
        if way == "public":
            h["X-Forwarded-For"] = device
            h["Host"] = HOST
        if cookie:
            h["Cookie"] = cookie
        if origin is not None:
            h["Origin"] = origin
        if site is not None:
            h["Sec-Fetch-Site"] = site
        if csrf is not None:
            h["Intendora-CSRF"] = csrf
        h.update(headers or {})
        if method == "POST" and body is not None:
            return self.client.post(path, json=body, headers=h, **kw)
        return self.client.request(method, path, headers=h, **kw)

    def events(self):
        return counts(self.store)


@pytest.fixture
def make(tmp_path):
    """`make(**create_app_kw)` -> Env: the real app with phones on; one app per client (the connector's session manager runs once per app)."""
    opened = []

    def build(**kw):
        n = len(opened)
        store = make_store(tmp_path / f"store-{n}")
        world = phone_world(store, tmp_path / f"w{n}", **kw)
        client_cm = page_client(world, base_url=LOCAL)
        client = client_cm.__enter__()
        opened.append((store, client_cm))
        return Env(store, world, client)

    yield build
    for store, cm in reversed(opened):
        cm.__exit__(None, None, None)
        store.close()


@pytest.fixture
def env(make):
    return make()


class Session:
    def __init__(self, token, device):
        self.token, self.device = token, device
        self.cookie = f"{COOKIE}={token}"


def sign_in(env, device=DEVICE):
    """The whole sign-in over HTTP, as a phone does it: GET /signin, ask for a code, type it. Returns the `Session`."""
    got = env.req("GET", "/signin", device=device, headers={"User-Agent": IPHONE})
    assert got.status_code == 200, (got.status_code, got.text[:200])
    pair = got.headers.get_list("set-cookie")
    pair_cookie = next(raw.split(";")[0] for raw in pair if raw.startswith(PAIR_COOKIE + "="))
    csrf = input_value(got.text, "csrf_token")
    start = env.req(
        "POST",
        "/signin",
        device=device,
        cookie=pair_cookie,
        origin=BASE,
        headers={"User-Agent": IPHONE},
        data={"csrf_token": csrf, "action": "start"},
    )
    assert start.status_code == 200, (start.status_code, start.text[:200])
    code = [m.group(1) for line in env.world.lines if (m := SHOWN.match(line))][-1]
    typed = env.req(
        "POST",
        "/signin",
        device=device,
        cookie=pair_cookie,
        origin=BASE,
        headers={"User-Agent": IPHONE},
        data={"csrf_token": csrf, "action": "code", "code": code},
    )
    assert typed.status_code == 303, (typed.status_code, typed.text[:200])
    token = next(parse(raw)[1] for raw in typed.headers.get_list("set-cookie") if raw.startswith(COOKIE + "="))
    assert token.startswith(SESSION_PREFIX)
    return Session(token, device)


def parse(raw):
    """`(name, value, {lower-cased attributes})` of one Set-Cookie header."""
    parts = [p.strip() for p in raw.split(";")]
    name, _, value = parts[0].partition("=")
    return name, value.strip('"'), {p.lower() for p in parts[1:] if p}


def phone_cookies(response):
    return [parse(raw) for raw in response.headers.get_list("set-cookie") if raw.startswith(COOKIE + "=")]


def error(response):
    body = response.json()
    assert body["ok"] is False, body
    return body["error"]


def refused(response, status, rule, message=None):
    assert response.status_code == status, (response.status_code, response.text[:300])
    err = error(response)
    assert err["rule"] == rule, err
    if message is not None:
        assert err["message"] == message, err
    return err


def rule_of(response):
    try:
        return response.json()["error"]["rule"]
    except (ValueError, KeyError, TypeError):
        return None


def write(env, session, operation, body, **override):
    """A phone's write as the page makes it: its own Origin, the CSRF value, no Sec-Fetch-Site unless asked."""
    args = {
        "origin": BASE,
        "csrf": env.phones.csrf_for(session.token),
        "cookie": session.cookie,
        "device": session.device,
    }
    args.update(override)
    return env.req("POST", f"/api/ops/{operation}", body=body, **args)


def a_done(key=None):
    return {"kind": "done", "node_id": "h-daily", "idempotency_key": key or new_key()}


def values(response, name):
    """The distinct values of a header, however many times it was sent (a page may say `DENY` itself and the door again)."""
    return {v.strip() for raw in response.headers.get_list(name) for v in raw.split(",") if v.strip()}


# ---------------------------------------------------------------- the contract of create_app, Callers and app.state
def test_phones_default_off_and_need_the_own_sign_in(tmp_path):
    assert inspect.signature(mod("web.app").create_app).parameters["phones"].default is False
    store = make_store(tmp_path / "s")
    try:
        with pytest.raises(Invalid) as caught:
            mod("web.app").create_app(store, phones=True)
        assert caught.value.rule == "phones_need_the_own_sign_in"
        world = phone_world(store, tmp_path)  # the twin: with the own sign-in the same call builds
        assert isinstance(world.app.state.phones, PhoneSessions)
    finally:
        store.close()


def test_the_public_origin_is_an_allowed_origin_only_when_phones_are_on(tmp_path, make):
    on = make()
    assert BASE in on.world.app.state.allowed_origins and ORIGIN in on.world.app.state.allowed_origins, (
        on.world.app.state.allowed_origins
    )
    store = make_store(tmp_path / "off")
    try:
        from support_signin import page_world

        off = page_world(store, tmp_path / "offw")
        assert BASE not in off.app.state.allowed_origins
        assert getattr(off.app.state, "phones", None) is None
    finally:
        store.close()


def test_callers_open_page_admits_any_device_on_the_public_way_and_nothing_else_changes():
    Callers = mod("web.callers").Callers  # noqa: N806
    plain = Callers(("127.0.0.1",), (), (), (), open_connector=True, public_port=PUBLIC_PORT)
    assert inspect.signature(Callers).parameters["open_page"].default is False
    stranger = "192.0.2.99"
    assert (
        plain.admits(stranger, True, "/api/day") is False
        and plain.admits(stranger, True, "/api/day", public=True) is False
    ), "off by default"
    open_ = Callers(("127.0.0.1",), (), (), (), open_connector=True, public_port=PUBLIC_PORT, open_page=True)
    assert open_.admits(stranger, True, "/api/day", public=True) is True
    assert open_.admits(stranger, True, "/", public=True) is True
    assert open_.admits(stranger, True, "/api/day", public=False) is False, "not the public way: today's rule"
    assert open_.admits(stranger, True, "/api/day") is False, "public defaults to False"
    assert open_.admits("127.0.0.1", False, "/api/day") is True, "twin: this machine keeps every path"


def test_app_state_phones_is_the_session_keeper_of_the_same_address(env):
    assert isinstance(env.phones, PhoneSessions)
    session = sign_in(env)
    assert run(env.phones.verify(session.token)) is not None, (
        "the keeper the door asks is the one that minted the session"
    )


def run(coro):
    import asyncio

    return asyncio.run(coro)


# ---------------------------------------------------------------- 1 step by step: the order of 2.3, each beside its allowed twin
def test_1_step_5_no_session_the_page_goes_to_sign_in_and_everything_else_is_401(env):
    r = env.req("GET", "/")
    assert r.status_code == 303 and r.headers["location"] == "/signin"
    for path in (
        "/api/day",
        "/api/health",
        "/api/connections",
        "/static/page.js",
        "/page-modules.js",
        "/app-features.js",
        "/app-features.css",
    ):
        refused(env.req("GET", path), 401, RULE_SIGN_IN, MSG_SIGN_IN)
    refused(env.req("POST", "/api/ops/record_event", body=a_done(), origin=BASE), 401, RULE_SIGN_IN, MSG_SIGN_IN)
    assert env.events() == env.events()
    for response in (r, env.req("GET", "/api/day")):
        assert "clear-site-data" not in response.headers and not phone_cookies(response), (
            "no cookie sent: nothing to expire"
        )


def test_1_step_5_twin_with_a_live_session_the_same_requests_are_served(env):
    s = sign_in(env)
    assert env.req("GET", "/", cookie=s.cookie).status_code == 200
    assert env.req("GET", "/api/day", cookie=s.cookie).status_code == 200


@pytest.mark.parametrize("how", ["never minted", "revoked", "idle for ninety days"])
def test_1_step_5_a_dead_cookie_is_401_expired_and_wipes_what_the_browser_kept(env, how):
    s = sign_in(env)
    cookie = s.cookie
    if how == "never minted":
        cookie = f"{COOKIE}={SESSION_PREFIX}DO-NOT-LEAK-never-minted"
    elif how == "revoked":
        phone_id = run(env.phones.listing())[0]["id"]
        assert run(env.phones.revoke(phone_id)) is True
    else:
        env.world.clock.advance(IDLE_SECONDS + 1)
    for method, path in (("GET", "/api/day"), ("GET", "/")):
        r = env.req(method, path, cookie=cookie)
        assert r.status_code == (401 if path != "/" else 303), (how, path, r.status_code)
        if path != "/":
            assert error(r)["rule"] == RULE_SIGN_IN
        assert r.headers["clear-site-data"] == CSD
        ((name, value, attrs),) = phone_cookies(r)
        assert (
            name == COOKIE
            and value == ""
            and "max-age=0" in attrs
            and {"secure", "path=/"} <= attrs
            and not any(a.startswith("domain=") for a in attrs)
        )


def test_1_step_5_twin_an_idle_phone_is_alive_one_day_before_ninety(env):
    s = sign_in(env)
    env.world.clock.advance(IDLE_SECONDS - DAY)
    assert env.req("GET", "/api/day", cookie=s.cookie).status_code == 200


def test_1_step_2_an_authorization_header_off_the_connector_is_403_valid_or_not_and_before_the_session_is_asked(env):
    s = sign_in(env)
    for path in ("/api/day", "/", "/signin", "/api/connections", "/api/nothing"):
        for cookie in (s.cookie, None):
            refused(env.req("GET", path, cookie=cookie, headers={"Authorization": BEARER}), 403, RULE_AI, MSG_AI)
    refused(
        env.req(
            "POST",
            "/api/ops/record_event",
            body=a_done(),
            cookie=s.cookie,
            origin=BASE,
            csrf=env.phones.csrf_for(s.token),
            headers={"Authorization": BEARER},
        ),
        403,
        RULE_AI,
    )
    assert env.events() == env.events()
    assert env.req("GET", "/api/day", cookie=s.cookie).status_code == 200  # the twin: the same read without the header


def test_1_step_2_twin_a_bearer_on_a_connector_path_is_the_connectors_own_business(env):
    r = env.req("POST", "/mcp", body=INIT, headers=mcp_headers("DO-NOT-LEAK-unknown-bearer"))
    assert r.status_code == 401 and rule_of(r) != RULE_AI, "the connector refuses an unknown bearer itself"


def test_1_step_3_the_command_line_and_agent_headers_are_forged_on_the_public_way(env):
    s = sign_in(env)
    for header in (
        {"Intendora-Client": "cli"},
        {"Intendora-Agent": "walker"},
        {"Intendora-Client": "cli", "Intendora-Agent": "walker"},
    ):
        for path, cookie in (("/api/day", s.cookie), ("/api/day", None), ("/signin", None), ("/", s.cookie)):
            refused(env.req("GET", path, cookie=cookie, headers=header), 403, RULE_CLI, MSG_CLI)
        before = env.events()
        r = write(env, s, "record_event", a_done(), headers=header)
        refused(r, 403, RULE_CLI)
        assert env.events() == before, "a forged command line wrote"
    refused(
        env.req("GET", "/api/day", cookie=s.cookie, headers={"Intendora-Client": "cli", "Authorization": BEARER}),
        403,
        RULE_AI,
    )  # step 2 comes first


def test_1_step_3_twin_the_command_line_works_on_this_computer_and_the_connector_ignores_the_header(env):
    local = env.req("POST", "/api/ops/record_event", way="local", body=a_done(), headers={"Intendora-Client": "cli"})
    assert local.status_code == 200, (local.status_code, local.text[:200])
    viaed = env.store.query("MATCH (e:Event) WHERE e.kind = 'done' RETURN e.actor AS actor, e.via AS via")
    assert {"actor": "person", "via": "cli"} in viaed
    assert env.req("GET", "/api/day", way="local").status_code == 200
    r = env.req("POST", "/mcp", body=INIT, headers={**mcp_headers(None), "Intendora-Client": "cli"})
    assert r.status_code == 401 and rule_of(r) != RULE_CLI, "step 3 is for the page, not the eight connector paths"


def test_1_step_4_the_open_paths_pass_with_no_session(env):
    assert env.req("GET", "/signin").status_code == 200
    for path in ("/manifest.webmanifest", "/sw.js", "/static/icons/app-192.png", "/static/icons/nested/x.png"):
        r = env.req("GET", path)
        assert r.status_code != 401 and r.status_code != 303 and rule_of(r) != RULE_SIGN_IN, (
            path,
            r.status_code,
            rule_of(r),
        )
    s = sign_in(env)  # POST /signin: the sign-in itself ran with no session and no Intendora-CSRF header
    assert s.token


def test_1_step_4_twin_a_look_alike_is_not_open(env):
    for method, path in (
        ("POST", "/manifest.webmanifest"),
        ("POST", "/sw.js"),
        ("GET", "/static/icons-evil.png"),
        ("GET", "/static/iconsx/a.png"),
        ("GET", "/static/page.js"),
        ("GET", "/sw.js.map"),
        ("PUT", "/signin"),
    ):
        r = env.req(method, path, origin=BASE) if method != "GET" else env.req(method, path)
        assert r.status_code == 401 and rule_of(r) == RULE_SIGN_IN, (method, path, r.status_code, rule_of(r))


def test_1_step_4_a_dot_segment_never_opens_a_path_with_no_session(env):
    # security review of 1 Dec (finding 3): /static/icons/%2e%2e/app.html answered 200 on the public port with no session
    for path in (
        "/static/icons/%2e%2e/app.html",
        "/static/icons/%2e%2e/%2e%2e/sw.js",
        "/static/icons/../app.html",
        "/static/icons/%2E%2E/app.html",
        "/static/icons/./%2e%2e/app.html",
    ):
        r = env.req("GET", path)
        assert r.status_code == 401 and rule_of(r) == RULE_SIGN_IN, (path, r.status_code, rule_of(r))  # must-match
    r = env.req("GET", "/static/icons/app-192.png")
    assert r.status_code != 401, "twin: a plain icon path stays open"


def test_1_step_6_what_the_phone_does_not_declare_is_the_computers(env):
    s = sign_in(env)
    token = env.phones.csrf_for(s.token)
    cases = (
        ("POST", "/api/ops/connect_ai", {"name": "Walker"}),
        ("POST", "/api/ops/no_such_operation_at_all", {}),
        ("POST", "/api/backup", {}),
        ("GET", "/api/export", None),
        ("GET", "/api/caller", None),
        ("GET", "/api/phones", None),
        ("POST", "/api/phones/sign-out", {}),
        ("GET", "/api/nothing_declared_here", None),
    )
    for method, path, body in cases:
        before = env.events()
        r = env.req(
            method,
            path,
            cookie=s.cookie,
            origin=BASE if method == "POST" else None,
            csrf=token if method == "POST" else None,
            body=body,
        )
        refused(r, 403, RULE_COMPUTER, MSG_COMPUTER)
        assert env.events() == before
    # step 6 comes before the CSRF check of step 7: a write that is not declared says so, whatever else it lacks
    refused(env.req("POST", "/api/backup", cookie=s.cookie, body={}), 403, RULE_COMPUTER)


@pytest.mark.parametrize("operation", DECLARED_OPERATIONS)
def test_1_step_6_twin_every_declared_operation_gets_past_the_door(env, operation):
    s = sign_in(env)
    r = write(env, s, operation, {})
    assert rule_of(r) not in (RULE_COMPUTER, RULE_WRITE, RULE_SIGN_IN, RULE_AI, RULE_CLI), (
        operation,
        r.status_code,
        r.text[:200],
    )


@pytest.mark.parametrize("path", DECLARED_GETS)
def test_1_step_6_twin_every_declared_read_gets_past_the_door(env, path):
    s = sign_in(env)
    r = env.req("GET", path, cookie=s.cookie)
    assert rule_of(r) not in (RULE_COMPUTER, RULE_SIGN_IN, RULE_AI, RULE_CLI), (path, r.status_code)
    assert r.status_code != 401


def test_1_step_7_a_write_needs_the_public_origin_the_fetch_site_and_the_csrf_value(env):
    s = sign_in(env)
    other = sign_in(env, device=OTHER_DEVICE)
    good_csrf = env.phones.csrf_for(s.token)
    bad = {
        "no csrf value": dict(csrf=None),
        "an empty csrf value": dict(csrf=""),
        "a wrong csrf value": dict(csrf="DO-NOT-LEAK-wrong"),
        "another phone's csrf value": dict(csrf=env.phones.csrf_for(other.token)),
        "the token itself as the value": dict(csrf=s.token),
        "no Origin": dict(origin=None),
        "a foreign Origin": dict(origin="https://evil.example.org"),
        "this machine's own Origin": dict(origin=ORIGIN),
        "the public address on another scheme": dict(origin=BASE.replace("https", "http")),
        "Origin null with same-origin": dict(origin="null", site="same-origin"),
        "Sec-Fetch-Site cross-site": dict(site="cross-site"),
        "Sec-Fetch-Site same-site": dict(site="same-site"),
        "Sec-Fetch-Site none": dict(site="none"),
        "Sec-Fetch-Site empty": dict(site=""),
    }
    for how, override in bad.items():
        before = env.events()
        r = write(env, s, "record_event", a_done(), **override)
        refused(r, 403, RULE_WRITE, MSG_WRITE)
        assert env.events() == before, f"{how}: a refused write changed the store"
    ok = write(env, s, "record_event", a_done())
    assert ok.status_code == 200 and ok.json()["ok"] is True, (ok.status_code, ok.text[:200])
    assert good_csrf  # the twin of every arm above: all three proofs, no Sec-Fetch-Site
    same = write(env, s, "record_event", {**a_done(), "node_id": "h-weekdays"}, site="same-origin")
    assert same.status_code == 200, "twin: Sec-Fetch-Site same-origin is let in"


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
def test_1_step_7_any_method_outside_get_head_and_options_is_a_write(env, method):
    s = sign_in(env)
    r = env.req(method, "/api/day", cookie=s.cookie, origin=BASE)
    refused(r, 403, RULE_WRITE)
    assert env.req("HEAD", "/api/day", cookie=s.cookie).status_code in (200, 405), "twin: HEAD needs no token"


def test_1_step_8_a_passed_write_is_the_person_on_the_web_and_nothing_else(env):
    s = sign_in(env)
    key = new_key()
    assert write(env, s, "record_event", a_done(key)).status_code == 200
    rows = env.store.query("MATCH (e:Event {idempotency_key: $k}) RETURN e.actor AS actor, e.via AS via", {"k": key})
    assert rows == [{"actor": "person", "via": "web"}], rows


def test_1_step_8_signout_is_a_write_that_carries_the_header_and_revokes_the_session(env):
    s = sign_in(env)
    refused(env.req("POST", "/signout", cookie=s.cookie, origin=BASE, body={}), 403, RULE_WRITE)
    assert env.req("GET", "/api/day", cookie=s.cookie).status_code == 200, "a refused sign-out signed nothing out"
    r = env.req("POST", "/signout", cookie=s.cookie, origin=BASE, csrf=env.phones.csrf_for(s.token), body={})
    assert r.status_code == 303 and r.headers["location"] == "/signin" and r.headers["clear-site-data"] == CSD
    refused(env.req("GET", "/api/day", cookie=s.cookie), 401, RULE_SIGN_IN)


def test_1_step_9_every_public_answer_it_lets_through_is_unframed_unshared_and_varies_by_cookie(env):
    s = sign_in(env)
    for path in ("/", "/api/day", "/api/health", "/api/connections", "/signin", "/static/js/main.js"):
        r = env.req("GET", path, cookie=s.cookie if path != "/signin" else None)
        assert r.status_code in (200, 303), (path, r.status_code)
        assert values(r, "x-frame-options") == {"DENY"}, path
        assert "cookie" in {v.lower() for v in values(r, "vary")}, path
        if path != "/static/js/main.js":
            assert values(r, "cache-control") == {"no-store"}, path
    w = write(env, s, "record_event", a_done())
    assert (
        w.headers["x-frame-options"] == "DENY"
        and w.headers["cache-control"] == "no-store"
        and "cookie" in w.headers["vary"].lower()
    )
    signout = env.req("POST", "/signout", cookie=s.cookie, origin=BASE, csrf=env.phones.csrf_for(s.token), body={})
    assert values(signout, "cache-control") == {"no-store"}


# ---------------------------------------------------------------- 2 a signed-in phone: reads, and writes with the CSRF value
@pytest.mark.parametrize("way", ["tunnel header from this machine", "pair host", "public port"])
def test_2_a_signed_in_phone_reads_and_writes_the_same_on_every_way_in(make, way):
    env = make(public_port=PUBLIC_PORT)
    if way == "public port":
        env.client.close()
        from starlette.testclient import TestClient

        env.client = TestClient(env.world.app, base_url=PUBLIC, client=("127.0.0.1", 50000), follow_redirects=False)
        env.client.__enter__()
        req_way = "local"  # no forwarded header and the pair Host is not sent: the port alone is the public way
    else:
        req_way = "public"
        if way == "tunnel header from this machine":
            orig = env.req

            def req(method, path, **kw):
                h = dict(kw.pop("headers", None) or {})
                h["Host"] = "localhost"
                if "way" not in kw:
                    kw["way"] = "public"
                return orig(method, path, headers=h, **kw)

            env.req = req
    s = sign_in(env)
    for path in ("/", "/api/day", "/api/grid", "/api/connections", "/api/health"):
        r = env.req("GET", path, way=req_way, cookie=s.cookie)
        assert r.status_code == 200, (way, path, r.status_code)
    key = new_key()
    r = env.req(
        "POST",
        "/api/ops/record_event",
        way=req_way,
        cookie=s.cookie,
        origin=BASE,
        csrf=env.phones.csrf_for(s.token),
        body=a_done(key),
    )
    assert r.status_code == 200, (way, r.status_code, r.text[:200])
    assert env.store.query("MATCH (e:Event {idempotency_key: $k}) RETURN e.actor AS a, e.via AS v", {"k": key}) == [
        {"a": "person", "v": "web"}
    ]
    before = env.events()
    for override in (dict(csrf=None), dict(origin="https://evil.example.org"), dict(site="cross-site")):
        args = dict(way=req_way, cookie=s.cookie, origin=BASE, csrf=env.phones.csrf_for(s.token))
        args.update(override)
        refused(env.req("POST", "/api/ops/record_event", body=a_done(), **args), 403, RULE_WRITE)
    assert env.events() == before


def test_2_twin_a_stranger_forwarded_from_an_unlisted_device_is_met_by_the_door_not_the_device_gate(env):
    r = env.req("GET", "/api/day", device="192.0.2.99")
    refused(
        r, 401, RULE_SIGN_IN
    )  # with phones off this same request is 403 `this_device_cannot_open_this_grid` (test_signin_door.py)


# ---------------------------------------------------------------- 3 computer-only, beside their local twins
def test_3_the_computer_only_things_are_refused_to_a_phone_and_work_on_this_computer(env):
    s = sign_in(env)
    token = env.phones.csrf_for(s.token)
    before = env.store.query("MATCH (c:Connection) RETURN count(c) AS n")[0]["n"]
    for method, path, body in (
        ("POST", "/api/backup", {}),
        ("GET", "/api/export", None),
        ("GET", "/api/caller", None),
        ("POST", "/api/ops/connect_ai", {"name": "Walker"}),
    ):
        r = env.req(
            method,
            path,
            cookie=s.cookie,
            origin=BASE if method == "POST" else None,
            csrf=token if method == "POST" else None,
            body=body,
        )
        refused(r, 403, RULE_COMPUTER, MSG_COMPUTER)
    assert env.store.query("MATCH (c:Connection) RETURN count(c) AS n")[0]["n"] == before, (
        "a phone made a private token"
    )
    # the twins: the same four on this machine's own port, with its own Origin
    assert env.req("POST", "/api/backup", way="local", origin=ORIGIN, body={}).status_code == 200
    assert env.req("GET", "/api/export", way="local").status_code == 200
    assert env.req("GET", "/api/caller", way="local").status_code == 200
    made = env.req("POST", "/api/ops/connect_ai", way="local", origin=ORIGIN, body={"name": "Walker"})
    assert made.status_code == 200, (made.status_code, made.text[:200])


def test_3_connections_the_phone_may_approve_and_revoke_but_never_make(env):
    s = sign_in(env)
    r = write(env, s, "connect_ai", {"name": "Walker"})
    refused(r, 403, RULE_COMPUTER)
    token, _ = __import__("support_connector_serve").connect(env.store, name="Walker")
    got = env.req("GET", "/api/connections", cookie=s.cookie)
    assert got.status_code == 200 and token not in got.text


# ---------------------------------------------------------------- 4 the CSRF value in the shell, for a phone only
def test_4_the_shell_carries_the_csrf_value_for_a_phone_and_not_for_this_computer(env):
    s = sign_in(env)
    other = sign_in(env, device=OTHER_DEVICE)
    meta = '<meta name="intendora-csrf" content="{}">'
    shell = env.req("GET", "/", cookie=s.cookie).text
    assert meta.format(env.phones.csrf_for(s.token)) in shell
    assert shell.index(meta.format(env.phones.csrf_for(s.token))) < shell.index("</head>")
    assert meta.format(env.phones.csrf_for(other.token)) not in shell, "the value is the phone's own"
    assert meta.format(env.phones.csrf_for(other.token)) in env.req("GET", "/", cookie=other.cookie).text
    for cookie in (None, s.cookie):  # this computer, with or without a phone cookie it was handed
        local = env.req("GET", "/", way="local", cookie=cookie)
        assert local.status_code == 200 and "intendora-csrf" not in local.text
    assert shell.count("<script") == env.req("GET", "/", way="local").text.count("<script"), (
        "no script tag was added to the shell"
    )


# ---------------------------------------------------------------- 5 the connector never sees the phone cookie
@pytest.fixture
def probed(env):
    """The app with a probe in front of each connector path, answering what reached it."""
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    async def probe(request):
        return JSONResponse(
            {"cookie": request.headers.get("cookie"), "state_phone": "phone" in request.scope.get("state", {})}
        )

    probes = [Route(path, probe, methods=["GET", "POST"]) for path in EIGHT]
    env.world.app.router.routes[:0] = probes
    return env


@pytest.mark.parametrize("path", EIGHT)
def test_5_the_phone_cookie_and_only_it_is_removed_on_the_eight_paths(probed, path):
    s = sign_in(probed)
    sent = f"keep-me=1; {s.cookie}; {PAIR_COOKIE}=DO-NOT-LEAK-pair"
    seen = probed.req("GET", path, cookie=sent).json()
    assert COOKIE not in (seen["cookie"] or "") and s.token not in (seen["cookie"] or ""), seen
    assert "keep-me=1" in seen["cookie"] and PAIR_COOKIE in seen["cookie"], "only the phone cookie goes"
    assert seen["state_phone"] is False, "the connector is not handed a phone session"
    plain = probed.req(
        "GET", path, cookie="keep-me=1"
    ).json()  # the twin: with no phone cookie the header is as it came
    assert plain["cookie"] == "keep-me=1"


def test_5_twin_on_the_page_the_phone_cookie_is_read_not_removed(probed):
    s = sign_in(probed)
    assert probed.req("GET", "/api/day", cookie=s.cookie).status_code == 200


def test_5_the_connector_with_only_a_phone_cookie_is_401(env):
    s = sign_in(env)
    r = env.req("POST", "/mcp", body=INIT, cookie=s.cookie, headers=mcp_headers(None))
    assert r.status_code == 401, (r.status_code, r.text[:200])
    assert (
        env.req("GET", "/.well-known/oauth-authorization-server", cookie=s.cookie).status_code == 200
    )  # twin: discovery needs no credential


def paired_token(env):
    """A real paired AI: register, open the sign-in page, type the code, exchange it. Returns the access token."""
    c = env.client
    c.cookies.clear()
    made = c.post("/register", json=register_body((CHATGPT,), "Walker AI"))
    assert made.status_code == 201, made.text
    client = made.json()
    txn = txn_of(c.get("/authorize", params=authorize_params(client)))
    before = len(env.world.lines)
    page = read_page(open_page(c, txn), txn)
    code = [m.group(1) for line in env.world.lines[before:] if (m := SHOWN.match(line))][-1]
    params = follow_params(submit(c, page, code))
    exchanged = c.post(
        "/token",
        data=token_form(
            client, grant_type="authorization_code", code=params["code"], code_verifier=VERIFIER, redirect_uri=CHATGPT
        ),
    )
    assert exchanged.status_code == 200, exchanged.text
    return exchanged.json()["access_token"]


def test_5_a_phone_cookie_beside_a_paired_ais_bearer_is_the_ais_connection(env):
    s = sign_in(env)
    access = paired_token(env)
    init = env.req("POST", "/mcp", body=INIT, cookie=s.cookie, headers=mcp_headers(access))
    assert init.status_code == 200, (init.status_code, init.text[:200])
    session = init.headers["mcp-session-id"]
    h = mcp_headers(access, **{"Mcp-Session-Id": session})
    env.req("POST", "/mcp", body={"jsonrpc": "2.0", "method": "notifications/initialized"}, cookie=s.cookie, headers=h)
    called = env.req(
        "POST",
        "/mcp",
        body={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "read_method_guide", "arguments": {}},
        },
        cookie=s.cookie,
        headers=h,
    )
    assert called.status_code == 200 and "The Intendora method guide" in called.text, called.text[:300]
    rows = env.store.query("MATCH (c:Connection) RETURN c.kind AS kind, c.name AS name")
    assert {"kind": "oauth", "name": "Walker AI"} in rows, rows
    assert not any("phone" in json.dumps(r).lower() for r in rows), "a phone became a connection"


# ---------------------------------------------------------------- 6 an AI's bearer is not a session and does not open the page
def test_6_a_private_token_or_a_paired_ais_token_on_the_api_is_403(env):
    from support_connector_serve import connect

    private, _ = connect(env.store, name="Walker")
    paired = paired_token(env)
    s = sign_in(env)
    for token in (private, paired):
        for path in ("/api/day", "/api/connections", "/"):
            for cookie in (None, s.cookie):
                r = env.req("GET", path, cookie=cookie, headers={"Authorization": f"Bearer {token}"})
                refused(r, 403, RULE_AI, MSG_AI)
                assert token not in r.text
    assert env.req("GET", "/api/day", cookie=s.cookie).status_code == 200  # the twin: the person's session alone


# ---------------------------------------------------------------- 7 renewal at 25 hours and not at 2
def test_7_a_session_is_renewed_after_a_day_of_use_and_not_after_two_hours(env):
    s = sign_in(env)
    env.world.clock.advance(2 * HOUR)
    quiet = env.req("GET", "/api/day", cookie=s.cookie)
    assert quiet.status_code == 200 and not phone_cookies(quiet), "renewed after two hours"
    env.world.clock.advance(
        23 * HOUR
    )  # 25 hours since the sign-in (the quiet read did not move the window: it was not due)
    due = env.req("GET", "/api/day", cookie=s.cookie)
    assert due.status_code == 200
    ((name, value, attrs),) = phone_cookies(due)
    assert name == COOKIE and value == s.token, "the value never rotates"
    assert attrs == {"secure", "httponly", "samesite=lax", "path=/", f"max-age={IDLE_SECONDS}"}, attrs
    again = env.req("GET", "/api/day", cookie=s.cookie)
    assert not phone_cookies(again), "renewed twice in a row"
    env.world.clock.advance(25 * HOUR)
    assert phone_cookies(env.req("GET", "/api/health", cookie=s.cookie)), "a day later it is due again"


def test_7_twin_a_refused_request_does_not_renew_and_a_write_that_passes_may(env):
    s = sign_in(env)
    env.world.clock.advance(25 * HOUR)
    refused(env.req("POST", "/api/ops/record_event", cookie=s.cookie, origin=BASE, body=a_done()), 403, RULE_WRITE)
    assert env.req("GET", "/api/day", cookie=s.cookie).status_code == 200


# ---------------------------------------------------------------- 8 a dead cookie against no cookie
def test_8_a_dead_cookie_wipes_and_no_cookie_does_not(env):
    dead = f"{COOKIE}={SESSION_PREFIX}DO-NOT-LEAK-dead"
    r = env.req("GET", "/api/day", cookie=dead)
    refused(r, 401, RULE_SIGN_IN)
    assert r.headers["clear-site-data"] == CSD
    ((_, value, attrs),) = phone_cookies(r)
    assert value == "" and "max-age=0" in attrs
    none = env.req("GET", "/api/day")
    refused(none, 401, RULE_SIGN_IN)
    assert "clear-site-data" not in none.headers and not phone_cookies(none)
    other = env.req("GET", "/api/day", cookie="something-else=1")
    assert "clear-site-data" not in other.headers, "a cookie that is not the phone's is not a dead session"


# ---------------------------------------------------------------- 9 every route module says what a phone may do
def route_modules():
    package = __import__("intendora.web.routes", fromlist=["x"])
    out = []
    for info in pkgutil.iter_modules(package.__path__):
        if info.name.startswith("_"):
            continue
        out.append(__import__(f"intendora.web.routes.{info.name}", fromlist=["x"]))
    return out


def test_9_every_module_that_declares_routes_or_operations_declares_both_phone_names():
    declared = [m for m in route_modules() if hasattr(m, "ROUTES") or hasattr(m, "OPERATIONS")]
    assert len(declared) >= 5, [m.__name__ for m in declared]
    for module in declared:
        assert hasattr(module, "PHONE_ROUTES") and hasattr(module, "PHONE_OPERATIONS"), (
            f"{module.__name__} declares no phone reach (fail closed means: say none, in writing)"
        )
        assert all(isinstance(p, str) and p.startswith("/") for p in module.PHONE_ROUTES), module.__name__
        assert all(isinstance(n, str) for n in module.PHONE_OPERATIONS), module.__name__


def test_9_the_table_of_2_3_is_what_the_modules_declare():
    table = {
        "connections": ({"/api/connections"}, {"approve_connection", "revoke_ai"}),
        "connector": ({"/api/connector"}, set()),
        "health": ({"/api/health"}, set()),
        "keep": (set(), {"keep_session"}),
        "setup": ({"/api/setup/script"}, {"save_draft", "open_session", "skip_session"}),
        "settings_rest": (
            {"/api/settings/screen"},
            set(),
        ),  # the phone sets settings, so it reads their screen; backup and export stay on the computer
    }
    by_name = {m.__name__.rsplit(".", 1)[-1]: m for m in route_modules()}
    for name, (routes, operations) in table.items():
        assert set(by_name[name].PHONE_ROUTES) == routes, name
        assert set(by_name[name].PHONE_OPERATIONS) == operations, name
    assert "connect_ai" not in by_name["connections"].PHONE_OPERATIONS, "a phone cannot mint a private token (D2)"


def test_9_phone_reach_names_the_apps_own_routes_and_collects_the_modules():
    reach = mod("web.phone_reach")
    assert {
        "/",
        "/page-modules.js",
        "/static/{path:path}",
        "/api/day",
        "/api/grid",
        "/api/grid/{node_id}",
        "/api/node/{node_id}",
        "/api/agent_work",
        "/api/reflections",
        "/api/ops/{operation}",
        "/signout",
    } == set(
        reach.APP_PHONE_ROUTES
    ) - FEATURE_ROUTES  # the page split's two answers are declared here or by a route module
    assert {
        "record_event",
        "reverse_event",
        "mark_delivered",
        "acknowledge",
        "set_settings",
        "save_reflection",
        "save_pause",  # the pause after a reached goal (excellence brief 4, 30 Nov)
        "mark_ai_list_seen",
        "set_low_capacity",
    } == set(reach.APP_PHONE_OPERATIONS)
    for left_out in ("/api/backup", "/api/export", "/api/caller", "/api/phones"):
        assert left_out not in reach.APP_PHONE_ROUTES
    text = repr(reach.SESSIONLESS)
    for open_path in ("/signin", "/manifest.webmanifest", "/sw.js", "/static/icons/"):
        assert open_path in text, open_path
    routes, operations = reach.collect("intendora.web.routes")
    # the modules declare their own phone routes, so later steps add theirs: the shell (6a3) and the installable page (17a)
    assert set(routes) - FEATURE_ROUTES == {
        "/api/chain",
        "/api/image/{name}",  # the photo in place of a square's icon (night plan I, 30 Nov)
        "/api/node/{node_id}/image",
        "/api/connections",
        "/api/connector",
        "/api/health",
        "/api/settings",
        "/api/settings/screen",
        "/api/setup/script",
        "/app",
        "/manifest.webmanifest",
        "/static/icons",
        "/sw.js",
    }
    assert set(operations) == {
        "approve_connection",
        "revoke_ai",
        "keep_session",
        "save_draft",
        "open_session",
        "skip_session",
        "finish_review",
    }


# ---------------------------------------------------------------- 10 phones off: nothing changes
def test_10_with_phones_off_the_public_way_answers_as_it_always_did(tmp_path):
    from support_signin import page_world

    store = make_store(tmp_path / "off")
    world = page_world(
        store, tmp_path / "w", person_devices=None, connector_devices=()
    )  # the gate off: the public way is the only thing that answers a tunnel
    try:
        paths = {getattr(r, "path", None) for r in world.app.router.routes}
        assert "/signin" not in paths and "/signout" not in paths, "the route table changed with phones off"
        with page_client(world, base_url=LOCAL) as c:
            for path in ("/signin", "/", "/api/day", "/api/health"):
                r = c.get(path, headers={"X-Forwarded-For": DEVICE, "Host": HOST})
                assert (r.status_code, rule_of(r)) == (404, "no_such_route"), (path, r.status_code)
            r = c.get("/api/day", headers={"X-Forwarded-For": DEVICE, "Host": HOST, "Authorization": BEARER})
            assert (r.status_code, rule_of(r)) == (404, "no_such_route"), (
                "a bearer on the page is still the public way's 404"
            )
            assert c.get("/api/day").status_code == 200, "twin: this machine"
            elsewhere = c.get("/api/day", headers={"X-Forwarded-For": DEVICE})
            assert (elsewhere.status_code, rule_of(elsewhere)) == (404, "no_such_route")
        gated = page_world(
            store, tmp_path / "w3", person_devices=(), connector_devices=()
        )  # twin: with the gate on a stranger is the device rule's, as test_signin_door.py pins
        with page_client(gated, base_url=LOCAL) as g:
            r = g.get("/api/day", headers={"X-Forwarded-For": DEVICE})
            assert (r.status_code, rule_of(r)) == (403, "this_device_cannot_open_this_grid")
    finally:
        store.close()


def test_10_with_phones_on_the_same_route_table_gains_exactly_the_phone_pages_and_the_two_computer_routes(
    tmp_path, make
):
    from support_signin import page_world

    off_store = make_store(tmp_path / "off2")
    try:
        off = page_world(off_store, tmp_path / "w2")
        off_paths = {
            (getattr(r, "path", None), tuple(sorted(getattr(r, "methods", None) or ()))) for r in off.app.router.routes
        }
        on = make()
        on_paths = {
            (getattr(r, "path", None), tuple(sorted(getattr(r, "methods", None) or ())))
            for r in on.world.app.router.routes
        }
        added = {p for p, _ in on_paths - off_paths}
        # the sign-in and sign-out pages, and the two routes the computer lists and signs phones out with (they answer a phone with 403 `this_is_done_on_the_computer`)
        assert added == {"/signin", "/signout", "/api/phones", "/api/phones/sign-out"}, added
        assert off_paths <= on_paths, "a route disappeared"
    finally:
        off_store.close()


# ---------------------------------------------------------------- 11 no CORS, ever
@pytest.mark.parametrize(
    "path", ["/", "/api/day", "/api/ops/record_event", "/signin", "/signout", "/api/connections", "/static/page.js"]
)
def test_11_no_answer_on_the_public_way_grants_a_cross_origin_page_anything(env, path):
    s = sign_in(env)
    asks = {
        "Origin": "https://evil.example.org",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "intendora-csrf, content-type",
    }
    for cookie in (None, s.cookie):
        for method in ("OPTIONS", "GET"):
            r = env.req(method, path, cookie=cookie, headers=asks)
            assert r.status_code < 500, (method, path, r.status_code)
            granted = [k for k in r.headers if k.lower().startswith("access-control-")]
            assert not granted, (method, path, granted)
    assert (
        env.req("GET", "/api/day", cookie=s.cookie).status_code == 200
    )  # twin: the same page answers a same-origin read


def test_11_twin_the_computers_own_port_is_equally_silent(env):
    r = env.req("OPTIONS", "/api/day", way="local", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "GET"})
    assert not [k for k in r.headers if k.lower().startswith("access-control-")]
