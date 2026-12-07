"""Slice 2b: the page and the grid, now served by Starlette under a strict Content-Security-Policy.
Replaces the step 1 page tests; the old `intendora.server` is deleted. Written by the tester; the builder never edits tests/.

Contract pinned here:
    intendora.ops.page_grid.page_grid(store, node_id=None) -> the dict the old `grid()` returned, unchanged (a pure read,
        nine blocks of nine cells in reading order, the clockwise mapping 1->0 2->1 3->2 8->3 (centre 4) 4->5 7->6 6->7 5->8;
        positionless children and waiting successors in no cell; an unknown node_id raises KeyError).
    intendora.web.app.create_app(store, *, label="Goal grid", allowed_origins=(), clock=None) -> an ASGI app. The tests use
        Starlette's TestClient (the `client(store, **kw)` fixture of conftest.py), so no port is opened.
    GET /  200 text/html: the shell. Two scripts: the embedded day (`type="application/json"`, `id="day"`) and
        <script src="/static/js/main.js"> with no inline body, no inline style, no inline event handler, the stylesheets
        at /static/css/tokens.css and /static/css/app.css, the label HTML-escaped in the title (`Intendora` by default),
        and the header Content-Security-Policy containing default-src 'self'.
    GET /static/js/main.js (a JavaScript content type) and /static/css/app.css (text/css): 200, no http:// or https:// URL.
        The old page's files (/static/page.js, /static/page.css) are not served.
    GET /api/grid and /api/grid/<id>: 200 JSON equal to page_grid(...).
    Every refusal is the one error shape (see tests/unit/test_error_shape.py): an unknown node is 404 `not_found` / rule
    `no_such_node`; an unknown route (also a missing static file) is 404 `not_found` / rule `no_such_route`; a store that
    raises is 500 `internal` / `something_went_wrong`, and the next request is still answered.

Ported from the step 1 file, none dropped: the 81 squares, the clockwise placement of all eight positions, each cell's
reason/position/type, the nested blocks, the empty block, has_children, hidden items, drill-down, the unknown id, the
API equals the read function, 404 keeps serving, "a GET changes no counts" (36 events). Changed by the move: the old
`Running` helper (a real thread and port) is replaced by TestClient; "its own JS is inline" becomes "its script is the
one file /static/page.js and nothing is inline", because the CSP forbids inline script; the old "unknown id gives {error: ...}"
is now the error shape. Reworded, not weakened: no off-host script and no "cdn" are checked in the shell AND the script.
Note for the builder (not pinned, because the old script's text is not): the old script reads `g.error` as a string;
the body's `error` is now an object, so the script should show `error.message`.
"""

import json
import re

import pytest

from conftest import mod

CENTRE = "A kitchen I cook in every day"
TOP = [  # reading index -> title of the cell in the top block, computed from demo-grid.json positions
    "Cooking suppers",  # position 1
    "Pantry in order",  # 2
    "Eating well, for good",  # 3
    None,  # 8 (free)
    CENTRE,
    "Hosting friends",  # 4
    None,  # 7 (free)
    "Learn the basic knife cuts",  # 6
    "First dinner for four",  # 5
]
HIDDEN = [
    "Weekly review of the kitchen",
    "Plan the week's suppers",
    "Second dinner, for six",
]  # positionless x2, waiting


def page_grid(store, node_id=None):
    return mod("ops.page_grid").page_grid(store, node_id)


@pytest.fixture
def store(tmp_path, demo):
    s = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(s, demo)
    yield s
    s.close()


def titles(block):
    return [c["title"] if c else None for c in block["cells"]]


def all_titles(g):
    return [c["title"] for b in g["blocks"] for c in b["cells"] if c]


def counts(st):
    return (
        st.query("MATCH (n) RETURN count(n) AS c")[0]["c"],
        st.query("MATCH ()-[r]->() RETURN count(r) AS c")[0]["c"],
        st.query("MATCH (e:Event) RETURN count(e) AS c")[0]["c"],
    )


def assert_error(r, status, code, rule):
    assert r.status_code == status, r.text
    assert "application/json" in r.headers["content-type"]
    body = r.json()
    assert body["ok"] is False
    err = body["error"]
    assert set(err) == {"code", "rule", "message", "field", "fix", "nothing_written"}, err
    assert (err["code"], err["rule"]) == (code, rule) and err["nothing_written"] is True
    assert isinstance(err["message"], str) and err["message"].strip()


