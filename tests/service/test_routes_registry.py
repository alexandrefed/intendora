"""Slice r-split: one file per route, one door for every route. Written by the tester; the builder never edits tests/.

Pins acceptance check 8 (a Host the service does not serve gets 421) and the rule ids `a_route_is_declared_once` and
`an_operation_is_declared_once` of the plan's section 3; the plan's own text of r-split carries the rest ("derived" below marks
the tester's reading where the brief is silent). Names the builder must implement:

    intendora/web/routes/__init__.py        the loader: every module of the package whose name does not start with `_`, in file-name
                                            order, gathers its `ROUTES`, `OPERATIONS`, `START_CHECKS`
    intendora/web/routes/health.py   GET /api/health -> {ok, store, rehearsal, seq, setup_complete}
    create_app(..., routes_package="intendora.web.routes", page_modules_dir=None)
    a duplicate (method + path, or an operation name) raises a refusal whose rule is `a_route_is_declared_once` or
        `an_operation_is_declared_once` and whose message names BOTH declarers (a module's file name stem, or the word `app`
        for web/app.py); it may be raised while the package is imported or by create_app
    ops/result.py: STATUS_FOR_RULE["this_host_is_not_served"] == 421
    WriteDoor, an ASGI middleware inside CallerGate: every request that is not GET, HEAD or OPTIONS, on every path but the eight
        connector paths, answers 403 `a_write_names_its_door` without a door header, 403 `a_write_must_come_from_this_app`
        for an Origin that is not served; every request has `scope["state"]["caller"] == {"actor", "via"}` or answers
        who_did_it's refusal (422)
    serve(): prints `Intendora serves the store <absolute path>` to stderr before uvicorn.run, runs every START_CHECKS function,
        and a problem line stops it with Invalid("a_start_check_failed", lines): `intendora serve` exits 2, nothing listening

How the tests reach a package they may not write into: `route_app` (support_routes_registry.py) copies src/intendora/web/routes into a
temporary folder under another package name and adds throwaway modules there, as q-split's tests do for queries. `intendora serve`
builds its app with the default package, so the serve tests add a throwaway module through the real package's `__path__` (a
temporary folder, removed at the end), which every loader that walks `pkgutil.iter_modules(package.__path__)` sees.
"""

import importlib
import sys

import pytest
from support_cli import loaded_path
from support_record_and_patch import CLOCK_MON, ORIGIN, bad, open_loaded
from support_routes_registry import calls, refusal_text, route_app_factory, route_module

from conftest import mod

DOOR = "a_write_names_its_door"
FOREIGN = "a_write_must_come_from_this_app"
DEVICE = "this_device_cannot_open_this_grid"
PHONE4, STRANGER = "100.64.0.9", "192.0.2.99"
GATE = {"person_devices": (PHONE4,), "local_peers": ("testclient",)}
CONNECTOR_PATHS = [
    "/mcp",
    "/.well-known/oauth-authorization-server",
    "/.well-known/oauth-protected-resource/mcp",
    "/authorize",
    "/token",
    "/register",
    "/consent",
    "/auth/callback",
]
ECHO_FILES = {"echo_rsplit.py": route_module("/api/test/echo", methods=("GET", "POST", "PUT", "DELETE"))}


@pytest.fixture
def route_app(tmp_path, client):
    yield from route_app_factory(tmp_path, client)


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def echo(route_app, store):
    """A service over a copy of the routes package with one throwaway module, the device gate on, ORIGIN served."""
    c, name = route_app(store, ECHO_FILES, allowed_origins=[ORIGIN], clock=CLOCK_MON, **GATE)
    return c, name


def refused_at_build(make):
    """The refusal a build raises, as text (it may come from the package import or from create_app)."""
    with pytest.raises(Exception) as caught:
        make()
    return refusal_text(caught.value)


# ---------------------------------------------------------------- the door, for a route in a NEW module
def test_a_write_with_no_door_header_is_refused_and_the_route_never_runs(echo):
    c, name = echo
    before = calls(name)
    bad(c.post("/api/test/echo", json={}), 403, DOOR)
    assert calls(name) == before == 0
    # must-allow twin: the same write with the served Origin reaches the route
    assert c.post("/api/test/echo", json={}, headers={"Origin": ORIGIN}).status_code == 200
    assert calls(name) == 1


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_every_write_method_needs_a_door_not_only_post(
    echo, method
):  # derived: "every request whose method is not GET, HEAD or OPTIONS"
    c, name = echo
    bad(c.request(method, "/api/test/echo"), 403, DOOR)
    assert calls(name) == 0
    assert c.request(method, "/api/test/echo", headers={"Origin": ORIGIN}).status_code == 200
    assert calls(name) == 1


