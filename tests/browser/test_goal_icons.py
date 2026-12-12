"""Step 6e: each Goal shows its own icon from the common-goals set; an unknown one falls back to the type icon.
The set checks run everywhere; the ones that open a page need the browser test machine (INTENDORA_BROWSER=1).

Run:  uv run pytest -q tests/browser/test_goal_icons.py
      INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_goal_icons.py

Source: the research note on common goals and icons (85 different Phosphor bold icons, all in `@phosphor-icons/core` 2.1.1; the
names are copied into GOAL_ICONS below, area icons included), Story 5.1 ("a Goal ... with its icon") and DESIGN.md 4 (Icons).
Contract (derived):
  * `js/icons.js` holds the bold paths of the nine icons it already has and of all 85 goal icons, and `scripts/fetch_icons.py`
    lists them in NAMES, so the file is regenerated from the package and never typed by hand.
  * A Goal whose projection `icon` is one of the 85 paints that icon on every one of its squares (a related Goal has two) and not
    the `target` icon; a Goal whose `icon` is not in `icons.js`, or that has none, paints `target`; the centre Goal paints
    `target`; a Habit, a Milestone and a Quest draw no type icon in the default Plain style and a glyph of their kind in the Illustrated one (see test_drawings_inside.py).
"""

import importlib.util
import os
import re

import pytest
from support_look import COMBOS, VIEWPORTS, look_grid, open_page, projection, serve

from conftest import ROOT

STATIC = ROOT / "src" / "intendora" / "web" / "static"
TYPE_ICONS = [
    "repeat",
    "arrow-fat-line-right",
    "list-numbers",
    "flag-pennant",
    "target",
    "moon",
    "plus",
    "hourglass-medium",
    "check",
]
GOAL_ICONS = [
    "alarm",
    "baby-carriage",
    "barbell",
    "bed",
    "book-open-text",
    "brain",
    "briefcase",
    "broadcast",
    "broom",
    "calculator",
    "calendar-check",
    "camera",
    "carrot",
    "certificate",
    "chalkboard-teacher",
    "champagne",
    "chats-circle",
    "cheers",
    "cigarette-slash",
    "clover",
    "coffee",
    "coins",
    "compass",
    "cookie",
    "cooking-pot",
    "couch",
    "credit-card",
    "device-mobile",
    "door-open",
    "drop",
    "flower-lotus",
    "footprints",
    "fork-knife",
    "gift",
    "globe-hemisphere-east",
    "graduation-cap",
    "hand-coins",
    "hand-heart",
    "hand-waving",
    "hands-praying",
    "handshake",
    "heart",
    "heart-straight",
    "heartbeat",
    "house",
    "identification-badge",
    "kanban",
    "key",
    "ladder-simple",
    "lamp",
    "lighthouse",
    "list-checks",
    "map-trifold",
    "money",
    "mountains",
    "notebook",
    "package",
    "paint-brush",
    "paint-roller",
    "palette",
    "pants",
    "parachute",
    "pen-nib",
    "person-simple-run",
    "phone-call",
    "piano-keys",
    "piggy-bank",
    "recycle",
    "scales",
    "smiley",
    "soccer-ball",
    "stethoscope",
    "storefront",
    "suitcase-rolling",
    "sun-horizon",
    "terminal-window",
    "ticket",
    "translate",
    "tree",
    "umbrella",
    "users-four",
    "users-three",
    "wallet",
    "wind",
    "wine",
]
BROWSER = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: browser test machine only (INTENDORA_BROWSER=1)"
)

PICKED = {"g-meals": "cooking-pot", "g-health": "stethoscope", "g-guests": "no-such-icon-in-the-set"}
# g-pantry has no icon at all; g-kitchen is the centre.

SQUARES = """(id) => [...document.querySelectorAll(`[role="gridcell"][data-node="${id}"]`)].map(el => ({
  cell: el.dataset.cell,
  icons: [...el.querySelectorAll('svg')].map(svg => [...svg.querySelectorAll('path')].map(p => p.getAttribute('d'))),
}))"""


def icons_js():
    text = (STATIC / "js" / "icons.js").read_text()
    return {
        name: re.findall(r' d="([^"]+)"', body) for name, body in re.findall(r"'([a-z0-9-]+)':\s*'(.*?)',?\n", text)
    }


def test_the_research_set_is_85_different_icons():
    assert len(GOAL_ICONS) == 85 and len(set(GOAL_ICONS)) == 85


def test_icons_js_holds_the_type_icons_and_every_goal_icon_with_real_paths():
    held = icons_js()
    missing_types = [n for n in TYPE_ICONS if not held.get(n)]
    assert not missing_types, f"must-allow: the type icons stay ({missing_types})"
    missing = [n for n in GOAL_ICONS if not held.get(n)]
    assert not missing, f"icons.js lacks {len(missing)} goal icons: {missing[:12]}"
    seen = {tuple(held[n]): n for n in GOAL_ICONS}
    assert len(seen) == 85, "two goal icons share one drawing"
    assert "MIT License" in (STATIC / "js" / "icons.js").read_text()


