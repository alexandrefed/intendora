"""A demo that stays open for days never offers a later part of the setup above its board: on the copy's own day and on later ones (3, 7, 14 and 30 days on, which takes in a review day), no card of the setup stands over the grid, and on the copy's own day the raised key's Done is in the first screen. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  mac-heavy env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest tests/browser/test_demo_later_days_first_screen.py -q -p no:cacheprovider
"""

import datetime
import socket
import threading
from contextlib import contextmanager
from zoneinfo import ZoneInfo

import pytest
from support_polling import poll_until

from conftest import mod

TODAY = datetime.date(2026, 12, 10)
ZONES = {"build": "Europe/Paris", "doug": "UTC"}
SCREENS = {"desktop": {"width": 1280, "height": 800}, "phone": {"width": 390, "height": 844}}

pytestmark = [pytest.mark.browser]


@contextmanager
def serve_demo(tmp_path, grid, days_on):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(mod("demo").make_copy(grid, TODAY, tmp_path)))
    clock = datetime.datetime.combine(
        TODAY + datetime.timedelta(days=days_on), datetime.time(10, 0), ZoneInfo(ZONES[grid])
    )
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: clock)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    try:
        yield url
    finally:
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


@pytest.mark.parametrize("days_on", [0, 3, 7, 14, 30])
@pytest.mark.parametrize("screen", ["desktop", "phone"])
@pytest.mark.parametrize("grid", ["build", "doug"])
def test_no_part_of_the_setup_stands_over_the_demos_board(browser, tmp_path, grid, screen, days_on):
    import os

    if os.environ.get("INTENDORA_BROWSER") != "1":
        pytest.skip("browser machine only")
    phone = screen == "phone"
    with serve_demo(tmp_path, grid, days_on) as url:
        context = browser.new_context(
            viewport=SCREENS[screen], has_touch=phone, is_mobile=phone, reduced_motion="reduce"
        )
        try:
            page = context.new_page()
            page.goto(url + "/app", wait_until="load", timeout=30000)
            page.wait_for_selector("[data-tray] [data-tray-node]", timeout=30000)
            page.wait_for_timeout(800)
            assert page.locator("#setup-home, #setup, [data-say]").count() == 0, (
                "a part of the setup is offered over the demo"
            )
            if (
                days_on == 0
            ):  # the day's own cards (quiet days, the morning strip) may stand over the board on a later day; the setup's never
                done = page.eval_on_selector("[data-tray] .is-next .done", "e => e.getBoundingClientRect().bottom")
                assert done <= SCREENS[screen]["height"], (
                    f"the raised key's Done ends at {done}, below the first screen"
                )
        finally:
            context.close()
