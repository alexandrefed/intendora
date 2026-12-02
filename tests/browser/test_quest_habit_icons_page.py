"""A Quest square shows the `list-numbers` icon and a Habit square the `repeat` icon, both plain svg line icons like the Step's;
the yellow and blue exclamation marks are gone. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1). Written by the tester; the builder never edits tests/.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q -p no:cacheprovider tests/browser/test_quest_habit_icons_page.py

Source: the owner's decision of 1 Dec 2026 (the marks clash with the style of the other icons; Habit goes back to `repeat`, Quest gets the
Phosphor `list-numbers`, "a series of steps, in order", in place of `stairs`). Every contract line is derived.

What the person sees, per square (`[role="gridcell"][data-node=...]`) and per glance row (`#glance [data-node=...]`):
  * an active Quest paints the paths of icons.js `list-numbers` in an svg, a Habit those of `repeat`; no element with `data-type-mark`, no
    `img` and no svg `image` inside the square or row (so no PNG), whatever `node.icon` the server sends: `quest-mark` / `routine-mark`
    (today's server), `list-numbers` / `repeat` (after the server change), or `route` (the old Quest default).
  * Must-allow beside it: a resting or delivered Quest and a resting Habit paint `moon`; a Step, a Milestone and a Goal keep
    `arrow-fat-line-right`, `flag-pennant`, `target`; a Goal's own chosen icon wins; none of them gets a list-numbers or repeat drawing.
Not pinned: how the glance view paints a resting row.
"""

import json
import os
import re
import urllib.request

import pytest
from support_look import COMBOS, SCHEMES, VIEWPORTS, look_grid, serve
from support_polling import poll_until

from conftest import ROOT

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

STATIC = ROOT / "src" / "intendora" / "web" / "static"
QUEST, HABIT, STEP, MILESTONE = "q-knife", "h-cook-supper", "s-clean-out", "m-dinner-party"
RESTING_HABIT, GOAL_PLAIN, GOAL_PICKED, DELIVERED_QUEST = "h-rest", "g-pantry", "g-meals", "q-delivered"
SQUARE = '[role="gridcell"][data-node="{}"]'
NOT_ICONS = "[data-type-mark], img, image"
# What the server may send as the `icon` of a Quest and of a Habit: today's, after the lead's change, and the old Quest default.
SERVER_NAMES = [
    pytest.param(("quest-mark", "routine-mark"), id="server-today"),
    pytest.param(("list-numbers", "repeat"), id="server-after"),
    pytest.param(("route", "repeat"), id="server-old"),
]


def icons_js():
    text = (STATIC / "js" / "icons.js").read_text()
    return {
        name: re.findall(r' d="([^"]+)"', body) for name, body in re.findall(r"'([a-z0-9-]+)':\s*'(.*?)',?\n", text)
    }


def held_icon(name):
    paths = icons_js().get(name)
    assert paths, f"icons.js has no `{name}` icon yet"
    return paths


def not_painted(el, name):
    """True when the square paints no `name` drawing (also when icons.js has none yet, so a must-allow check passes before the build)."""
    paths = icons_js().get(name)
    return not paths or paths not in paths_in(el)


def _post_delivered(url, node_id):
    request = urllib.request.Request(
        url + "/api/ops/mark_delivered",
        data=json.dumps({"node_id": node_id, "idempotency_key": "deliver-1"}).encode(),
        headers={"Content-Type": "application/json", "Origin": url},
    )
    assert json.load(urllib.request.urlopen(request))["ok"] is True


def _grid():
    grid = look_grid({GOAL_PICKED: "cooking-pot"})
    grid["nodes"].append(
        {
            "id": DELIVERED_QUEST,
            "type": "Quest",
            "title": "Bake the first loaf",
            "important": False,
            "urgent": False,
            "owner": "person",
            "result": "One loaf, risen.",
            "daily_target": 1,
        }
    )
    grid["links"].append(
        {
            "type": "SUPPORTS",
            "from": DELIVERED_QUEST,
            "to": GOAL_PLAIN,
            "reason": "baking helps the pantry",
            "position": 2,
            "rank": 2,
        }
    )
    return grid


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    with serve(
        tmp_path_factory.mktemp("qh-icons"), _grid(), record=lambda url: _post_delivered(url, DELIVERED_QUEST)
    ) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _open(browser, url, viewport, scheme, server_names=None):
    """Like support_look.open_page, but the day the page receives may carry other `icon` names for a Quest and a Habit."""
    w, h = VIEWPORTS[viewport]
    context = browser.new_context(
        viewport={"width": w, "height": h}, color_scheme=scheme, has_touch=viewport == "phone"
    )
    if server_names:
        quest_icon, habit_icon = server_names

        def rename_json(day):
            for node in day.get("nodes", []):
                if node.get("type") == "quest":
                    node["icon"] = quest_icon
                elif node.get("type") == "habit":
                    node["icon"] = habit_icon
            return day

        def rewrite(route):
            response = route.fetch()
            body = response.text()
            if route.request.url.split("?")[0].endswith("/api/day"):
                body = json.dumps(rename_json(json.loads(body)))
            else:
                body = re.sub(
                    r'(<script type="application/json" id="day">)(.*?)(</script>)',
                    lambda m: m.group(1) + json.dumps(rename_json(json.loads(m.group(2)))) + m.group(3),
                    body,
                    flags=re.S,
                )
            route.fulfill(response=response, body=body)

        context.route(re.compile(r".*/(app(\?.*)?|api/day(\?.*)?)$"), rewrite)
    page = context.new_page()
    page.goto(url + "/app", wait_until="load", timeout=15000)
    poll_until(lambda: page.locator('[role="gridcell"]').count() >= 81, 15)
    page.evaluate(
        "() => { const s = new CSSStyleSheet(); s.replaceSync('*{transition:none!important;animation:none!important}');"
        " document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; }"
    )
    return context, page


