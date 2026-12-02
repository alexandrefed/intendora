"""Slice 11b-1: the public route at the door. Written by the tester; the builder never edits tests/.

Pins acceptance checks 1 and 6 (the connector reaches Intendora only through its own paths), 7 (a private token is the private network's),
8 (the public name answers 404 on everything but the connector's paths; the 421 half belongs to r-split and is repeated here once) and
the `GET /api/connector` answer. Every refusal sits beside the twin that must stay allowed, so a door that refuses everything cannot pass.

Names the builder must implement (plan section 3, the 11b-1 contract, and where the plan was silent the tester's reading, marked "derived"):

    intendora.web.callers.Callers(local_peers, person_devices, connector_devices)
        a connector device (the device of a request that came through Serve; the VPS) is admitted ONLY on the eight connector paths,
        exact: `/mcp`, `/.well-known/oauth-authorization-server`, `/.well-known/oauth-protected-resource/mcp`, `/authorize`, `/token`,
        `/register`, `/consent`, `/auth/callback`; any other path (`/mcp/`, `/mcpx`, `/api/*`, `/`, the bare protected-resource path)
        answers 403 `this_device_cannot_open_this_grid`. A person device and this machine keep every path.
        The scope state gains `public_route`: true when the device is a connector device, or the Host (without port) is in `public_hosts`.
    intendora.web.app.create_app(..., connector_devices=(), public_hosts=(), public_auth=None, owner_github_id=None)
        `public_hosts` are served hosts. With such a Host every path that is not one of the eight answers 404 `no_such_route`, from any
        device that the gate admitted (derived: the device is judged first, so a connector device on a page path under the public Host
        gets 403 `this_device_cannot_open_this_grid`, as ServedHosts runs first and CallerGate second)
        On the public route, a request whose bearer token is a private token (its SHA-256 matches a token connection) answers
        403 `a_private_token_works_only_on_your_network` before FastMCP sees it. An unknown bearer is not that: it reaches FastMCP (401).
    intendora.web.app.serve(..., connector_devices=(), public_hosts=()) and `intendora serve --connector-device <ip> --public-host <name>`,
        both repeatable; a connector device that is not an IP address refuses with `a_connector_device_is_an_ip_address` (exit 2)
    GET /api/connector (new module web/routes/connector.py), the person only:
        {ok: true, private_path: "/mcp", public_address: "<INTENDORA_PUBLIC_BASE_URL>/mcp"} with the sign-in on, public_address null off.
    ops/result.py: STATUS_FOR_RULE maps `a_private_token_works_only_on_your_network` to 403

Where the plan and the code disagree: the plan names the worktree `intendora-11b-1-app`; the worktree given to this slice is `intendora-11b1-app`.
Nothing else differed. The five session tools of 5c are not in this tree (5c is not merged), so the tests that need a tool that writes use a
throwaway module added to a copy of the connector package, as m-split's tests do; see the tester's report.
"""

import pytest
from support_connector_serve import connect, make_store, revoke
from support_public_sign_in import (
    BASE,
    CONNECTOR,
    CONNECTOR6,
    DEVICE_RULE,
    HOST,
    OWNER_ID,
    OWNER_TOKEN,
    PERSON,
    PRIVATE_RULE,
    STRANGER,
    UNKNOWN_PRIVATE,
    body_of,
    connections,
    door_app,
    door_client,
    initialize,
    mcp_headers,
    put_env,
    rule_of,
    sign_in_env,
    stand_in,
    via,
)
from support_record_and_patch import ORIGIN

from conftest import mod

EIGHT = (
    ("POST", "/mcp"),
    ("GET", "/.well-known/oauth-authorization-server"),
    ("GET", "/.well-known/oauth-protected-resource/mcp"),
    ("GET", "/authorize"),
    ("POST", "/token"),
    ("POST", "/register"),
    ("GET", "/consent"),
    ("GET", "/auth/callback"),
)
PAGES = (
    "/",
    "/api/day",
    "/api/health",
    "/api/connections",
    "/api/connector",
    "/api/caller",
    "/api/grid",
    "/page-modules.js",
    "/app-features.js",
    "/app-features.css",
)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """`make(**app_kw)` -> (store, app) with the sign-in ON (the seven settings are set, all invented); the apps are closed after."""
    made = []
    put_env(monkeypatch, sign_in_env(tmp_path))

    def make(store=None, **kw):
        """A new app (FastMCP's session manager runs once per app, so a test that needs two clients asks for two apps)."""
        if store is None:
            store = make_store(tmp_path / f"store-{len(made)}")
            made.append(store)
        return store, door_app(store, **kw)

    yield make
    for store in made:
        store.close()


