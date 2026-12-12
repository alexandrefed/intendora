# ruff: noqa: F811  (the fixtures `service` and `pages` are used by name)
"""The worst-day question and a Habit's days are answered on the setup screen by picking tiles, never by typing an id. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  mac-heavy env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest tests/browser/test_setup_page_choices_page.py -q -p no:cacheprovider
"""

import pytest
from support_polling import poll_until
from support_setup_app import BROWSER, DESKTOP, PHONE, pages, service  # noqa: F401
from support_setup_end import WEDNESDAY, sitting

pytestmark = [pytest.mark.browser, BROWSER]

SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]


def at(field):
    def build(folder):
        made = sitting(folder.parent, pillars=1, name=folder.name, stop_at=field, tomorrow_first=True)
        return made.world.store, made

    return build


def open_setup(pages, url, size):
    p = pages(url, size=size, load=False)
    p.load()
    p.page.wait_for_selector("#board, .board, main", state="attached")
    card = p.page.locator("#setup-home, #setup").first
    unfold = p.page.locator("#setup-home [data-unfold]")
    if unfold.count():
        unfold.click()
    return p, card


@pytest.mark.parametrize("size", SIZES)
def test_the_worst_day_is_picked_among_the_habits_and_saved_as_those_habits(service, pages, size):
    url, _store, built = service(at("worst_day"), now=WEDNESDAY)
    world = built[1].world
    habits = [n for n in world.state()["nodes"] if n["type"] == "Habit" and not n.get("role")]
    p, card = open_setup(pages, url, size)
    p.expect(card.locator(".stile").first).to_be_visible()
    assert card.locator("textarea").count() == 0, "no bare text box"
    assert card.locator(".stile").count() == len(habits)
    p.expect(card.get_by_role("button", name="Not yet known", exact=True)).to_be_visible()
    p.page.screenshot(
        path=f"/private/tmp/claude-501/s/693927098727/scratchpad/worst-{p.page.viewport_size['width']}.png"
    )
    p.tap(card.locator(".stile").first)
    p.tap(card.get_by_role("button", name="Next", exact=True))
    assert poll_until(lambda: world.state()["settings"].get("worst_day") == [habits[0]["id"]], 8)


@pytest.mark.parametrize("size", SIZES)
def test_the_days_of_a_habit_are_picked_on_day_tiles(service, pages, size):
    url, _store, built = service(at("schedule"), now=WEDNESDAY)
    world = built[1].world
    habit = built[1].stopped["save"]["id"]
    p, card = open_setup(pages, url, size)
    p.expect(card.get_by_role("button", name="Monday", exact=True)).to_be_visible()
    assert card.locator("textarea").count() == 0
    p.page.screenshot(
        path=f"/private/tmp/claude-501/s/693927098727/scratchpad/days-{p.page.viewport_size['width']}.png"
    )
    p.tap(card.get_by_role("button", name="Monday", exact=True))
    p.tap(card.get_by_role("button", name="Thursday", exact=True))
    p.tap(card.get_by_role("button", name="Next", exact=True))
    assert poll_until(lambda: world.node(habit).get("schedule_weekdays") == ["monday", "thursday"], 8)
