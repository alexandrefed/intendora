"""Slice 6a3: today's 9x9 paints in Quiet relief from the projection embedded in the shell, with no second request.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless
INTENDORA_BROWSER=1 (the import of Playwright is behind importorskip, so the Mac never needs it).

Run on the box:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_shell_paints.py
Optional:        INTENDORA_PAINT_MS=<n>  the paint budget in milliseconds (default 100) for a slow machine
                 INTENDORA_SCREENSHOT_DIR=<dir>  where the four screenshots go (default: the test's tmp path)

DOM contract the builder implements (the test relies on exactly these):
  * One element with role="grid" holds nine elements role="row", each holding nine role="gridcell" elements: 81 squares.
  * Every square carries `data-cell="<row>-<col>"` (the projection's `cells[i].cell`, row and column of the 9x9, 1 to 9). A square with a node also carries
    `data-node="<node id>"`; an empty square carries no `data-node`.
  * A square's FACE is its computed `background-color` (the colour of `intendora.colour.face(priority, level, scheme)`, where
    priority and level come from the embedded node). The wall shadow, height and icon are not pinned here.
  * Exactly one element inside the grid has tabindex="0" (roving tab stop); every other focusable inside it has tabindex="-1".
  * The first paint reads only the embedded `<script type="application/json" id="day">`; it makes no /api/* request.
The schemes are the browser's `prefers-color-scheme` (light and dark), at 390x844 and 1280x800.

Fixture: the demo grid, the clock Monday 2026-12-07 10:00, and one Done recorded on the daily Habit `h-cook-supper` through the
service before the page loads, so a square at full level exists.
"""

import json
import os
import socket
import threading
import urllib.request
from datetime import datetime
from urllib.parse import urlsplit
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
BUDGET_MS = float(os.environ.get("INTENDORA_PAINT_MS", "100"))
VIEWPORTS = {"phone": (390, 844), "desktop": (1280, 800)}
SCHEMES = ("light", "dark")
COMBOS = [(v, s) for v in VIEWPORTS for s in SCHEMES]

# Runs before any page script: records DOMContentLoaded and the first moment 81 squares each have a painted face.
WATCH = """
(() => {
  window.__t = {dcl: null, painted: null};
  document.addEventListener('DOMContentLoaded', () => { window.__t.dcl = performance.now(); });
  const check = () => {
    if (window.__t.painted !== null) return;
    const cells = document.querySelectorAll('[role="grid"] [role="gridcell"]');
    if (cells.length !== 81) return;
    for (const c of cells) {
      // Painted means drawn: a filled square has a face, an empty one (transparent by design) shows its dotted contour and its plus.
      const cs = getComputedStyle(c);
      const bg = cs.backgroundColor;
      const face = bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent';
      const contour = !!c.querySelector('svg') && parseFloat(cs.borderTopWidth) > 0 && cs.borderTopStyle !== 'none';
      if (!face && !contour) return;
    }
    window.__t.painted = performance.now();
  };
  new MutationObserver(check).observe(document, {subtree: true, childList: true, attributes: true});
  document.addEventListener('DOMContentLoaded', check);
  window.addEventListener('load', check);
})();
"""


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
    done = urllib.request.Request(
        url + "/api/ops/record_event",
        data=json.dumps({"kind": "done", "node_id": "h-cook-supper", "idempotency_key": "6a3-fixture-done"}).encode(),
        headers={"Content-Type": "application/json", "Origin": url},
    )
    assert json.load(urllib.request.urlopen(done))["ok"] is True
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


def open_page(browser, base_url, viewport, scheme):
    w, h = VIEWPORTS[viewport]
    context = browser.new_context(
        viewport={"width": w, "height": h}, color_scheme=scheme, has_touch=viewport == "phone"
    )
    context.add_init_script(WATCH)
    page = context.new_page()
    seen = []
    page.on("request", lambda r: seen.append(r.url))
    page.goto(base_url + "/app", wait_until="load")
    # polled from outside: wait_for_function evaluates a string, which the page's CSP refuses
    poll_until(lambda: page.evaluate("window.__t ? window.__t.painted : null") is not None, 5)
    return context, page, seen


