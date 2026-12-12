# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""R9 of the first walk round: on any day the setup has a question waiting (here a later part's), Home shows it above the grid, the same card as the setup screen. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1)."""

import os

import pytest
from support_page_steps import Page, browser  # noqa: F401  (the fixture, by its exact name)
from test_setup_goals_choice import served

from conftest import mod

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)


def test_home_shows_the_next_question_above_the_grid_and_nothing_else_of_the_setup(browser, tmp_path):
    with served(tmp_path) as (url, world, needs):
        # no AI connected: the card asks at once (with an AI it folds away, see test_morning_after_setup)
        mod("ops.connections").revoke_ai(world.store, {"connection_id": world.connection}, actor="person", via="web")
        page = Page(browser, url)
        try:
            page.need("#setup-home [data-say]")
            assert page.page.locator("#setup-home [data-say]").first.inner_text().strip()
            assert page.page.locator(".board").count() >= 1, "the grid is still there"
            assert page.page.locator("#setup-home [data-node], #setup-home [data-paste]").count() == 0, (
                "only the question"
            )
            assert needs["next"] is not None
            assert page.errors == []
        finally:
            page.close()
