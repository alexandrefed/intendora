"""Slice 2b: `intendora serve` on Starlette: where it listens, what it refuses, migrations before listening, one real start.
Written by the tester; the builder never edits tests/. Names the tests expect:
    intendora.web.app.serve(store_path, host, port, label, allowed_origins) opens the store (StoreLocked -> the command
        exits 5), runs schema.ensure, then calls `uvicorn.run(app, host=..., port=..., workers=1, ...)` with KEYWORDS for
        host, port and workers (as uvicorn's own signature needs). The module does `import uvicorn` and calls
        `uvicorn.run`, so a test can replace it; the tests set `intendora.web.app.uvicorn.run`.
    `intendora serve --store S [--host H] [--port P] [--label L] [--allow-origin O ...]`: host default 127.0.0.1, port
        default 8771; intendora.cli.main(argv) returns the exit code.
    A host that means every interface (0.0.0.0, ::, and their other spellings) exits 2 and names the rule
        `the_service_never_listens_on_every_interface`, before uvicorn is called.
Derived: after uvicorn.run returns, the store is closed again (the folder can be opened by the next process); a store
made by a newer program is refused (exit 2) and not served.
Not observable in 2b and so not pinned: the default allowed origins (http://127.0.0.1:<port>, http://localhost:<port>)
and each `--allow-origin`, which only a write (slice 2d) checks; here `--allow-origin` is only required to be accepted.
"""

import contextlib
import json
import pathlib
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

from conftest import ROOT, mod

RULE = "the_service_never_listens_on_every_interface"
SUCCESSOR = "m-dinner-party-2"


def one(store, cypher, **params):
    rows = store.query(cypher, params)
    assert len(rows) == 1, rows
    return rows[0]


def version_of(path):
    s = mod("store").open_store(str(path))
    try:
        return one(s, "MATCH (m:Meta {key:'schema'}) RETURN m.version AS v")["v"]
    finally:
        s.close()


def make_store(path, demo, version=None):
    """The demo, loaded; with version=1 made to look like a store written before slice 2a, as in test_migrate."""
    s = mod("store").open_store(str(path))
    try:
        mod("loader").load_grid(s, demo)
        if version is not None:
            s.query("MATCH (m:Meta {key:'schema'}) SET m.version = $v", {"v": version})
        if version == 1:
            s.query("MATCH (n:Node {id:$id}) REMOVE n.placement_reason_source", {"id": SUCCESSOR})
    finally:
        s.close()
    return path


class Spy:
    def __init__(self):
        self.calls = []  # (args, kwargs) of each uvicorn.run call
        self.order = []  # "transaction" (a migration step ran) and "run", in the order they happened
        self.answers = []  # (status of GET /api/grid, text of GET /) asked of the app while the store was still open


@pytest.fixture
def spy(monkeypatch):
    from starlette.testclient import TestClient

    store_mod = mod("store")
    s = Spy()
    _SPY[:] = [s]
    real_tx = store_mod.Store.transaction

    def counting(self, work):
        s.order.append("transaction")
        return real_tx(self, work)

    def fake_run(*args, **kw):
        s.order.append("run")
        s.calls.append((args, kw))
        app = args[0] if args else kw.get("app")
        assert callable(app), "uvicorn.run needs the ASGI app"
        # a host the service always serves, from this machine (slice 3a: the peer is checked)
        with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as c:
            s.answers.append((c.get("/api/grid").status_code, c.get("/").text))

    monkeypatch.setattr(store_mod.Store, "transaction", counting)
    monkeypatch.setattr(mod("web.app").uvicorn, "run", fake_run)
    return s


_SPY = []


def serve(*argv):
    """Run the command. The spy's record starts empty here, so it holds only the service's own calls and not the
    transactions the test's own make_store used to load the demo."""
    for s in _SPY:
        s.order.clear()
    return mod("cli").main(["serve", *map(str, argv)])


def test_the_readme_names_the_new_port_and_no_longer_the_old_one():
    text = (ROOT / "README.md").read_text()
    assert "8771" in text and "8765" not in text