def rgb(hexstr):
    return tuple(int(hexstr[i : i + 2], 16) for i in (1, 3, 5))


def computed_rgb(page, selector):
    text = page.eval_on_selector(selector, "e => getComputedStyle(e).backgroundColor")
    nums = [
        float(x)
        for x in text[text.index("(") + 1 : text.index(")")].replace("/", ",").replace(" ", ",").split(",")
        if x
    ]
    return tuple(round(n) for n in nums[:3])


def near(a, b, tol=1):
    return all(abs(x - y) <= tol for x, y in zip(a, b, strict=True))


def projection(page):
    return json.loads(page.eval_on_selector('script[type="application/json"]#day', "e => e.textContent"))


@pytest.mark.parametrize("viewport,scheme", COMBOS)
def test_81_squares_paint_as_a_grid_with_one_tab_stop(browser, base_url, viewport, scheme):
    context, page, _ = open_page(browser, base_url, viewport, scheme)
    try:
        assert page.locator('[role="grid"]').count() == 1
        assert page.locator('[role="grid"] [role="row"]').count() == 9
        assert page.locator('[role="grid"] [role="row"] > [role="gridcell"]').count() == 81
        cells = projection(page)["cells"]
        assert [e.get_attribute("data-cell") for e in page.locator('[role="gridcell"]').all()] != [None] * 81
        assert sorted(e.get_attribute("data-cell") for e in page.locator('[role="gridcell"]').all()) == sorted(
            c["cell"] for c in cells
        )
        filled = {c["cell"]: c["node_id"] for c in cells}
        for el in page.locator('[role="gridcell"]').all():  # data-node only where the projection has a node
            assert el.get_attribute("data-node") == filled[el.get_attribute("data-cell")]
        zero = page.locator('[role="grid"] [tabindex="0"]').count()
        # what Tab can reach: a control or a tabindex element, but never one taken out of the Tab order (`tabindex="-1"`, or any negative value): a Goal's not-pressed button (6f) is such a control
        focusable = page.locator(
            '[role="grid"] :is(button, a[href], input, select, textarea, [tabindex]):not([tabindex^="-"])'
        ).count()
        assert zero == 1 and focusable == 1, (zero, focusable)  # one tab stop, and nothing else focusable in the grid
    finally:
        context.close()


@pytest.mark.parametrize("viewport,scheme", COMBOS)
def test_a_square_face_equals_colour_py(browser, base_url, viewport, scheme, tmp_path):
    colour = mod("colour")
    context, page, _ = open_page(browser, base_url, viewport, scheme)
    try:
        day = projection(page)
        nodes = {n["node_id"]: n for n in day["nodes"]}
        assert nodes["h-cook-supper"]["level"] == 1, "the fixture's Done did not reach the projection"
        on_the_board = {c["node_id"] for c in day["cells"] if c["node_id"]}
        counted = [
            i
            for i, n in nodes.items()
            if i in on_the_board and n["target"] > 0 and n["state"] not in ("parked", "resting") and n["level"] == 0
        ]
        checked = {"full": 0, "empty-level": 0}
        for node_id in ("h-cook-supper", *counted[:3]):
            n = nodes[node_id]
            want = rgb(colour.ramp_face(n["priority"], n["done_today"], n["target"], scheme))
            got = computed_rgb(page, f'[role="gridcell"][data-node="{node_id}"]')
            assert near(got, want), (node_id, n["priority"], n["done_today"], n["target"], scheme, got, want)
            checked["full" if n["level"] == 1 else "empty-level"] += 1
        assert (
            checked["full"] >= 1 and checked["empty-level"] >= 1
        )  # must-allow beside must-refuse: both ends are covered
        # must-refuse: a done square and an untouched one of the same priority must not look the same
        done = computed_rgb(page, '[role="gridcell"][data-node="h-cook-supper"]')
        same_priority = [i for i in counted if nodes[i]["priority"] == nodes["h-cook-supper"]["priority"]]
        if same_priority:
            assert not near(done, computed_rgb(page, f'[role="gridcell"][data-node="{same_priority[0]}"]'), tol=2)
        shots = os.environ.get("INTENDORA_SCREENSHOT_DIR") or str(tmp_path)
        os.makedirs(shots, exist_ok=True)
        page.screenshot(path=os.path.join(shots, f"intendora-6a3-{viewport}-{scheme}.png"))
    finally:
        context.close()


