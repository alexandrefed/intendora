"""Own sign-in, the tunnel door (slice S4). Written by the tester; the builder never edits tests/.

Through the public way any device reaches ONLY the eight connector paths; the page and the API stay on this machine's own port.
The public way is: a request that carries `X-Forwarded-For` from this machine (a tunnel), or one that arrived on the second loopback
port (`public_port`, read from `scope["server"]`), even when the tunnel rewrote the Host to `localhost`.

Names the builder must implement (spec section 2.5):

    Callers(local_peers, person_devices, connector_devices, public_hosts, open_connector=False, public_port=None)
        `admits(device, through_proxy, path)`: with `open_connector`, any device is admitted on the eight paths; every other path keeps
        today's rule. `public_route(device, host, through_proxy=False, port=None)`: also true for any forwarded request and for any
        request that arrived on `public_port`, when `open_connector` is on; the defaults behave exactly as today.
    create_app(..., own_signin=None, public_port=None): own sign-in turns `open_connector` on.
    serve(..., own_signin=None, public_port=None): a second loopback socket only when `public_port` is given, run through
        `uvicorn.Server(config).run(sockets=[local, public])`; without it `uvicorn.run(...)` stays as it is.

Every refusal sits beside the twin that must stay allowed. Everything here is invented; nothing secret-shaped is written down.
"""

import socket

import pytest
from support_connector_serve import connect, make_store
from support_public_sign_in import (
    CONNECTOR,
    DEVICE_RULE,
    PERSON,
    PRIVATE_RULE,
    STRANGER,
    initialize,
    mcp_headers,
    rule_of,
)
from support_signin import BASE, page_client, page_world

from conftest import mod

LOCAL_PORT = 48001
PUBLIC_PORT = 48002
LOCAL = f"http://127.0.0.1:{LOCAL_PORT}"
PUBLIC = f"http://127.0.0.1:{PUBLIC_PORT}"
FORWARDED = "203.0.113.7"  # a documentation address: a cloud AI's server arriving through a tunnel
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
PAGES = ("/", "/api/day", "/api/connections", "/api/connector", "/static/page.js", "/page-modules.js")


@pytest.fixture
def world(tmp_path):
    """`make(**kw)` -> (store, PageWorld): the real app, own sign-in on at the pair name, the device gate on with nobody listed."""
    made = []

    def make(**kw):
        store = make_store(tmp_path / f"store-{len(made)}")
        made.append(store)
        kw.setdefault("person_devices", ())
        kw.setdefault("connector_devices", ())
        return store, page_world(store, tmp_path, **kw)

    yield make
    for store in made:
        store.close()


def hit(client, method, path, headers=None):
    if method == "POST":
        return client.post(path, json={}, headers=headers or {})
    return client.get(path, headers=headers or {})


def forwarded(host=None, device=FORWARDED, **more):
    headers = {"X-Forwarded-For": device, **more}
    if host is not None:
        headers["Host"] = host
    return headers


# ---------------------------------------------------------------- 1 and 2: the tunnel arrives forwarded, from an unlisted device
@pytest.mark.parametrize(
    "host", [None, "localhost", "pair.example.org"], ids=["loopback-host", "host-rewritten", "pair-host"]
)
def test_through_a_tunnel_any_device_reaches_the_eight_paths_and_nothing_else(world, host):
    store, w = world()
    with page_client(w, base_url=LOCAL) as c:
        for method, path in EIGHT:
            r = hit(c, method, path, forwarded(host))
            assert rule_of(r) != DEVICE_RULE, f"{method} {path} was refused as a device (Host {host})"
            assert r.status_code != 403, (method, path, r.status_code)
        assert c.post("/mcp", json={}, headers=mcp_headers(None, **forwarded(host))).status_code == 401
        assert c.get("/.well-known/oauth-authorization-server", headers=forwarded(host)).status_code == 200
        for path in PAGES:
            r = c.get(path, headers=forwarded(host))
            assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE), (path, host)
        for path in ("/mcpx", "/mcp/", "/.well-known/oauth-protected-resource"):
            r = c.get(path, headers=forwarded(host))
            assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE), (path, host)
        before = store.query("MATCH (c:Connection) RETURN count(c) AS n")[0]["n"]
        r = c.post("/api/ops/connect_ai", json={"name": "Walker"}, headers=forwarded(host, Origin="http://testserver"))
        assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE)
        assert store.query("MATCH (c:Connection) RETURN count(c) AS n")[0]["n"] == before, "a tunnel device wrote"


def test_the_same_paths_are_open_to_this_machine_with_no_forwarded_header(world):  # the twin of every refusal above
    _store, w = world()
    with page_client(w, base_url=LOCAL) as c:
        for path in ("/", "/api/day", "/api/connections"):
            assert c.get(path).status_code == 200, path
        assert c.get("/", headers={"Host": "localhost"}).status_code == 200
        r = c.post("/api/ops/connect_ai", json={"name": "Walker"}, headers={"Origin": "http://testserver"})
        assert r.status_code == 200, (r.status_code, r.text[:200])
        assert c.post("/mcp", json={}, headers=mcp_headers(None)).status_code == 401


