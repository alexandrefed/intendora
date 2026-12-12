"""The closing words' "Start here" names the key the page raises first on Today. BROWSER TEST MACHINE ONLY.

Run:  INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests uv run --group browser pytest -q tests/browser/test_start_here_is_the_first_key_page.py

Fixture: the walk's finished setup (a Milestone whose next Step is dated tomorrow, an undated Step, a Habit), the real service over it on the clock of the walk; 390x844 with touch.
"""

import contextlib
import os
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


@contextlib.contextmanager
def service_over(tmp_path):
    uvicorn = pytest.importorskip("uvicorn")
    world = finished_world(tmp_path)
    closing = finish(world)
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
        yield url, closing
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        world.close()


def test_the_page_raises_the_key_the_closing_words_name(tmp_path):
    sync_api = pytest.importorskip("playwright.sync_api")
    with service_over(tmp_path) as (url, closing), sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(
            viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, service_workers="block"
        )
        try:
            page = context.new_page()
            page.set_default_timeout(10000)
            page.goto(url)
            key = page.get_by_role("button", name="Done next step").first
            key.wait_for(state="visible")
            card = page.locator("li", has=key).first
            first_title = card.inner_text().split("\n")[0].strip()
            assert f"Start here: {first_title}, the first key under Today" in closing, (first_title, closing)
        finally:
            context.close()
            browser.close()