def hit(client, method, path, headers=None):
    """The one request, with a JSON body for a POST so that no route fails on the body before the door is judged."""
    if method == "POST":
        return client.post(path, json={}, headers=headers or {})
    return client.get(path, headers=headers or {})


def test_the_eight_connector_paths_are_the_ones_the_door_already_names():  # guard: passes today, keeps the list the tests use honest
    assert frozenset(path for _m, path in EIGHT) == mod("web.app").CONNECTOR_PATHS


def test_callers_takes_the_connector_devices_as_its_third_argument():
    callers = mod("web.callers").Callers(("127.0.0.1",), (PERSON,), (CONNECTOR,))
    assert callers.device_of({"client": ("127.0.0.1", 1), "headers": [(b"x-forwarded-for", CONNECTOR.encode())]}) == (
        CONNECTOR,
        True,
    )


# ---------------------------------------------------------------- the device that is the connector's own (the VPS through Serve)
@pytest.mark.parametrize("device", [CONNECTOR, CONNECTOR6], ids=["ipv4", "ipv6"])
def test_a_connector_device_reaches_the_eight_paths_and_no_other(world, device):
    store, app = world()
    with door_client(app) as c:
        for method, path in EIGHT:
            r = hit(c, method, path, via(device))
            assert rule_of(r) != DEVICE_RULE, f"{method} {path} was refused as a device"
            assert r.status_code != 403, (method, path, r.status_code)
        no_token = c.post("/mcp", json={}, headers=mcp_headers(None, **via(device)))
        assert no_token.status_code == 401, "a request without a token must reach FastMCP and be asked for one"
        assert c.get("/.well-known/oauth-authorization-server", headers=via(device)).status_code == 200
        before = len(connections(store))
        for path in (*PAGES, "/mcpx", "/mcp/", "/.well-known/oauth-protected-resource", "/static/page.js"):
            r = c.get(path, headers=via(device))
            assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE), path
        for operation in ("connect_ai", "approve_connection", "keep_session"):
            r = c.post(f"/api/ops/{operation}", json={"name": "Walker"}, headers=via(device, Origin=ORIGIN))
            assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE), operation
        assert len(connections(store)) == before == 0, "a connector device wrote through an operation"


def test_the_person_device_and_this_machine_keep_every_page(world):  # the twin of the refusals above
    store, app = world()
    with door_client(app) as c:
        for headers in (via(PERSON), {}):
            for path in ("/api/day", "/", "/api/health", "/api/connections", "/api/connector"):
                r = c.get(path, headers=headers)
                assert r.status_code == 200, (path, headers, r.status_code)
        r = c.post("/api/ops/connect_ai", json={"name": "Walker"}, headers=via(PERSON, Origin=ORIGIN))
        assert r.status_code == 200, "the person on the page can still connect an AI"
        assert len(connections(store)) == 1


def test_a_header_can_only_lower_trust_for_the_connector_device(world):
    store, app = world()
    with door_client(app) as c:
        # last entry decides: a person address written first by the caller does not help, it is not the last
        r = c.get("/api/day", headers=via(f"{PERSON}, {CONNECTOR}"))
        assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE)
        # and the other way round the last entry is the person's device: allowed
        assert c.get("/api/day", headers=via(f"{CONNECTOR}, {PERSON}")).status_code == 200
    with door_client(
        world(store)[1], peer="198.51.100.77"
    ) as c:  # not a local peer: the header is never believed, the peer is the device
        for path in ("/.well-known/oauth-authorization-server", "/api/day"):
            r = c.get(path, headers=via(CONNECTOR))
            assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE), path
    with door_client(world(store)[1]) as c:  # the same header from this machine is believed
        assert c.get("/.well-known/oauth-authorization-server", headers=via(CONNECTOR)).status_code == 200


