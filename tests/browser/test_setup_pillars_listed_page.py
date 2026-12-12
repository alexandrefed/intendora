# ruff: noqa: F811  (the fixtures `service` and `pages` are used by name)
"""A list typed at the pillar questions of the setup screen becomes one pillar for each entry, not one pillar named with the whole list and not a note. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  mac-heavy env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest tests/browser/test_setup_pillars_listed_page.py -q -p no:cacheprovider
"""

from pathlib import Path

import pytest
from support_g_world import World
from support_polling import poll_until
from support_setup_app import BROWSER, DESKTOP, PHONE, pages, service  # noqa: F401
from support_setup_end import WEDNESDAY

pytestmark = [pytest.mark.browser, BROWSER]

SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]
LIST = "Writing every day, Getting honest readers, Finding a publisher"


def started(folder, *, with_pillar=False):
    world = World.open(Path(folder))
    world.clock = WEDNESDAY
    world.ai(
        {
            "type": "Goal",
            "fields": {
                "title": "I want to publish my first novel by next spring.",
                "role": "centre",
                "told_as": "A book out in the world.",
                "target_date": "2027-04",
                "test_of_done": "The book is published.",
            },
        }
    )
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is", "path_kept_on": "2026-12-09"}})
    if with_pillar:
        world.ai(
            {
                "type": "Goal",
                "fields": {"title": "Writing every day", "role": "pillar", "lasting": True},
                "reason": "It is how a book gets written.",
            }
        )
    return world


def build(with_pillar):
    def make(folder):
        made = started(folder, with_pillar=with_pillar)
        make.world = made
        return made.store

    return make


def open_setup(pages, url, size):
    p = pages(url, size=size, load=False)
    p.load()
    p.page.wait_for_selector("#board, .board, main", state="attached")
    card = p.page.locator("#setup-home, #setup").first
    unfold = p.page.locator("#setup-home [data-unfold]")
    if unfold.count():
        unfold.click()
    return p, card


def pillars(world):
    return sorted(n["title"] for n in world.state()["nodes"] if n["type"] == "Goal" and n.get("role") == "pillar")


@pytest.mark.parametrize("size", SIZES)
def test_a_typed_list_of_the_main_parts_is_one_pillar_for_each_entry(service, pages, size):
    make = build(False)
    url, _store, _ = service(make, now=WEDNESDAY)
    p, card = open_setup(pages, url, size)
    card.locator("textarea").first.fill(LIST)
    p.tap(card.get_by_role("button", name="Next", exact=True))
    expected = ["Finding a publisher", "Getting honest readers", "Writing every day"]
    assert poll_until(lambda: pillars(make.world) == expected, 8), pillars(make.world)


@pytest.mark.parametrize("size", SIZES)
def test_the_other_goals_named_become_pillars_and_not_a_note(service, pages, size):
    make = build(True)
    url, _store, _ = service(make, now=WEDNESDAY)
    world = make.world
    nxt = world.needs("page")["next"]
    assert (nxt["save"] or {}).get("answers") == "4.o1" or (nxt["save"] or {}).get("type") == "Note", nxt["save"]
    p, card = open_setup(pages, url, size)
    card.locator("textarea").first.fill("Getting honest readers\nFinding a publisher")
    p.tap(card.get_by_role("button", name="Next", exact=True))
    expected = ["Finding a publisher", "Getting honest readers", "Writing every day"]
    assert poll_until(lambda: pillars(world) == expected, 8), pillars(world)
    assert not [n for n in world.state()["nodes"] if n["type"] == "Note"]


@pytest.mark.parametrize("size", SIZES)
def test_next_on_an_empty_date_question_says_to_pick_a_month_not_to_write(service, pages, size):
    def make(folder):
        world = World.open(Path(folder))
        world.clock = WEDNESDAY
        world.ai({"type": "Goal", "fields": {"title": "Row across the lake", "role": "centre", "told_as": "Across."}})
        world.ai({"id": "settings", "fields": {"path": "kept_as_it_is", "path_kept_on": "2026-12-09"}})
        return world.store

    url, _store, _ = service(make, now=WEDNESDAY)
    p, card = open_setup(pages, url, size)
    if not card.locator("input[type=month]").count():
        pytest.skip("the open question is not a date on this build")
    p.tap(card.get_by_role("button", name="Next", exact=True))
    assert "Pick a month" in card.locator(".sstatus").inner_text()
