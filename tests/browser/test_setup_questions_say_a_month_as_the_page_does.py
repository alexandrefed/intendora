"""The Setup questions screen writes a date the person gave as a month the way the page does elsewhere ("By April 2027"), never as the stored 2027-04. BROWSER TEST MACHINE ONLY.

Run:  INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests uv run --group browser pytest -q tests/browser/test_setup_questions_say_a_month_as_the_page_does.py

Fixture: the walk's finished setup (its main goal is dated "2027-04"), the real service over it; 390x844 with touch.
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


def test_a_month_is_written_as_the_page_writes_it(tmp_path):
    sync_api = pytest.importorskip("playwright.sync_api")
    with service_over(tmp_path) as url, sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(
            viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, service_workers="block"
        )
        try:
            page = context.new_page()
            page.set_default_timeout(10000)
            page.goto(url)
            page.get_by_role("button", name="Menu").tap()
            page.get_by_text("Setup questions").first.tap()
            page.wait_for_selector('[data-said-field="target_date"]')
            lines = [t.strip() for t in page.locator('[data-said-field="target_date"]').all_inner_texts()]
            assert "By April 2027" in lines, lines
            assert not [t for t in lines if "2027-04" in t], lines
            assert "By Dec 22, 2026" in lines, lines  # a day keeps its own form
        finally:
            context.close()
            browser.close()
