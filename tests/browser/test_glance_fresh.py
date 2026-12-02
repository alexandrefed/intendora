"""The open glance view follows the page after a Done recorded from a square's panel, and its bar leaves the notice's Undo
tappable. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_glance_fresh.py

Source: the walk of Why, Traceability, Deep dive and the Glance view (29 Nov), findings 1 and 2.
  1. With the glance open, a Done recorded from a square's panel (the next square's, a rest row's) left the view showing the
     finished square until it was reopened from the menu. It must follow the page's own answer at once, with no reload, no
     reopening and no request of its own (the glance story: "the view reads the page's current state", "no polling"). Undo from
     the notice does the same the other way.
  2. At 1280 px the glance bar sat over the notice's `Undo`: a hit test at its centre landed on `.gl-bar` and a tap timed out.

Reused as they are from test_glance.py (the same demo grid, clock and helpers): the glance DOM (`#glance`,
`[data-glance="next"]`, `[data-glance="rest"]`, rows `[data-node]`, the `Done` key), the panel (`[role="dialog"]` with
`button[data-action="done"]`), `#notice` and its `button[data-action="undo"]`.
Must-allow beside each must-refuse: the panel's Done is recorded (one write) while the view stays with no GET of its own.
"""

import json
import os
import re

import pytest
from support_polling import poll_until
from test_glance import (  # the shared service, page helper and demo constants
    CLEAN,
    DESKTOP,
    DONE_KEY,
    KNIFE,
    NEXT,
    PHONE,
    PREP,
    REST,
    SUPPER,
    TITLES,
    Page,
    badge,
    service,
)

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

UNDO = '#notice button[data-action="undo"]'
PANEL_DONE = '[role="dialog"] button[data-action="done"]'


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def rest_ids(p):
    return p.page.locator(REST + " [data-node]").evaluate_all("els => els.map(e => e.dataset.node)")


def rest_row(p, node_id):
    row = p.page.locator(f'{REST} [data-node="{node_id}"]')
    return " ".join(row.first.inner_text().split()) if row.count() else ""


def wait_for(condition, seconds=3.0):
    return poll_until(condition, seconds, step=0.15)


def reads_over(p, since):
    """GET requests of fetch or XHR kind the page sent after `since` (an index into p.requests): the view's own polling."""
    return [(r.method, r.url) for r in p.requests[since:] if r.method == "GET" and r.resource_type in ("fetch", "xhr")]


def panel_done(p, opener):
    """Open the panel by tapping `opener` (a locator inside the glance), then Done in the panel. Returns (answer, index)."""
    opener.tap()
    p.page.wait_for_selector('[role="dialog"]', state="visible", timeout=4000)
    key = p.page.locator(PANEL_DONE)
    assert key.count() == 1, "the panel has no single Done key"
    since = len(
        p.requests
    )  # after the panel opened: what opening a panel reads is not the glance asking again after the write
    with p.page.expect_response(
        lambda r: "/api/ops/record_event" in r.url and r.request.method == "POST", timeout=4000
    ) as info:
        key.tap()
    out = info.value.json()
    assert out["ok"] is True, out
    return out, since


