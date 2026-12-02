"""Slice 3a: the door knows the calling device, and a write names its door. Written by the tester; the builder never edits tests/.

Contract (the step 3 hosting plan, "Decisions" 1 and the 3a brief, part 4):
    create_app(store, *, ..., person_devices=None, local_peers=("127.0.0.1", "::1"))
        person_devices=None: no device gate (today's behaviour). A tuple: the gate is on.
        The peer is `scope["client"][0]`. The TestClient's peer is "testclient", so these tests pass
        local_peers=("testclient",) to stand for "this machine".
        Peer in local_peers and X-Forwarded-For present: the device is the LAST comma-separated entry, stripped, and
        through_proxy is true. Otherwise the device is the peer and through_proxy is false. Addresses are compared after
        ipaddress.ip_address() normalisation when they parse; other strings as they are.
        Admitted: this machine (peer in local_peers, not through a proxy), or a device in person_devices. Anyone else gets
        403, code `refused`, rule `this_device_cannot_open_this_grid`, field `device`, a message naming the address.
    GET /api/caller -> {ok: true, device, through_proxy, actor, via} (actor and via from who_did_it(request.headers)).
    A POST to /api/ops/<op> with no Origin, no Intendora-Client and no Intendora-Agent: 403 `a_write_names_its_door`,
        before anything is read or written.
    serve(..., person_devices=()) builds the app with the gate ON and local_peers=("127.0.0.1", "::1"), calls
        uvicorn.run(..., proxy_headers=False), and refuses a value that is not an IP address (`a_person_device_is_an_ip_address`,
        exit 2 on the command line). `intendora serve --person-device <ip>` repeats.

Items marked "derived" are the tester's own reading of the plan, not a line of the brief. A test that passes today (before the
slice exists) is a guard and says so. Every refusal sits beside the allowed twin that proves it does not refuse everything.
Invented data only; the addresses are documentation-style examples.
"""

import pytest
from starlette.testclient import TestClient
from support_cli import loaded_path
from support_header import I_WILL, WHEN, open_header
from support_readiness_and_acknowledge import AGENT, CLI, acknowledge, agent_done, open_ready
from support_record_and_patch import CLOCK_MON, ORIGIN, bad, counts, good, new_key, open_loaded, stored

from conftest import ROOT, mod

DEVICE_RULE = "this_device_cannot_open_this_grid"
DOOR_RULE = "a_write_names_its_door"
PHONE4, PHONE6, STRANGER = (
    "100.64.0.9",
    "fd7a:115c:a1e0::10",
    "192.0.2.99",
)  # the scan allows only this one 100.x address
GATE = {"person_devices": (PHONE4, PHONE6), "local_peers": ("testclient",)}


# ---------------------------------------------------------------- helpers
@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def gated(client, store):
    """The service with the gate on; the TestClient is this machine (peer `testclient`)."""
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON, **GATE)


def shape(store):
    """Nodes, links, events and Meta.seq: taken before and after, so a request that wrote anything is visible."""
    nodes = store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"]
    links = store.query("MATCH (:Node)-[r]->(:Node) RETURN count(r) AS n")[0]["n"]
    return nodes, links, counts(store)


