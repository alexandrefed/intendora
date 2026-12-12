"""The ramp, the gold and night to sea on a served page. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_ramp_on_the_page.py

An important-and-urgent Habit with a count of 3 walks ramp-0, ramp-1, ramp-2 and ends on ramp-4 after the third Done; a Habit of neither
kind with a count of 2 starts on ramp-1 and ends on ramp-4; the main goal is gold; the ring Goals wear the eight "night to sea" pillars
clockwise from the top left, and a pillar has the same colour in the middle block and at the centre of its own block; Settings has no
Palette row. Colours are read from design/tokens.json, none is typed here. Every check runs at 390 and 1280 px, light and dark.
"""

import json
import os
import pathlib

import pytest
from support_look import COMBOS, look_grid, open_page, person_done, rgb_of, serve
from support_polling import poll_until

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

TOKENS = json.loads((pathlib.Path(__file__).resolve().parents[2] / "design" / "tokens.json").read_text())["colors"]
RING = ["4-4", "4-5", "4-6", "5-6", "6-6", "6-5", "6-4", "5-4"]  # clockwise from the top left, around the main goal
FACE = '[role="gridcell"][data-node="%s"]'


def rgb_hex(hexstr):
    return tuple(int(hexstr[i : i + 2], 16) for i in (1, 3, 5))


def near(got, want):
    return max(abs(a - b) for a, b in zip(got, want, strict=True)) <= 2


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def face_of(page, node_id):
    return rgb_of(page.eval_on_selector(FACE % node_id, "e => getComputedStyle(e).backgroundColor"))


def reload(page):
    page.reload(wait_until="load")
    poll_until(lambda: page.locator('[role="gridcell"]').count() >= 81, 15)


@pytest.mark.parametrize(("viewport", "scheme"), COMBOS)
def test_a_count_walks_the_ramp_by_priority_and_ends_green(tmp_path, browser, viewport, scheme):
    suffix = "-dark" if scheme == "dark" else ""

    def stop(i):
        return rgb_hex(TOKENS[f"ramp-{i}{suffix}"])

    with serve(tmp_path, look_grid()) as url:
        context, page = open_page(browser, url, viewport, scheme)
        try:
            # important and urgent, a count of 3: ramp-0, ramp-1, ramp-2, then green
            for presses, index in enumerate((0, 1, 2, 4)):
                if presses:
                    person_done(url, "h-count", f"ramp-iu-{presses}")
                    reload(page)
                assert near(face_of(page, "h-count"), stop(index)), (presses, face_of(page, "h-count"), stop(index))
            # neither, a count of 2: ramp-1, ramp-2, then green
            for presses, index in enumerate((1, 2, 4)):
                if presses:
                    person_done(url, "h-plain", f"ramp-n-{presses}")
                    reload(page)
                assert near(face_of(page, "h-plain"), stop(index)), (presses, face_of(page, "h-plain"), stop(index))
            # a one-press square of neither kind: ramp-1 then green
            assert near(face_of(page, "h-over"), stop(1))
            person_done(url, "h-over", "ramp-over")
            reload(page)
            assert near(face_of(page, "h-over"), stop(4))
        finally:
            context.close()


@pytest.mark.parametrize(("viewport", "scheme"), COMBOS)
def test_the_main_goal_is_gold_and_the_ring_goals_are_night_to_sea_in_order(tmp_path, browser, viewport, scheme):
    suffix = "-dark" if scheme == "dark" else ""
    with serve(tmp_path, look_grid()) as url:
        context, page = open_page(browser, url, viewport, scheme)
        try:
            ground = page.evaluate(
                """() => [...document.querySelectorAll('[role="gridcell"]')].map(el => ({
                  cell: el.dataset.cell, node: el.dataset.node || null, goal: el.classList.contains('goal'),
                  own: el.style.getPropertyValue('--goal').trim().toUpperCase()}))"""
            )
            by_cell = {sq["cell"]: sq for sq in ground}
            assert by_cell["5-5"]["own"] == TOKENS[f"goal-main{suffix}"].upper(), by_cell["5-5"]
            seen = 0
            for position, cell in enumerate(RING):
                sq = by_cell[cell]
                if not (sq["node"] and sq["goal"]):
                    continue
                seen += 1
                assert sq["own"] == TOKENS[f"pillar-{position + 1}{suffix}"].upper(), (cell, sq)
            assert seen >= 3, "the demo ring holds at least three Goals"
            # one node, one colour: a pillar wears the same colour in the middle block and at the centre of its own block
            for node in {sq["node"] for sq in ground if sq["goal"] and sq["node"]} - {by_cell["5-5"]["node"]}:
                colours = {sq["own"] for sq in ground if sq["node"] == node}
                assert len(colours) == 1, (node, colours)
            # none of the eight is the old pale lilac
            assert all(sq["own"] != "#EBD3F5" for sq in ground)
        finally:
            context.close()


def test_settings_has_no_palette_row(tmp_path, browser):
    with serve(tmp_path, look_grid()) as url:
        context, page = open_page(browser, url, "desktop", "light")
        try:
            page.get_by_role("button", name="Menu", exact=True).first.click()
            page.get_by_role("menuitem", name="Settings", exact=True).click()
            page.get_by_role("heading", name="Settings", exact=True).wait_for(timeout=10000)
            assert page.get_by_text("Time zone").count() >= 1, "the Settings screen is open"
            assert page.get_by_text("Palette", exact=False).count() == 0
        finally:
            context.close()