# ---------------------------------------------------------------- where it listens
def test_serve_calls_uvicorn_with_loopback_8771_and_one_worker_by_default(spy, tmp_path, demo):
    s = make_store(tmp_path / "s", demo)
    assert serve("--store", s) == 0
    assert len(spy.calls) == 1
    kw = spy.calls[0][1]
    assert (kw["host"], kw["port"], kw["workers"]) == ("127.0.0.1", 8771, 1)


def test_the_app_it_hands_uvicorn_serves_the_stored_grid_while_the_store_is_open(spy, tmp_path, demo):
    assert serve("--store", make_store(tmp_path / "s", demo)) == 0
    status, html = spy.answers[0]
    assert status == 200 and "<title>Intendora</title>" in html


def test_a_chosen_host_port_and_label_are_passed_through(spy, tmp_path, demo):
    s = make_store(tmp_path / "s", demo)
    assert serve("--store", s, "--host", "100.64.0.9", "--port", "9123", "--label", "Our chart") == 0
    kw = spy.calls[0][1]
    assert (kw["host"], kw["port"], kw["workers"]) == ("100.64.0.9", 9123, 1)  # not bound here: uvicorn is faked
    assert "<title>Our chart</title>" in spy.answers[0][1]


def test_allow_origin_may_be_given_more_than_once(spy, tmp_path, demo):
    s = make_store(tmp_path / "s", demo)
    code = serve("--store", s, "--allow-origin", "https://one.example", "--allow-origin", "https://two.example")
    assert code == 0 and len(spy.calls) == 1


def test_the_function_itself_takes_the_five_values_of_the_contract(spy, tmp_path, demo):
    s = make_store(tmp_path / "s", demo)
    mod("web.app").serve(str(s), "127.0.0.1", 9124, "Direct", ["https://x.example"])
    kw = spy.calls[0][1]
    assert (kw["host"], kw["port"], kw["workers"]) == ("127.0.0.1", 9124, 1)
    assert "<title>Direct</title>" in spy.answers[0][1]


# ---------------------------------------------------------------- every interface is refused
@pytest.mark.parametrize("host", ["0.0.0.0", "::", "0:0:0:0:0:0:0:0"])  # the last: derived, another spelling of ::
def test_a_host_that_means_every_interface_exits_2_naming_the_rule_and_calls_nothing(spy, tmp_path, demo, capsys, host):
    s = make_store(tmp_path / "s", demo)
    assert serve("--store", s, "--host", host) == 2
    out = capsys.readouterr()
    assert RULE in out.err + out.out
    assert spy.calls == []  # uvicorn was never called


@pytest.mark.parametrize("host", ["127.0.0.1", "100.64.0.9", "::1", "localhost"])
def test_the_hosts_that_name_one_interface_are_allowed(spy, tmp_path, demo, host):  # the must-allow twin of the above
    s = make_store(tmp_path / "s", demo)
    assert serve("--store", s, "--host", host) == 0
    assert spy.calls[0][1]["host"] == host


# ---------------------------------------------------------------- a held store, a migration
def test_a_store_held_by_another_open_exits_5_and_calls_nothing(spy, tmp_path, demo, capsys):
    s = make_store(tmp_path / "s", demo)
    holder = mod("store").open_store(str(s))
    try:
        assert serve("--store", s) == 5
        out = capsys.readouterr()
        assert "Stop" in out.err + out.out or "locked" in out.err + out.out
        assert spy.calls == []
    finally:
        holder.close()
    assert serve("--store", s) == 0 and len(spy.calls) == 1  # must-allow: released, it serves


def test_a_version_1_store_is_migrated_before_uvicorn_is_called(spy, tmp_path, demo):
    s = make_store(tmp_path / "s", demo, version=1)
    assert version_of(s) == 1  # the setup really made it old (this reopen is not the serve)
    assert serve("--store", s) == 0
    assert "transaction" in spy.order[: spy.order.index("run")], spy.order  # the migration ran, before listening
    assert spy.answers[0][0] == 200
    assert version_of(s) == mod("model").SCHEMA_VERSION == 2
    reopened = mod("store").open_store(str(s))
    try:
        row = one(reopened, "MATCH (n:Node {id:$id}) RETURN n.placement_reason_source AS s", id=SUCCESSOR)
        assert row["s"] == "person"
    finally:
        reopened.close()


