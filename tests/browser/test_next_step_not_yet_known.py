"""In the weekly review, a goal's `What is the next Step?` offers `Not yet known`, and choosing it saves that on the goal (one `save` of `next_step`) and makes no Step. BROWSER TEST MACHINE ONLY.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_next_step_not_yet_known.py
"""

import pytest
from support_page_steps import BROWSER, SUNDAY, VIEWPORTS, Page, service

pytestmark = [pytest.mark.browser, BROWSER]

VIEW = '[data-view="weekly-review"]'
BRANCH = f'{VIEW} [data-step="branch"]'


def to_first_branch(p):
    p.choose("weekly-review")
    p.need(f"{VIEW} [data-step]")
    for _ in range(12):
        if p.page.locator(BRANCH).count():
            return
        p.hit(p.page.locator(f'{VIEW} button[data-action="next"]'))
        p.poll(lambda: p.page.locator(f"{VIEW} [data-step]").count() == 1)
    raise AssertionError("the review has no branch step")


def not_yet_known(p):
    return p.page.locator(BRANCH).get_by_role("button", name="Not yet known", exact=True)


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_not_yet_known_is_one_save_on_the_goal_and_writes_no_step(browser, viewport):
    with service(clock=SUNDAY) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            to_first_branch(p)
            p.need(f"{BRANCH} [data-action='keep']")
            assert not_yet_known(p).count() == 1  # the offer is on the branch step
            before = len(p.writes())
            p.hit(not_yet_known(p))
            assert p.poll(lambda: len(p.writes()) == before + 1), p.writes()
            sent = p.body_of(p.writes()[-1])
            assert sent["fields"] == {"next_step": "Not yet known"} and sent["id"], (
                sent
            )  # one save on the goal: no Step, no Quest made
            assert p.errors == []
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_keep_and_next_on_the_branch_open_no_setup_and_write_nothing(browser, viewport):
    with service(clock=SUNDAY) as svc:  # must-allow beside the key above
        p = Page(browser, svc.url, viewport)
        try:
            to_first_branch(p)
            p.hit(p.page.locator(f'{BRANCH} button[data-action="keep"]'))
            assert p.writes() == [], p.writes()
            assert p.page.locator("#setup").count() == 0
        finally:
            p.close()
