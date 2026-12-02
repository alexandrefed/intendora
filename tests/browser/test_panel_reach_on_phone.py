"""Every key of every panel can be reached on a phone, and the notice sits clear of the top bar with an Undo of 44 px.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_panel_reach_on_phone.py

What the tests pin (page-fix brief item 1, item 3, step 7 review finding 9; the sheet's own contract is test_panel_sheet.py's):
  * At 390 x 844, once a panel is open, every one of its keys lies inside the screen and inside the sheet, OR one drag of the
    handle upward moves the sheet and then every key does. A panel whose keys sit below the screen edge, with a handle that
    does not move it, fails. The keys are all the node's panel keys: a Goal's, a Milestone's, a Step's, a Habit's (with and
    without time slots), a Quest's, a done Step's (with Undo), the suggested square's (with the `Even just` line).
  * After a Done the notice `#notice` does not overlap the top bar (`.top`, which holds the title and the date), nor any square;
    it lies inside the screen; its `Undo` is at least 44 px tall (and wide) and a tap on it reverses the Done.
"""

import pytest
from support_grid_pages import (
    Finger,
    browser_only,
    chromium,
    dialogs,
    open_page,
    wait_until,
)
from support_panel_and_notice_pages import (
    Writes,
    handle_centre,
    open_panel,
    open_panel_of,
    press_key,
    serve_fix,
    settle,
    state_of,
    wait_for_notice,
)

pytestmark = browser_only

SCREEN_H = 844
OVER = '[data-view="overview"]'
KEYS = '[role="dialog"] button:not(.grab)'
TY = """() => { const d = document.querySelector('[role="dialog"]'); const t = getComputedStyle(d).transform;
  return t && t !== 'none' ? new DOMMatrix(t).m42 : 0; }"""
RECTS = """() => { const d = document.querySelector('[role="dialog"]').getBoundingClientRect();
  return {dialog: [d.top, d.bottom], keys: [...document.querySelectorAll('[role="dialog"] button:not(.grab)')].map((e) => {
    const r = e.getBoundingClientRect(); return [e.dataset.action, r.top, r.bottom, r.height]; })}; }"""


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    with serve_fix(tmp_path_factory.mktemp("fix7r")) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


def square(node_id):
    return f'{OVER} [data-node="{node_id}"]'


def unreachable(page):
    """The keys that are not wholly inside the screen and inside the sheet."""
    r = page.evaluate(RECTS)
    top, bottom = r["dialog"]
    return [
        (action, round(t), round(b))
        for action, t, b, _h in r["keys"]
        if t < -0.5 or b > SCREEN_H + 0.5 or t < top - 0.5 or b > bottom + 0.5
    ]


def assert_reachable(context, page, label):
    assert page.locator(KEYS).count() >= 1
    hidden = unreachable(page)
    if not hidden:
        return
    before = page.evaluate(TY)
    x, y = handle_centre(page)
    finger = Finger(context, page)
    finger.swipe(x, y, 0, -500, steps=12, gap=0.03)
    settle(page)
    after = page.evaluate(TY)
    assert after < before - 10, (
        f"{label}: keys {hidden} are below the screen and the handle did not move the sheet ({before} to {after})"
    )
    still = unreachable(page)
    assert not still, f"{label}: after one drag up these keys are still not inside the screen: {still}"


@pytest.mark.parametrize("node_id", ["s-clean-out", "h-cook-supper", "h-prep", "q-knife", "m-cook-three", "g-meals"])
def test_every_key_of_the_panel_is_inside_the_screen_or_one_drag_of_the_handle_brings_it_there(
    browser, base_url, node_id
):
    context, page = open_page(browser, base_url)
    try:
        open_panel_of(page, square(node_id))
        assert_reachable(context, page, node_id)
    finally:
        context.close()


