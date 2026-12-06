"""Step 15c: the monthly revision rereads his why (Story 10.3; A-5; AD-21; views-2026-11-24/lists-and-states.html, view "5. Monthly revision"). BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_monthly_revision_page.py

Spec wording tested (Story 10.3): "`Monthly revision` is opened, then it shows the goal, its test of done, the goal's floor and the stretch, and the four answers about why to reread; and a date left `Not yet known` is asked again here";
The first Monday of the month is the clock (MONDAY, 7 Dec 2026).

DOM contract (derived; the story names the words, not the hooks; it follows 15b2's weekly review):
  * Menu row `[data-item="monthly-revision"]` (`Monthly revision`). Choosing it opens `[data-view="monthly-revision"]` (role region, named `Monthly revision`), ONE `[data-step]` at a time,
    and `button[data-action="close"]` on every step (44 px), `button[data-action="finish-review"]` on the last. The first step (`data-step="why"`, the only one) holds the centre goal's title, its test of done, its floor and its stretch, and the
    four answers about why in the person's own words (the purposes for me and for others, counted and not).
  * Closing writes nothing. No sideways scroll at 390 px.
"""

import json
import pathlib

import pytest
from support_page_steps import BROWSER, MONDAY, VIEWPORTS, Page, service, tall_enough

from conftest import mod  # noqa: F401

pytestmark = [pytest.mark.browser, BROWSER]

SCRIPT = json.loads(
    (pathlib.Path(__file__).resolve().parents[2] / "src" / "intendora" / "content" / "sessions.json").read_text(
        encoding="utf-8"
    )
)
QUESTION = {q["id"]: q for part in SCRIPT["sessions"] for q in part["questions"]}  # the script's own words
VIEW = '[data-view="monthly-revision"]'
STEP = f"{VIEW} [data-step]"
CENTRE_WHY = [  # the demo centre's four answers about why, word for word
    "I eat better and spend less.",
    "The quiet of an evening spent cooking.",
    "Guests are fed well.",
    "A table people like to sit at.",
]


def monthly_due(store):
    """The demo's one review Habit becomes the monthly revision (first Monday, 7 December): the server then says a monthly review is due, and the menu lists the row."""
    store.query(
        "MATCH (n:Habit {id:'h-review'}) SET n.role = 'monthly_revision', n.schedule_kind = 'monthly', n.schedule_nth = 1, "
        "n.schedule_weekday = 'monday', n.schedule_weekdays = [] RETURN n.id AS id"
    )


def open_revision(p):
    p.choose("monthly-revision")
    p.need(STEP)


def steps_through(p, limit=10):
    """Press `Next` to the last step, returning the text of every step on the way (the first included)."""
    seen = []
    for _ in range(limit):
        seen.append(p.visible_text(STEP))
        nxt = p.page.locator(f'{VIEW} button[data-action="next"]')
        if nxt.count() == 0:
            return seen
        before = p.page.eval_on_selector(STEP, "e => e.dataset.step")
        p.hit(nxt)
        assert p.poll(lambda b=before: p.page.eval_on_selector(STEP, "e => e.dataset.step") != b), (
            "Next did not move on"
        )
    raise AssertionError("the revision never ended")


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_menu_opens_the_revision_on_the_goal_and_its_why_in_his_own_words(browser, viewport):
    with service(clock=MONDAY, seed=monthly_due) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            p.open_menu()
            row = p.page.locator('#main-menu [data-item="monthly-revision"]')
            assert row.count() == 1 and "Monthly revision" in row.inner_text()
            p.page.keyboard.press("Escape")
            open_revision(p)
            assert p.page.locator(VIEW).get_attribute("role") == "region"
            assert p.page.locator(STEP).count() == 1 and p.page.eval_on_selector(STEP, "e => e.dataset.step") == "why"
            text = p.visible_text(f'{VIEW} [data-step="why"]')
            for words in (
                "A kitchen I cook in every day",
                "I cooked supper at home on five evenings in the last week of March, and nobody had to remind me.",
                "Three home-cooked suppers a week.",
                "A supper for six friends, cooked start to finish.",
                *CENTRE_WHY,
            ):
                assert words in text, words
            assert tall_enough(p.box(f'{VIEW} button[data-action="finish-review"]')) and tall_enough(
                p.box(f'{VIEW} button[data-action="close"]')
            )
            if p.phone:
                assert p.no_sideways_scroll()
        finally:
            p.close()
