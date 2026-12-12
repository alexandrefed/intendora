"""The sheet of a square whose title is a short form shows the person's whole words under its status line: "In your words: ...".
BROWSER TEST MACHINE ONLY. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_sheet_in_your_words.py

A square without whole words beside its title shows no such line. The words wrap whole: nothing is clipped and the sheet does not scroll sideways. Phone (390x844, touch) and desktop (1280x800), light and dark.
"""

import pytest
from support_grid_pages import browser_only, chromium, open_panel
from test_every_title_reads import open_view, serve_store

pytestmark = browser_only

SAID = "I would like to paste the Stripe checkout link into the upgrade button and then run one test charge on my own card before anybody else sees it, so that nothing surprising happens"
SHORT = "checkout-works-on-the"
PLAIN = "laptop-shut-at-7"


def prepare(store):
    rows = store.query(
        "MATCH (n:Milestone {id: $id}) SET n.title_original = $said RETURN n.id AS id", {"id": SHORT, "said": SAID}
    )
    assert rows == [{"id": SHORT}]


def open_sheet(page, node_id, phone):
    page.evaluate(
        '(id) => document.querySelector(`[data-view="overview"] [data-node="${id}"]`)?.scrollIntoView({block: \'center\'})',
        node_id,
    )
    open_panel(page, f'[data-view="overview"] [data-node="{node_id}"]', phone)


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_the_sheet_shows_the_whole_words_when_the_title_is_a_short_form(tmp_path, viewport, scheme):
    phone = viewport == "phone"
    with serve_store(tmp_path, "doug", prepare) as url, chromium() as browser:
        context, page = open_view(browser, url, viewport, scheme)
        try:
            open_sheet(page, SHORT, phone)
            line = page.locator("[data-in-your-words]")
            line.wait_for(state="visible")
            assert line.inner_text() == f"In your words: {SAID}"
            after = page.evaluate(
                "() => { const l = document.querySelector('[data-in-your-words]'); return l.previousElementSibling && l.previousElementSibling.hasAttribute('data-status'); }"
            )
            assert after, "the line sits right after the status line"
            whole = page.evaluate(
                "() => { const l = document.querySelector('[data-in-your-words]'); return [l.scrollHeight <= l.clientHeight + 1, document.documentElement.scrollWidth <= window.innerWidth + 1]; }"
            )
            assert whole == [True, True], "the words wrap whole and the sheet does not scroll sideways"
        finally:
            context.close()


@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_a_square_without_whole_words_shows_no_such_line(tmp_path, viewport):
    phone = viewport == "phone"
    with serve_store(tmp_path, "doug", prepare) as url, chromium() as browser:
        context, page = open_view(browser, url, viewport, "light")
        try:
            open_sheet(page, PLAIN, phone)
            page.wait_for_selector("[data-status]", state="visible")
            page.wait_for_timeout(600)
            assert page.locator("[data-in-your-words]").count() == 0
        finally:
            context.close()
