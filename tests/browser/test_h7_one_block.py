"""One 3x3 until the goal has two sides, and what the person met kept in the store. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run: mac-heavy env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest tests/browser/test_h7_one_block.py -q -p no:cacheprovider

Pinned: with one pillar the page holds that pillar's 3x3 and Today (no 81 squares drawn, the arrows and the minimap away, the Overview key there); with none, the main goal's 3x3; a second
pillar brings the 9x9 and one line, once; on a phone the starting 3x3 does not fold Today; a kind's line shown in one browser is not shown in a second one with empty storage.
"""

import pytest
from support_g_world import World
from support_page_steps import BROWSER
from support_polling import poll_until
from support_setup_app import PHONE
from support_setup_end import WEDNESDAY

pytest_plugins = ["support_setup_app"]  # the fixtures `service` and `pages`
pytestmark = [pytest.mark.browser, BROWSER]

CENTRE = {"title": "Row across the lake", "role": "centre", "test_of_done": "The boat touches the far jetty"}
LINE = "Your main goal has more than one side. Here is the whole grid."


def goal_alone(path):
    world = World.open(path)
    world.clock = WEDNESDAY
    world.ai({"type": "Goal", "fields": CENTRE})
    return world.store


def one_pillar(path):
    world = World.open(path)
    world.clock = WEDNESDAY
    centre = world.ai({"type": "Goal", "fields": CENTRE})["result"]["node"]["id"]
    boat = world.ai(
        {
            "type": "Goal",
            "fields": {"title": "The boat", "role": "pillar", "lasting": True},
            "reason": "A sound boat crosses",
        }
    )["result"]["node"]["id"]
    for title in ("Sand the oars", "Patch the hull"):
        world.ai(
            {
                "type": "Step",
                "under": boat,
                "fields": {"title": title, "due_date": "2026-12-09"},
                "reason": "It keeps the boat safe",
            }
        )
    world.centre, world.boat = centre, boat
    return world.store, world


def visible(p, selector):
    return p.page.locator(selector).filter(visible=True).count()


def test_one_pillar_starts_in_its_3x3_with_today_and_the_overview_key(service, pages):
    url, _store, _world = service(one_pillar, now=WEDNESDAY)
    p = pages(url)
    assert poll_until(lambda: visible(p, '[data-view="block"]') == 1, 8)
    assert visible(p, ".board") == 0
    assert visible(p, '[data-view="block"] [role="gridcell"]') == 9
    assert visible(p, "[data-move]") == 0
    assert visible(p, '[data-action="overview"]') == 1  # nothing is locked: the whole board is one key away
    assert visible(p, ".tray") == 1


def test_the_overview_key_shows_the_whole_board_and_it_stays(service, pages):
    url, _store, _world = service(one_pillar, now=WEDNESDAY)
    p = pages(url)
    assert poll_until(lambda: visible(p, '[data-view="block"]') == 1, 8)
    p.tap(p.page.locator('[data-action="overview"]'))
    assert poll_until(lambda: visible(p, ".board") == 1 and visible(p, '[data-view="block"]') == 0, 8)
    assert visible(p, "[data-whole-board]") == 0  # the person asked for it; the line belongs to the second pillar


def test_a_goal_alone_starts_in_block_5(service, pages):
    url, _store, _built = service(goal_alone)
    p = pages(url)
    assert poll_until(
        lambda: p.page.locator('[data-view="block"][data-block="5"]').filter(visible=True).count() == 1, 8
    )
    assert visible(p, ".board") == 0


def test_a_second_pillar_brings_the_9x9_and_the_line_once(service, pages):
    url, store, built = service(one_pillar, now=WEDNESDAY)
    world = built[1]
    p = pages(url)
    assert poll_until(lambda: visible(p, '[data-view="block"]') == 1, 8)
    world.ai(
        {
            "type": "Goal",
            "fields": {"title": "The body", "role": "pillar", "lasting": True},
            "reason": "A rested body rows",
        }
    )
    p.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    assert poll_until(lambda: visible(p, ".board") == 1, 8)
    assert visible(p, '[data-view="block"]') == 0
    assert p.page.locator("[data-whole-board]").inner_text() == LINE
    assert poll_until(lambda: "whole_board" in (store.query("MATCH (s:Settings) RETURN s.met AS m")[0]["m"] or []), 8)
    top = p.page.eval_on_selector(".board", "e => e.getBoundingClientRect().top + scrollY")
    p.page.locator('.board [role="gridcell"][data-node]').first.tap()
    assert poll_until(lambda: p.page.locator('[role="dialog"]').filter(visible=True).count() >= 1, 8)
    assert (
        p.page.eval_on_selector(".board", "e => e.getBoundingClientRect().top + scrollY") == top
    )  # a sheet opening moves nothing above the board
    p.page.keyboard.press("Escape")
    p.load()
    assert poll_until(lambda: visible(p, ".board") == 1, 8)
    assert visible(p, "[data-whole-board]") == 0


def test_on_a_phone_the_starting_3x3_does_not_fold_today(service, pages):
    url, _store, _world = service(one_pillar, now=WEDNESDAY)
    p = pages(url, size=PHONE)
    assert poll_until(lambda: visible(p, '[data-view="block"]') == 1, 8)
    assert visible(p, ".tray .tk-cell") >= 2  # both Steps stay on Today


def test_a_kind_line_shown_in_one_browser_is_not_shown_in_a_second(service, pages):
    url, store, built = service(one_pillar, now=WEDNESDAY)
    world = built[1]
    step = next(n["id"] for n in world.state()["nodes"] if n["title"] == "Sand the oars")
    first = pages(url)
    assert poll_until(lambda: visible(first, '[data-view="block"]') == 1, 8)
    first.page.locator(f'[data-view="block"] [role="gridcell"][data-node="{step}"]').tap()
    assert poll_until(lambda: first.page.locator(".kind-line").count() == 1, 8)
    assert poll_until(lambda: "kind:step" in (store.query("MATCH (s:Settings) RETURN s.met AS m")[0]["m"] or []), 8)
    other = first.browser.new_context(
        viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True
    )  # empty storage, as a second device
    page = other.new_page()
    page.goto(url + "/app", timeout=30000)
    assert poll_until(lambda: page.locator('[data-view="block"]').filter(visible=True).count() == 1, 8)
    page.locator(f'[data-view="block"] [role="gridcell"][data-node="{step}"]').tap()
    assert poll_until(
        lambda: page.locator('[role="dialog"]').get_by_text("Sand the oars").filter(visible=True).count() >= 1, 8
    )
    assert page.locator(".kind-line").count() == 0
    other.close()