def test_a_store_already_at_the_current_version_runs_no_migration(spy, tmp_path, demo):  # the must-allow twin
    s = make_store(tmp_path / "s", demo)
    assert serve("--store", s) == 0
    assert "transaction" not in spy.order[: spy.order.index("run")], spy.order


def test_a_store_made_by_a_newer_program_is_refused_and_not_served(spy, tmp_path, demo):  # derived
    s = make_store(tmp_path / "s", demo, version=99)
    assert serve("--store", s) == 2
    assert spy.calls == []


def test_the_store_is_released_when_the_service_stops(spy, tmp_path, demo):  # derived  # noqa: ARG001
    s = make_store(tmp_path / "s", demo)
    assert serve("--store", s) == 0
    mod("store").open_store(str(s)).close()  # would raise StoreLocked if serve had left it open


# ---------------------------------------------------------------- one real start
def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def fetch(url):
    """(status, headers, body), or None when nothing answers."""
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()
    except OSError:
        return None


@contextlib.contextmanager
def real_service(tmp_path, demo):
    """`intendora serve --store S --port P` as a subprocess, up (polled for 10 s) and then terminated by its own handle."""
    store_dir = make_store(tmp_path / "s", demo)
    port = free_port()
    exe = pathlib.Path(sys.executable).parent / "intendora"
    assert exe.exists(), f"console command not installed: {exe}"
    log = open(tmp_path / "serve.log", "w+")  # noqa: SIM115
    proc = subprocess.Popen([str(exe), "serve", "--store", str(store_dir), "--port", str(port)], stdout=log, stderr=log)
    try:
        got, deadline = None, time.monotonic() + 10
        while time.monotonic() < deadline and proc.poll() is None:
            got = fetch(f"http://127.0.0.1:{port}/api/grid")
            if got and got[0] == 200:
                break
            time.sleep(0.2)
        log.seek(0)
        assert got and got[0] == 200, ("the service did not answer within 10 s", proc.poll(), log.read())
        yield port, store_dir
    finally:
        if proc.poll() is None:
            proc.terminate()  # the process we started, by its own handle
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        log.close()
    assert proc.returncode is not None


def test_one_real_start_answers_on_the_chosen_port_and_frees_the_store_when_terminated(tmp_path, demo):
    with real_service(tmp_path, demo) as (port, store_dir):
        base = f"http://127.0.0.1:{port}"
        body = json.loads(fetch(base + "/api/grid")[2])
        assert body["centre"]["id"] == "g-kitchen" and body["breadcrumb"] == ["g-kitchen"]
        status, headers, page = fetch(base + "/")
        assert status == 200 and b'id="day"' in page and b"/static/js/main.js" in page  # the shell is the page at `/`
        assert b'id="grid"' not in page  # must-refuse: nothing of the old page
        assert "default-src 'self'" in headers["content-security-policy"]
        status, _, miss = fetch(base + "/api/grid/no-such-id")
        assert status == 404 and json.loads(miss)["error"]["rule"] == "no_such_node"
        assert fetch(base + "/api/grid")[0] == 200  # still serving after the refusal
    mod("store").open_store(str(store_dir)).close()  # the store is free again


def test_the_default_bind_is_loopback_only(tmp_path, demo):  # derived: must-refuse beside the real start above
    try:
        other = socket.gethostbyname(socket.gethostname())
    except OSError:
        other = None
    if not other or other.startswith("127."):
        pytest.skip("this machine has no address besides loopback to try")
    with real_service(tmp_path, demo) as (port, _):
        assert fetch(f"http://127.0.0.1:{port}/api/grid")[0] == 200  # must-allow: loopback answers
        assert fetch(f"http://{other}:{port}/api/grid") is None, f"it also answered on {other}"
