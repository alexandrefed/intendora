"""Shared pieces of the browser tests of the page steps 9a, 15b2 and 15e (the new shell at /app). Written by the tester; the builders never edit tests/. Not a test file.

BROWSER TEST MACHINE ONLY: a test that uses it is marked `browser` and skipped unless INTENDORA_BROWSER=1.

It holds the server (the demo grid under uvicorn on a free port, a clock of the test's choosing, the store handle so a test can seed it and read what was written), the browser fixture, and a
`Page` that records every request, so a test can say what the page sent and what it did not send. Waits are `Page.poll` (a Playwright call each round, so request events are delivered) or a
`page.evaluate` between polls, never a bare sleep.

The demo grid (tests/fixtures/demo-grid.json), Europe/Lisbon, day start 04:00: centre g-kitchen with the live Goals g-meals, g-pantry, g-health and the parked g-guests; h-cook-supper (daily, the one
Habit of the worst-day list, note `Toast and fruit still count as supper.`), h-prep, s-clean-out (in the block of g-pantry), the weekly review Habit h-review (Sundays, no square) and the centre's two
obstacle plans (`When I get home late and tired, I will cook the two-pan supper from the card on the fridge.` and `When the fridge is empty, I will make eggs and toast and count it as cooked.`).
"""

import contextlib
import json
import os
import socket
import tempfile
import threading
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_polling import poll_until
from support_writes import persons_writes

from conftest import mod

TZ = ZoneInfo("Europe/Lisbon")
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
MONDAY = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
SUNDAY = datetime(2026, 12, 13, 10, 0, tzinfo=TZ)  # the weekly review's day, and not the first Monday of a month
PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1280, "height": 800}
VIEWPORTS = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]
BROWSER = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: browser test machine only (INTENDORA_BROWSER=1)"
)
OBSTACLES = [
    "You planned: When I get home late and tired, I will cook the two-pan supper from the card on the fridge.",
    "You planned: When the fridge is empty, I will make eggs and toast and count it as cooked.",
]

OBSERVE = "(() => { const b = document.querySelector('.board'); window.__board = b; b.__same = true; })();"


@dataclass
class Svc:
    url: str
    store: object


@contextlib.contextmanager
def service(clock=MONDAY, seed=None):
    """The demo grid under uvicorn. `seed(store)` runs after the grid is loaded and before the page is served."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(os.path.join(tempfile.mkdtemp(), "store"))
    with open(os.path.join(os.path.dirname(__file__), "..", "fixtures", "demo-grid.json")) as f:
        mod("loader").load_grid(store, json.load(f), now=LOADED_AT)
    mod("schema").ensure(store)
    if seed is not None:
        seed(store)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: clock)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    try:
        yield Svc(url, store)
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


def record(store, node_id, *, actor="person", via="web", now=MONDAY, key=None, connection=None, **more):
    """A `record_event` done through the real operation. Returns the event id."""
    out = mod("ops.record").record_event(
        store, {"kind": "done", "node_id": node_id, "idempotency_key": key or f"seed-{node_id}-{actor}-{now.isoformat()}", **more},
        actor=actor, via=via, now=now, connection=connection,
    )  # fmt: skip
    assert out["ok"], out
    return out["result"]["event_id"]


class Page:
    def __init__(self, browser, url, viewport=PHONE):
        self.url = url
        self.phone = viewport is PHONE
        self.context = browser.new_context(
            viewport=viewport, has_touch=self.phone, is_mobile=self.phone, timezone_id="Europe/Lisbon"
        )
        self.page = self.context.new_page()
        self.page.set_default_timeout(12000)
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.requests = []
        self.page.on("request", lambda r: self.requests.append(r))
        self.load()

    def load(self):
        self.page.goto(
            self.url + "/app", wait_until="load", timeout=15000
        )  # the first load only; every interaction after keeps the default
        self.page.wait_for_selector('[role="gridcell"][data-node]', timeout=30000)
        self.page.evaluate(OBSERVE)

    def reload(self):
        self.requests.clear()
        self.load()

    def close(self):
        self.context.close()

    # ---- what was sent
    def posts(self, op):
        return [r for r in self.requests if r.method == "POST" and r.url.endswith(f"/api/ops/{op}")]

    def writes(self):
        # the page's own note that the morning strip was painted (AD-21) is not a write by the person
        return persons_writes(self.requests)

    def body_of(self, request):
        return json.loads(request.post_data)

    # ---- waiting without a bare sleep
    def poll(self, fn, seconds=3.0):
        return poll_until(lambda: (self.page.evaluate("true"), fn())[1], seconds)

    def settle(self):
        """Let anything the page does on its own happen, and deliver its request events."""
        self.page.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        self.page.evaluate("true")

    # ---- touching
    def need(self, selector, seconds=4.0):
        """Wait until something matches and shows, or fail saying what is missing (a missing key must read as that, not as a timeout)."""
        loc = self.page.locator(selector)
        assert self.poll(lambda: loc.count() > 0 and loc.first.is_visible(), seconds), (
            f"nothing visible matches {selector!r}"
        )
        return loc

    def hit(self, locator):
        loc = self.need(locator) if isinstance(locator, str) else locator
        loc = loc.first
        loc.tap() if self.phone else loc.click()

    def hit_and_wait_for(self, locator, op):
        """Tap `locator`, and wait for the answer of `POST /api/ops/<op>`; returns its JSON."""
        with self.page.expect_response(
            lambda r: r.url.endswith(f"/api/ops/{op}") and r.request.method == "POST", timeout=5000
        ) as info:
            self.hit(locator)
        return info.value.json()

    def open_panel(self, node_id):
        square = self.page.locator(f'.board [data-node="{node_id}"]').first
        if square.get_attribute("data-type") == "goal":
            from support_grid_pages import has_a_3x3
            from support_panel_and_notice_pages import open_panel_of

            if has_a_3x3(self.page, node_id):  # decision 0013: its panel opens from inside its 3x3
                open_panel_of(self.page, f'[data-view="overview"] [data-node="{node_id}"]', self.phone)
                return self.need('[role="dialog"]')
        self.hit(square)
        return self.need('[role="dialog"]')

    def open_menu(self):
        if self.page.locator("#main-menu").is_hidden():
            self.hit("#menu-button")
        self.need("#main-menu")

    def choose(self, item):
        self.open_menu()
        self.hit(f'#main-menu [data-item="{item}"]')

    def menu_count(self, item):
        self.open_menu()
        text = self.page.locator(f'#main-menu [data-item="{item}"] .count').inner_text().strip()
        self.page.keyboard.press("Escape")
        return int(text)

    # ---- reading
    def text(self):
        return " ".join(self.page.evaluate("document.body.innerText").split())

    def visible_text(self, selector):
        return " ".join(self.page.locator(selector).first.inner_text().split())

    def box(self, selector):
        return self.page.locator(selector).first.bounding_box()

    def no_sideways_scroll(self):
        return self.page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")

    def board_same(self):
        return self.page.evaluate("window.__board === document.querySelector('.board') && window.__board.__same")

    def day(self):
        with urllib.request.urlopen(self.url + "/api/day") as r:
            return json.loads(r.read())


def node_state(day, node_id):
    return next(n for n in day["nodes"] if n["node_id"] == node_id)


def tall_enough(box):
    return box["height"] >= 44 - 0.5 and box["width"] >= 44 - 0.5
