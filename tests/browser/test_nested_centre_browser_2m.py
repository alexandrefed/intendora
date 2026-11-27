"""Slice 2m, review finding 1 in a real browser: the page names the open grid on every nested read and write. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1 (the Mac never runs it).

Run on the box:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_nested_centre_browser_2m.py

Contract: on any grid but the top sheet (the centre Goal's), the page reads `GET /api/day?centre=<that grid's id>` and sends `?centre=<id>`
on every write; on the top sheet it sends no `centre`. The breadcrumb's length decides nothing.

The grid is `browser_grid()` of support_2m (invented data): the p11 grid, where the Milestone m-p1 has a second, UNPOSITIONED link to the
centre Goal, so its breadcrumb is two long (['g-centre', 'm-p1']); plus the Habit h-top on the top sheet. The service uses the real clock
and the page's own origin. m-p1 is reached by calling the page's own `show('m-p1')`, because no square of the top sheet opens it.
  * m-p1 (breadcrumb of two, a grid of its own): the Step s-shared shows its count `0/1` and a Done button; the Done request carries
    `centre=m-p1`; after a reload and another visit it shows `1/1`, an Undo and no Done.
  * g-a (a related Goal's own block, breadcrumb of two): Done on the Step s-placed carries `centre=g-a`.
  * the top sheet: Done on h-top carries no `centre`.
"""

import os
import pathlib
import socket
import sys
import threading
import time
from datetime import datetime
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "service"))

from conftest import mod  # noqa: E402

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: browser test machine only (INTENDORA_BROWSER=1)"
    ),
]


def square(node_id):
    return f'[data-node="{node_id}"]'


def button(node_id, action):
    return f'{square(node_id)} button[data-action="{action}"]'


@pytest.fixture
def base_url(tmp_path):
    from support_2m import browser_grid

    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, browser_grid(), now=datetime(2026, 11, 30, 9, 0, tzinfo=ZoneInfo("Europe/Paris")))
    app = mod("web.app").create_app(store, allowed_origins=[url])
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started, "the service did not start"
    yield url
    server.should_exit = True
    thread.join(timeout=10)
    store.close()


@pytest.fixture
def phone(base_url):
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
        page = context.new_page()
        page.goto(base_url + "/")
        page.set_default_timeout(10000)
        page.expect = sync_api.expect
        page.requests = []  # every request the page sends: (method, path, query dict)
        page.on("request", lambda r: page.requests.append((r.method, urlsplit(r.url).path, parse_qs(urlsplit(r.url).query))))
        yield page
        browser.close()


def tap_done(page, node_id):
    with page.expect_request(lambda r: r.method == "POST" and urlsplit(r.url).path == "/api/ops/record_event") as info:
        page.locator(button(node_id, "done")).tap()
    return parse_qs(urlsplit(info.value.url).query)


def open_milestone_with_two_parents(page):
    page.evaluate("show('m-p1')")
    page.expect(page.locator(square("s-shared"))).to_be_visible()


def test_the_milestone_with_a_second_parent_shows_its_step_with_a_count_and_a_done_button(phone):
    page, expect = phone, phone.expect
    open_milestone_with_two_parents(page)
    assert page.locator("#crumbs button").count() == 1, "the premise: the breadcrumb is two long (one crumb button, one current)"
    expect(page.locator(square("s-shared") + " .badge")).to_have_text("0/1")
    expect(page.locator(button("s-shared", "done"))).to_be_visible()
    assert any(m == "GET" and p == "/api/day" and q.get("centre") == ["m-p1"] for m, p, q in page.requests), page.requests


def test_a_done_on_that_step_sends_the_centre_and_survives_a_reload(phone):
    page, expect = phone, phone.expect
    open_milestone_with_two_parents(page)
    query = tap_done(page, "s-shared")
    assert query.get("centre") == ["m-p1"], query
    expect(page.locator(square("s-shared") + " .badge")).to_have_text("1/1")
    page.reload()
    open_milestone_with_two_parents(page)
    expect(page.locator(square("s-shared") + " .badge")).to_have_text("1/1")
    expect(page.locator(button("s-shared", "undo"))).to_have_count(1)
    expect(page.locator(button("s-shared", "done"))).to_have_count(0)


def test_a_done_in_a_related_goals_own_block_sends_that_goal_as_the_centre(phone):
    page = phone
    page.locator(square("g-a")).tap()
    page.expect(page.locator(square("s-placed"))).to_be_visible()
    assert page.locator("#crumbs button").count() == 1  # the breadcrumb of two
    assert tap_done(page, "s-placed").get("centre") == ["g-a"]


def test_a_done_on_the_top_sheet_sends_no_centre(phone):  # the twin
    page, expect = phone, phone.expect
    expect(page.locator(button("h-top", "done"))).to_be_visible()
    assert page.locator("#crumbs button").count() == 0
    query = tap_done(page, "h-top")
    assert "centre" not in query, query
    expect(page.locator(square("h-top") + " .badge")).to_have_text("1/1")
    assert not any(q.get("centre") for m, p, q in page.requests if p == "/api/day"), "the top sheet reads the plain day"
