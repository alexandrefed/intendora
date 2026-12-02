"""Gap of the shell swap, page half: the shell says `Rehearsal store: nothing here is kept for you.` at its top.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_rehearsal_mark_gap_page.py

The old page said it from `/api/health` (condition 2 of the rehearsal's safety: the person must know nothing in the store is kept).
The shell paints with no data call at load, so the service puts `<meta name="intendora-rehearsal" content="1">` in the page
(tests/service/test_rehearsal_mark_gap.py) and the page only reads it: the sentence, once, above the grid, on the grid and on the
setup screen of an empty store; no request to `/api/health` at load; and nowhere in a store that is not the rehearsal one.
These tests open `/app`, so they hold before and after the shell takes `/`.
"""

import pytest
from support_polling import poll_until
from support_record_and_patch import open_loaded  # noqa: E402
from support_setup_app import (  # noqa: F401  (the fixtures of the shell's setup tests; it puts tests/service on the path)
    BROWSER,
    START,
    blank,
    pages,
    service,
)

pytestmark = BROWSER

SENTENCE = "Rehearsal store: nothing here is kept for you."


def the_line(p):
    return p.page.get_by_text(SENTENCE, exact=True)


def health_reads(p):
    return [path for _m, path, _b, _q, _h in p.requests if path == "/api/health"]


def test_the_grid_of_a_rehearsal_store_says_so_once_above_the_grid_with_no_health_read(service, pages):  # noqa: F811
    url, _store, _ = service(open_loaded, name="store-rehearsal")
    p = pages(url)
    p.page.wait_for_selector('[role="gridcell"][data-node]')
    p.expect(the_line(p)).to_have_count(1)
    p.expect(the_line(p)).to_be_visible()
    line = the_line(p).bounding_box()
    grid = p.page.locator('[role="grid"]').first.bounding_box()
    assert line["y"] + line["height"] <= grid["y"] + 0.5, f"the sentence is not above the grid: {line} {grid}"
    assert health_reads(p) == [], "the page asked /api/health at load; the shell paints with no data call"
    assert p.console_errors == [], p.console_errors


def test_the_setup_screen_of_an_empty_rehearsal_store_says_so_once(service, pages):  # noqa: F811
    url, _store, _ = service(blank, name="store-rehearsal")
    p = pages(url)
    p.page.get_by_text(START).first.wait_for(state="visible")
    p.expect(the_line(p)).to_have_count(1)
    p.expect(the_line(p)).to_be_visible()
    assert health_reads(p) == [], "the page asked /api/health at load"


@pytest.mark.parametrize("maker,waits_for", [(open_loaded, '[role="gridcell"][data-node]'), (blank, None)])
def test_a_store_that_is_not_the_rehearsal_one_never_shows_the_sentence(service, pages, maker, waits_for):  # noqa: F811
    url, _store, _ = service(maker, name="store")
    p = pages(url)
    if waits_for:
        p.page.wait_for_selector(waits_for)
    else:
        p.page.get_by_text(START).first.wait_for(state="visible")
    # the window is the test's subject: a late line would show in it
    assert not poll_until(lambda: SENTENCE in p.page.locator("body").inner_text(), 0.5), "the line showed up late"
    p.expect(the_line(p)).to_have_count(0)
