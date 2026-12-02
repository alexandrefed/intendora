"""Slice 6a3: GET / and GET /app are the shell (the swap gave the root to the shell) with today's projection embedded, so the first paint needs no second request.
Written by the tester; the builder never edits tests/.

Contract fixed here (architecture 9.1 and 10; every point is derived from them, none is a looks or wording choice):
  * GET /app answers 200 text/html with exactly ONE `<script type="application/json" id="day">` whose text is the JSON body that
    `GET /api/day` returns (keys day, seq, generated_at, next_day_start_at, header, cells, nodes; `ok` may be present or not).
    `cells` holds 81 entries {cell, node_id} and is the same list, in the same order, as GET /api/day gives.
  * The shell links `/static/css/tokens.css` and `/static/css/app.css` as stylesheets and loads `/static/js/main.js` as
    `<script type="module" src=...>`. Every other `<script>` is that JSON block or has a `src` (the CSP forbids inline script);
    no `<style>` element; no URL that leaves the origin anywhere outside the JSON block.
  * Those four files, plus js/grid.js, js/square.js, js/colour.js and js/icons.js, are served 200 from /static.
  * The route module is named `intendora.web.routes.shell` and declares PHONE_ROUTES and PHONE_OPERATIONS (phone sign-in
    plan, section 5), each a list, tuple, set or dict (empty is allowed).
Old tests that cannot hold beside a new shell are NOT edited here; the tester's report lists them.
"""

import importlib
import json
import re

import pytest
from starlette.testclient import TestClient
from support_record_and_patch import CLOCK_MON, LOADED_AT

from conftest import mod

JSON_BLOCK = re.compile(
    r'<script\b(?=[^>]*\btype="application/json")(?=[^>]*\bid="day")[^>]*>(.*?)</script\s*>', re.I | re.S
)
STATIC_FILES = [
    "css/tokens.css",
    "css/app.css",
    "js/main.js",
    "js/grid.js",
    "js/square.js",
    "js/colour.js",
    "js/icons.js",
]


@pytest.fixture
def client(tmp_path, demo):
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, demo, now=LOADED_AT)
    app = mod("web.app").create_app(store, clock=CLOCK_MON)
    with TestClient(app, base_url="http://localhost") as c:
        yield c
    store.close()


def shell(client):
    r = client.get("/app")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    return r.text


def embedded(html):
    found = JSON_BLOCK.findall(html)
    assert len(found) == 1, f'expected one <script type="application/json" id="day">, found {len(found)}'
    return json.loads(found[0])


def outside_the_json(html):
    return JSON_BLOCK.sub("", html)


def test_the_shell_embeds_the_day_projection_as_json(client):
    day = embedded(shell(client))
    for key in ("day", "seq", "generated_at", "next_day_start_at", "header", "cells", "nodes"):
        assert key in day, key
    assert isinstance(day["nodes"], list) and day["nodes"]


def test_the_embedded_cells_are_81_in_the_order_the_api_gives(client):
    cells = embedded(shell(client))["cells"]
    assert len(cells) == 81
    assert [c["cell"] for c in cells] == [f"{b}-{p}" for b in range(1, 10) for p in range(1, 10)]
    assert cells == client.get("/api/day").json()["cells"]  # must-allow: the same list, not a reshaped one


def test_every_node_a_cell_names_is_in_the_embedded_nodes(
    client,
):  # must-refuse: a projection with cells but no node data
    day = embedded(shell(client))
    have = {n["node_id"] for n in day["nodes"]}
    named = {c["node_id"] for c in day["cells"] if c["node_id"] is not None}
    assert named and named <= have, sorted(named - have)
    assert any(c["node_id"] is None for c in day["cells"])  # the demo grid has empty squares; they stay None


def test_the_shell_links_the_two_stylesheets_and_the_main_module(client):
    html = outside_the_json(shell(client))
    hrefs = re.findall(r'<link\b[^>]*\brel="stylesheet"[^>]*\bhref="([^"]+)"', html, re.I) + re.findall(
        r'<link\b[^>]*\bhref="([^"]+)"[^>]*\brel="stylesheet"', html, re.I
    )
    assert "/static/css/tokens.css" in hrefs and "/static/css/app.css" in hrefs, hrefs
    assert re.search(r'<script\b(?=[^>]*\btype="module")(?=[^>]*\bsrc="/static/js/main\.js")[^>]*>', html, re.I), html