@pytest.mark.parametrize("viewport,scheme", COMBOS)
def test_no_second_request_and_none_off_origin(browser, base_url, viewport, scheme):
    context, page, seen = open_page(browser, base_url, viewport, scheme)
    try:
        origin = urlsplit(base_url)
        paths = []
        for u in seen:
            parts = urlsplit(u)
            assert (parts.scheme, parts.netloc) == (origin.scheme, origin.netloc), f"off-origin request: {u}"
            paths.append(parts.path)
        assert paths[0] == "/app"
        # The page's own note that a feature painted what it shows (`POST /api/ops/note_shown`, AD-21: the morning strip, 15a) is part of load, by operation;
        # any other /api/ or /mcp request is still a data call.
        noted = [
            p for p in paths if p in ("/api/ops/note_shown", "/api/signin-code")
        ]  # GR30: the page's one read of the sign-in code
        assert not [p for p in paths if (p.startswith("/api/") or p.startswith("/mcp")) and p not in noted], (
            paths
        )  # must-refuse: no data call
        # The features loader and stylesheet are the shell's own same-origin static answers, as /static/ files are.
        rest = [
            p
            for p in paths[1:]
            if p not in ("/favicon.ico", "/manifest.webmanifest", "/app-features.js", "/app-features.css", *noted)
        ]
        assert rest and all(p.startswith("/static/") for p in rest), rest  # only its own static files
        for need in (
            "/static/css/tokens.css",
            "/static/css/app.css",
            "/static/js/main.js",
        ):  # must-allow: they were used
            assert need in paths, (need, paths)
    finally:
        context.close()


@pytest.mark.parametrize("viewport,scheme", COMBOS)
def test_the_first_paint_comes_within_the_budget_after_dom_content_loaded(browser, base_url, viewport, scheme):
    context, page, _ = open_page(browser, base_url, viewport, scheme)
    try:
        t = page.evaluate("window.__t")
        assert t["dcl"] is not None and t["painted"] is not None
        assert t["painted"] - t["dcl"] <= BUDGET_MS, f"painted {t['painted'] - t['dcl']:.1f} ms after DOMContentLoaded"
    finally:
        context.close()


@pytest.mark.parametrize("scheme", SCHEMES)
def test_no_horizontal_overflow_and_every_square_is_big_enough_at_390(browser, base_url, scheme):
    context, page, _ = open_page(browser, base_url, "phone", scheme)
    try:
        assert page.evaluate(
            "document.documentElement.scrollWidth <= window.innerWidth"
        )  # must-refuse: no sideways scroll
        sizes = page.evaluate(
            "[...document.querySelectorAll('[role=gridcell]')].map(e => {const r = e.getBoundingClientRect(); return [r.width, r.height]})"
        )
        assert len(sizes) == 81 and all(w >= 37 and h >= 37 for w, h in sizes), min(
            sizes
        )  # must-allow: they fit and are big
        right = page.evaluate(
            "Math.max(...[...document.querySelectorAll('[role=gridcell]')].map(e => e.getBoundingClientRect().right))"
        )
        assert right <= 390
    finally:
        context.close()


@pytest.mark.parametrize("viewport", list(VIEWPORTS))
def test_controls_are_at_least_44_px(browser, base_url, viewport):
    context, page, _ = open_page(browser, base_url, viewport, "light")
    try:
        small = page.evaluate(
            """[...document.querySelectorAll('button, a[href], input, select, textarea, [role=button]')]
               .filter(e => !e.closest('[role=grid]') && e.offsetParent !== null)
               .map(e => {const r = e.getBoundingClientRect(); return [e.tagName, r.width, r.height]})
               .filter(([t, w, h]) => w < 44 || h < 44)"""
        )
        assert not small, small
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    finally:
        context.close()