def send(c, method, path, xff=None, headers=None):
    sent = dict(headers or {})
    if xff is not None:
        sent["X-Forwarded-For"] = xff
    if method == "POST":
        sent.setdefault("Origin", ORIGIN)
        body = {"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()}
        return c.post(path, json=body, headers=sent)
    return c.get(path, headers=sent)


def rule_of(response):
    try:
        return response.json()["error"]["rule"]
    except (ValueError, KeyError, TypeError):
        return None  # HTML or JavaScript, or a success


# ---------------------------------------------------------------- the gate: who is admitted
@pytest.mark.parametrize(
    "xff",
    [None, PHONE4, PHONE6, "FD7A:115C:A1E0:0:0:0:0:10", f"{STRANGER}, {PHONE4}", f" {STRANGER} ,  {PHONE4} "],
    ids=["this-machine", "phone-v4", "phone-v6", "phone-v6-upper-expanded", "last-entry-wins", "entries-are-stripped"],
)
def test_a_listed_device_or_this_machine_reads_the_day(gated, xff):  # the must-allow twin of the refusals below
    r = send(gated, "GET", "/api/day", xff)
    assert r.status_code == 200 and r.json()["ok"] is True, (r.status_code, r.text)


ROUTES = [
    ("GET", "/"), ("GET", "/api/day"), ("GET", "/static/page.js"), ("GET", "/api/caller"), ("GET", "/api/grid"),
    ("GET", "/api/node/g-a"), ("GET", "/api/agent_work"), ("GET", "/api/reflections"), ("GET", "/no/such/route"),
    ("POST", "/api/ops/record_event"), ("POST", "/api/ops/no_such_operation"),
]  # fmt: skip


@pytest.mark.parametrize(
    "xff", [STRANGER, f"{PHONE4}, {STRANGER}", "fd7a:115c:a1e0::99", "not-an-ip"],
    ids=["stranger", "listed-device-is-not-the-last-entry", "stranger-v6", "not-an-address"],
)  # fmt: skip
@pytest.mark.parametrize("method,path", ROUTES, ids=[f"{m} {p}" for m, p in ROUTES])
def test_any_other_device_is_refused_on_every_path_and_writes_nothing(gated, store, method, path, xff):
    before = shape(store)
    r = send(gated, method, path, xff)
    err = bad(r, 403, DEVICE_RULE, field="device")
    assert err["code"] == "refused", err
    assert xff.split(",")[-1].strip() in err["message"], err  # the message names the device's address
    assert shape(store) == before
    # the must-allow twin: the same request from a listed device is not this refusal (a route may still answer 404 or 422)
    assert rule_of(send(gated, method, path, PHONE4)) != DEVICE_RULE


def test_a_bare_write_from_another_device_is_the_device_refusal_first(gated, store):  # derived: the gate comes first
    before = shape(store)
    r = gated.post("/api/ops/record_event", json={}, headers={"X-Forwarded-For": STRANGER})
    bad(r, 403, DEVICE_RULE, field="device")
    assert shape(store) == before


def test_the_host_is_checked_before_the_device(
    gated,
):  # derived from the builder's note: the gate sits inside ServedHosts
    r = gated.get("/api/day", headers={"Host": "rebind.evil.example", "X-Forwarded-For": STRANGER})
    bad(r, 421, "this_host_is_not_served")
    assert (
        gated.get("/api/day", headers={"X-Forwarded-For": PHONE4}).status_code == 200
    )  # twin: served host, listed device


def test_a_forwarded_loopback_address_is_not_this_machine(
    gated, store
):  # derived: "this machine" means not through a proxy
    before = shape(store)
    bad(send(gated, "GET", "/api/day", "127.0.0.1"), 403, DEVICE_RULE, field="device")
    assert shape(store) == before
    assert send(gated, "GET", "/api/day", None).status_code == 200  # twin: the same machine, not through a proxy


def test_a_peer_that_is_not_local_is_checked_too_and_cannot_claim_a_device(client, store):
    c = client(
        store, allowed_origins=[ORIGIN], clock=CLOCK_MON, person_devices=(PHONE4, PHONE6), local_peers=("127.0.0.1",)
    )
    err = bad(c.get("/api/day"), 403, DEVICE_RULE, field="device")  # the peer is `testclient`: not local, not listed
    assert "testclient" in err["message"], err
    # a header can only lower trust: a direct peer that is not local cannot name itself his phone
    bad(c.get("/api/day", headers={"X-Forwarded-For": PHONE4}), 403, DEVICE_RULE, field="device")
    here = client(
        store, allowed_origins=[ORIGIN], clock=CLOCK_MON, person_devices=(PHONE4, PHONE6), local_peers=("testclient",)
    )
    assert (
        here.get("/api/day", headers={"X-Forwarded-For": PHONE4}).status_code == 200
    )  # twin: the same header from a local peer


def test_an_empty_device_list_admits_this_machine_only(client, store):  # derived: `serve` with no --person-device
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON, person_devices=(), local_peers=("testclient",))
    assert c.get("/api/day").status_code == 200
    bad(c.get("/api/day", headers={"X-Forwarded-For": PHONE4}), 403, DEVICE_RULE, field="device")


