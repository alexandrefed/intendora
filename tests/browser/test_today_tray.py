"""GR43, direction C "Today Tray": today's squares as large keys in a tray under the board, the next one raised with its Done key, a column
beside the board (a phone's one line under the tray) that says why the next one matters, from the square up to the main goal.
BROWSER TEST MACHINE ONLY. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_today_tray.py

Fixture: a real `intendora demo --grid <name> --no-browser` child process on a faked clock (support_demo_clock.Clocked), as the other demo
page tests do. Doug's grid has two counted squares today (a Habit at 0 of 1, the Suggested next, and a Milestone at 1 of 3); the build grid has more.
Screens: 1920x1080, 1280x800 and 390x844 (touch), each in the light and the dark scheme.

What is pinned:
  1. The tray holds exactly the squares of the day that carry a count today (a Habit, Step, Quest or Milestone with a target, not resting or
     parked), each once, each key saying its count ("<done> of <target> today"); exactly one is the next one (the day's Suggested next while it
     is still to do), it comes first, and every open key carries its own Done (the raised one wide, the others small). Keys are at least 44 px. The page does not scroll sideways.
  2. Layout: on a computer the board is in the middle, the why-column on the right and the tray under the board; on a phone the tray is a list
     of keys under the board, the why-line under the raised key, and the raised key's Done and the why-line are inside the first screen (844 px).
  3. Done on a tray key records it (the service says so) and the raised mark moves to the next square still to do. A phone presses with a tap.
  4. The why-column (a phone's why-line) shows the next square's chain to the main goal, each link with its reason, the words the service
     gives for it (GET /api/chain); the chain ends at the main goal.
  5. GR43, the relief: a square is ONE solid block, its face and its wall together, rising with the day's count. The tray's keys are squares
     drawn by the same code, so the same material. Pinned on a key and on the board's square for the same node (the 9x9 lifts the block on the
     square's own ::before, a key on itself; either way face and wall are one element): the wall is the stack of one-pixel steps in its box-shadow (step i is i pixels down and `across` times i pixels right, in one colour darker than the
     face), there is no second layer inside the key that covers it, and the wall grows with the count: 2 px at 0 of 1, 5 px at 1 of 1.
"""

import json
import math
import os
import pathlib
import re
import sys
import time
import urllib.request

import pytest

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

SCREENS = {"desktop-1920": (1920, 1080), "desktop-1280": (1280, 800), "phone-390": (390, 844)}
SCHEMES = ("light", "dark")
COMBOS = [(s, c) for s in SCREENS for c in SCHEMES]
FAKE = {"build": "2030-03-15T15:00:00+01:00", "doug": "2030-03-15T20:00:00+00:00"}
COUNTED = ("habit", "step", "quest", "milestone")


def _support():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "service"))
    import support_demo_clock

    return support_demo_clock


class Demo:
    def __init__(self, grid, tmp):
        self.grid = grid
        self.run = _support().Clocked(
            tmp / "home", FAKE[grid], "demo", "--no-browser", "--grid", grid, INTENDORA_DEMO_VAR=str(tmp / "var")
        )
        self.base = f"http://127.0.0.1:{self.run.wait_for_page()}"

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=10) as r:
            return json.load(r)

    def stop(self):
        self.run.kill()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture(scope="module", params=["doug", "build"])
def shared(request, tmp_path_factory):
    d = Demo(request.param, tmp_path_factory.mktemp(f"tray-{request.param}"))
    yield d
    d.stop()


@pytest.fixture()
def fresh(tmp_path):
    """Doug's demo for a test that writes."""
    d = Demo("doug", tmp_path)
    yield d
    d.stop()


def open_page(browser, base, screen, scheme):
    w, h = SCREENS[screen]
    phone = screen.startswith("phone")
    context = browser.new_context(
        viewport={"width": w, "height": h}, color_scheme=scheme, has_touch=phone, is_mobile=phone
    )
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base + "/app")
    page.wait_for_selector("[data-tray] [data-tray-node]")
    return context, page, errors


def press(page, locator, screen):
    locator.tap() if screen.startswith("phone") else locator.click()


def poll(check, seconds=8):
    end = time.time() + seconds
    last = None
    while time.time() < end:
        last = check()
        if last:
            return last
        time.sleep(0.1)
    raise AssertionError(f"not reached within {seconds} s (last: {last!r})")


def counted_today(day):
    placed = []
    for c in day["cells"]:
        if c["node_id"] and c["node_id"] not in placed:
            placed.append(c["node_id"])
    nodes = {n["node_id"]: n for n in day["nodes"]}
    return [
        nodes[i]
        for i in placed
        if nodes[i]["type"] in COUNTED and nodes[i]["target"] > 0 and nodes[i]["state"] not in ("resting", "parked")
    ]