def test_a_device_that_is_listed_nowhere_gets_nothing(world):
    _store, app = world()
    with door_client(app) as c:
        for path in ("/api/day", "/.well-known/oauth-authorization-server"):
            r = c.get(path, headers=via(STRANGER))
            assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE), path


def test_with_no_connector_device_given_the_vps_is_refused_on_every_path(world):
    _store, app = world(connector_devices=())
    with door_client(app) as c:
        r = c.get("/.well-known/oauth-authorization-server", headers=via(CONNECTOR))
        assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE)
        assert c.get("/.well-known/oauth-authorization-server", headers=via(PERSON)).status_code == 200


# ---------------------------------------------------------------- the public name
def test_the_public_name_answers_404_outside_the_eight_paths(world):
    _store, app = world()
    with door_client(app) as c:
        for headers in (via(PERSON, HOST), {"Host": HOST}):  # the person's device through Serve, and this machine
            for path in (*PAGES, "/mcpx", "/mcp/", "/.well-known/oauth-protected-resource", "/static/page.js"):
                r = c.get(path, headers=headers)
                assert (r.status_code, rule_of(r)) == (404, "no_such_route"), (path, headers)
            r = c.post("/api/ops/connect_ai", json={"name": "Walker"}, headers={**headers, "Origin": ORIGIN})
            assert (r.status_code, rule_of(r)) == (404, "no_such_route"), (
                "an operation is not reachable by the public name"
            )
        assert c.get("/api/day", headers=via(PERSON, HOST)).json()["ok"] is False
        # the eight stay answered under the same Host
        assert c.get("/.well-known/oauth-authorization-server", headers=via(PERSON, HOST)).status_code == 200
        assert c.get("/.well-known/oauth-protected-resource/mcp", headers={"Host": HOST}).status_code == 200
        assert c.post("/mcp", json={}, headers=mcp_headers(None, Host=HOST)).status_code == 401
        # twin: the same device, the loopback Host, the same page
        assert c.get("/api/day", headers=via(PERSON)).status_code == 200
        assert c.get("/", headers=via(PERSON)).status_code == 200


def test_the_public_name_is_matched_without_its_port_and_in_any_case(world):
    _store, app = world()
    with door_client(app) as c:
        for host in (f"{HOST}:443", HOST.upper()):
            r = c.get("/api/day", headers=via(PERSON, host))
            assert (r.status_code, rule_of(r)) == (404, "no_such_route"), host
        r = c.get(
            "/api/day", headers=via(PERSON, f"x{HOST}")
        )  # a name that merely ends like it is another name: not served
        assert r.status_code == 421
        assert c.get("/api/day", headers=via(PERSON, "localhost")).status_code == 200


def test_a_host_that_is_not_served_is_421_and_the_public_name_is_not_one_of_them(
    world,
):  # the r-split half, with its twin
    _store, app = world()
    with door_client(app) as c:
        r = c.get("/.well-known/oauth-authorization-server", headers={"Host": "evil.example.org"})
        assert (r.status_code, rule_of(r)) == (421, "this_host_is_not_served")
        assert c.get("/.well-known/oauth-authorization-server", headers={"Host": HOST}).status_code == 200


def test_the_device_is_judged_before_the_host_derived(world):
    _store, app = world()
    with door_client(app) as c:
        r = c.get("/api/day", headers=via(CONNECTOR, HOST))
        assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE)
        r = c.get("/api/day", headers=via(STRANGER, HOST))
        assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE)


def test_with_no_public_host_given_nothing_is_404_for_a_name(world):
    _store, app = world(public_hosts=())
    with door_client(app) as c:
        r = c.get("/api/day", headers=via(PERSON, HOST))  # the name is not served at all, so it is the 421 of r-split
        assert r.status_code == 421
        assert c.get("/api/day", headers=via(PERSON)).status_code == 200