@pytest.fixture
def page(browser, base_url, request):
    viewport, scheme = request.param
    context, page = _open(browser, base_url, viewport, scheme)
    try:
        yield page
    finally:
        context.close()


def squares(page, node_id):
    found = page.locator(SQUARE.format(node_id))
    assert found.count() >= 1, f"{node_id} has no square"
    return [found.nth(i) for i in range(found.count())]


def paths_in(el):
    return el.evaluate(
        "e => [...e.querySelectorAll('svg')].map(s => [...s.querySelectorAll('path')].map(p => p.getAttribute('d')))"
    )


def assert_plain_svg_icon(el, name, label):
    drawn = paths_in(el)
    assert held_icon(name) in drawn, (label, f"must paint `{name}`", len(drawn))
    assert el.locator(NOT_ICONS).count() == 0, (
        label,
        "no exclamation mark, img or image",
        el.locator(NOT_ICONS).count(),
    )


def open_glance(page):
    menu = page.get_by_role("button", name=re.compile(r"^Menu"))
    assert menu.count() == 1, "the page has no single `Menu` button"
    menu.click()
    row = page.get_by_role("menuitem", name="Glance view")
    assert row.count() == 1, "the main menu has no `Glance view` row"
    row.click()
    page.wait_for_selector("#glance", state="visible", timeout=4000)


# ----------------------------------------------------------------------------------------------- the grid squares
@pytest.mark.parametrize("page", COMBOS, indirect=True)
def test_an_active_quest_square_paints_list_numbers_and_a_habit_square_repeat(page):
    for el in squares(page, QUEST):
        assert_plain_svg_icon(el, "list-numbers", QUEST)
        assert not_painted(el, "repeat"), "a Quest never paints `repeat`"
    for el in squares(page, HABIT):
        assert_plain_svg_icon(el, "repeat", HABIT)
        assert not_painted(el, "list-numbers"), "a Habit never paints `list-numbers`"


@pytest.mark.parametrize("page", COMBOS, indirect=True)
def test_a_resting_habit_and_a_delivered_quest_still_paint_the_moon(page):
    nodes = json.loads(page.eval_on_selector('script[type="application/json"]#day', "e => e.textContent"))["nodes"]
    states = {n["node_id"]: n["state"] for n in nodes}
    assert states[RESTING_HABIT] == "resting" and states[DELIVERED_QUEST] == "resting", states
    for node_id in (RESTING_HABIT, DELIVERED_QUEST):
        for el in squares(page, node_id):
            assert held_icon("moon") in paths_in(el), (node_id, "a resting square paints the moon")
            assert not_painted(el, "list-numbers") and not_painted(el, "repeat")
            assert el.locator(NOT_ICONS).count() == 0, node_id


@pytest.mark.parametrize("page", COMBOS, indirect=True)
def test_step_milestone_and_goal_are_unchanged_and_a_goals_own_icon_wins(page):
    for node_id, name in (
        (STEP, "arrow-fat-line-right"),
        (MILESTONE, "flag-pennant"),
        (GOAL_PLAIN, "target"),
        (GOAL_PICKED, "cooking-pot"),
    ):
        for el in squares(page, node_id):
            assert held_icon(name) in paths_in(el), (node_id, f"must keep {name}")
            assert not_painted(el, "list-numbers") and not_painted(el, "repeat"), node_id
            assert el.locator(NOT_ICONS).count() == 0, node_id


# ----------------------------------------------------------------------------------------------- the glance view
@pytest.mark.parametrize("page", COMBOS, indirect=True)
def test_the_glance_view_shows_the_same_two_icons(page):
    open_glance(page)
    for node_id, name, other in ((QUEST, "list-numbers", "repeat"), (HABIT, "repeat", "list-numbers")):
        block = page.locator(f'#glance [data-node="{node_id}"]')
        poll_until(lambda b=block: b.count() >= 1, 3)
        assert block.count() == 1, f"{node_id} is not in the glance view"
        assert_plain_svg_icon(block, name, f"glance {node_id}")
        assert not_painted(block, other), (node_id, f"must not paint `{other}`")


# ------------------------------------------------------------ whatever icon name the server sends for a Quest and a Habit
@pytest.mark.parametrize("server_names", SERVER_NAMES)
def test_the_server_icon_name_does_not_change_what_a_quest_and_a_habit_paint(browser, base_url, server_names):
    context, page = _open(browser, base_url, "phone", SCHEMES[0], server_names)
    try:
        sent = {
            n["node_id"]: n["icon"]
            for n in json.loads(page.eval_on_selector('script[type="application/json"]#day', "e => e.textContent"))[
                "nodes"
            ]
        }
        assert (sent[QUEST], sent[HABIT]) == server_names, (
            "the test's rewrite did not apply",
            sent[QUEST],
            sent[HABIT],
        )
        for el in squares(page, QUEST):
            assert_plain_svg_icon(el, "list-numbers", f"{QUEST} sent {server_names[0]}")
        for el in squares(page, HABIT):
            assert_plain_svg_icon(el, "repeat", f"{HABIT} sent {server_names[1]}")
        open_glance(page)
        for node_id, name in ((QUEST, "list-numbers"), (HABIT, "repeat")):
            block = page.locator(f'#glance [data-node="{node_id}"]')
            poll_until(lambda b=block: b.count() >= 1, 3)
            assert_plain_svg_icon(block, name, f"glance {node_id} sent {server_names}")
    finally:
        context.close()