def tray_state(page):
    return page.evaluate(
        """() => [...document.querySelectorAll('[data-tray] [data-tray-node]')].map((li) => ({
            id: li.dataset.trayNode,
            next: li.dataset.next === 'true',
            count: li.querySelector('[data-tray-count]').textContent,
            title: li.querySelector('[data-tray-title]').textContent,
            done: !!li.querySelector('.done'),
            box: (() => { const r = li.querySelector('[data-tray-key]').getBoundingClientRect(); return [r.width, r.height]; })(),
        }))"""
    )


# ------------------------------------------------------------------------------------------------ 1 and 2. what the tray holds, where it sits


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_the_tray_holds_exactly_todays_squares_with_their_counts_and_the_next_one_raised(
    browser, shared, screen, scheme
):
    context, page, errors = open_page(browser, shared.base, screen, scheme)
    try:
        day = shared.get("/api/day")
        today = counted_today(day)
        assert today, "the fixture has no counted square today"
        keys = tray_state(page)
        assert sorted(k["id"] for k in keys) == sorted(n["node_id"] for n in today), keys
        counts = {  # a key says its count only when it tells something: a week count, or a target above one
            n["node_id"]: f"{n['week']['done']} of {n['week']['count']} this week"
            if n.get("week")
            else f"{n['done_today']} of {n['target']} today"
            if n["target"] > 1
            else ""
            for n in today
        }
        assert {k["id"]: k["count"] for k in keys} == counts
        raised = [k for k in keys if k["next"]]
        assert len(raised) == 1 and keys[0]["next"], f"exactly one raised key and it comes first: {keys}"
        open_ones = [n for n in today if n["done_today"] < n["target"]]
        # The raised key is the first open one in the day's own order (`day_order`, lowest first) that does not wait for another square.
        in_order = sorted(open_ones, key=lambda n: n.get("day_order", 10**6))
        first = [n["node_id"] for n in in_order if not n.get("waits_behind")]
        assert raised[0]["id"] == first[0]
        served_today = {n["node_id"]: n for n in today}
        wants = sorted(
            i
            for i, n in served_today.items()
            if n["done_today"] < n["target"] and not n.get("waits_behind") and "done" in n.get("actions", [])
        )
        assert sorted(k["id"] for k in keys if k["done"]) == wants, (
            "every open key that can be done carries its own Done key"
        )
        assert [k for k in keys if k["id"] == raised[0]["id"]][0]["done"], "the raised key carries the wide Done"
        assert all(w >= 44 and h >= 44 for w, h in (k["box"] for k in keys)), keys
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "the page scrolls sideways"
        assert errors == []
    finally:
        context.close()


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_the_layout_the_tray_stands_under_the_board_and_the_raised_key_with_its_done_is_on_the_first_screen(
    browser, shared, screen, scheme
):
    if shared.grid != "doug":
        pytest.skip("the first-screen budget is pinned on Doug's grid")
    context, page, _ = open_page(browser, shared.base, screen, scheme)
    try:

        def rect(sel):
            return page.eval_on_selector(
                sel,
                "e => { const r = e.getBoundingClientRect(); return {l: r.left, t: r.top, r: r.right, b: r.bottom}; }",
            )

        height = page.evaluate("innerHeight")
        width = page.evaluate("innerWidth")
        board, tray = rect('[role="grid"]'), rect("[data-tray]")
        assert tray["t"] >= board["b"] - 1, "the tray sits under the board"
        done = rect("[data-tray] .is-next .done")
        assert done["b"] <= height, f"the raised key's Done is below the first screen: {done} on a screen {height} high"
        if screen.startswith("desktop"):
            poll(lambda: page.query_selector("[data-why-column] [data-why-chain]"))
            column = rect("[data-why-column]")
            assert column["l"] >= board["r"], "the why-column is beside the board, on its right"
            assert page.eval_on_selector("[data-why-line]", "e => getComputedStyle(e).display") == "none"
        else:
            poll(lambda: page.is_visible("[data-why-line] [data-reason]"))
            keys = page.evaluate(
                "() => [...document.querySelectorAll('[data-tray-key]')].map((e) => { const r = e.getBoundingClientRect(); return [r.left, r.right]; })"
            )
            assert keys and all(r <= width for _, r in keys), f"a key of the day is off the right edge: {keys}"
            line, raised = rect("[data-why-line]"), rect("[data-tray] .is-next")
            assert line["t"] >= raised["b"] - 1, "the why-line is under the raised key"
            assert line["b"] <= height, f"the why-line is below the first screen: {line}"
            assert page.query_selector("[data-why-column]") is None
    finally:
        context.close()


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_a_key_of_a_milestone_or_a_quest_reads_its_next_steps_title_with_the_toward_line(
    browser, shared, screen, scheme
):
    if shared.grid != "doug":
        pytest.skip("the keys are pinned on Doug's grid")
    context, page, _ = open_page(browser, shared.base, screen, scheme)
    try:
        today = {n["node_id"]: n for n in counted_today(shared.get("/api/day"))}
        keys = page.evaluate(
            "() => [...document.querySelectorAll('[data-tray-node]')].map((e) => ({id: e.dataset.trayNode, title: e.querySelector('[data-tray-title]').textContent, toward: e.querySelector('[data-tray-toward]').textContent}))"
        )
        for k in keys:
            node = today[k["id"]]
            step = (node.get("next_step") or {}).get("title")
            if step:
                assert k["title"] == step and k["toward"] == f"Toward: {node['title']}", (k, node["title"])
            else:
                assert k["title"] == node["title"] and k["toward"] == "", k
    finally:
        context.close()