def test_without_a_device_list_there_is_no_gate(client, store):  # guard today: the gate off is today's behaviour
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    for xff in (None, STRANGER, "not-an-ip"):
        assert send(c, "GET", "/api/day", xff).status_code == 200, xff
        assert send(c, "GET", "/", xff).status_code == 200, xff


# ---------------------------------------------------------------- GET /api/caller
def test_the_caller_read_names_the_device_and_the_person(gated):
    r = gated.get("/api/caller", headers={"X-Forwarded-For": PHONE4})
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "device": PHONE4, "through_proxy": True, "actor": "person", "via": "web"}


def test_the_caller_read_names_an_agent_by_its_header(gated):
    r = gated.get("/api/caller", headers={"X-Forwarded-For": PHONE4, **AGENT})
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["actor"], body["via"], body["device"], body["through_proxy"]) == ("agent:helper", "cli", PHONE4, True)


def test_the_caller_read_on_this_machine_is_not_through_a_proxy(gated):
    body = gated.get("/api/caller").json()
    assert (body["device"], body["through_proxy"]) == ("testclient", False)
    assert (body["actor"], body["via"]) == ("person", "web")
    via_cli = gated.get("/api/caller", headers=CLI).json()
    assert (via_cli["actor"], via_cli["via"]) == ("person", "cli")


def test_the_forwarded_address_counts_only_from_a_local_peer(client, store):
    default_peers = client(
        store, allowed_origins=[ORIGIN], clock=CLOCK_MON
    )  # local_peers default: `testclient` is not local
    body = default_peers.get("/api/caller", headers={"X-Forwarded-For": STRANGER}).json()
    assert (body["device"], body["through_proxy"]) == ("testclient", False)
    local = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON, local_peers=("testclient",))
    body = local.get("/api/caller", headers={"X-Forwarded-For": f"{PHONE6}, {STRANGER}"}).json()
    assert (body["device"], body["through_proxy"]) == (STRANGER, True)  # gate off: the caller is still worked out


# ---------------------------------------------------------------- a write names its door
@pytest.fixture(params=[False, True], ids=["gate-off", "gate-on"])
def door(request, client, store):
    kw = GATE if request.param else {}
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON, **kw)


def record(c, headers, k=None):
    return c.post(
        "/api/ops/record_event",
        json={"kind": "done", "node_id": "h-daily", "idempotency_key": k or new_key()},
        headers=headers,
    )


def test_a_write_that_names_no_door_is_refused_and_writes_nothing(door, store):
    before = shape(store)
    bad(record(door, {}), 403, DOOR_RULE)
    assert shape(store) == before
    # the twin: the same body with a door named goes through
    good(record(door, {"Origin": ORIGIN}))
    assert shape(store)[2][0] == before[2][0] + 1


@pytest.mark.parametrize(
    "headers,actor,via",
    [({"Origin": ORIGIN}, "person", "web"), (CLI, "person", "cli"), (AGENT, "agent:helper", "cli")],
    ids=["the-app", "the-command-line", "an-agent"],
)
def test_each_named_door_is_allowed_and_recorded_as_itself(door, store, headers, actor, via):
    body = good(record(door, headers))
    row = stored(store, body["events"][0]["id"])
    assert (row["actor"], row["via"]) == (actor, via)


def test_the_refusal_comes_before_the_body_is_read(
    door, store
):  # an unknown operation and a broken body are not looked at
    before = shape(store)
    bad(door.post("/api/ops/no_such_operation", json={}), 403, DOOR_RULE)
    bad(door.post("/api/ops/record_event", content=b"this is not json"), 403, DOOR_RULE)
    assert shape(store) == before
    bad(
        door.post("/api/ops/no_such_operation", json={}, headers=CLI), 404, "no_such_operation"
    )  # twin: a named door is read


