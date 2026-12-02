"""The judge chooses how to start: the demo entry screen, served by the demo command only (story 6.1, step 8a, second slice).

Interface fixed by these checks (derived from the story and the 8a1 command; written by the tester, the builder never edits tests/):

  How the entry is reached
    * `intendora demo` with NO `--grid` serves the build copy as before (the `Page:` line and `/` are unchanged), prints one more
      address `http://127.0.0.1:<port>/demo`, and, unless `--no-browser`, opens THAT address in the browser: the entry first.
    * `intendora demo --grid build|ohtani` is the command line making the choice: the browser opens `/` (never `/demo`).
    * In every demo run, `GET /demo` answers the entry screen (200 text/html, no inline script, no outside address).
    * Choosing is `POST /demo/choose` with a form body `grid=build` or `grid=ohtani` and an allowed `Origin`: the served copy
      becomes a fresh, date-moved copy of that grid (the same `make_copy` as the command line) and the answer is 303 to `/`.
      Any other `grid` value is refused with a 4xx and changes nothing; a GET of `/demo/choose` changes nothing; a POST that names
      no door (no Origin) is refused 403.
    * The normal service (`create_app` without demo mode, `intendora start`) never serves `/demo` or `/demo/choose`: 404.
  The route module is a sibling in `intendora.web.routes` (any file name) whose ROUTES hold `/demo`; it declares PHONE_ROUTES and
  PHONE_OPERATIONS (each a list, tuple, set or dict; empty is allowed).
  Wording (story 6.1 and the requirement UX-DR26, as the app-face mock-up shows it): `Choose how to start`, `Blank start`,
  `Open this demo`, `Demo data`, `Building Intendora` before `Ohtani’s 2010 chart` (typographic apostrophe).
"""

import hashlib
import importlib
import json
import pathlib
import pkgutil
import re
import stat
import time

import httpx2 as httpx
import pytest
from support_onecmd import Running

from conftest import mod

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
DEMO = ROOT / "demo"
CENTRE = {"build": "g-released", "ohtani": "g-first-pick"}
APP_FACE = {  # app-face.html, view "Demo entry": the words of the three choices
    "heading": "Choose how to start",
    "blank": "Blank start",
    "build": "Building Intendora",
    "ohtani": "Ohtani’s 2010 chart",
    "act": "Open this demo",
    "tag": "Demo data",
}