def test_a_done_from_the_next_squares_panel_moves_the_open_view_on_with_no_reload_and_no_request_of_its_own(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_glance()
            assert TITLES[SUPPER] in p.next_text()
            _, since = panel_done(p, p.page.locator(NEXT + " .gl-open"))
            assert badge(url, SUPPER) == "1/1", "the panel's Done was not recorded"
            assert len(p.writes()) == 1, f"{len(p.writes())} writes were sent, one was wanted"
            assert p.wait_next(TITLES[KNIFE]), f"the open view still shows the finished square: {p.next_text()!r}"
            assert TITLES[SUPPER] not in p.next_text()
            assert SUPPER not in rest_ids(p), "the finished square is still listed in the rest"
            assert p.page.locator(DONE_KEY).count() == 0, "a Quest is next: no one-touch Done there"
            assert reads_over(p, since) == [], "the view asked the server for the day again"
            assert p.page.evaluate("window.__same_document === true"), "the page reloaded"
            assert p.errors == []
        finally:
            p.close()


def test_a_done_from_a_rest_rows_panel_updates_that_row_and_leaves_the_next_square_alone(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_glance()
            assert "0 of 2 today" in rest_row(p, PREP)
            _, since = panel_done(p, p.page.locator(f'{REST} [data-node="{PREP}"]'))
            assert badge(url, PREP) == "1/2"
            assert wait_for(lambda: "1 of 2 today" in rest_row(p, PREP)), f"the row still reads {rest_row(p, PREP)!r}"
            # must-allow beside it: what was not touched is unchanged
            assert TITLES[SUPPER] in p.next_text() and "0 of 1 today" in p.next_text(), p.next_text()
            assert sorted(rest_ids(p)) == sorted([KNIFE, CLEAN, PREP])
            assert reads_over(p, since) == []
            assert len(p.writes()) == 1
        finally:
            p.close()


def test_a_done_from_a_rest_rows_panel_that_reaches_its_target_takes_the_row_out(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_glance()
            assert CLEAN in rest_ids(p)
            _, since = panel_done(p, p.page.locator(f'{REST} [data-node="{CLEAN}"]'))
            assert badge(url, CLEAN) == "1/1"
            assert wait_for(lambda: CLEAN not in rest_ids(p)), "the finished Step is still in the rest list"
            assert sorted(rest_ids(p)) == sorted([KNIFE, PREP])  # must-allow: the others stay
            assert TITLES[SUPPER] in p.next_text()
            assert reads_over(p, since) == []
        finally:
            p.close()


def test_undo_from_the_notice_after_a_panel_done_puts_the_square_back_in_the_open_view(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_glance()
            panel_done(p, p.page.locator(NEXT + " .gl-open"))
            assert p.wait_next(TITLES[KNIFE]), p.next_text()
            undo = p.page.locator(UNDO)
            assert undo.count() == 1, "the notice has no Undo"
            since = len(p.requests)
            with p.page.expect_response(
                lambda r: "/api/ops/reverse_event" in r.url and r.request.method == "POST", timeout=4000
            ) as info:
                undo.tap()
            assert info.value.json()["ok"] is True
            assert badge(url, SUPPER) == "0/1"
            assert p.wait_next(TITLES[SUPPER]), f"after Undo the view still shows {p.next_text()!r}"
            assert p.page.locator(DONE_KEY).count() == 1
            assert reads_over(p, since) == []
            assert p.page.evaluate("window.__same_document === true")
        finally:
            p.close()


@pytest.mark.parametrize("size", [PHONE, DESKTOP], ids=["390x844", "1280x800"])
def test_with_the_glance_open_the_notices_undo_is_on_top_and_tapping_it_undoes(browser, size):
    with service() as url:
        p = Page(browser, url, size=size)
        try:
            p.open_glance()
            p.tap_done()
            assert p.wait_next(TITLES[KNIFE]), p.next_text()
            p.page.wait_for_selector(UNDO, state="visible", timeout=4000)
            hit = p.page.evaluate(
                """() => {
                  const key = document.querySelector('#notice button[data-action="undo"]');
                  const r = key.getBoundingClientRect();
                  const x = r.left + r.width / 2, y = r.top + r.height / 2;
                  const top = document.elementFromPoint(x, y);
                  return { inView: x >= 0 && y >= 0 && x <= innerWidth && y <= innerHeight,
                           onKey: !!top && (top === key || key.contains(top)),
                           top: top ? (top.className || top.tagName) : null };
                }"""
            )
            assert hit["inView"], f"the Undo key's centre is off the screen at {size}"
            assert hit["onKey"], f"something else covers the Undo key at {size}: {hit['top']!r}"
            with p.page.expect_response(
                lambda r: "/api/ops/reverse_event" in r.url and r.request.method == "POST", timeout=4000
            ) as info:
                p.page.locator(UNDO).tap(timeout=4000)
            assert info.value.json()["ok"] is True
            sent = [json.loads(r.post_data) for r in p.writes() if r.url.endswith("/reverse_event")]
            assert len(sent) == 1
            assert badge(url, SUPPER) == "0/1"
            assert p.wait_next(TITLES[SUPPER]), p.next_text()
            assert re.search(r"Glance view", p.glance_text()), "the view must still be the glance"
        finally:
            p.close()
