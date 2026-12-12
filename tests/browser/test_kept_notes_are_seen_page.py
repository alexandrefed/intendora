"""A thing an AI keeps for later through the setup's own save shows on the page as the closed line "Kept for later" and opens to the person's words. BROWSER TEST MACHINE ONLY.

Run:  INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests uv run --group browser pytest -q tests/browser/test_kept_notes_are_seen_page.py

Fixture: a finished invented setup (the service tests' own), one problem of today kept through the AI's save, the real service over it; 390x844 with touch. Nothing is patched in flight.
"""

import contextlib
import os
import socket
import threading

import pytest
from support_polling import poll_until
from support_setup_end import WEDNESDAY, sitting

from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

PROBLEM = "I still have not answered the accountant about the VAT letter"


@contextlib.contextmanager
def service_over(tmp_path, keep):
    uvicorn = pytest.importorskip("uvicorn")
    sat = sitting(tmp_path, pillars=2)
    if keep:
        sat.world.ai({"type": "Note", "fields": {"title": PROBLEM}})
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    app = mod("web.app").create_app(sat.world.store, allowed_origins=[url], clock=lambda: WEDNESDAY)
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
        sat.world.close()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def phone(browser, url):
    context = browser.new_context(
        viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, service_workers="block"
    )
    page = context.new_page()
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    page.wait_for_selector("[data-tray-kept]", state="attached")
    return context, page, errors


def test_a_problem_kept_through_the_save_shows_under_one_closed_line_and_opens_read_only(browser, tmp_path):
    with service_over(tmp_path, keep=True) as url:
        context, page, errors = phone(browser, url)
        try:
            box = page.locator("[data-tray-kept]")
            key = box.locator("button", has_text="Kept for later")
            key.wait_for(state="visible")
            assert key.get_attribute("aria-expanded") == "false"
            assert not box.locator("li").first.is_visible()
            key.tap()
            assert key.get_attribute("aria-expanded") == "true"
            assert [t.strip() for t in box.locator("li").all_inner_texts()] == [PROBLEM]
            assert box.locator("li button, li input, li a").count() == 0
            assert key.bounding_box()["height"] >= 44
            assert not errors, errors
        finally:
            context.close()


def test_with_nothing_kept_there_is_no_line(browser, tmp_path):
    with service_over(tmp_path, keep=False) as url:
        context, page, errors = phone(browser, url)
        try:
            assert page.locator("[data-tray-kept]").is_hidden()
            assert not errors, errors
        finally:
            context.close()