def test_the_old_server_module_is_gone():
    import importlib.util

    assert importlib.util.find_spec("intendora.server") is None


# ---------------------------------------------------------------- the read function (moved to ops/page_grid.py)
def test_the_grid_is_nine_blocks_of_nine_cells(store):
    g = page_grid(store)
    assert len(g["blocks"]) == 9 and all(len(b["cells"]) == 9 for b in g["blocks"])
    filled = sum(c is not None for b in g["blocks"] for c in b["cells"])
    assert (
        filled == 14
    )  # top block 7 (centre + 6 children), Cooking suppers 5 (GR24: h-market hangs under it), Pantry in order 2


def test_the_centre_is_in_the_middle_of_the_middle_block(store):
    g = page_grid(store)
    assert g["centre"]["id"] == "g-kitchen" and g["centre"]["title"] == CENTRE and g["centre"]["type"] == "Goal"
    mid = g["blocks"][4]
    assert mid["centre"]["id"] == "g-kitchen"
    assert mid["cells"][4]["id"] == "g-kitchen" and mid["cells"][4]["title"] == CENTRE
    assert g["parent_id"] is None and g["breadcrumb"] == ["g-kitchen"]


def test_the_top_block_places_each_child_clockwise_from_the_top_left(store):
    assert titles(page_grid(store)["blocks"][4]) == TOP


def test_a_cell_carries_its_position_reason_and_type(store):
    cells = page_grid(store)["blocks"][4]["cells"]
    hosting = cells[5]  # position 4
    assert (hosting["id"], hosting["type"], hosting["position"]) == ("g-guests", "Goal", 4)
    assert hosting["reason"] == "Cooking for others is the point of a good kitchen."
    dinner = cells[8]  # position 5
    assert (dinner["type"], dinner["position"]) == ("Milestone", 5)
    assert cells[7]["type"] == "Quest" and cells[7]["position"] == 6


def test_all_eight_positions_map_to_their_reading_squares(tmp_path, demo):
    for i, pos in enumerate((7, 8)):
        demo["nodes"].append(
            {
                "role": "later",
                "id": f"g-extra-{i}",
                "type": "Goal",
                "title": ("Seventh", "Eighth")[i],
                "important": False,
                "urgent": False,
                "owner": "person",
                "live": True,
                "test_of_done": "x",
            }
        )
        demo["links"].append(
            {"type": "SUPPORTS", "from": f"g-extra-{i}", "to": "g-kitchen", "reason": "r", "position": pos, "rank": 9}
        )
    s = mod("store").open_store(str(tmp_path / "full"))
    try:
        mod("loader").load_grid(s, demo)
        top = page_grid(s)["blocks"][4]
        assert titles(top) == [
            "Cooking suppers", "Pantry in order", "Eating well, for good",
            "Eighth", CENTRE, "Hosting friends",
            "Seventh", "Learn the basic knife cuts", "First dinner for four",
        ]  # fmt: skip
    finally:
        s.close()


def test_each_cell_with_children_has_its_own_block_in_the_same_reading_square(store):
    blocks = page_grid(store)["blocks"]
    meals = blocks[0]  # the block of the cell at reading index 0
    assert meals["centre"]["id"] == "g-meals"
    assert titles(meals) == [
        "Three suppers cooked in a week", "Cook supper", "Prepare the next day's food",
        None, "Cooking suppers", "Go to the market",
        None, None, None,
    ]  # fmt: skip
    pantry = blocks[1]
    assert pantry["centre"]["id"] == "g-pantry"
    assert titles(pantry) == [
        "Clear out the shelf of expired jars",
        None,
        None,
        None,
        "Pantry in order",
        None,
        None,
        None,
        None,
    ]


def test_a_cell_without_children_has_the_empty_block(store):
    blocks = page_grid(store)["blocks"]
    empty = {"centre": None, "cells": [None] * 9}
    for r in (2, 3, 5, 6, 7, 8):  # Eating well, free, Hosting friends, free, Quest, Milestone: none supports anything
        assert blocks[r] == empty, r


def test_has_children_is_true_only_for_cells_that_support_something(store):
    cells = page_grid(store)["blocks"][4]["cells"]
    flags = {c["title"]: c["has_children"] for c in cells if c and c["id"] != "g-kitchen"}
    assert flags["Cooking suppers"] is True and flags["Pantry in order"] is True  # must-allow
    assert [t for t, f in flags.items() if f] == ["Cooking suppers", "Pantry in order"]  # must-refuse: the other four