def tree_hash(folder):
    h = hashlib.sha256()
    for p in sorted(pathlib.Path(folder).rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(folder)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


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


def choose(port, grid, origin=True):
    headers = {"Origin": f"http://127.0.0.1:{port}"} if origin else {}
    return httpx.post(
        f"http://127.0.0.1:{port}/demo/choose", data={"grid": grid}, headers=headers, follow_redirects=False, timeout=20
    )


def entry_module():
    package = importlib.import_module("intendora.web.routes")
    for info in pkgutil.iter_modules(package.__path__):
        if info.name.startswith("_"):
            continue
        module = importlib.import_module(f"intendora.web.routes.{info.name}")
        if any(getattr(r, "path", None) == "/demo" for r in getattr(module, "ROUTES", ())):
            return module
    return None


# ---------------------------------------------------------------- the module and the normal service
def test_a_route_module_serves_the_demo_entry_and_declares_both_phone_names():
    module = entry_module()
    assert module is not None, "no module of intendora.web.routes has a ROUTES entry for /demo"
    for name in ("PHONE_ROUTES", "PHONE_OPERATIONS"):
        assert hasattr(module, name), name
        assert isinstance(getattr(module, name), (list, tuple, set, frozenset, dict)), name
    routes = importlib.import_module("intendora.web.routes")
    gathered, operations, _ = routes.gather()  # must-allow: it gathers beside every sibling with no clash
    assert isinstance(gathered, list) and isinstance(operations, dict)


def test_the_normal_service_never_serves_the_entry(tmp_path):
    from starlette.testclient import TestClient

    store = mod("store").open_store(str(tmp_path / "store"))
    try:
        origin = "http://testserver"
        app = mod("web.app").create_app(store, allowed_origins=[origin])
        with TestClient(app, base_url=origin) as client:
            assert client.get("/demo").status_code == 404
            assert client.post("/demo/choose", data={"grid": "build"}, headers={"Origin": origin}).status_code == 404
            assert client.get("/app").status_code == 200  # must-allow: the same service still serves its own pages
    finally:
        store.close()


# ---------------------------------------------------------------- the entry in a running demo
@pytest.mark.parametrize("args", [(), ("--grid", "ohtani")])
def test_a_demo_run_serves_the_entry_screen_with_the_story_wording(started, tmp_path, args):
    r = started(demo(tmp_path, "--no-browser", *args))
    port = r.wait_for_page()
    got = httpx.get(f"http://127.0.0.1:{port}/demo", timeout=10)
    assert got.status_code == 200 and got.headers["content-type"].startswith("text/html")
    text = got.text
    for key in ("heading", "blank", "build", "ohtani"):
        assert APP_FACE[key] in text, key
    assert text.count(APP_FACE["act"]) == 2, "each of the two demos offers Open this demo, the blank start does not"
    assert text.count(APP_FACE["tag"]) == 2, "each of the two demos is marked Demo data, the blank start is not"
    assert text.index(APP_FACE["build"]) < text.index(APP_FACE["ohtani"]), "the build grid comes first"
    scripts = re.findall(r"<script\b([^>]*)>", text)
    assert all("src=" in s or "application/json" in s for s in scripts), "the CSP forbids an inline script"
    assert "<style" not in text.lower()
    assert not re.search(
        r"https?://(?!www\.w3\.org/)", re.sub(r"<script[^>]*application/json[^>]*>.*?</script>", "", text, flags=re.S)
    )
    assert r.interrupt() == 0


def test_without_a_grid_the_entry_address_is_printed_and_the_page_line_is_unchanged(started, tmp_path):
    r = started(demo(tmp_path, "--no-browser"))
    port = r.wait_for_page()
    assert f"http://127.0.0.1:{port}/demo" in r.text
    assert re.search(rf"http://127\.0\.0\.1:{port}/(?=\s|$)", r.text), "the Page: line keeps its address"
    assert centre_of(port) == CENTRE["build"], "must-allow: with no choice made the build copy is what is served"
    r.interrupt()


def recorder(tmp_path):
    """A browser command that records the address it is given in `opened.txt` instead of opening anything."""
    log = tmp_path / "opened.txt"
    script = tmp_path / "record-open.sh"
    script.write_text(f'#!/bin/sh\necho "$1" >> "{log}"\n')
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return log, f"{script} %s"


def wait_for(path, seconds=8):
    end = time.time() + seconds
    while time.time() < end:
        if path.exists() and path.read_text().strip():
            return path.read_text().split()
        time.sleep(0.1)
    return []


def test_without_a_grid_the_browser_opens_the_entry(started, tmp_path):
    log, browser = recorder(tmp_path)
    r = started(demo(tmp_path, BROWSER=browser))
    port = r.wait_for_page()
    assert wait_for(log) == [f"http://127.0.0.1:{port}/demo"]
    r.interrupt()


def test_with_a_grid_the_command_line_has_chosen_and_the_browser_skips_the_entry(started, tmp_path):
    log, browser = recorder(tmp_path)
    r = started(demo(tmp_path, "--grid", "ohtani", BROWSER=browser))
    port = r.wait_for_page()
    assert wait_for(log) == [f"http://127.0.0.1:{port}/"]
    assert (
        httpx.get(f"http://127.0.0.1:{port}/demo", timeout=10).status_code == 200
    )  # must-allow: the entry is still there
    assert centre_of(port) == CENTRE["ohtani"]
    r.interrupt()


# ---------------------------------------------------------------- choosing
def test_choosing_switches_the_served_copy_and_leaves_the_committed_stores_untouched(started, tmp_path):
    before = {g: tree_hash(DEMO / f"store-{g}") for g in CENTRE}
    r = started(demo(tmp_path, "--no-browser"))
    port = r.wait_for_page()
    assert centre_of(port) == CENTRE["build"]
    for grid in ("ohtani", "build", "ohtani"):
        got = choose(port, grid)
        assert got.status_code == 303 and got.headers["location"] == "/", (
            grid,
            got.status_code,
            got.headers,
        )
        assert centre_of(port) == CENTRE[grid], grid
        shell = httpx.get(f"http://127.0.0.1:{port}/app", timeout=10).text
        assert f'data-node="{CENTRE[grid]}"' in shell or CENTRE[grid] in shell
    assert r.interrupt() == 0
    assert {g: tree_hash(DEMO / f"store-{g}") for g in CENTRE} == before


def test_a_wrong_grid_a_get_and_a_post_with_no_door_change_nothing(started, tmp_path):
    r = started(demo(tmp_path, "--no-browser"))
    port = r.wait_for_page()
    for bad in ("nope", "", "../store-ohtani", "ohtani;build"):
        assert choose(port, bad).status_code in (400, 422), bad  # refused by name, not merely not found
    got = httpx.get(
        f"http://127.0.0.1:{port}/demo/choose", params={"grid": "ohtani"}, follow_redirects=False, timeout=10
    )
    assert got.status_code in (404, 405)
    assert choose(port, "ohtani", origin=False).status_code == 403
    foreign = httpx.post(
        f"http://127.0.0.1:{port}/demo/choose",
        data={"grid": "ohtani"},
        headers={"Origin": "http://evil.example"},
        follow_redirects=False,
    )
    assert foreign.status_code == 403
    assert centre_of(port) == CENTRE["build"], "nothing a refused request sent reached the served copy"
    assert choose(port, "ohtani").status_code == 303  # must-allow: the same door opens for the real request
    assert centre_of(port) == CENTRE["ohtani"]
    r.interrupt()


def test_a_choice_serves_a_fresh_copy_whose_anchor_is_today(started, tmp_path):
    r = started(demo(tmp_path, "--no-browser", INTENDORA_TODAY="2030-03-15"))
    port = r.wait_for_page()
    assert choose(port, "ohtani").status_code == 303
    r.interrupt()
    store = mod("store").open_store(str(tmp_path / "var" / "demo-store"), read_only=True)
    try:
        anchor = store.query("MATCH (m:Meta {key: 'schema'}) RETURN m.demo_anchor_day AS a")[0]["a"]
        ids = {row["i"] for row in store.query("MATCH (n:Node) RETURN n.id AS i")}
    finally:
        store.close()
    assert str(anchor) == "2030-03-15"
    ohtani = {n["id"] for n in json.loads((DEMO / "ohtani-grid.json").read_text("utf-8"))["nodes"]}
    assert ids == ohtani, "the copy on disk is the chosen grid"
