# ruff: noqa: F811  (the fixtures `service` and `pages` are used by name)
"""Menu, Setup questions on a grid whose setup is finished never opens the first question again. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  mac-heavy env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest tests/browser/test_setup_questions_on_a_finished_grid_page.py -q -p no:cacheprovider
"""

import pytest
from support_first_day import first_day_store
from support_setup_app import BROWSER, DESKTOP, NOW_MON, PHONE, pages, service  # noqa: F401

pytestmark = [pytest.mark.browser, BROWSER]


@pytest.mark.parametrize("size", [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")])
def test_the_menu_row_shows_a_finished_setup_and_not_its_first_question(service, pages, size):
    url, _store, _ = service(first_day_store(due=True), now=NOW_MON)
    p = pages(url, size=size)
    p.tap(p.page.get_by_role("button", name="Menu"))
    p.tap(p.page.locator("button.row", has_text="Setup questions").first)
    p.page.wait_for_timeout(1200)
    text = p.page.locator("body").inner_text()
    assert "It sounds like you don't have a goal yet" not in text and "the setup takes this path" not in text