def test_positionless_children_and_a_waiting_successor_appear_in_no_cell(store):
    stored = {r["t"] for r in store.query("MATCH (n:Node) RETURN n.title AS t")}
    assert set(HIDDEN) <= stored  # they are in the store, so their absence below is meaningful
    seen = all_titles(page_grid(store))
    assert "Cooking suppers" in seen
    for t in HIDDEN:
        assert t not in seen


def test_drilling_into_a_cell_makes_it_the_centre_with_its_own_nine_by_nine(store):
    top = page_grid(store)
    g = page_grid(store, "g-meals")
    assert g["centre"]["id"] == "g-meals" and g["parent_id"] == "g-kitchen"
    assert g["breadcrumb"] == ["g-kitchen", "g-meals"]
    assert titles(g["blocks"][4]) == [
        "Three suppers cooked in a week", "Cook supper", "Prepare the next day's food",
        None, "Cooking suppers", "Go to the market",
        None, None, None,
    ]  # fmt: skip
    sub = g["blocks"][0]  # Three suppers cooked in a week supports "A shopping list I trust"
    assert sub["centre"]["id"] == "m-cook-three" and sub["cells"][0]["title"] == "A shopping list I trust"
    assert page_grid(store, "g-kitchen") == top  # must-allow: the top centre by its id is the same as no id


def test_the_grid_of_an_unknown_id_is_refused(store):
    with pytest.raises(mod("ops").NotFound):
        page_grid(store, "no-such-id")


# ---------------------------------------------------------------- the HTTP routes
def test_api_grid_returns_json_equal_to_the_read_and_carries_the_titles(store, client):
    c = client(store)
    r = c.get("/api/grid")
    assert r.status_code == 200 and "application/json" in r.headers["content-type"]
    assert r.json() == json.loads(json.dumps(page_grid(store)))
    for t in TOP + ["Clear out the shelf of expired jars", "Cook supper"]:
        assert t is None or t in r.text
    r = c.get("/api/grid/g-meals")
    assert r.status_code == 200 and "application/json" in r.headers["content-type"]
    assert r.json() == json.loads(json.dumps(page_grid(store, "g-meals")))


def test_the_top_centre_by_its_id_is_the_same_as_no_id_over_http(store, client):  # must-allow twin
    c = client(store)
    assert c.get("/api/grid/g-kitchen").json() == c.get("/api/grid").json()


def test_an_unknown_node_is_the_error_shape_and_the_service_keeps_serving(store, client):
    c = client(store)
    assert_error(c.get("/api/grid/no-such-id"), 404, "not_found", "no_such_node")
    assert c.get("/api/grid").status_code == 200  # must-allow: a valid request right after still works


def test_an_unknown_route_is_the_error_shape_with_its_own_rule(store, client):
    c = client(store)
    for path in ("/no/such/route", "/api/nope", "/static/not-there.js"):
        assert_error(c.get(path), 404, "not_found", "no_such_route")
    assert c.get("/").status_code == 200


def test_a_store_that_raises_is_a_500_in_the_error_shape_and_the_next_request_is_answered(store):
    from starlette.testclient import TestClient

    class Failing:
        def __init__(self, real):
            self.real, self.fail = real, True

        def query(self, cypher, params=None):
            if self.fail:
                self.fail = False
                raise RuntimeError("the disk melted")
            return self.real.query(cypher, params)

        def __getattr__(self, name):
            return getattr(self.real, name)

    c = TestClient(
        mod("web.app").create_app(Failing(store)), raise_server_exceptions=False, base_url="http://127.0.0.1"
    )
    assert_error(c.get("/api/grid"), 500, "internal", "something_went_wrong")
    ok = c.get("/api/grid")  # must-allow: the same route, the store is fine again
    assert ok.status_code == 200 and ok.json() == json.loads(json.dumps(page_grid(store)))
    c.close()


# ---------------------------------------------------------------- the page shell
JSON_BLOCK = re.compile(
    r'<script\b(?=[^>]*\btype="application/json")(?=[^>]*\bid="day")[^>]*>(.*?)</script\s*>', re.I | re.S
)


def shell(c):
    r = c.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    return r


