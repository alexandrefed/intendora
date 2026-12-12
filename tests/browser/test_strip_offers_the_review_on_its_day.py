"""On the weekly review's day the morning strip offers the review (the experience spec: opened from the main menu, or from the morning strip on its day); on other days it does not.
BROWSER TEST MACHINE ONLY. Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_strip_offers_the_review_on_its_day.py
Doug's demo grid: its review day is Sunday; the first opening of a later day shows the strip."""

import datetime
import pathlib
import shutil
import socket
import tempfile
import threading
from zoneinfo import ZoneInfo

import pytest
import support_visual_walk as vw
from support_page_steps import BROWSER

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]


@pytest.fixture(scope="module")
def browser():
    from playwright import sync_api

    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def serve_on(day):
    uvicorn = pytest.importorskip("uvicorn")
    demo = mod("demo")
    var = pathlib.Path(tempfile.mkdtemp(prefix="visual-walk-"))
    path = demo.make_copy("doug", datetime.date(2026, 12, 7), var)
    zone = ZoneInfo(demo.grid_settings("doug")["time_zone"])
    now = [
        datetime.datetime(2026, 12, 7, 9, 0, tzinfo=zone)
    ]  # the first opening is on the copy's own day; the clock moves after it
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(path))
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: now[0], demo="doug", demo_var=var)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    vw.poll_until(lambda: server.started, 15)
    return url, server, thread, store, var, now, zone


def close(server, thread, store, var):
    server.should_exit = True
    thread.join(timeout=10)
    store.close()
    shutil.rmtree(var, ignore_errors=True)


@pytest.mark.parametrize("day,offered", [(datetime.date(2026, 12, 13), True), (datetime.date(2026, 12, 9), False)])
def test_the_strip_offers_the_weekly_review_only_on_its_day(browser, day, offered):
    url, server, thread, store, var, now, zone = serve_on(day)
    try:
        p = vw.WalkPage(browser, url, vw.PHONE, "light")
        vw.go_home(p)
        vw.settle(p)
        now[0] = datetime.datetime(day.year, day.month, day.day, 9, 0, tzinfo=zone)
        p.page.reload(wait_until="load")
        p.page.wait_for_timeout(1200)
        vw.settle(p)
        link = p.page.locator('#strip button[data-action="strip-weekly-review"]')
        assert link.count() == (1 if offered else 0)
        if offered:
            p.hit('#strip button[data-action="strip-weekly-review"]')
            p.page.get_by_text("Last week, in your words").wait_for(timeout=5000)
        p.close()
    finally:
        close(server, thread, store, var)
