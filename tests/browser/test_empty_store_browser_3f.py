"""Slice 3f: an empty store shows an empty state, never an error, in a real browser at 390 px. BROWSER TEST MACHINE ONLY. Written by the
tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run on the browser test machine:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser

The service runs over a store that `serve` would have made and nobody has loaded (schema only), under uvicorn in a thread on a free
port of 127.0.0.1. The twin runs over tests/fixtures/demo-grid.json. The test thread loads the demo into the open store while the
page is open (the store is the same object the service reads, as in test_day_change_and_retry.py).

What the page must do on the empty store: show `#empty-state` holding EMPTY_SENTENCE, leave `#err` empty, never ask for a node
that does not exist (no request to /api/grid/None, /null or /undefined), show nothing to act on, log no console error.
"""

import os
import socket
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

EMPTY_SENTENCE = (
    "Your grid is empty. It fills after your goal-setting session."  # the owner's wording, to change in this one place
)
TZ = ZoneInfo("Europe/Lisbon")
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
BAD_NODE_URLS = ("/api/grid/None", "/api/grid/null", "/api/grid/undefined")
FORBIDDEN_TEXT = ("Could not load", "None", "no node")
CENTRE = '[data-node="g-kitchen"]'


def start_service(tmp_path, demo, loaded):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    if loaded:
        mod("loader").load_grid(store, demo, now=LOADED_AT)
    else:
        mod("schema").ensure(store)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: NOW)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started, "the service did not start"
    return url, store, server, thread


@pytest.fixture(params=["empty", "loaded"])
def world(request, tmp_path, demo):
    """(url, store, loaded?) for the empty store and, beside it, the loaded twin."""
    loaded = request.param == "loaded"
    url, store, server, thread = start_service(tmp_path, demo, loaded)
    yield url, store, loaded
    server.should_exit = True
    thread.join(timeout=10)
    store.close()


@pytest.fixture
def empty_world(tmp_path, demo):
    url, store, server, thread = start_service(tmp_path, demo, loaded=False)
    yield url, store
    server.should_exit = True
    thread.join(timeout=10)
    store.close()


class Phone:
    """A 390 px page that records every request, console error and page error from before its first load."""

    def __init__(self, sync_api, url):
        self.pw = sync_api.sync_playwright().start()
        self.browser = self.pw.chromium.launch()
        context = self.browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
        self.page = context.new_page()
        self.expect = sync_api.expect
        self.requests, self.console_errors = [], []
        self.page.on("request", lambda r: self.requests.append(r.url))
        self.page.on("console", lambda m: self.console_errors.append(m.text) if m.type == "error" else None)
        self.page.on("pageerror", lambda e: self.console_errors.append(str(e)))
        self.url = url

    def open(self):
        self.page.goto(self.url + "/")
        self.page.wait_for_load_state("networkidle")

    def close(self):
        self.browser.close()
        self.pw.stop()


@pytest.fixture
def phone_for(request):
    sync_api = pytest.importorskip("playwright.sync_api")
    made = []

    def make(url):
        p = Phone(sync_api, url)
        made.append(p)
        p.open()
        return p

    yield make
    for p in made:
        p.close()


def asked(phone, tail):
    return [u for u in phone.requests if u.split("?")[0].endswith(tail)]


# ---------------------------------------------------------------- the empty store and, beside it, the loaded twin
def test_the_empty_store_shows_the_empty_state_and_the_loaded_store_does_not(world, phone_for):
    url, _store, loaded = world
    p = phone_for(url)
    state = p.page.locator("#empty-state")
    if loaded:  # must-allow: a store with a grid shows the grid and no empty state
        p.expect(p.page.locator(CENTRE).first).to_be_visible()
        assert state.count() == 0 or not state.is_visible()
    else:  # must-refuse: no error, no blank wall
        p.expect(state).to_be_visible()
        p.expect(state).to_have_text(EMPTY_SENTENCE)
        p.expect(p.page.locator(CENTRE)).to_have_count(0)


def test_the_empty_store_shows_no_error_anywhere_on_the_page(world, phone_for):
    url, _store, loaded = world
    p = phone_for(url)
    p.expect(p.page.locator("#err")).to_have_text("")
    text = p.page.locator("body").inner_text()
    for needle in FORBIDDEN_TEXT:
        assert needle not in text, (needle, text)
    assert p.console_errors == [], p.console_errors
    if not loaded:
        p.expect(p.page.locator("#empty-state")).to_be_visible()  # the page is not blank either


def test_the_page_never_asks_for_a_node_that_does_not_exist(world, phone_for):
    url, _store, loaded = world
    p = phone_for(url)
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    bad = [u for u in p.requests if any(u.split("?")[0].endswith(b) for b in BAD_NODE_URLS)]
    assert bad == [], bad
    assert asked(p, "/api/day"), "the page no longer reads the day: this check lost its subject"  # must-allow twin


def test_the_empty_store_offers_nothing_to_act_on(world, phone_for):
    url, _store, loaded = world
    p = phone_for(url)
    page = p.page
    if loaded:  # twin: the loaded page still has its controls
        p.expect(page.locator("#toggle")).to_be_visible()
        p.expect(page.get_by_text("Show the whole sheet")).to_be_visible()
        return
    p.expect(page.locator("#empty-state")).to_be_visible()
    assert page.locator("button[data-action]:visible").count() == 0  # no Done, Undo, Acknowledge, Reopen
    assert (
        page.get_by_role("button", name="Done").count() == 0
        or not page.get_by_role("button", name="Done").first.is_visible()
    )
    p.expect(page.locator("#toggle")).not_to_be_visible()
    assert not page.get_by_text("Show the whole sheet").is_visible()
    assert not page.get_by_text("Acknowledge").is_visible()


def test_a_reload_of_the_empty_store_shows_the_same_empty_state(empty_world, phone_for):
    url, _store = empty_world
    p = phone_for(url)
    p.expect(p.page.locator("#empty-state")).to_have_text(EMPTY_SENTENCE)
    p.page.reload()
    p.expect(p.page.locator("#empty-state")).to_have_text(EMPTY_SENTENCE)
    p.expect(p.page.locator("#err")).to_have_text("")
    assert p.console_errors == [], p.console_errors


def test_when_the_store_gets_loaded_a_reload_shows_the_grid_and_drops_the_empty_state(empty_world, phone_for, demo):
    url, store = empty_world
    p = phone_for(url)
    p.expect(p.page.locator("#empty-state")).to_be_visible()  # before: empty
    mod("loader").load_grid(store, demo, now=LOADED_AT)  # the person's goal-setting session lands in the same store
    p.page.reload()
    p.expect(p.page.locator(CENTRE).first).to_be_visible()
    state = p.page.locator("#empty-state")
    assert state.count() == 0 or not state.is_visible()
    p.expect(p.page.locator("#err")).to_have_text("")
    assert p.console_errors == [], p.console_errors