def test_root_serves_the_shell_with_its_day_block_and_its_one_script_from_static(store, client):
    html = shell(client(store)).text
    scripts = re.findall(r"<script\b([^>]*)>(.*?)</script\s*>", html, flags=re.I | re.S)
    assert len(scripts) == 2, scripts  # the embedded day (data) and the shell's module; nothing else runs
    assert html.lower().count("<script") == 2
    data = [s for s in scripts if re.search(r"""\btype\s*=\s*["']application/json["']""", s[0])]
    assert len(data) == 1 and re.search(r"""\bid\s*=\s*["']day["']""", data[0][0]), scripts
    (code,) = [s for s in scripts if s not in data]
    assert re.search(r"""\bsrc\s*=\s*["']/static/js/main\.js["']""", code[0]), code
    assert code[1].strip() == ""  # no inline script: the CSP forbids it
    assert not re.search(r"/static/page\.js|/page-modules\.js", html)  # must-refuse: nothing of the old page
    assert not re.search(r"""id\s*=\s*["']grid["']""", html)


def test_the_shell_has_no_inline_style_and_no_inline_handler_and_links_its_stylesheets(store, client):  # derived
    html = shell(client(store)).text
    assert not re.search(r"<style\b", html, flags=re.I)  # default-src 'self' forbids inline style too
    assert not re.search(r"<[^>]*\sstyle\s*=", html, flags=re.I)
    assert not re.search(r"<[^>]*\son[a-z]+\s*=", html, flags=re.I)
    for sheet in ("/static/css/tokens.css", "/static/css/app.css"):
        assert re.search(rf"""<link\b[^>]*href\s*=\s*["']{re.escape(sheet)}["']""", html, flags=re.I), sheet
    assert not re.search(r"""<link\b[^>]*href\s*=\s*["']/static/page\.css["']""", html, flags=re.I)


def test_the_page_forbids_everything_that_is_not_its_own_origin(store, client):
    r = shell(client(store))
    csp = r.headers["content-security-policy"]
    assert "default-src 'self'" in csp
    for loosening in ("unsafe-inline", "unsafe-eval", "*", "http:", "https:"):  # derived: strict means strict
        assert loosening not in csp, csp


def test_head_on_the_root_shows_the_policy_too(store, client):  # derived: `curl -sI` is the hand check of this slice
    r = client(store).head("/")
    assert r.status_code == 200 and "default-src 'self'" in r.headers["content-security-policy"]


def test_the_static_files_are_served_with_the_right_types(store, client):
    c = client(store)
    js = c.get("/static/js/main.js")
    assert js.status_code == 200 and "javascript" in js.headers["content-type"]
    assert js.text.strip()
    css = c.get("/static/css/app.css")
    assert css.status_code == 200 and "text/css" in css.headers["content-type"]
    assert css.text.strip()
    for gone in ("/static/page.js", "/static/page.css"):  # must-refuse: the old page's files are not served
        assert c.get(gone).status_code == 404, gone


def test_nothing_in_the_shell_the_script_or_the_stylesheet_leaves_the_origin(store, client):
    c = client(store)
    for path in ("/", "/static/js/main.js", "/static/css/app.css"):
        text = JSON_BLOCK.sub("", c.get(path).text)  # the embedded day is the person's data, not the page's references
        assert not re.search(r"https?://", text, flags=re.I), (path, re.findall(r".{20}https?://.{20}", text)[:3])
        assert "cdn" not in text.lower(), path


def test_the_label_is_the_title_and_is_escaped_and_the_default_is_the_product_name(store, client):
    html = shell(client(store)).text  # must-allow: the default
    assert "<title>Intendora</title>" in html
    nasty = '<script>alert(1)</script> & "co"'
    html = shell(client(store, label=nasty)).text
    assert "<script>alert(1)" not in html and "&lt;script&gt;alert(1)&lt;/script&gt;" in html and "&amp;" in html
    assert html.lower().count("<script") == 2  # still only the day block and the one module
    assert "<title>My chart</title>" in shell(client(store, label="My chart")).text


# ---------------------------------------------------------------- a read changes nothing
def test_a_get_changes_no_counts(store, client):
    before = counts(store)
    assert before[0] > 19 and before[1] > 19  # the grid and its events are really there
    assert before[2] == 36
    c = client(store)
    for path in ("/", "/app", "/static/js/main.js", "/static/css/app.css", "/api/grid", "/api/grid/g-meals",
                 "/api/grid/no-such-id", "/nope"):  # fmt: skip
        c.get(path)
    assert counts(store) == before
