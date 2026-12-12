"""A Milestone's `Reached?` key, shown on its card once the day's step is done, stands in the card's key column like the other keys: inside the card's own margins, as wide as More, nothing cut on the right. BROWSER TEST MACHINE ONLY.

Run:  INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests uv run --group browser pytest -q tests/browser/test_reached_key_fits_the_card.py

Fixture: the walk's finished setup (its Milestone's one Step is done through the page first), the real service over it; 390x844 with touch and 1280x800. The card is opened as the person does: the pillar's 3x3, then the Milestone's tile.
"""

import contextlib
import os
import re
import socket
import threading

import pytest
from support_polling import poll_until
from test_start_here_is_the_first_key import NOW, finish, finished_world

from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

SIZES = {"phone": (390, 844), "desktop": (1280, 800)}


@contextlib.contextmanager
def service_over(tmp_path):
    uvicorn = pytest.importorskip("uvicorn")
    world = finished_world(tmp_path)
    finish(world)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    app = mod("web.app").create_app(world.store, allowed_origins=[url], clock=lambda: NOW)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    try:
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        world.close()


@pytest.mark.parametrize("size", list(SIZES))
def test_the_reached_key_is_whole_and_as_wide_as_more(tmp_path, size):
    sync_api = pytest.importorskip("playwright.sync_api")
    width, height = SIZES[size]
    touch = size == "phone"
    with service_over(tmp_path) as url, sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(
            viewport={"width": width, "height": height}, has_touch=touch, is_mobile=touch, service_workers="block"
        )
        try:
            page = context.new_page()
            page.set_default_timeout(10000)
            page.goto(url)
            page.get_by_role("button", name="Done next step").first.click()  # the Milestone's one Step, done
            page.get_by_role("button", name=re.compile("Writing every morning")).first.click()
            page.get_by_role("button", name="Overview").wait_for(
                state="visible"
            )  # the pillar's 3x3 has taken the place of the whole grid
            page.wait_for_timeout(600)
            tile = page.locator('[role="gridcell"][data-node="a-laptop-that-lasts"]:visible').first
            # the notice band stays at the top of the screen while the page scrolls: bring the tile to the middle, as a person scrolls to it, so the band is not over it
            tile.evaluate("e => e.scrollIntoView({ block: 'center' })")
            page.wait_for_timeout(400)
            tile.click()
            page.wait_for_timeout(900)
            got = page.evaluate(
                """() => {
                  const d = document.querySelector('[role="dialog"]').getBoundingClientRect();
                  const rect = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.right]; };
                  const key = document.querySelector('[role="dialog"] .row.primary');
                  const more = document.querySelector('[role="dialog"] .more-key');
                  return {dialog: [d.left, d.right], key: rect(key), more: rect(more), inColumn: !!key.closest('.pr')};
                }"""
            )
            assert got["inColumn"], got
            assert got["key"][1] <= got["dialog"][1] - 10, got  # a margin is left on the right
            assert abs(got["key"][0] - got["more"][0]) <= 4 and abs(got["key"][1] - got["more"][1]) <= 4, (
                got
            )  # the same column as More
        finally:
            context.close()
            browser.close()
