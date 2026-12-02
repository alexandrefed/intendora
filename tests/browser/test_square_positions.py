"""Slice 6a3-fix: every square is DRAWN where its cell says, and carries the id `sq-<row>-<col>`.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_square_positions.py

Contract (derived from view.cell_of, ops/day.py _all_cells and Story 5.1):
  * a cell is "<row>-<col>", both 1 to 9, row 1 at the top and column 1 at the left of the 9x9; the 3x3 blocks are rows/cols 1-3, 4-6, 7-9.
  * a square is drawn at the on-screen row and column its cell names (measured without transforms, from layout offsets).
  * the three block gutters (between rows 3|4 and 6|7, columns 3|4 and 6|7) are wider than the gaps inside a block.
  * every gridcell has id `sq-<row>-<col>` equal to its cell; ids are unique (a node in two cells has two squares, two ids).
  * the gridcells appear in the DOM in reading order, row by row (the order of the projection's cells).
Previously the page read the cell as "<block>-<position>", so 10 of 17 placed squares were drawn in the wrong place.
"""

import json
import os
import socket
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_polling import poll_until

from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

TZ = ZoneInfo("Europe/Lisbon")
CLOCK = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
VIEWPORTS = {"phone": (390, 844), "desktop": (1280, 800)}

MEASURE = """[...document.querySelectorAll('[role=gridcell]')].map(e => {
  let x = 0, y = 0, o = e;
  while (o) { x += o.offsetLeft; y += o.offsetTop; o = o.offsetParent; }
  return {id: e.id, cell: e.dataset.cell, node: e.dataset.node || null,
          left: x, top: y, right: x + e.offsetWidth, bottom: y + e.offsetHeight, w: e.offsetWidth, h: e.offsetHeight};
})"""


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path_factory.mktemp("store") / "store"))
    with open(os.path.join(os.path.dirname(__file__), "..", "fixtures", "demo-grid.json")) as f:
        mod("loader").load_grid(store, json.load(f), now=LOADED_AT)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    yield url
    server.should_exit = True
    thread.join(timeout=10)
    store.close()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture(params=list(VIEWPORTS))
def drawn(request, browser, base_url):
    """(day projection, one measured box per gridcell in DOM order, viewport name)."""
    w, h = VIEWPORTS[request.param]
    context = browser.new_context(viewport={"width": w, "height": h}, has_touch=request.param == "phone")
    page = context.new_page()
    try:
        page.goto(base_url + "/app", wait_until="load")
        poll_until(lambda: page.locator('[role="gridcell"]').count() >= 81, 5)
        day = json.loads(page.eval_on_selector('script[type="application/json"]#day', "e => e.textContent"))
        boxes = page.evaluate(MEASURE)
        yield day, boxes, request.param
    finally:
        context.close()


def clusters(values, tol=2.0):
    """Sorted distinct positions, values within `tol` px counted as one."""
    out = []
    for v in sorted(values):
        if not out or v - out[-1] > tol:
            out.append(v)
    return out


def screen_rc(boxes):
    """The on-screen (row, col), 1-based, of each box: by the order of distinct tops and lefts."""
    tops, lefts = clusters(b["top"] for b in boxes), clusters(b["left"] for b in boxes)
    assert len(tops) == 9 and len(lefts) == 9, (len(tops), len(lefts))
    near = lambda cs, v: min(range(9), key=lambda i: abs(cs[i] - v)) + 1  # noqa: E731
    return [(near(tops, b["top"]), near(lefts, b["left"])) for b in boxes], tops, lefts


def test_every_square_is_drawn_at_the_row_and_column_its_cell_names(drawn):
    day, boxes, vp = drawn
    assert len(boxes) == 81
    where, _, _ = screen_rc(boxes)
    wrong = [
        (b["cell"], b["node"], f"{r}-{c}") for b, (r, c) in zip(boxes, where, strict=True) if b["cell"] != f"{r}-{c}"
    ]
    assert not wrong, f"{len(wrong)} squares are drawn away from their cell at {vp} (cell, node, drawn at): {wrong}"
    # must-allow beside it: the projection's own cells are exactly the ones drawn, each once
    assert sorted(b["cell"] for b in boxes) == sorted(c["cell"] for c in day["cells"])
    placed = [b for b in boxes if b["node"]]
    assert len(placed) >= 10, "the fixture should place many nodes; otherwise this proves little"


def test_the_centre_goal_is_at_row_5_col_5_and_the_ring_is_in_the_centre_block(drawn):
    day, boxes, _ = drawn
    where, _, _ = screen_rc(boxes)
    at = {(r, c): b for b, (r, c) in zip(boxes, where, strict=True)}
    centre_cell = next(c for c in day["cells"] if c["cell"] == "5-5")
    assert centre_cell["node_id"], "the fixture has no centre goal"
    assert at[(5, 5)]["node"] == centre_cell["node_id"], "the centre goal is not drawn at row 5, column 5"
    ring_cells = [f"{r}-{c}" for r in (4, 5, 6) for c in (4, 5, 6) if (r, c) != (5, 5)]
    expected = {c["cell"]: c["node_id"] for c in day["cells"] if c["cell"] in ring_cells}
    assert sum(1 for v in expected.values() if v) >= 4, "the fixture's centre block should hold related squares"
    for cell in ring_cells:
        r, c = map(int, cell.split("-"))
        assert at[(r, c)]["node"] == expected[cell], (cell, at[(r, c)]["node"], expected[cell])
    # must-refuse: no related Goal of the centre sits outside the centre block on screen
    goals_in_ring = {v for v in expected.values() if v}
    for (r, c), b in at.items():
        if b["node"] in goals_in_ring and b["cell"] in ring_cells:
            assert 4 <= r <= 6 and 4 <= c <= 6, (b["cell"], b["node"], r, c)


def test_the_block_gutters_are_wider_than_the_gaps_inside_a_block(drawn):
    _, boxes, _ = drawn
    _, tops, lefts = screen_rc(boxes)
    for axis in (tops, lefts):
        gaps = [axis[i + 1] - axis[i] for i in range(8)]
        inner = [g for i, g in enumerate(gaps) if i not in (2, 5)]
        assert max(inner) - min(inner) <= 2.0, gaps  # squares inside a block are evenly spaced
        for i in (2, 5):
            assert gaps[i] > max(inner) + 1.0, f"no block gutter after line {i + 1}: {gaps}"


def test_each_square_has_the_id_sq_row_col_and_ids_are_unique(drawn):
    day, boxes, _ = drawn
    ids = [b["id"] for b in boxes]
    assert all(ids), f"{ids.count('')} of 81 squares have no id"
    assert [b["id"] for b in boxes] == [f"sq-{b['cell']}" for b in boxes]
    assert len(set(ids)) == 81
    assert "sq-1-1" in ids and "sq-9-9" in ids and "sq-5-5" in ids
    # a node that stands in two cells has two squares with two ids (the demo's meals Goal stands in two cells)
    by_node = {}
    for b in boxes:
        if b["node"]:
            by_node.setdefault(b["node"], []).append(b["id"])
    twice = {n: i for n, i in by_node.items() if len(i) > 1}
    assert twice, "the fixture should have a node in two cells"
    for n, i in twice.items():
        assert len(set(i)) == len(i), (n, i)


def test_the_gridcells_are_in_the_dom_in_reading_order_row_by_row(drawn):
    day, boxes, _ = drawn
    want = [f"{r}-{c}" for r in range(1, 10) for c in range(1, 10)]
    assert [b["cell"] for b in boxes] == want
    assert [c["cell"] for c in day["cells"]] == want  # the projection itself reads row by row