def test_every_operation_refuses_a_bare_write(door, store):
    names = sorted(mod("web.app").OPERATIONS)
    assert len(names) >= 8, names  # guard: the table is not empty
    before = shape(store)
    for name in names:
        bad(door.post(f"/api/ops/{name}", json={}), 403, DOOR_RULE)
    assert shape(store) == before
    for name in names:  # twin: with a door named the same bodies are read (and refused for their own content)
        assert rule_of(door.post(f"/api/ops/{name}", json={}, headers=CLI)) != DOOR_RULE, name


def test_reads_need_no_door_header(door):  # the must-allow twin: only a write names its door
    for path in ("/", "/api/day", "/api/grid", "/api/agent_work", "/static/js/main.js"):
        assert door.get(path).status_code == 200, path


def test_a_foreign_origin_is_still_refused_for_its_own_reason(door, store):  # guard today: the old rule keeps its words
    before = shape(store)
    bad(record(door, {"Origin": "http://evil.test"}), 403, "a_write_must_come_from_this_app")
    assert shape(store) == before


# ---------------------------------------------------------------- a bare request can no longer acknowledge at all
@pytest.fixture
def ready_store(tmp_path):
    s = open_ready(tmp_path / "ready")
    yield s
    s.close()


def test_a_bare_request_cannot_acknowledge_and_the_command_line_still_cannot(client, ready_store):
    c = client(ready_store, allowed_origins=[ORIGIN], clock=CLOCK_MON, **GATE)
    done_id = good(agent_done(c, "s-ag"))["events"][0]["id"]
    before = shape(ready_store)
    bad(acknowledge(c, done_id, origin=None), 403, DOOR_RULE)  # a bare request: no door named
    bad(acknowledge(c, done_id, headers=CLI, origin=None), 409, "acknowledging_happens_in_the_app")
    assert shape(ready_store) == before
    good(acknowledge(c, done_id))  # the twin: the app acknowledges
    assert shape(ready_store)[2][0] == before[2][0] + 1


# ---------------------------------------------------------------- obstacle plans stay with the person in the app (finding 2)
@pytest.fixture
def header_store(tmp_path):
    s = open_header(tmp_path / "h")
    yield s
    s.close()


