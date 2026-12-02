"""Slice 2f-fix, review findings 1 and 8: the service answers only the Hosts it serves, and refuses a body over 64 KB.
Written by the tester; the builder never edits tests/.

Names the tests expect:
    create_app(store, *, label=..., allowed_origins=(), allowed_hosts=(), clock=None)
    A request whose `Host` is not served: HTTP 421 (r-split; it was 400), the one error shape, code `invalid`, rule `this_host_is_not_served`,
        on every route (the page, the API, the static files, an unknown path, a write), before anything else is looked at.
    Served: 127.0.0.1 and localhost (any port) always; each `allowed_hosts` entry (any port); the host of each allowed origin.
    `intendora serve --allow-host NAME` (repeatable) is handed to create_app; `--host ADDRESS` serves that address too.
    A POST body over 65536 bytes: HTTP 413, code `invalid`, rule `the_request_body_is_too_large`, nothing written.
Derived (no decision of the owner): the 421 and the 413 use the one error shape; a lookalike name (`127.0.0.1.evil.example`)
is not served; a body without a Content-Length is counted as it arrives; exactly 65536 bytes is allowed.
"""

import json

import pytest
from starlette.testclient import TestClient
from support_cli import loaded_path
from support_record_and_patch import CLOCK_MON, ORIGIN, bad, counts, good, new_key, post, record

from conftest import mod

RULE = "this_host_is_not_served"
BIG = "the_request_body_is_too_large"
LIMIT = 64 * 1024
ROUTES = [
    ("GET", "/"),
    ("GET", "/api/day"),
    ("GET", "/api/grid"),
    ("GET", "/api/grid/g-a"),
    ("GET", "/api/reflections"),
    ("GET", "/static/page.js"),
    ("GET", "/no/such/route"),
    ("POST", "/api/ops/record_event"),
]


@pytest.fixture
def store(tmp_path):
    from support_record_and_patch import open_loaded

    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


def titles(store):
    return [r["t"] for r in store.query("MATCH (n:Node) RETURN n.title AS t") if r["t"]]


