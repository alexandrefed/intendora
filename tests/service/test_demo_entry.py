"""The demo opens straight on Doug's grid: no chooser, the old address, and the replay's turns (day/demo-path).

* `intendora demo` with no `--grid` serves Doug's grid; `--grid build` still serves the plan for building Intendora.
* `GET /demo` answers 303 to `/` (older links and printed addresses keep working); `POST /demo/choose` no longer exists.
* `GET /demo/replay.json` answers `demo/doug-replay.json`, valid, with the replay's steps; the normal service answers 404 to both.
* The browser opens the page `/` (never `/demo`), and nothing printed says `Choose how to start`.
"""

import importlib
import json
import pathlib
import pkgutil
import subprocess
import sys

import httpx2 as httpx
import pytest
from support_onecmd import Running

from conftest import mod

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
DEMO = ROOT / "demo"
REPLAY = ROOT / "demo" / "doug-replay.json"


@pytest.fixture
def started():
    runs = []

    def start(r):
        runs.append(r)
        return r

    yield start
    for r in runs:
        r.kill()


def demo(tmp_path, *args, **env):
    env.setdefault("INTENDORA_DEMO_VAR", str(tmp_path / "var"))
    return Running(tmp_path / "home", "demo", *args, **env)


def centre_of(port):
    day = httpx.get(f"http://127.0.0.1:{port}/api/day", timeout=10).json()
    return next(c["node_id"] for c in day["cells"] if c["cell"] == "5-5")


def entry_module():
    package = importlib.import_module("intendora.web.routes")
    for info in pkgutil.iter_modules(package.__path__):
        if info.name.startswith("_"):
            continue
        module = importlib.import_module(f"intendora.web.routes.{info.name}")
        if any(getattr(r, "path", None) == "/demo" for r in getattr(module, "ROUTES", ())):
            return module
    return None


def test_a_route_module_serves_the_old_address_and_the_replay_and_declares_both_phone_names():
    module = entry_module()
    assert module is not None, "no module of intendora.web.routes has a ROUTES entry for /demo"
    assert {r.path for r in module.ROUTES} == {"/demo", "/demo/replay.json"}  # the chooser's POST route is gone
    for name in ("PHONE_ROUTES", "PHONE_OPERATIONS"):
        assert isinstance(getattr(module, name), (list, tuple, set, frozenset, dict)), name
    routes = importlib.import_module("intendora.web.routes")
    gathered, operations, _ = routes.gather()
    assert isinstance(gathered, list) and isinstance(operations, dict)


def test_the_normal_service_never_serves_either_address(tmp_path):
    from starlette.testclient import TestClient

    store = mod("store").open_store(str(tmp_path / "store"))
    try:
        origin = "http://testserver"
        app = mod("web.app").create_app(store, allowed_origins=[origin])
        with TestClient(app, base_url=origin) as client:
            assert client.get("/demo").status_code == 404
            assert client.get("/demo/replay.json").status_code == 404
            assert client.get("/app").status_code == 200  # must-allow: the same service still serves its own pages
    finally:
        store.close()


def as_list(x):
    return x if isinstance(x, list) else [x] if x else []


def test_the_replay_is_what_the_build_makes_from_the_exchange():
    """One test for every line: demo/doug-replay.json is rebuilt from demo/doug-exchange/ and must be identical, so a hand edit, or a line that is not in the exchange, cannot exist. The build itself refuses talk that does not alternate."""
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_doug_replay.py"), "--check"], capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr


def test_every_square_the_replay_names_is_in_the_grid_it_ends_on():
    grid = json.loads((DEMO / "doug-grid.json").read_text("utf-8"))
    if len(grid["nodes"]) < 40:
        pytest.skip("the grid is still the short one: run this against the full grid (day/doug-full-grid)")
    nodes = {n["id"]: n for n in grid["nodes"]}
    parent = {link["from"]: link["to"] for link in grid["links"] if link["type"] == "SUPPORTS"}
    kind_of = {"goal": "Goal", "pillar": "Goal", "milestone": "Milestone", "step": "Step", "habit": "Habit"}
    problems = []
    sittings = json.loads(REPLAY.read_text("utf-8"))["sittings"]
    assert not any("own_squares" in t for t in sittings), "no sitting is exempt from the grid"
    real = [s for t in sittings for s in t["steps"]]
    for s in real:
        for x in as_list(s.get("saved")) + (s.get("already") or []):
            if x["kind"] == "done" or x.get("gone"):
                continue  # a done is an event, and a square the replay takes away is not in the finished grid
            n = nodes.get(x["id"])
            if n is None:
                problems.append(f"{x['id']} is not in the grid")
                continue
            if n["type"] != kind_of[x["kind"]]:
                problems.append(f"{x['id']} is a {x['kind']} in the replay and a {n['type']} in the grid")
            if x.get("parent") and parent.get(x["id"]) != x["parent"]:
                problems.append(f"{x['id']} sits under {parent.get(x['id'])} in the grid, not {x['parent']}")
            names = {n["title"], n.get("title_original"), *(s.get("titles") or {}).values()}
            if x["title"] not in names:
                problems.append(f"{x['id']} is called {x['title']!r} in the replay and {n['title']!r} in the grid")
    assert problems == []


@pytest.mark.parametrize("args,grid", [((), "doug"), (("--grid", "doug"), "doug"), (("--grid", "build"), "build")])
def test_a_demo_run_opens_on_the_grid_it_names_with_no_chooser(started, tmp_path, args, grid):
    r = started(demo(tmp_path, "--no-browser", *args))
    port = r.wait_for_page()
    base = f"http://127.0.0.1:{port}"
    assert centre_of(port) == {"build": "g-released", "doug": "ship-my-estimate-checker"}[grid]
    old = httpx.get(f"{base}/demo", follow_redirects=False)
    assert old.status_code == 303 and old.headers["location"] == "/"
    assert httpx.post(f"{base}/demo/choose", data={"grid": "build"}, headers={"Origin": base}).status_code in (404, 405)
    replay = httpx.get(f"{base}/demo/replay.json")
    assert replay.status_code == 200 and replay.json()["sittings"]
    assert "Choose how to start" not in r.text and f"{base}/demo" not in r.text


def test_the_browser_is_sent_to_the_page_and_never_the_old_address(started, tmp_path):
    record = tmp_path / "opened.txt"
    shim = tmp_path / "bin"
    shim.mkdir()
    for name in ("open", "xdg-open"):
        f = shim / name
        f.write_text(f'#!/bin/sh\necho "$@" >> {record}\n')
        f.chmod(0o755)
    import os

    r = started(demo(tmp_path, BROWSER=str(shim / "open"), PATH=f"{shim}:{os.environ['PATH']}"))
    port = r.wait_for_page()
    for _ in range(80):
        if record.exists() and record.read_text().strip():
            break
        import time

        time.sleep(0.1)
    opened = record.read_text() if record.exists() else ""
    assert f"127.0.0.1:{port}" in opened and "/demo" not in opened, opened