@pytest.fixture
def hdoor(client, header_store):
    return client(header_store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


@pytest.mark.parametrize("who", [AGENT, CLI], ids=["agent", "command-line"])
def test_an_agent_or_the_command_line_reading_the_centre_node_gets_no_obstacle_plans(hdoor, who):
    # BEYOND the 3a brief (the plan does not pin who the caller is on /api/node). Found while reading the code: today
    # `GET /api/node/g-centre` returns the centre's stored `obstacles_json` to any caller, because `read_node` takes no caller.
    # Architecture 9.3 and B3 say obstacle plans are web only. The lead may move this test to step 5c.
    r = hdoor.get("/api/node/g-centre", headers=who)
    assert r.status_code == 200, r.text
    assert WHEN not in r.text and I_WILL not in r.text, r.text
    # the twin: the person in the app still reads them from the same route
    mine = hdoor.get("/api/node/g-centre", headers={"Origin": ORIGIN})
    assert mine.status_code == 200 and WHEN in mine.text and I_WILL in mine.text, mine.text


@pytest.mark.parametrize("path", ["/api/grid", "/api/grid/g-centre", "/api/agent_work"])
@pytest.mark.parametrize("who", [AGENT, CLI], ids=["agent", "command-line"])
def test_the_other_reads_never_carry_the_obstacle_plans(
    hdoor, path, who
):  # guard today: these routes do not carry them
    r = hdoor.get(path, headers=who)
    assert r.status_code == 200, (path, r.status_code, r.text)
    assert WHEN not in r.text and I_WILL not in r.text, path


# ---------------------------------------------------------------- serving: the gate is on in the real service
class Run:
    """uvicorn.run faked: the keywords it got, and what the app it was handed answers while the store is still open."""

    PROBES = {
        # name: (peer, X-Forwarded-For)
        "direct-stranger": ("testclient", None),
        "this-machine-v4": ("127.0.0.1", None),
        "this-machine-v6": ("::1", None),
        "phone-v4": ("127.0.0.1", PHONE4),
        "phone-v6": ("127.0.0.1", PHONE6),
        "other-device": ("127.0.0.1", STRANGER),
        "spoof-from-a-direct-peer": ("198.51.100.77", PHONE4),
    }

    def __init__(self):
        self.calls, self.answers = [], {}

    def __call__(self, *args, **kw):
        self.calls.append(kw)
        for name, (peer, xff) in self.PROBES.items():
            with TestClient(args[0], base_url="http://127.0.0.1", client=(peer, 50000)) as c:
                r = c.get("/api/day", headers={"X-Forwarded-For": xff} if xff else {})
                self.answers[name] = (r.status_code, rule_of(r))


@pytest.fixture
def run(monkeypatch):
    out = Run()
    monkeypatch.setattr(mod("web.app").uvicorn, "run", out)
    return out


def serve(*argv):
    return mod("cli").main(["serve", *map(str, argv)])


def test_serve_turns_the_proxy_headers_off_and_the_gate_on(run, tmp_path):
    assert serve("--store", loaded_path(tmp_path), "--person-device", PHONE4, "--person-device", PHONE6) == 0
    (kw,) = run.calls
    assert kw["proxy_headers"] is False
    assert kw["host"] == "127.0.0.1"  # the default host is still loopback
    assert run.answers == {
        "direct-stranger": (403, DEVICE_RULE),  # peer `testclient`: not this machine, not listed
        "this-machine-v4": (200, None),
        "this-machine-v6": (200, None),
        "phone-v4": (200, None),
        "phone-v6": (200, None),
        "other-device": (403, DEVICE_RULE),
        "spoof-from-a-direct-peer": (403, DEVICE_RULE),
    }


def test_serve_with_no_person_device_still_has_the_gate_on(
    run, tmp_path
):  # derived: serve builds the gate with a tuple
    assert serve("--store", loaded_path(tmp_path)) == 0
    assert run.calls[0]["proxy_headers"] is False
    assert run.answers["direct-stranger"] == (403, DEVICE_RULE)
    assert run.answers["this-machine-v4"] == (200, None)
    assert run.answers["phone-v4"] == (403, DEVICE_RULE)  # nobody is listed


def test_the_function_takes_person_devices_and_gates_with_them(run, tmp_path):
    mod("web.app").serve(str(loaded_path(tmp_path)), "127.0.0.1", 9125, "Direct", [], [], person_devices=(PHONE4,))
    assert run.calls[0]["proxy_headers"] is False
    assert run.answers["phone-v4"] == (200, None)
    assert run.answers["phone-v6"] == (403, DEVICE_RULE)  # only the listed device


@pytest.mark.parametrize("value", ["not-an-ip", "192.0.2", "192.0.2.10/32", "tailnet-phone", ""])
def test_a_person_device_that_is_not_an_ip_address_exits_2_and_serves_nothing(run, tmp_path, capsys, value):
    path = loaded_path(tmp_path)
    capsys.readouterr()
    assert serve("--store", path, "--person-device", value) == 2
    seen = capsys.readouterr()
    assert "a_person_device_is_an_ip_address" in seen.err + seen.out
    assert run.calls == []
    # one bad value among good ones is still refused
    assert serve("--store", path, "--person-device", PHONE4, "--person-device", value) == 2
    assert run.calls == []
    assert (
        serve("--store", path, "--person-device", PHONE4, "--person-device", PHONE6) == 0
    )  # the twin: addresses are served
    mod("store").open_store(
        str(path)
    ).close()  # derived: a refused start leaves the store free (would raise StoreLocked)


def test_the_function_refuses_a_bad_device_with_its_rule(
    run, tmp_path
):  # derived: the cli reports the function's refusal
    with pytest.raises(mod("ops").Invalid) as caught:
        mod("web.app").serve(str(loaded_path(tmp_path)), "127.0.0.1", 9126, "Direct", [], [], person_devices=("nope",))
    assert caught.value.rule == "a_person_device_is_an_ip_address"
    assert run.calls == []


def test_the_readme_names_the_flags_of_the_slice():
    text = (ROOT / "README.md").read_text()
    assert "--person-device" in text and "--as-person" in text