# ------------------------------------------------------------------------------------------------ 3. Done on a key


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_done_on_the_raised_key_records_it_and_the_raised_key_keeps_its_place_until_it_is_done(
    browser, fresh, screen, scheme
):
    context, page, errors = open_page(browser, fresh.base, screen, scheme)
    try:
        before = tray_state(page)
        first = before[0]
        # The first key is the day's first open square in its own order (`day_order`): on Doug's grid a Milestone at 1 of 3, which stays first until its three are done.
        assert first["next"] and first["id"] == "checkout-works-on-the" and first["count"] == "1 of 3 today"
        press(page, page.locator(f'[data-tray-node="{first["id"]}"] .done'), screen)
        poll(lambda: {k["id"]: k for k in tray_state(page)}[first["id"]]["count"] == "2 of 3 today")
        after = {k["id"]: k for k in tray_state(page)}
        assert after[first["id"]]["next"], f"still open, still the raised key: {after}"
        served = {n["node_id"]: n for n in fresh.get("/api/day")["nodes"]}
        assert served[first["id"]]["done_today"] == 2, "the service recorded the Done"
        assert page.evaluate("document.activeElement && document.activeElement.closest('[data-tray]') !== null"), (
            "focus stays in the tray"
        )
        assert errors == []
    finally:
        context.close()


# ------------------------------------------------------------------------------------------------ 4. why it matters


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_the_why_shows_the_chain_to_the_main_goal_with_every_reason(browser, shared, screen, scheme):
    if shared.grid != "doug":
        pytest.skip("the chain is pinned on Doug's grid")
    context, page, _ = open_page(browser, shared.base, screen, scheme)
    try:
        raised = page.evaluate(
            "document.querySelector('[data-tray] .is-next').dataset.trayNode"
        )  # the day's first open key (its own order), whichever square that is
        chain = shared.get(f"/api/chain?node={raised}")
        path = chain["paths"][0]
        reasons = [h["reason"] for h in path]
        assert len(reasons) >= 2 and all(reasons)
        if screen.startswith("desktop"):
            poll(lambda: page.query_selector("[data-why-column] [data-why-chain] [data-reason]"))
            shown = page.eval_on_selector_all(
                "[data-why-column] [data-chain-node]",
                "els => els.map((e) => ({node: e.dataset.chainNode, reason: e.querySelector('[data-reason]').childNodes[0].textContent, title: e.querySelector('.wc-title').textContent}))",
            )
            assert [s["node"] for s in shown] == [h["to"] for h in path]
            assert [s["reason"] for s in shown] == reasons
            assert [s["title"] for s in shown] == [h["title"] for h in path]
            assert shown[-1]["node"] == chain["centre"]["id"], "the chain ends at the main goal"
            assert page.inner_text("[data-why-column]").strip()
        else:
            poll(lambda: page.is_visible("[data-why-line] [data-reason]"))
            text = page.inner_text("[data-why-line]")
            assert reasons[0] in text and path[-1]["title"] in text, text
    finally:
        context.close()


# ------------------------------------------------------------------------------------------------ 5. the relief

