"""The Habit card in the sheet of a Step that comes back. BROWSER TEST MACHINE ONLY: marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_h6_habit_card.py

The demo Step `s-clean-out` is marked as coming back. Its sheet holds the sentence and two keys; `Yes, a Habit` swaps the square in place for a
Habit and closes the sheet; `No, just this once` removes the card, and it stays away after a reload.
"""

import json
import os
import socket
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_polling import poll_until

from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

TZ = ZoneInfo("Europe/Lisbon")
CLOCK = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
STEP = "s-clean-out"
SAID = "This one comes back. A Habit: once a week, any day."
YES, NO = "Yes, a Habit", "No, just this once"


def serve(tmp_path_factory, name):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path_factory.mktemp(name) / "store"))
    with open(os.path.join(os.path.dirname(__file__), "..", "fixtures", "demo-grid.json")) as f:
        grid = json.load(f)
    for n in grid["nodes"]:
        if n["id"] == STEP:
            n["comes_back"] = True
    mod("loader").load_grid(store, grid, now=LOADED_AT)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    return url, server, thread, store


@pytest.fixture
def base_url(tmp_path_factory):
    url, server, thread, store = serve(tmp_path_factory, "h6")
    yield url
    server.should_exit = True
    thread.join(timeout=10)
    store.close()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def open_page(browser, base_url):
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    page = context.new_page()
    page.goto(base_url + "/app", wait_until="load")
    page.wait_for_selector('[role="gridcell"][data-node]')
    return context, page


def open_sheet(page, node_id):
    page.locator(f'[role="gridcell"][data-node="{node_id}"]').first.tap()
    page.wait_for_selector('[role="dialog"].sheet')
    page.wait_for_timeout(600)  # the card has grown to its size
    return page.locator('[role="dialog"].sheet')


def test_the_card_is_in_the_sheet_with_two_keys(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        sheet = open_sheet(page, STEP)
        assert SAID in sheet.inner_text()
        keys = sheet.locator(".offer-key")
        assert [keys.nth(i).inner_text() for i in range(keys.count())] == [YES, NO]
        assert all(keys.nth(i).bounding_box()["height"] >= 44 for i in range(keys.count()))
    finally:
        context.close()


def test_yes_changes_the_square_in_place(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        sheet = open_sheet(page, STEP)
        sheet.get_by_role("button", name=YES).tap()
        poll_until(lambda: page.locator(f'[role="gridcell"][data-node="{STEP}"]').count() == 0, 5)
        assert page.locator(f'[role="gridcell"][data-node="{STEP}"]').count() == 0
        assert page.locator('[role="gridcell"]', has_text="Clear out the shelf of expired jars").count() >= 1
        poll_until(lambda: not sheet.is_visible(), 5)
        assert not sheet.is_visible()
    finally:
        context.close()


def test_no_removes_the_card_and_it_stays_away_after_a_reload(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        sheet = open_sheet(page, STEP)
        sheet.get_by_role("button", name=NO).tap()
        poll_until(lambda: sheet.locator(".offer-block").count() == 0, 5)
        assert sheet.locator(".offer-block").count() == 0
        page.reload(wait_until="load")
        page.wait_for_selector('[role="gridcell"][data-node]')
        sheet = open_sheet(page, STEP)
        assert sheet.locator(".offer-block").count() == 0
        assert SAID not in sheet.inner_text()
    finally:
        context.close()
