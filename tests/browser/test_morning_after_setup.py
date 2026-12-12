# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""The morning page after a setup that is not finished. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Pinned: with an AI connected the setup is one quiet line above the board (Today's tray stands under the board) and its question opens only on "See the next question"; with no AI connected the Home card is as it was;
with an AI connected and the setup finished there is no setup card; neither case shows "Not set up yet" once a goal is on the grid; the centre's Why shows the centre's own why.
"""

import os

import pytest
from support_grid_pages import at_view, choose, get_day, open_page, open_panel, serve, wait_until
from support_page_steps import Page, browser  # noqa: F401  (the fixture, by its exact name)
from support_store import set_setting
from test_setup_goals_choice import served

from conftest import mod

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)

FOLD = "#setup-home [data-fold]"
SAY = "#setup-home [data-say]"


def going_on(world):
    """The setup is not finished: its day mark is gone, its saved words stay."""
    set_setting(world.store, "setup_complete_on", None)


def disconnect(world):
    out = mod("ops.connections").revoke_ai(world.store, {"connection_id": world.connection}, actor="person", via="web")
    assert out["ok"], out


def test_with_an_ai_the_setup_is_one_line_under_today_and_the_question_waits(browser, tmp_path):
    with served(tmp_path) as (url, world, _needs):
        going_on(world)
        page = Page(browser, url)
        try:
            page.need(FOLD)
            assert page.page.locator(".not-set-up").count() == 0, "the line says to start a setup that is going on"
            assert page.page.locator(FOLD).first.inner_text().strip() == (
                "Your setup goes on with your AI, whenever you next talk. If your AI drifts, say: refocus."
            )
            assert page.page.locator(SAY).count() == 0, "the question is on show before it is asked for"
            assert page.page.evaluate(
                "() => !!(document.querySelector('section.tray').compareDocumentPosition(document.querySelector('#setup-home')) & Node.DOCUMENT_POSITION_PRECEDING)"
            ), "the card is not in the page's top block, above the board that Today's tray stands under"
            assert page.errors == []
        finally:
            page.close()


def test_the_key_opens_the_question_and_the_fold_line_goes(browser, tmp_path):
    with served(tmp_path) as (url, world, _needs):
        going_on(world)
        page = Page(browser, url)
        try:
            page.need(FOLD)
            page.hit("#setup-home [data-unfold]")
            assert page.need(SAY).first.inner_text().strip()
            assert page.page.locator(FOLD).count() == 0
            assert page.errors == []
        finally:
            page.close()


def test_with_no_ai_the_home_card_asks_at_once_as_before(browser, tmp_path):
    with served(tmp_path) as (url, world, _needs):
        going_on(world)
        disconnect(world)
        page = Page(browser, url)
        try:
            assert page.need(SAY).first.inner_text().strip()
            assert page.page.locator(FOLD).count() == 0
            assert page.errors == []
        finally:
            page.close()


def test_with_an_ai_and_a_finished_setup_there_is_no_card_and_no_line(browser, tmp_path):
    with served(tmp_path) as (url, _world, _needs):
        page = Page(browser, url)
        try:
            page.settle()
            assert page.page.locator("#setup-home").count() == 0
            assert page.page.locator(".not-set-up").count() == 0
            assert page.errors == []
        finally:
            page.close()


def test_the_centres_why_is_its_own_why_never_no_way_up(browser, tmp_path):
    with serve(tmp_path) as url:
        context, page = open_page(browser, url, "desktop")
        try:
            cell = next(c["cell"] for c in get_day(url)["cells"] if c["node_id"] == "g-kitchen")
            open_panel(page, f'[data-view="overview"] [data-cell="{cell}"]', False)
            choose(page, "Why", False)
            at_view(page, "square")
            assert wait_until(
                lambda: (
                    page.locator(
                        '[data-view="square"] [data-why] [data-chain-node], [data-view="square"] .why-none'
                    ).count()
                    > 0
                )
            ), "choosing Why shows nothing"
            assert page.locator('[data-view="square"] .why-none').count() == 0
            assert page.locator('[data-view="square"] [data-chain-node="g-kitchen"]').count() == 1
        finally:
            context.close()