def test_a_read_needs_no_door_header_and_sees_the_caller_too(echo):
    c, name = echo
    r = c.get("/api/test/echo")
    assert r.status_code == 200 and r.json() == {"actor": "person", "via": "web"}, r.text
    assert c.head("/api/test/echo").status_code == 200
    r = c.get("/api/test/echo", headers={"Intendora-Agent": "helper"})
    assert r.status_code == 200 and r.json() == {"actor": "agent:helper", "via": "cli"}, r.text
    assert calls(name) == 3


def test_a_read_that_claims_both_a_page_and_an_agent_is_refused_by_the_caller_check(
    echo,
):  # derived: "for every request"
    c, name = echo
    r = c.get("/api/test/echo", headers={"Origin": ORIGIN, "Intendora-Agent": "helper"})
    bad(r, 422, "a_browser_cannot_claim_the_command_line")
    assert calls(name) == 0


@pytest.mark.parametrize(
    "headers,caller",
    [
        ({"Origin": ORIGIN}, {"actor": "person", "via": "web"}),
        ({"Intendora-Client": "cli"}, {"actor": "person", "via": "cli"}),
        ({"Intendora-Agent": "helper"}, {"actor": "agent:helper", "via": "cli"}),
        ({"Intendora-Agent": "claude-code-2"}, {"actor": "agent:claude-code-2", "via": "cli"}),
    ],
    ids=["page", "command-line", "agent", "agent-with-dashes"],
)
def test_the_route_reads_the_caller_the_door_worked_out(echo, headers, caller):
    c, name = echo
    r = c.post("/api/test/echo", json={}, headers=headers)
    assert r.status_code == 200 and r.json() == caller, r.text
    assert calls(name) == 1


def test_a_body_cannot_name_the_caller(echo):  # derived: AD-7, the door sets actor and via, never a request body
    c, _name = echo
    r = c.post("/api/test/echo", json={"actor": "agent:forged", "via": "mcp"}, headers={"Origin": ORIGIN})
    assert r.json() == {"actor": "person", "via": "web"}, r.text


def test_a_foreign_origin_is_refused_and_the_route_never_runs(echo):
    c, name = echo
    bad(c.post("/api/test/echo", json={}, headers={"Origin": "http://evil.example"}), 403, FOREIGN)
    bad(
        c.post("/api/test/echo", json={}, headers={"Origin": "http://evil.example", "Intendora-Agent": "helper"}),
        403,
        FOREIGN,
    )  # a foreign Origin is refused whatever else it carries
    assert calls(name) == 0
    assert c.post("/api/test/echo", json={}, headers={"Origin": ORIGIN}).status_code == 200  # twin


def test_a_page_cannot_claim_to_be_the_command_line_or_an_agent(echo):
    c, name = echo
    bad(
        c.post("/api/test/echo", json={}, headers={"Origin": ORIGIN, "Intendora-Agent": "helper"}),
        422,
        "a_browser_cannot_claim_the_command_line",
    )
    bad(
        c.post("/api/test/echo", json={}, headers={"Origin": ORIGIN, "Intendora-Client": "cli"}),
        422,
        "a_browser_cannot_claim_the_command_line",
    )
    assert calls(name) == 0
    assert c.post("/api/test/echo", json={}, headers={"Intendora-Agent": "helper"}).status_code == 200  # twin


def test_a_bad_agent_name_is_refused_by_the_door_not_by_the_route(echo):  # derived
    c, name = echo
    bad(
        c.post("/api/test/echo", json={}, headers={"Intendora-Agent": "Not Allowed"}),
        422,
        "an_agent_name_is_lowercase_letters_digits_and_dashes",
    )
    assert calls(name) == 0


def test_another_device_is_refused_before_the_route_and_a_listed_one_is_not(echo):
    c, name = echo
    for headers in ({"Origin": ORIGIN, "X-Forwarded-For": STRANGER}, {"X-Forwarded-For": STRANGER}):
        bad(c.post("/api/test/echo", json={}, headers=headers), 403, DEVICE, field="device")
    bad(c.get("/api/test/echo", headers={"X-Forwarded-For": STRANGER}), 403, DEVICE, field="device")
    assert calls(name) == 0
    r = c.post("/api/test/echo", json={}, headers={"Origin": ORIGIN, "X-Forwarded-For": PHONE4})
    assert r.status_code == 200 and r.json() == {"actor": "person", "via": "web"}, r.text
    assert calls(name) == 1


