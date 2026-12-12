# ruff: noqa: F811  (the fixtures `service` and `pages` are used by name)
"""The first Done ever recorded on a fresh store shows his sentence in the notice on the page, and the Done after an Undo does not repeat it. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  mac-heavy env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest tests/browser/test_first_done_notice_page.py -q -p no:cacheprovider
"""

import pytest
from support_first_day import first_day_store, press, the_first_day_is_open
from support_setup_app import BROWSER, DESKTOP, NOW_MON, PHONE, pages, service  # noqa: F401

pytestmark = [pytest.mark.browser, BROWSER]

SENTENCE = "The first one. Everything on this grid started as a sentence you wrote."


@pytest.mark.parametrize("size", [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")])
def test_the_first_done_on_a_fresh_store_shows_his_sentence_and_the_next_one_does_not_repeat_it(service, pages, size):
    build = first_day_store(due=True)
    url, _store, _ = service(build, now=NOW_MON)
    p = pages(url, size=size)
    the_first_day_is_open(p)
    habit = p.page.locator(
        ".board [data-node][data-type='habit']:visible, .blockwrap [data-node][data-type='habit']:visible"
    ).first.get_attribute("data-node")
    press(p, habit, "done")
    notice = p.page.get_by_text("Recorded.", exact=False).first
    p.expect(notice).to_be_visible()
    assert SENTENCE in p.page.locator("body").inner_text()
    p.tap(p.page.get_by_role("button", name="Undo").first)
    dialog = p.page.locator('[role="dialog"]')
    if dialog.count():
        p.tap(dialog.locator(".x"))
        p.expect(dialog).to_have_count(0)
    press(p, habit, "done")
    p.expect(p.page.get_by_text("Recorded.", exact=False).first).to_be_visible()
    assert p.page.locator("body").inner_text().count(SENTENCE) == 0