# ---------------------------------------------------------------- a private token is the private network's
@pytest.mark.parametrize(
    "headers",
    [via(CONNECTOR), via(PERSON, HOST), {"Host": HOST}, via(CONNECTOR, HOST)],
    ids=["connector-device", "public-name-from-person-device", "public-name-from-this-machine", "both"],
)
def test_a_private_token_is_refused_on_the_public_route(world, headers):
    store, app = world()
    token, _cid = connect(store)
    with door_client(app) as c:
        r = initialize(c, token, **headers)
        assert (r.status_code, rule_of(r)) == (403, PRIVATE_RULE)
        assert token not in body_of(r), "the refusal repeated the token"
        assert token[:12] not in body_of(r)
        again = c.post(
            "/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, headers=mcp_headers(token, **headers)
        )
        assert (again.status_code, rule_of(again)) == (403, PRIVATE_RULE), (
            "the refusal is for every call, not the first"
        )


def test_the_same_private_token_works_on_the_private_network(world):  # the twin
    store, app = world()
    token, _cid = connect(store)
    with door_client(app) as c:
        assert initialize(c, token, **via(PERSON)).status_code == 200
        assert initialize(c, token).status_code == 200  # this machine, loopback Host
        assert initialize(c, token, Host="localhost").status_code == 200


def test_an_unknown_or_missing_token_on_the_public_route_is_the_connectors_401_not_the_private_refusal(world):
    store, app = world()
    token, cid = connect(store)
    with door_client(app) as c:
        for given in (UNKNOWN_PRIVATE, "not-a-token", None):
            r = initialize(c, given, **via(CONNECTOR))
            assert r.status_code == 401 and rule_of(r) != PRIVATE_RULE, given
        revoke(store, cid)  # a disconnected token matches no live connection: it is unknown now
        r = initialize(c, token, **via(CONNECTOR))
        assert r.status_code in (401, 403), "a revoked token is never admitted"
        assert (
            initialize(c, token, **via(PERSON)).status_code == 401
        )  # the private network refuses it too: it is revoked


def test_a_signed_in_token_is_not_the_private_refusal_on_the_public_route(tmp_path, monkeypatch):
    put_env(monkeypatch, {})  # a stand-in sign-in, no settings at all
    store = make_store(tmp_path / "s")
    try:
        app = door_app(store, public_auth=stand_in(), owner_github_id=OWNER_ID)
        with door_client(app) as c:
            ok = initialize(c, OWNER_TOKEN, **via(CONNECTOR, HOST))
            assert ok.status_code == 200, (ok.status_code, ok.text[:200])
            assert initialize(c, OWNER_TOKEN, **via(CONNECTOR)).status_code == 200
            assert initialize(c, "nope", **via(CONNECTOR, HOST)).status_code == 401
    finally:
        store.close()


# ---------------------------------------------------------------- GET /api/connector
def test_the_connector_page_gives_the_private_and_the_public_address_with_the_sign_in_on(world):
    _store, app = world()
    with door_client(app) as c:
        r = c.get("/api/connector", headers=via(PERSON))
        assert r.status_code == 200
        assert r.json() == {"ok": True, "private_path": "/mcp", "public_address": f"{BASE}/mcp"}
        assert "DO-NOT-LEAK" not in body_of(r)


def test_a_trailing_slash_in_the_public_base_url_does_not_double_the_slash_derived(tmp_path, monkeypatch):
    put_env(monkeypatch, sign_in_env(tmp_path, INTENDORA_PUBLIC_BASE_URL=BASE + "/"))
    store = make_store(tmp_path / "s")
    try:
        with door_client(door_app(store)) as c:
            assert c.get("/api/connector").json()["public_address"] == f"{BASE}/mcp"
    finally:
        store.close()


def test_the_connector_page_says_null_with_the_sign_in_off(tmp_path, monkeypatch):
    put_env(monkeypatch, {})
    store = make_store(tmp_path / "s")
    try:
        with door_client(door_app(store)) as c:
            r = c.get("/api/connector", headers=via(PERSON))
            assert r.status_code == 200
            assert r.json() == {"ok": True, "private_path": "/mcp", "public_address": None}
    finally:
        store.close()


def test_an_agent_cannot_read_the_connector_page_and_the_person_can(world):
    _store, app = world()
    with door_client(app) as c:
        for door in ({"Intendora-Agent": "helper"}, {"Intendora-Agent": "other-helper"}):
            r = c.get("/api/connector", headers={**via(PERSON), **door})
            assert r.status_code == 403 and r.json()["ok"] is False, door
            assert "public_address" not in r.text
        assert c.get("/api/connector", headers=via(PERSON)).status_code == 200