def test_a_host_that_is_not_served_never_reaches_the_new_route(echo):
    c, name = echo
    r = c.post("/api/test/echo", json={}, headers={"Origin": ORIGIN, "Host": "rebind.evil.example"})
    bad(r, 421, "this_host_is_not_served")
    assert calls(name) == 0
    assert c.post("/api/test/echo", json={}, headers={"Origin": ORIGIN}).status_code == 200  # twin


def test_a_write_to_an_unknown_path_is_still_refused_for_want_of_a_door(
    echo,
):  # derived: "on every path except the eight"
    c, _name = echo
    bad(c.post("/no/such/route", json={}), 403, DOOR)
    r = c.post("/no/such/route", json={}, headers={"Origin": ORIGIN})
    bad(r, 404, "no_such_route")  # twin: with a door it is the ordinary 404


@pytest.mark.parametrize("path", CONNECTOR_PATHS)
def test_the_eight_connector_paths_are_not_asked_for_a_door_header(echo, path):
    c, _name = echo
    r = c.post(path, json={})
    assert not (r.status_code == 403 and r.json().get("error", {}).get("rule") == DOOR), (path, r.text)


def test_the_connector_exemption_is_exactly_those_eight_paths(echo):  # the must-refuse beside the eight above
    c, _name = echo
    for path in ("/mcp/extra", "/api/mcp", "/token/x", "/authorize2", "/api/ops/token"):
        bad(c.post(path, json={}), 403, DOOR)


# ---------------------------------------------------------------- the door that was already there is unchanged
def test_the_operations_that_exist_still_need_a_door_and_still_work_with_one(client, store):  # GUARD
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    bad(c.post("/api/ops/record_event", json={}), 403, DOOR)
    r = c.post("/api/ops/record_event", json={"kind": "done"}, headers={"Origin": ORIGIN})
    assert r.status_code != 403, r.text  # a 422 for the missing fields is the operation's own answer


def test_the_existing_reads_are_still_reads(client, store):  # GUARD
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    for path in ("/api/day", "/api/grid", "/api/caller", "/api/agent_work", "/api/export"):
        assert c.get(path).status_code == 200, path


# ---------------------------------------------------------------- the host check answers 421
@pytest.mark.parametrize(
    "path", ["/", "/api/day", "/api/health", "/api/caller", "/static/js/main.js", "/page-modules.js"]
)
def test_a_host_that_is_not_served_gets_421_and_localhost_gets_200(client, store, path):  # check 8, second half
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    err = bad(c.get(path, headers={"Host": "rebind.evil.example"}), 421, "this_host_is_not_served")
    assert err["code"] == "invalid" and err["field"] == "Host", err
    assert c.get(path, headers={"Host": "localhost"}).status_code == 200, path  # must-allow twin


def test_a_write_to_a_host_that_is_not_served_is_421_before_the_door(client, store):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    bad(
        c.post("/api/ops/record_event", json={}, headers={"Host": "rebind.evil.example"}),
        421,
        "this_host_is_not_served",
    )


# ---------------------------------------------------------------- the registry: duplicates are refused, naming both
def test_a_route_the_app_already_has_is_refused_naming_app_and_the_module(route_app, store):
    text = refused_at_build(lambda: route_app(store, {"zz_dup_rsplit.py": route_module("/api/day", methods=("GET",))}))
    assert "a_route_is_declared_once" in text, text
    assert "zz_dup_rsplit" in text and "app" in text.replace("a_route_is_declared_once", ""), text


def test_the_same_path_with_another_method_is_not_a_duplicate(route_app, store):  # derived: the key is method + path
    c, name = route_app(
        store, {"zz_post_day_rsplit.py": route_module("/api/day", methods=("POST",))}, allowed_origins=[ORIGIN]
    )
    assert c.get("/api/day").status_code == 200  # the app's own GET still answers
    r = c.post("/api/day", json={}, headers={"Origin": ORIGIN})
    assert r.status_code == 200 and calls(name, "zz_post_day_rsplit") == 1, r.text  # and the module's POST is served


def test_two_modules_declaring_one_new_path_are_refused_naming_both(route_app, store):
    files = {
        "aa_one_rsplit.py": route_module("/api/test/same", methods=("GET",)),
        "bb_two_rsplit.py": route_module("/api/test/same", methods=("GET",)),
    }
    text = refused_at_build(lambda: route_app(store, files))
    assert "a_route_is_declared_once" in text and "aa_one_rsplit" in text and "bb_two_rsplit" in text, text


