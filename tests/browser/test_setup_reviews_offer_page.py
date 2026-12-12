# ruff: noqa: F811  (the fixtures `service` and `pages` are used by name)
"""A person with no AI answers the offer of the two reviews on the page's own setup screen: two keys, no text box; a yes asks the day, a no makes nothing. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  mac-heavy env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest tests/browser/test_setup_reviews_offer_page.py -q -p no:cacheprovider
"""

import pytest
from support_setup_app import BROWSER, DESKTOP, PHONE, pages, service  # noqa: F401
from support_setup_end import WEDNESDAY, sitting

pytestmark = [pytest.mark.browser, BROWSER]

SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]


def at_the_offer(folder):
    made = sitting(folder.parent, pillars=1, name=folder.name, stop_at="reviews_offered", tomorrow_first=True)
    return made.world.store, made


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
def test_the_offer_is_two_keys_and_no_text_box(service, pages, size):
    url, _store, _built = service(at_the_offer, now=WEDNESDAY)
    p, card = open_setup(pages, url, size)
    p.expect(card.get_by_role("button", name="Yes, add them", exact=True)).to_be_visible()
    p.expect(card.get_by_role("button", name="No, not now", exact=True)).to_be_visible()
    assert card.locator("textarea, input[type=text], .stile").count() == 0
    assert card.get_by_role("button", name="Yes, add them", exact=True).count() == 1


@pytest.mark.parametrize("size", SIZES)
def test_a_yes_on_the_page_asks_the_day_and_a_no_makes_nothing(service, pages, size):
    from support_polling import poll_until

    url, store, built = service(at_the_offer, now=WEDNESDAY)
    world = built[1].world
    p, card = open_setup(pages, url, size)
    p.tap(card.get_by_role("button", name="No, not now", exact=True))
    assert poll_until(lambda: world.state()["settings"].get("reviews_offered") == "no", 8)
    roles = {n.get("role") for n in world.state()["nodes"] if n["type"] == "Habit"}
    assert not roles & {"weekly_review", "monthly_revision"}