def test_a_forwarded_device_that_is_a_listed_person_device_keeps_every_path_in_the_gate(world):
    # the gate's own rule is unchanged: a listed device passes it (the twin of the unlisted device's 403)
    _store, w = world(person_devices=(PERSON,))
    with page_client(w, base_url=LOCAL) as c:
        assert rule_of(c.get("/api/day", headers=forwarded(device=PERSON))) != DEVICE_RULE
        assert rule_of(c.get("/api/day", headers=forwarded(device=FORWARDED))) == DEVICE_RULE


# ---------------------------------------------------------------- 3: the public port
def test_on_the_public_port_only_the_connector_answers(world):
    _store, w = world(public_port=PUBLIC_PORT)
    with page_client(w, base_url=PUBLIC) as c:
        for path in ("/", "/api/day", "/api/health", "/api/connections", "/api/connector", "/page-modules.js"):
            r = c.get(path)
            assert (r.status_code, rule_of(r)) == (404, "no_such_route"), path
            rewritten = c.get(path, headers={"Host": "localhost"})
            assert (rewritten.status_code, rule_of(rewritten)) == (404, "no_such_route"), f"{path} with Host rewritten"
        r = c.post("/api/ops/connect_ai", json={"name": "Walker"}, headers={"Origin": "http://testserver"})
        assert (r.status_code, r.json()["error"]["rule"]) == (404, "no_such_route")
        assert c.post("/mcp", json={}, headers=mcp_headers(None)).status_code == 401
        assert c.get("/.well-known/oauth-authorization-server").status_code == 200
        assert c.get("/.well-known/oauth-protected-resource/mcp").status_code == 200


def test_on_the_local_port_the_same_requests_are_this_machines_own(world):  # the twin of the public port
    _store, w = world(public_port=PUBLIC_PORT)
    with page_client(w, base_url=LOCAL) as c:
        for path in ("/", "/api/day", "/api/health", "/api/connections"):
            assert c.get(path).status_code == 200, path
        assert c.post("/mcp", json={}, headers=mcp_headers(None)).status_code == 401


# ---------------------------------------------------------------- 4: a private token is the private network's
def test_a_private_token_forwarded_or_on_the_public_port_is_refused(world):
    # one app per client: the connector's session manager runs once per app, so two clients on one app would hang
    store, w = world(public_port=PUBLIC_PORT)
    token, _cid = connect(store)
    with page_client(w, base_url=LOCAL) as local:
        assert initialize(local, token).status_code == 200, "twin: this machine, local port"
        r = initialize(local, token, **forwarded())
        assert (r.status_code, rule_of(r)) == (403, PRIVATE_RULE)
        assert "sign in from your AI app with the code Intendora shows." in r.text
        assert token not in r.text
    store, w = world(public_port=PUBLIC_PORT)
    token, _cid = connect(store)
    with page_client(w, base_url=PUBLIC) as public:
        r = initialize(public, token)
        assert (r.status_code, rule_of(r)) == (403, PRIVATE_RULE)
        assert initialize(public, "not-a-token").status_code == 401, "an unknown bearer is the connector's 401"


# ---------------------------------------------------------------- 5: Callers directly, and hosted unchanged
def test_hosted_callers_still_refuse_a_stranger_on_the_connector_path():
    callers = mod("web.callers").Callers(("127.0.0.1", "::1"), (PERSON,), (CONNECTOR,))
    assert callers.admits(STRANGER, True, "/mcp") is False
    assert callers.admits(CONNECTOR, True, "/mcp") is True  # twin: the listed connector device
    assert callers.admits(CONNECTOR, True, "/api/day") is False
    assert callers.admits(PERSON, True, "/api/day") is True


def test_hosted_callers_do_not_treat_a_forwarded_request_or_a_port_as_the_public_way():
    callers = mod("web.callers").Callers(("127.0.0.1",), (PERSON,), (CONNECTOR,), ("pair.example.org",))
    assert callers.public_route(PERSON, "127.0.0.1", through_proxy=True) is False
    assert callers.public_route("127.0.0.1", "127.0.0.1", through_proxy=False, port=PUBLIC_PORT) is False
    assert callers.public_route(CONNECTOR, "127.0.0.1") is True  # twin: the old rules still hold
    assert callers.public_route(PERSON, "pair.example.org") is True


def test_open_connector_admits_any_device_on_exactly_the_eight_paths():
    callers = mod("web.callers").Callers(("127.0.0.1",), (), (), (), open_connector=True, public_port=PUBLIC_PORT)
    for _method, path in EIGHT:
        assert callers.admits(STRANGER, True, path) is True, path
        assert callers.admits(STRANGER, False, path) is True, path
    for path in ("/", "/api/day", "/mcpx", "/mcp/", "/.well-known/oauth-protected-resource", "/static/x.js", None):
        assert callers.admits(STRANGER, True, path) is False, path
    assert callers.admits("127.0.0.1", False, "/api/day") is True, "twin: this machine keeps every path"