def test_two_modules_with_different_paths_both_load_and_both_answer(route_app, store):  # the twin of the two refusals
    files = {
        "aa_one_rsplit.py": route_module("/api/test/one", methods=("GET",)),
        "bb_two_rsplit.py": route_module("/api/test/two", methods=("GET",)),
    }
    c, name = route_app(store, files)
    assert c.get("/api/test/one").status_code == 200 and c.get("/api/test/two").status_code == 200
    assert calls(name, "aa_one_rsplit") == 1 and calls(name, "bb_two_rsplit") == 1


def test_an_operation_the_app_already_has_is_refused_naming_app_and_the_module(route_app, store):
    files = {"zz_op_rsplit.py": route_module("/api/test/op", operations=("record_event",))}
    text = refused_at_build(lambda: route_app(store, files))
    assert "an_operation_is_declared_once" in text, text
    assert "zz_op_rsplit" in text and "record_event" in text, text


def test_two_modules_declaring_one_new_operation_are_refused_naming_both(route_app, store):
    files = {
        "aa_one_rsplit.py": route_module("/api/test/one", operations=("echo_op",)),
        "bb_two_rsplit.py": route_module("/api/test/two", operations=("echo_op",)),
    }
    text = refused_at_build(lambda: route_app(store, files))
    assert "an_operation_is_declared_once" in text and "aa_one_rsplit" in text and "bb_two_rsplit" in text, text


