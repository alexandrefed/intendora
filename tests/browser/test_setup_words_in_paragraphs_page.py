# ruff: noqa: F811  (the fixtures `service` and `pages` are used by name)
"""The setup screen draws the question's words as paragraphs: the title, each method text on its own, the question last. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  mac-heavy env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest tests/browser/test_setup_words_in_paragraphs_page.py -q -p no:cacheprovider
"""

from pathlib import Path

import pytest
from support_g_world import World
from support_setup_app import BROWSER, DESKTOP, NOW_MON, PHONE, pages, service  # noqa: F401

pytestmark = [pytest.mark.browser, BROWSER]


def empty(folder):
    world = World.open(Path(folder))
    world.ai(  # the next question is the first to use the method's terms
        {
            "type": "Goal",
            "fields": {
                "title": "Row across the lake",
                "role": "centre",
                "told_as": "Across.",
                "target_date": "2027-04",
            },
        }
    )
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is", "path_kept_on": "2026-12-09"}})
    return world.store


@pytest.mark.parametrize("size", [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")])
def test_the_first_question_is_a_title_then_a_paragraph_for_each_method_text_then_the_question(service, pages, size):
    url, _store, _ = service(empty, now=NOW_MON)
    p = pages(url, size=size)
    p.load()
    unfold = p.page.locator("#setup-home [data-unfold]")
    if unfold.count():
        unfold.click()
    say = p.page.locator("[data-say]").first
    say.wait_for()
    paragraphs = say.locator("p")
    assert paragraphs.count() >= 3, say.inner_text()
    assert "stext-lead" in paragraphs.first.get_attribute("class")
    assert "stext-ask" in paragraphs.last.get_attribute("class")
    text = say.inner_text()
    assert "?." not in text