def ask(c, method, path, host):
    headers = {"Host": host}
    if method == "POST":
        return c.post(path, json={"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()}, headers=headers)
    return c.get(path, headers=headers)


def refused_host(r):
    err = bad(r, 421, RULE)
    assert err["code"] == "invalid", err
    return err


# ---------------------------------------------------------------- A. the Host check
@pytest.mark.parametrize("method,path", ROUTES, ids=[f"{m} {p}" for m, p in ROUTES])
def test_a_host_that_is_not_served_gets_421_on_every_route_and_no_title(client, store, method, path):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    before = counts(store)
    r = ask(c, method, path, "rebind.evil.example")
    refused_host(r)
    assert not any(t in r.text for t in titles(store)), "a refused Host still got something from the store"
    assert counts(store) == before
    # must-allow twin: the same request with a served Host is answered by the route itself (not by the host check)
    ok = ask(c, method, path, "127.0.0.1:8771")
    assert ok.status_code != 421 or ok.json()["error"]["rule"] != RULE, (ok.status_code, ok.text)


@pytest.mark.parametrize("path", ["/api/day", "/api/grid", "/"])
@pytest.mark.parametrize("host", ["127.0.0.1:8771", "127.0.0.1", "localhost", "localhost:9999"])
def test_the_loopback_names_are_served_with_any_port(client, store, path, host):
    r = client(store).get(path, headers={"Host": host})
    assert r.status_code == 200, (host, path, r.status_code, r.text[:200])


@pytest.mark.parametrize(
    "host",
    [
        "127.0.0.1.evil.example",
        "localhost.evil.example",
        "evil.example:127",
        "127.0.0.2",
        "0.0.0.0",
        "[::1]",
        "",
        "a b",
    ],
)
def test_a_lookalike_or_other_loopback_name_is_not_served(client, store, host):
    r = client(store).get("/api/day", headers={"Host": host})
    refused_host(r)


def test_the_test_clients_own_host_is_served_only_because_the_test_passes_it(store):
    # No fixture here: the app is built without allowed_hosts, so `testserver` is just another stranger.
    c = TestClient(mod("web.app").create_app(store))
    try:
        refused_host(c.get("/api/day"))
        assert c.get("/api/day", headers={"Host": "127.0.0.1"}).status_code == 200  # must-allow twin
    finally:
        c.close()
    served = TestClient(mod("web.app").create_app(store, allowed_hosts=["testserver"]))
    try:
        assert served.get("/api/day").status_code == 200
    finally:
        served.close()


@pytest.mark.parametrize("host", ["chart.example", "chart.example:8771", "other.example:1"])
def test_each_allowed_host_is_served_and_nothing_else(client, store, host):
    c = client(store, allowed_hosts=["testserver", "chart.example", "other.example"])
    assert c.get("/api/day", headers={"Host": host}).status_code == 200
    refused_host(c.get("/api/day", headers={"Host": "third.example"}))


def test_the_host_of_each_allowed_origin_is_served(client, store):
    c = client(store, allowed_origins=["https://app.example:8443", "http://plain.example"])
    for host in ("app.example:8443", "plain.example"):
        assert c.get("/api/day", headers={"Host": host}).status_code == 200, host
    refused_host(c.get("/api/day", headers={"Host": "app.example.evil.example"}))


def test_a_write_with_an_allowed_origin_but_a_foreign_host_is_refused_and_writes_nothing(client, store):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    before = counts(store)
    r = c.post(
        "/api/ops/record_event",
        json={"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()},
        headers={"Origin": ORIGIN, "Host": "rebind.evil.example"},
    )
    refused_host(r)
    assert counts(store) == before
    good(record(c, "done", "h-daily"))  # must-allow twin: the served Host writes


# ---------------------------------------------------------------- A. the command line
class Served:
    """`intendora serve` with uvicorn faked. While the store is still open (uvicorn.run has not returned) the app it
    would have served is asked `GET /api/grid` once under each Host of `probe`; `answers` holds the HTTP status of each."""

    def __init__(self, probe):
        self.probe, self.answers = probe, {}

    def run(self, app, **_kw):
        c = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))  # slice 3a: this machine
        try:
            for host in self.probe:
                self.answers[host] = c.get("/api/grid", headers={"Host": host}).status_code
        finally:
            c.close()


@pytest.fixture
def served(monkeypatch):
    def make(*probe):
        out = Served(probe)
        monkeypatch.setattr(mod("web.app").uvicorn, "run", out.run)
        return out

    return make


def serve(path, *argv):
    return mod("cli").main(["serve", "--store", str(path), *map(str, argv)])


def test_allow_host_reaches_the_app_and_may_be_repeated(served, tmp_path):
    out = served("one.example", "two.example:8771", "three.example", "127.0.0.1:8771", "localhost")
    assert serve(loaded_path(tmp_path), "--allow-host", "one.example", "--allow-host", "two.example") == 0
    assert out.answers == {
        "one.example": 200, "two.example:8771": 200, "three.example": 421,  # the stranger beside the two allowed
        "127.0.0.1:8771": 200, "localhost": 200,
    }  # fmt: skip


def test_the_host_the_service_listens_on_is_served_too_and_a_stranger_is_not(served, tmp_path):
    out = served("100.64.0.9:9123", "100.64.0.9.evil.example:9123", "rebind.evil.example")
    # an invented private-network address
    assert serve(loaded_path(tmp_path), "--host", "100.64.0.9", "--port", "9123") == 0
    assert out.answers == {"100.64.0.9:9123": 200, "100.64.0.9.evil.example:9123": 421, "rebind.evil.example": 421}


def test_the_default_service_serves_loopback_only(served, tmp_path):
    out = served("127.0.0.1:8771", "localhost:8771", "rebind.evil.example", "testserver")
    assert serve(loaded_path(tmp_path)) == 0
    assert out.answers == {"127.0.0.1:8771": 200, "localhost:8771": 200, "rebind.evil.example": 421, "testserver": 421}


# ---------------------------------------------------------------- B. the body limit
def padded(total):
    """A valid record_event body, padded with spaces to exactly `total` bytes."""
    body = json.dumps({"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()}).encode()
    assert len(body) <= total
    return body + b" " * (total - len(body))


def send_raw(c, content, **headers):
    return c.post("/api/ops/record_event", content=content, headers={"Origin": ORIGIN, **headers})


def test_a_body_over_64_kb_is_413_with_the_error_shape_and_nothing_is_written(client, store):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    before = counts(store)
    big = {"kind": "done", "node_id": "h-daily", "note": "x" * 70_000, "idempotency_key": new_key()}
    r = post(c, "record_event", big)
    err = bad(r, 413, BIG)
    assert err["code"] == "invalid", err
    assert counts(store) == before
    assert good(record(c, "done", "h-daily", note="x" * 2048))["events"]  # must-allow twin: a 2 KB note is accepted


def test_the_limit_is_exact_65536_is_allowed_and_one_more_is_not(client, store):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    before = counts(store)
    over = send_raw(c, padded(LIMIT + 1), **{"Content-Type": "application/json"})
    bad(over, 413, BIG)
    assert counts(store) == before
    exact = send_raw(c, padded(LIMIT), **{"Content-Type": "application/json"})
    assert exact.status_code == 200, (exact.status_code, exact.text[:200])  # must-allow: the limit itself passes


def test_a_body_without_a_length_is_counted_as_it_arrives(client, store):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    before = counts(store)
    chunks = (padded(LIMIT + 1)[i : i + 4096] for i in range(0, LIMIT + 1, 4096))  # a generator: sent chunked
    bad(send_raw(c, chunks, **{"Content-Type": "application/json"}), 413, BIG)
    assert counts(store) == before
    small = (padded(2048)[i : i + 512] for i in range(0, 2048, 512))
    assert send_raw(c, small, **{"Content-Type": "application/json"}).status_code == 200  # must-allow twin


def test_a_huge_body_to_another_operation_is_refused_the_same_way(client, store):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    r = post(c, "set_settings", {"day_start": "05:00", "idempotency_key": new_key(), "pad": "y" * 80_000})
    bad(r, 413, BIG)