def test_no_script_is_inline_and_no_style_element(client):  # must-refuse: inline code is blocked by the CSP
    html = outside_the_json(shell(client))
    for attrs, body in re.findall(r"<script\b([^>]*)>(.*?)</script\s*>", html, flags=re.I | re.S):
        assert "src=" in attrs and not body.strip(), (attrs, body[:80])
    assert not re.search(r"<style\b", html, re.I)
    assert not re.search(r"\son[a-z]+\s*=", html, re.I)  # no inline event handler


def test_the_shell_names_no_url_that_leaves_the_origin(client):  # must-refuse
    html = outside_the_json(shell(client))
    assert not re.search(r"https?://|(?<![:\w])//[\w.-]+\.", html, re.I), re.findall(r"https?://[^\s\"'<>]+", html)
    for ref in re.findall(r'\b(?:src|href|action)="([^"]*)"', html, re.I):
        assert (
            ref.startswith("/static/")
            or ref.startswith("#")
            or ref in ("/", "", "/manifest.webmanifest", "/app-features.css")
        ), ref  # must-allow: its own files, the sessionless manifest and the joined features stylesheet


@pytest.mark.parametrize(
    "ref,allowed",
    [
        ("/manifest.webmanifest", True),  # must-allow: the one new same-origin, sessionless file
        ("/static/icons/apple-touch-icon.png", True),
        ("/manifest.json", False),  # must-refuse: nothing else new
        ("/manifest.webmanifest.evil", False),
        ("//evil.example/manifest.webmanifest", False),
        ("https://evil.example/manifest.webmanifest", False),
    ],
)
def test_the_manifest_is_the_only_new_href_the_rule_lets_through(ref, allowed):
    ok = ref.startswith("/static/") or ref.startswith("#") or ref in ("/", "", "/manifest.webmanifest")
    assert ok is allowed or (ref.startswith("//") and not allowed), ref


@pytest.mark.parametrize("path", STATIC_FILES)
def test_the_files_the_shell_needs_are_served(client, path):
    r = client.get(f"/static/{path}")
    assert r.status_code == 200, path
    assert not re.search(
        r"https?://(?!www\.w3\.org/)", r.text.split("*/", 1)[-1] if path.endswith("icons.js") else r.text
    ), path


def test_the_shell_is_never_cached_by_the_browser(client):  # architecture 9.4 finding 15: the shell is network-first
    r = client.get("/app")
    cc = r.headers.get("cache-control", "")
    assert "no-cache" in cc or "no-store" in cc or "max-age=0" in cc, cc


def test_the_route_module_declares_both_phone_names():
    module = importlib.import_module("intendora.web.routes.shell")
    for name in ("PHONE_ROUTES", "PHONE_OPERATIONS"):
        assert hasattr(module, name), name
        assert isinstance(getattr(module, name), (list, tuple, set, frozenset, dict)), name


def test_the_route_module_name_is_a_valid_python_module():  # must-allow: the module imports as a sibling the gatherer finds
    routes = importlib.import_module("intendora.web.routes")
    importlib.import_module("intendora.web.routes.shell")
    routes_list, operations, checks = routes.gather()  # must still gather: no clash with app.py or a sibling
    assert isinstance(routes_list, list) and isinstance(operations, dict)


def test_the_root_serves_the_shell_and_the_app_path_answers_the_same_text(client):
    html = client.get("/").text
    assert "/static/js/main.js" in html
    assert "/static/page.js" not in html and "/static/page.css" not in html  # must-refuse: nothing of the old page
    assert 'id="grid"' not in html and 'id="empty-state"' not in html
    day = embedded(html)
    assert {k: v for k, v in day.items() if k != "ok"} == {
        k: v for k, v in client.get("/api/day").json().items() if k != "ok"
    }
    assert client.get("/app").text == html  # the twin: the old path still answers, with the same text