WALL = """(el) => {
  const h = parseFloat(el.style.getPropertyValue('--h'));
  const steps = [...el.style.getPropertyValue('--wall').matchAll(/(-?[\\d.]+)px (-?[\\d.]+)px 0 (#[0-9a-fA-F]{6})/g)].map((m) => [parseFloat(m[1]), parseFloat(m[2]), m[3]]);
  const own = el.getBoundingClientRect();
  const covers = [...el.querySelectorAll('*')].filter((c) => {
    if (c.closest('svg') || c.classList.contains('mk') || c.closest('.mk')) return false;
    const r = c.getBoundingClientRect();
    const bg = getComputedStyle(c).backgroundColor;
    return bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent' && r.width >= own.width * 0.9 && r.height >= own.height * 0.9;
  }).length;
  // On the 9x9 the page draws the block on the square's own ::before (face and wall in one element, lifted together); a key draws it on itself.
  const shadow = getComputedStyle(el, el.closest('.board') ? '::before' : null).boxShadow;
  return {h, steps, covers, face: getComputedStyle(el).backgroundColor, shadow, across: parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--relief-side-across-per-down'))};
}"""


def lum(rgb_or_hex):
    if rgb_or_hex.startswith("#"):
        nums = [int(rgb_or_hex[i : i + 2], 16) for i in (1, 3, 5)]
    else:
        nums = [float(x) for x in re.findall(r"[\d.]+", rgb_or_hex)[:3]]
    return sum(nums)


def assert_one_solid_block(info, label):
    h, steps = info["h"], info["steps"]
    assert h > 0 and steps, f"{label}: no wall at all: {info}"
    whole = [s for s in steps if abs(s[1] - round(s[1])) < 1e-6]
    assert [round(s[1]) for s in whole] == list(range(1, math.floor(h + 1e-6) + 1)), (
        f"{label}: the wall is not one stack of 1 px steps: {steps}"
    )
    if h - math.floor(h) > 1e-6:
        assert abs(steps[-1][1] - h) < 0.01, f"{label}: a fractional height ends its wall at the fraction: {steps}"
    for x, y, _ in steps:
        assert abs(x - info["across"] * y) < 0.2, (
            f"{label}: a wall step is not down and to the right by the page's slope: {steps}"
        )
    assert len({s[2] for s in steps}) == 1, f"{label}: the wall is one colour: {steps}"
    assert lum(steps[0][2]) < lum(info["face"]), f"{label}: the wall is darker than the face"
    assert info["covers"] == 0, f"{label}: a second layer covers the block"
    drawn = re.findall(r"rgb\([^)]*\) (-?[\d.]+)px (-?[\d.]+)px 0px 0px", info["shadow"])
    assert len(drawn) >= len(steps), f"{label}: the wall is drawn by the element's own box-shadow: {info['shadow']}"


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_a_square_is_one_solid_block_and_its_wall_rises_with_the_count_on_the_board_and_in_the_tray(
    browser, fresh, screen, scheme
):
    context, page, _ = open_page(browser, fresh.base, screen, scheme)
    try:
        node = "laptop-shut-at-7"
        page.wait_for_timeout(
            500
        )  # the first paint's transitions (about 280 ms) have ended: the computed shadow is the drawn one
        key = page.locator(f'[data-tray-node="{node}"] [data-tray-key]')
        square = page.locator(f'.board [role="gridcell"][data-node="{node}"]').first
        low = {"key": key.evaluate(WALL), "square": square.evaluate(WALL)}
        for label, info in low.items():
            assert_one_solid_block(info, f"{label} at 0 of 1")
            assert info["h"] == 2 and len(info["steps"]) == 2, f"{label} at 0 of 1 stands at 2 px: {info['h']}"
        assert low["key"]["face"] == low["square"]["face"], "a key has its square's face"
        # a Milestone is flush with a 1.5 px wall that never rises by itself: the same block, a fractional step
        ms = page.locator('[data-tray-node="checkout-works-on-the"] [data-tray-key]').evaluate(WALL)
        assert_one_solid_block(ms, "the Milestone key")
        assert ms["h"] == 1.5 and ms["steps"][-1][1] == 1.5
        press(
            page, key, screen
        )  # the Habit is not the raised key (the Milestone is first in the day's order): its Done is in its panel
        press(page, page.locator('.panel button[data-action="done"]').first, screen)
        poll(lambda: key.evaluate(WALL)["h"] > 2)
        page.wait_for_timeout(500)
        high = {"key": key.evaluate(WALL), "square": square.evaluate(WALL)}
        for label, info in high.items():
            assert_one_solid_block(info, f"{label} at 1 of 1")
            assert info["h"] == 5 and len(info["steps"]) == 5, f"{label} at 1 of 1 stands at 5 px: {info['h']}"
        assert high["key"]["face"] == high["square"]["face"], (
            "the raised key and the board's square still have one face"
        )
        assert high["key"]["face"] != low["key"]["face"], "the face moved toward green with the count"
    finally:
        context.close()