# ---------------------------------------------------------------- serve
class Probe:
    """uvicorn.run faked: it records the call and asks the app it was handed three questions while the store is still open."""

    def __init__(self):
        self.calls, self.answers = [], {}

    def __call__(self, app, **kw):
        self.calls.append(kw)
        probes = {
            "vps-page": ("127.0.0.1", "/api/day", via(CONNECTOR)),
            "vps-connector-path": ("127.0.0.1", "/.well-known/oauth-authorization-server", via(CONNECTOR)),
            "public-name-page": ("127.0.0.1", "/api/day", {"Host": HOST}),
            "public-name-other-name": ("127.0.0.1", "/api/day", {"Host": "other.example.org"}),
            "this-machine": ("127.0.0.1", "/api/day", {}),
            "stranger": ("127.0.0.1", "/api/day", via(STRANGER)),
        }
        with door_client(app) as c:
            for name, (_peer, path, headers) in probes.items():
                r = c.get(path, headers=headers)
                self.answers[name] = (r.status_code, rule_of(r))


@pytest.fixture
def run(monkeypatch, tmp_path):  # noqa: ARG001
    put_env(monkeypatch, {})
    probe = Probe()
    monkeypatch.setattr(mod("web.app").uvicorn, "run", probe)
    return probe


def serve(*argv):
    return mod("cli").main(["serve", *map(str, argv)])


def loaded(tmp_path):
    from support_cli import loaded_path

    return loaded_path(tmp_path)


def test_serve_takes_the_connector_device_and_the_public_host_and_the_door_follows(run, tmp_path):
    assert serve("--store", loaded(tmp_path), "--connector-device", CONNECTOR, "--public-host", HOST) == 0
    (kw,) = run.calls
    assert kw["proxy_headers"] is False
    assert run.answers["this-machine"] == (200, None)  # the twin of every refusal below
    assert run.answers["vps-page"] == (403, DEVICE_RULE)
    assert run.answers["public-name-page"] == (404, "no_such_route")
    assert run.answers["public-name-other-name"] == (421, "this_host_is_not_served")
    assert run.answers["stranger"] == (403, DEVICE_RULE)
    # a connector device is a device the gate knows now: its connector path is not the device refusal (the sign-in is off: 404 or 200)
    assert run.answers["vps-connector-path"][1] != DEVICE_RULE


def test_the_connector_device_and_the_public_host_repeat(run, tmp_path):
    assert (
        serve(
            "--store",
            loaded(tmp_path),
            "--connector-device",
            CONNECTOR,
            "--connector-device",
            CONNECTOR6,
            "--public-host",
            HOST,
            "--public-host",
            "second.example.org",
        )
        == 0
    )
    assert len(run.calls) == 1


@pytest.mark.parametrize("value", ["not-an-address", "intendora.example.org", "100.64.0", ""])
def test_a_connector_device_that_is_not_an_ip_address_exits_2_and_serves_nothing(run, tmp_path, capsys, value):
    assert serve("--store", loaded(tmp_path), "--connector-device", value) == 2
    seen = capsys.readouterr()
    assert "a_connector_device_is_an_ip_address" in seen.err + seen.out
    assert run.calls == []
    # twin: the same command with a real address reaches uvicorn
    assert serve("--store", loaded(tmp_path), "--connector-device", CONNECTOR) == 0
    assert len(run.calls) == 1


def test_one_bad_connector_device_among_good_ones_still_exits_2(run, tmp_path, capsys):
    assert serve("--store", loaded(tmp_path), "--connector-device", CONNECTOR, "--connector-device", "nope") == 2
    assert "a_connector_device_is_an_ip_address" in capsys.readouterr().err
    assert run.calls == []


def test_the_function_refuses_a_connector_device_that_is_not_an_address(run, tmp_path):
    from intendora.ops import Invalid

    with pytest.raises(Invalid) as caught:
        mod("web.app").serve(str(loaded(tmp_path)), "127.0.0.1", 9127, "Direct", [], [], connector_devices=("nope",))
    assert caught.value.rule == "a_connector_device_is_an_ip_address"
    assert run.calls == []


def test_the_private_token_refusal_has_its_status_in_the_error_table():
    assert mod("ops.result").STATUS_FOR_RULE[PRIVATE_RULE] == 403