def test_open_connector_makes_a_forwarded_request_and_the_public_port_the_public_way():
    callers = mod("web.callers").Callers(("127.0.0.1",), (), (), (), open_connector=True, public_port=PUBLIC_PORT)
    assert callers.public_route(STRANGER, "localhost", through_proxy=True) is True
    assert callers.public_route("127.0.0.1", "127.0.0.1", through_proxy=False, port=PUBLIC_PORT) is True
    assert callers.public_route("127.0.0.1", "127.0.0.1", through_proxy=False, port=LOCAL_PORT) is False  # twin
    assert callers.public_route("127.0.0.1", "127.0.0.1") is False  # twin: no port known, not forwarded
    assert callers.public_route("127.0.0.1", "127.0.0.1", through_proxy=False, port=PUBLIC_PORT) is True


def test_a_port_alone_is_not_the_public_way_when_no_public_port_was_given():
    callers = mod("web.callers").Callers(("127.0.0.1",), (), (), (), open_connector=True)
    assert callers.public_route("127.0.0.1", "127.0.0.1", through_proxy=False, port=PUBLIC_PORT) is False


def test_the_hosted_app_is_unchanged_a_stranger_forwarded_to_the_connector_is_refused(tmp_path):
    from support_public_sign_in import door_app, door_client

    store = make_store(tmp_path / "store")
    try:
        with door_client(door_app(store)) as c:
            r = c.post("/mcp", json={}, headers=mcp_headers(None, **forwarded()))
            assert (r.status_code, rule_of(r)) == (403, DEVICE_RULE)
            r = c.post("/mcp", json={}, headers=mcp_headers(None, **forwarded(device=CONNECTOR)))
            assert r.status_code == 401  # twin: the listed connector device
    finally:
        store.close()


# ---------------------------------------------------------------- 6: serve binds a second loopback socket only when asked
class Raised(Exception):  # noqa: N818
    pass


def free_ports(n):
    held = [socket.socket() for _ in range(n)]
    try:
        for s in held:
            s.bind(("127.0.0.1", 0))
        return [s.getsockname()[1] for s in held]
    finally:
        for s in held:
            s.close()


@pytest.fixture
def uvicorn_probe(monkeypatch):
    """Records `uvicorn.run` calls and `uvicorn.Server.run` calls (with what each socket was bound to and how)."""
    uv = mod("web.app").uvicorn
    seen = {"run": [], "server": []}

    def fake_run(app, **kw):  # noqa: ARG001
        seen["run"].append(kw)

    def fake_server_run(self, sockets=None):  # noqa: ARG001
        seen["server"].append(
            [
                {
                    "name": s.getsockname(),
                    "reuse": s.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR),
                    "sock": s,
                }
                for s in (sockets or [])
            ]
        )

    monkeypatch.setattr(uv, "run", fake_run)
    monkeypatch.setattr(uv.Server, "run", fake_server_run)
    yield seen
    for group in seen["server"]:
        for entry in group:
            entry["sock"].close()


def settings_for(tmp_path):
    return mod("signin").OwnSignin(base_url=BASE, state_dir=tmp_path / "signin", show=lambda line: None)  # noqa: ARG005


def test_serve_with_a_public_port_binds_two_loopback_sockets_and_closes_them_after(uvicorn_probe, tmp_path):
    from support_cli import loaded_path

    local, public = free_ports(2)
    mod("web.app").serve(
        str(loaded_path(tmp_path)),
        "127.0.0.1",
        local,
        "Direct",
        [],
        [],
        own_signin=settings_for(tmp_path),
        public_port=public,
        announce=False,
    )
    assert uvicorn_probe["run"] == [], "the one-socket call must not be made when a public port is given"
    (group,) = uvicorn_probe["server"]
    assert sorted(entry["name"] for entry in group) == sorted([("127.0.0.1", local), ("127.0.0.1", public)])
    assert all(entry["reuse"] for entry in group), "both sockets are bound with SO_REUSEADDR"
    assert all(entry["sock"].fileno() == -1 for entry in group), "both sockets are closed once serve returns"


def test_serve_without_a_public_port_is_the_one_socket_call_it_was(uvicorn_probe, tmp_path):
    from support_cli import loaded_path

    (port,) = free_ports(1)
    mod("web.app").serve(str(loaded_path(tmp_path)), "127.0.0.1", port, "Direct", [], [], announce=False)
    assert uvicorn_probe["server"] == []
    (kw,) = uvicorn_probe["run"]
    assert kw["proxy_headers"] is False and kw["host"] == "127.0.0.1" and kw["port"] == port and kw["workers"] == 1


def test_serve_with_own_signin_but_no_public_port_binds_no_second_socket(uvicorn_probe, tmp_path):
    from support_cli import loaded_path

    (port,) = free_ports(1)
    mod("web.app").serve(
        str(loaded_path(tmp_path)),
        "127.0.0.1",
        port,
        "Direct",
        [],
        [],
        own_signin=settings_for(tmp_path),
        announce=False,
    )
    assert uvicorn_probe["server"] == []
    assert len(uvicorn_probe["run"]) == 1