def test_a_new_operation_is_served_at_the_ops_path_and_passes_the_door(route_app, store):
    files = {"zz_op_rsplit.py": route_module("/api/test/op", operations=("echo_op",))}
    c, name = route_app(store, files, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    bad(c.post("/api/ops/echo_op", json={}), 403, DOOR)
    assert calls(name, "zz_op_rsplit") == 0
    r = c.post("/api/ops/echo_op", json={}, headers={"Origin": ORIGIN})
    assert r.status_code == 200 and r.json() == {"ok": True, "result": {"actor": "person", "via": "web"}}, r.text
    r = c.post("/api/ops/echo_op", json={}, headers={"Intendora-Agent": "helper"})
    assert r.json()["result"] == {"actor": "agent:helper", "via": "cli"}, r.text
    assert calls(name, "zz_op_rsplit") == 2
    assert (
        c.post("/api/ops/record_event", json={"kind": "done"}, headers={"Origin": ORIGIN}).status_code != 404
    )  # the old ones stay


def test_a_module_whose_name_starts_with_an_underscore_is_not_loaded(route_app, store):
    files = {
        "_hidden.py": route_module("/api/day", methods=("GET",)),  # would be a duplicate if it were loaded
        "zz_open_rsplit.py": route_module("/api/test/open", methods=("GET",)),
    }
    c, name = route_app(store, files)
    assert c.get("/api/test/open").status_code == 200  # twin: the visible one is loaded
    assert c.get("/api/day").status_code == 200
    assert f"{name}._hidden" not in sys.modules


def test_the_modules_are_loaded_in_file_name_order(route_app, store):  # derived: "in file-name order"
    files = {"zz_last_rsplit.py": route_module("/api/test/a"), "aa_first_rsplit.py": route_module("/api/test/b")}
    c, name = route_app(store, files)
    assert c.get("/api/test/a").status_code == 200 and c.get("/api/test/b").status_code == 200
    assert list(sys.modules).index(f"{name}.aa_first_rsplit") < list(sys.modules).index(f"{name}.zz_last_rsplit")


def test_the_real_package_has_the_health_module_and_the_loader():  # GUARD for the files (3) names
    pkg = importlib.import_module("intendora.web.routes")
    assert importlib.import_module("intendora.web.routes.health") is not None
    assert pkg.__file__.endswith("__init__.py")


# ---------------------------------------------------------------- GET /api/health
def health_of(client, tmp_path, name, loaded=True):
    s = mod("store").open_store(str(tmp_path / name))
    if loaded:
        mod("loader").load_grid(s, __import__("conftest").day_grid())
    else:
        mod("schema").ensure(s)
    return s, client(s, clock=CLOCK_MON, allowed_origins=[ORIGIN])


@pytest.mark.parametrize(
    "folder,rehearsal",
    [("store", False), ("store-rehearsal", True), ("store-rehearsal-2", True), ("old-store-rehearsal", False)],
)
def test_health_says_which_store_is_served_and_whether_it_is_the_rehearsal(client, tmp_path, folder, rehearsal):
    s, c = health_of(client, tmp_path, folder)
    try:
        r = c.get("/api/health")
        assert r.status_code == 200, r.text
        body = r.json()
        assert set(body) == {"ok", "store", "rehearsal", "seq", "setup_complete"}, body
        assert body["ok"] is True and body["store"] == folder and body["rehearsal"] is rehearsal, body
        assert body["seq"] == s.query(mod("queries").GET_SEQ)[0]["seq"] and isinstance(body["seq"], int), body
        assert isinstance(body["setup_complete"], bool), body
    finally:
        s.close()


def test_health_on_an_empty_store_is_an_answer_not_an_error(client, tmp_path):  # derived: the 3f empty store
    s, c = health_of(client, tmp_path, "store", loaded=False)
    try:
        body = c.get("/api/health").json()
        assert body["ok"] is True and body["store"] == "store" and body["setup_complete"] is False, body
    finally:
        s.close()


def test_health_is_behind_the_device_gate_and_is_a_read(client, tmp_path):
    s, c = health_of(client, tmp_path, "store")
    try:
        gated = client(s, clock=CLOCK_MON, **GATE)
        bad(gated.get("/api/health", headers={"X-Forwarded-For": STRANGER}), 403, DEVICE, field="device")
        assert gated.get("/api/health", headers={"X-Forwarded-For": PHONE4}).status_code == 200  # twin
        bad(c.post("/api/health", json={}, headers={"Origin": ORIGIN}), 405, "that_method_is_not_allowed_here")
    finally:
        s.close()


# ---------------------------------------------------------------- serve: the start line and the start checks
@pytest.fixture
def extra_route_module(tmp_path):
    """Add a throwaway module to the REAL routes package through its `__path__` (a temporary folder); removed afterwards."""
    pkg = importlib.import_module("intendora.web.routes")
    folder = tmp_path / "extra_routes"
    folder.mkdir()
    added = []

    def add(fname, text):
        (folder / fname).write_text(text, encoding="utf-8")
        if str(folder) not in pkg.__path__:
            pkg.__path__.append(str(folder))
        added.append(f"intendora.web.routes.{fname[:-3]}")
        importlib.invalidate_caches()

    yield add
    if str(folder) in pkg.__path__:
        pkg.__path__.remove(str(folder))
    for key in added:
        sys.modules.pop(key, None)
    importlib.invalidate_caches()


@pytest.fixture
def fake_run(monkeypatch, capsys):
    seen = {"runs": 0, "stderr_at_run": None}

    def run(app, **_kw):  # noqa: ARG001
        seen["runs"] += 1
        seen["stderr_at_run"] = capsys.readouterr().err

    monkeypatch.setattr(mod("web.app").uvicorn, "run", run)
    return seen


def serve(path, *argv):
    return mod("cli").main(["serve", "--store", str(path), *map(str, argv)])


def test_a_start_check_that_names_a_problem_stops_serve_with_exit_2_and_nothing_listens(
    tmp_path, extra_route_module, fake_run, capsys
):
    extra_route_module("zz_check_rsplit.py", 'START_CHECKS = [lambda: ["test-check: refused"]]\n')
    assert serve(loaded_path(tmp_path)) == 2
    err = capsys.readouterr().err
    assert "test-check" in err and "a_start_check_failed" in err, err
    assert fake_run["runs"] == 0


def test_a_start_check_with_no_problem_lets_serve_listen(tmp_path, extra_route_module, fake_run):  # the twin
    extra_route_module("zz_check_rsplit.py", "START_CHECKS = [lambda: []]\n")
    assert serve(loaded_path(tmp_path)) == 0
    assert fake_run["runs"] == 1


def test_every_start_check_runs_and_any_one_problem_is_enough(tmp_path, extra_route_module, fake_run, capsys):
    extra_route_module("aa_ok_rsplit.py", "START_CHECKS = [lambda: []]\n")
    extra_route_module("zz_bad_rsplit.py", 'START_CHECKS = [lambda: [], lambda: ["second-check: refused"]]\n')
    assert serve(loaded_path(tmp_path)) == 2
    assert "second-check" in capsys.readouterr().err and fake_run["runs"] == 0


def test_serve_says_which_store_it_serves_before_it_listens(tmp_path, fake_run):
    path = loaded_path(tmp_path, "store-rehearsal")
    assert serve(path) == 0
    line = f"Intendora serves the store {path.absolute()}"
    resolved = f"Intendora serves the store {path.resolve()}"
    assert fake_run["runs"] == 1
    assert line in fake_run["stderr_at_run"] or resolved in fake_run["stderr_at_run"], fake_run["stderr_at_run"]
