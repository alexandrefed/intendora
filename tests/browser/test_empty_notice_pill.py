"""No empty dark pill under the date: a notice with no words takes no room and shows nothing.
BROWSER TEST MACHINE ONLY. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q -p no:cacheprovider tests/browser/test_empty_notice_pill.py

Found 1 Dec 2026 in the README picture of the 3x3 view: an empty dark pill sat under the date. `.notice.problem { display: block }` is as specific as,
and later than, `.notice:empty { display: none }`, so the empty problem line of a freshly opened page was drawn as a 16 px dark pill.
The test reads the page as a person sees it, at 390 and at 1280, on the overview and inside a block: every `.notice` that holds no text has
display none, and no `.notices` child with no text has a height.
"""

import pytest
import support_look as look
from support_grid_pages import at_view, browser_only, chromium, tap

pytestmark = browser_only

VIEWPORTS = [pytest.param("phone", id="390"), pytest.param("desktop", id="1280")]

READ = """() => [...document.querySelectorAll('.notices > *')].map((e) => ({
  id: e.id, text: e.textContent.trim(), display: getComputedStyle(e).display, h: e.getBoundingClientRect().height,
}))"""


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


@pytest.fixture(scope="module")
def url(tmp_path_factory):
    with look.serve(tmp_path_factory.mktemp("emptynotice"), look.look_grid()) as u:
        yield u


def assert_no_empty_pill(page):
    notices = page.evaluate(READ)
    assert notices, "the notices band holds no notice lines at all"
    for n in notices:
        if not n["text"]:
            assert n["display"] == "none" and n["h"] == 0, f"an empty notice line #{n['id']} is drawn: {n}"


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_an_opened_page_draws_no_empty_notice_pill(browser, url, viewport):
    context, page = look.open_page(browser, url, viewport, "light")
    try:
        assert_no_empty_pill(page)
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_block_opened_draws_no_empty_notice_pill(browser, url, viewport):
    context, page = look.open_page(browser, url, viewport, "light")
    try:
        tap(page, page.locator('[data-view="overview"] [data-node="g-health"]').first, viewport == "phone")
        at_view(page, "block")
        assert_no_empty_pill(page)
    finally:
        context.close()
