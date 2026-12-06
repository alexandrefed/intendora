# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""R5 of the first walk round: no layout word (a class name) ever prints as text on a setup screen. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1)."""

import os

import pytest
from support_page_steps import browser  # noqa: F401  (the fixture, by its exact name)
from test_g_setup_screen import Screen, seed_two_goals, served

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)

LAYOUT_WORDS = ("sq-box", "skeys", "slist", "stiles", "scard", "sstatus", "swords", "stext", "dbhead", "dbsq")


def test_no_class_name_is_visible_text_on_the_setup_screen(browser):
    with served(seed_two_goals) as (url, _world):
        screen = Screen(browser, url)
        try:
            text = screen.page.locator("#setup").inner_text()
            assert text.strip()
            assert [w for w in LAYOUT_WORDS if w in text] == [], text
        finally:
            screen.close()
