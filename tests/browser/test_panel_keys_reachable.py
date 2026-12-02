# ruff: noqa: F811  (the fixture `browser` comes from support_page_steps and is used by name)
"""A person at 1280x800 can see and tap every key of a Milestone's panel, Why and History (the last two) included. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

The panel column spans the grid rows beside the board. With the day's banners above the board (the first-day strip and the low-capacity question) the board starts lower, and a column that spans too few rows is shorter than the panel:
the panel is clipped by the column and Why and History sit under the page, out of sight and out of reach.
"""

import pytest
from support_page_steps import BROWSER, DESKTOP, MONDAY, Page, browser, service  # noqa: F401  (`browser` must keep its name: it overrides the playwright plugin's session fixture, which leaves an event loop running)
from support_panel_and_notice_pages import settle

pytestmark = [pytest.mark.browser, BROWSER]

AT_CENTRE = """(action) => {
  const key = document.querySelector('[role="dialog"] button[data-action="' + action + '"]');
  const box = key.getBoundingClientRect();
  const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
  return {seen: key === hit || key.contains(hit), covered_by: hit && hit.tagName + '.' + hit.className, bottom: box.bottom, viewport: innerHeight};
}"""


@pytest.mark.parametrize("action", ["why", "history"])
def test_a_person_sees_and_taps_why_and_history_on_a_milestone_panel(browser, action):
    with service(clock=MONDAY) as svc:
        p = Page(browser, svc.url, DESKTOP)
        try:
            p.open_panel("m-cook-three")
            settle(p.page)
            p.settle()
            found = p.page.evaluate(AT_CENTRE, action)
            assert found["seen"], f"{action} is covered by {found['covered_by']} at the centre of the key"
            assert found["bottom"] <= found["viewport"], (
                f"{action} ends below the window ({found['bottom']} > {found['viewport']})"
            )
            before = p.page.locator('[role="dialog"]').inner_text()
            box = p.page.locator(f'[role="dialog"] button[data-action="{action}"]').bounding_box()
            p.page.mouse.click(
                box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            )  # a real tap at the key's centre, no scrolling first
            dialog = p.page.locator('[role="dialog"]')
            assert p.poll(lambda: dialog.count() == 0 or dialog.inner_text() != before), (
                f"tapping {action} changed nothing in the panel"
            )  # waits on the panel itself changing, not on a fixed pause
        finally:
            p.close()