def test_fetch_icons_lists_every_icon_so_the_file_is_generated():
    spec = importlib.util.spec_from_file_location("fetch_icons_under_test", ROOT / "scripts" / "fetch_icons.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    listed = set(module.NAMES)
    assert set(TYPE_ICONS) <= listed, "must-allow: the nine type icons are still fetched"
    assert not set(GOAL_ICONS) - listed, sorted(set(GOAL_ICONS) - listed)[:12]


# (a source check that square.js reads `node.icon` stood here; test_each_goal_paints_its_own_icon_and_an_unknown_one_falls_back below runs it)


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    with serve(tmp_path_factory.mktemp("icons"), look_grid(PICKED)) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@BROWSER
@pytest.mark.parametrize("viewport,scheme", COMBOS)
def test_each_goal_paints_its_own_icon_and_an_unknown_one_falls_back(browser, base_url, viewport, scheme):
    context, page = open_page(browser, base_url, viewport, scheme)
    try:
        held = icons_js()
        for name in ("cooking-pot", "stethoscope", "target"):
            assert held.get(name), f"icons.js has no {name}"
        nodes = {n["node_id"]: n for n in projection(page)["nodes"]}
        assert nodes["g-meals"]["icon"] == "cooking-pot" and nodes["g-health"]["icon"] == "stethoscope"
        assert nodes["g-guests"]["icon"] == "no-such-icon-in-the-set", "the fixture's unknown name reaches the page"
        assert nodes["g-pantry"]["icon"] == "target"

        def shown(node_id):
            squares = page.evaluate(SQUARES, node_id)
            assert squares, node_id
            return squares

        for node_id, want in (("g-meals", "cooking-pot"), ("g-health", "stethoscope")):
            squares = shown(node_id)
            assert len(squares) == 2, f"{node_id} has its two squares"
            for sq in squares:
                assert held[want] in sq["icons"], (node_id, sq["cell"], "does not paint", want)
                assert held["target"] not in sq["icons"], (node_id, sq["cell"], "still paints the type icon")
        assert held.get("compass"), "icons.js has no compass"
        # a pillar with no icon of its own (or an unknown name) shows the neutral one: only the main goal carries the target
        for node_id in ("g-pantry", "g-guests"):
            for sq in shown(node_id):
                assert held["compass"] in sq["icons"], (node_id, sq["cell"], "falls back to the neutral icon")
                assert held["target"] not in sq["icons"], (node_id, sq["cell"], "a pillar never shows the target")
        for sq in shown("g-kitchen"):  # the main goal
            assert held["target"] in sq["icons"], ("g-kitchen", sq["cell"], "the main goal carries the target")
        for node_id in ("g-pantry", "g-guests", "g-kitchen"):
            for sq in shown(node_id):
                assert held["cooking-pot"] not in sq["icons"] and held["stethoscope"] not in sq["icons"]
        for node_id, type_icon in (
            ("h-cook-supper", "repeat"),
            ("m-dinner-party", "flag-pennant"),
            ("q-knife", "list-numbers"),
        ):
            for sq in shown(node_id):
                assert held[type_icon] in sq["icons"], (node_id, "a task square always shows the icon of its kind")
    finally:
        context.close()


@BROWSER
@pytest.mark.parametrize("viewport,scheme", COMBOS)
def test_illustrated_draws_a_glyph_of_its_kind_in_place_of_the_type_icon(browser, base_url, viewport, scheme):
    """A Habit, a Milestone and a Quest keep a drawing of their kind in the Illustrated style: a 24-unit glyph, never the bold type icon."""
    w, h = VIEWPORTS[viewport]
    context = browser.new_context(
        viewport={"width": w, "height": h}, color_scheme=scheme, has_touch=viewport == "phone"
    )
    context.add_init_script("localStorage.setItem('intendora-drawings', 'illustrated')")
    page = context.new_page()
    try:
        page.goto(base_url + "/app", wait_until="load", timeout=15000)
        page.wait_for_function("() => document.querySelectorAll('[role=gridcell]').length >= 81", timeout=15000)
        held = icons_js()
        for node_id, type_icon in (
            ("h-cook-supper", "repeat"),
            ("m-dinner-party", "flag-pennant"),
            ("q-knife", "list-numbers"),
        ):
            squares = page.evaluate(SQUARES, node_id)
            assert squares, node_id
            for sq in squares:
                assert held[type_icon] not in sq["icons"], (node_id, "the bold type icon is gone")
            glyphs = page.evaluate(
                """(id) => [...document.querySelectorAll(`[role="gridcell"][data-node="${id}"] > svg`)].map(s => s.getAttribute('viewBox'))""",
                node_id,
            )
            assert glyphs and set(glyphs) == {"0 0 24 24"}, (node_id, glyphs)
    finally:
        context.close()