def test_the_panel_of_a_done_step_with_undo_is_reachable_too(browser, tmp_path):
    with serve_fix(tmp_path) as url:
        context, page = open_page(browser, url)
        try:
            open_panel(page, square("s-clean-out"))
            press_key(page, "done")
            wait_for_notice(page)
            assert wait_until(lambda: dialogs(page) == 0)
            open_panel(page, square("s-clean-out"))
            actions = [a for a, *_ in page.evaluate(RECTS)["keys"]]
            assert actions[0] == "undo", actions  # the panel it is reached for: Undo, Skip, Details
            assert_reachable(context, page, "done step")
        finally:
            context.close()


def test_a_drag_of_the_handle_moves_the_sheet_both_ways_whatever_the_panel_holds(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        open_panel(page, square("h-cook-supper"))  # the longest panel: status line, Even just, five keys
        settle(page)
        start = page.evaluate(TY)
        finger = Finger(context, page)
        x, y = handle_centre(page)
        finger.swipe(x, y, 0, -450, steps=12, gap=0.03)
        settle(page)
        up = page.evaluate(TY)
        assert up < start - 10, (start, up)
        x, y = handle_centre(page)
        finger.swipe(x, y, 0, 450, steps=12, gap=0.03)
        settle(page)
        assert page.evaluate(TY) > up + 10, "the handle would not bring the sheet back down"
    finally:
        context.close()


# ------------------------------------------------------------------ the notice (finding 9, brief item 3)

BOXES = """() => {
  const box = (e) => { if (!e) return null; const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  return {notice: box(document.querySelector('#notice')), top: box(document.querySelector('.top')),
    title: box(document.querySelector('.top h1')), label: box(document.querySelector('#day-label')),
    undo: box(document.querySelector('#notice [data-action="undo"]')),
    cells: [...document.querySelectorAll('[role="gridcell"]')].filter((e) => e.getBoundingClientRect().width > 0)
      .map((e) => box(e)), w: innerWidth, h: innerHeight}; }"""


def overlap(a, b):
    return min(a[2], b[2]) - max(a[0], b[0]) > 0.5 and min(a[3], b[3]) - max(a[1], b[1]) > 0.5


@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_the_notice_is_clear_of_the_top_bar_and_every_square_and_its_undo_is_44_px(browser, tmp_path, viewport):
    with serve_fix(tmp_path) as url:
        context, page = open_page(browser, url, viewport=viewport)
        try:
            phone = viewport == "phone"
            writes = Writes(page)
            open_panel(page, square("s-clean-out"), phone)
            press_key(page, "done", phone)
            wait_for_notice(page)
            b = page.evaluate(BOXES)
            assert b["notice"] and b["top"] and b["label"] and b["title"], b
            assert not overlap(b["notice"], b["top"]), f"the notice {b['notice']} covers the top bar {b['top']}"
            assert not overlap(b["notice"], b["title"]) and not overlap(b["notice"], b["label"])
            assert not any(overlap(b["notice"], c) for c in b["cells"]), "the notice covers a square"
            n = b["notice"]
            assert n[0] >= -0.5 and n[2] <= b["w"] + 0.5 and n[1] >= -0.5 and n[3] <= b["h"] + 0.5, n
            u = b["undo"]
            assert u[3] - u[1] >= 43.5 and u[2] - u[0] >= 43.5, (
                f"the notice's Undo is {u[2] - u[0]:.0f} x {u[3] - u[1]:.0f} px"
            )
            assert u[0] >= n[0] - 0.5 and u[2] <= n[2] + 0.5 and u[1] >= n[1] - 0.5 and u[3] <= n[3] + 0.5, (u, n)
            # must-allow beside it: the Undo still works from where it is
            if phone:
                page.locator('#notice [data-action="undo"]').tap()
            else:
                page.locator('#notice [data-action="undo"]').click()
            assert wait_until(lambda: state_of(url, "s-clean-out")["done_today"] == 0, seconds=6.0)
            assert writes.of("reverse_event"), writes.items
        finally:
            context.close()
