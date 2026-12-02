"""The shell takes `/`: opening the root paints the new page, and nothing of the old one. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_root_shell_swap.py

At 390 by 844 and at 1280 by 800, `/` paints the 81 squares of the overview (`[role="grid"]`, 81 `[role="gridcell"]`), has none of the old
page's elements (`#grid`, `#empty-state`, `#agent-work`, `#modules`), asks for none of its files (`/static/page.js`, `/static/page.css`,
`/page-modules.js`) and raises no page error. The address the manifest opens (`start_url`) shows the same shell.
Twin (must-allow): `/app` still paints the same 81 squares.
"""

import pytest
from support_record_and_patch import open_loaded
from support_setup_app import (  # noqa: F401  (the fixtures of the shell's setup tests)
    BROWSER,
    DESKTOP,
    PHONE,
    get_json,
    pages,
    service,
)

pytestmark = BROWSER

OLD_ELEMENTS = ["#grid", "#empty-state", "#agent-work", "#modules"]
OLD_FILES = ["/static/page.js", "/static/page.css", "/page-modules.js"]
SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]
SQUARES = '[role="grid"][data-view="overview"] [role="gridcell"]'


def paths(p):
    return [path for _m, path, _b, _q, _h in p.requests]


@pytest.mark.parametrize("size", SIZES)
def test_the_root_paints_the_81_squares_of_the_shell_and_nothing_of_the_old_page(service, pages, size):  # noqa: F811
    url, _store, _ = service(open_loaded)
    p = pages(url, size=size, path="/")
    p.page.wait_for_selector(SQUARES)
    assert p.page.locator(SQUARES).count() == 81
    assert p.page.locator('[role="gridcell"][data-node]').count() > 0  # the demo's nodes are on it
    for selector in OLD_ELEMENTS:
        assert p.page.locator(selector).count() == 0, f"the old page's {selector} is on the root"
    seen = paths(p)
    for old in OLD_FILES:
        assert old not in seen, f"the root asked for {old}"
    assert "/static/js/main.js" in seen  # must-allow: the shell's own script was asked for
    assert p.console_errors == [], p.console_errors


@pytest.mark.parametrize("size", SIZES)
def test_the_app_path_still_paints_the_same_81_squares(service, pages, size):  # noqa: F811
    url, _store, _ = service(open_loaded)
    p = pages(url, size=size, path="/")
    p.page.wait_for_selector(SQUARES)
    grid = "els => els.map(e => [e.dataset.cell, e.dataset.node || null])"
    at_root = p.page.eval_on_selector_all(SQUARES, grid)
    assert len(at_root) == 81
    p.page.goto(url + "/app", wait_until="load")
    p.page.wait_for_selector(SQUARES)
    assert p.page.eval_on_selector_all(SQUARES, grid) == at_root


def test_the_address_the_manifest_opens_shows_the_same_shell(service, pages):  # noqa: F811
    url, _store, _ = service(open_loaded)
    start = get_json(url, "/manifest.webmanifest")["start_url"]
    assert start == "/"
    p = pages(url, path=start)
    p.page.wait_for_selector(SQUARES)
    assert p.page.locator(SQUARES).count() == 81
    assert all(p.page.locator(s).count() == 0 for s in OLD_ELEMENTS)
    assert p.console_errors == [], p.console_errors
