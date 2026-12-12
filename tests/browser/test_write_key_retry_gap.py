"""Gap of the shell swap: a write that failed on the network keeps its idempotency key, so a retry cannot count twice.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_write_key_retry_gap.py

The rule (architecture AD-5): the page makes a key for a tap and reuses it on the retry. The key is kept when the request
never got an answer (the network failed), and is let go as soon as ANY answer arrives, a success or a refusal. The old plain
page did this; the shell makes a new key on every send, so a Done whose answer was lost is counted again on the retry.

These tests open `/app`, so they hold before and after the shell takes `/`.
Two ways to lose a Done: the request never reaches the service (aborted at the network), and the request reaches the service but
its answer is lost (the case that really counts twice). Twins: after a success and after a refusal the next tap makes a NEW key.
"""

import contextlib
import json
import os
import socket
import threading
from datetime import datetime

import pytest
from support_grid_pages import dialogs, wait_until
from support_polling import let_the_dom_settle, let_the_page_idle, poll_until
from test_panel_done_skip_undo import BUSY_DAY, HABIT, SLOTS, TZ, Page  # (the page and the days of the sibling file)

from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
RECORD = "**/api/ops/record_event"
DOWN = "Intendora is not answering. It runs on your computer: wake it, or run intendora there again. Showing your last saved view; changes wait until then."


@contextlib.contextmanager
def service_and_store():
    """The service of `test_panel_done_skip_undo` (the busy Monday), with its store handed back so a test can count events."""
    uvicorn = pytest.importorskip("uvicorn")
    import tempfile

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(os.path.join(tempfile.mkdtemp(), "store"))
    here = os.path.dirname(__file__)
    with open(os.path.join(here, "..", "fixtures", "demo-grid.json")) as f:
        mod("loader").load_grid(store, json.load(f), now=LOADED_AT)
    quiet = mod("ops.record").record_event(
        store,
        {"kind": "done", "node_id": "h-plan-week", "idempotency_key": "quiet-run-ender"},
        actor="person", via="web", now=datetime(2026, 12, 6, 10, 0, tzinfo=TZ),
    )  # fmt: skip
    assert quiet["ok"], quiet
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: BUSY_DAY)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    try:
        yield url, store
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


def done_events(store, node_id):
    return store.query(
        "MATCH (e:Event {kind: 'done', op: 'record_event'})-[:ON]->(n:Node {id: '" + node_id + "'}) RETURN e.id AS id"
    )


def record_keys(p):
    """The idempotency keys of every record_event the page sent, in order (aborted ones count: they were sent)."""
    return [
        json.loads(r.post_data)["idempotency_key"]
        for r in p.requests
        if r.method == "POST" and r.url.endswith("/api/ops/record_event")
    ]


def wait_for_text(p, text, seconds=4.0):
    p.page.wait_for_function("(t) => document.body.innerText.includes(t)", arg=text, timeout=seconds * 1000)


def open_square(p, node_id):
    """Open the panel of the visible copy of a square (the overview keeps a hidden copy of a node the open 3x3 also shows)."""
    p.page.evaluate(
        "Promise.all(document.getAnimations().map((a) => a.finished))"
    )  # a closing sheet or a travel has ended: nothing lies over the square
    square = p.page.locator(f'.board [data-node="{node_id}"]:visible').first
    square.wait_for(state="visible")
    square.tap()
    p.page.wait_for_selector('[role="dialog"]', state="visible")


def tap_done_and_wait_for_the_request(p, node_id, count_before):
    """Tap Done in the node's open panel; wait until a new record_event has been sent. Reopens the panel when it has closed."""
    if p.page.locator('[role="dialog"]').count() == 0 or not p.page.locator('[role="dialog"]').is_visible():
        open_square(p, node_id)
    key = p.page.locator('[role="dialog"] button[data-action="done"]')
    assert key.count() == 1, "the panel has no single Done key"
    key.tap()
    poll_until(lambda: len(record_keys(p)) > count_before, 4)
    assert len(record_keys(p)) > count_before, "the tap sent no record_event"


def settle(p):
    for request in list(p.requests):  # every Done sent has been answered (or has failed) ...
        if request.method == "POST" and request.url.endswith("/api/ops/record_event"):
            request.response()
    let_the_page_idle(p.page)
    let_the_dom_settle(p.page)  # ... and its answer is painted (a notice, a patch)


def test_a_done_that_never_reached_the_service_is_retried_with_the_same_key_and_counts_once(browser):
    with service_and_store() as (url, store):
        p = Page(browser, url)
        try:
            failing = {"left": 1}

            def handler(route):
                if failing["left"] > 0:
                    failing["left"] -= 1
                    route.abort("failed")
                else:
                    route.continue_()

            p.page.route(RECORD, handler)
            open_square(p, HABIT)
            tap_done_and_wait_for_the_request(p, HABIT, 0)
            wait_for_text(p, DOWN)  # must-refuse: the person is told it did not go through
            assert done_events(store, HABIT) == [], "a Done the service never saw is in the store"
            tap_done_and_wait_for_the_request(p, HABIT, 1)
            settle(p)
            keys = record_keys(p)
            assert len(keys) == 2, keys
            assert keys[0] == keys[1], f"the retry of a failed tap made a new key: {keys}"
            assert len(done_events(store, HABIT)) == 1  # must-allow: the retry went through, once
        finally:
            p.close()


def test_a_done_whose_answer_was_lost_is_retried_with_the_same_key_and_counts_once(browser):
    with service_and_store() as (url, store):
        p = Page(browser, url)
        try:
            lost = {"left": 1}

            def handler(route):
                if lost["left"] > 0:
                    lost["left"] -= 1
                    route.fetch()  # the service gets the Done and answers; the answer never reaches the page
                    route.abort("failed")
                else:
                    route.continue_()

            p.page.route(RECORD, handler)
            open_square(p, HABIT)
            tap_done_and_wait_for_the_request(p, HABIT, 0)
            wait_for_text(p, DOWN)
            assert len(done_events(store, HABIT)) == 1, "the service should have the Done whose answer was lost"
            tap_done_and_wait_for_the_request(p, HABIT, 1)
            settle(p)
            keys = record_keys(p)
            assert len(keys) == 2, keys
            assert keys[0] == keys[1], f"the retry of a lost answer made a new key: {keys}"
            assert len(done_events(store, HABIT)) == 1, "the Done was counted twice"
        finally:
            p.close()


def test_after_a_successful_done_the_next_done_of_a_two_slot_habit_sends_a_new_key_and_counts_twice(browser):
    with service_and_store() as (url, store):
        p = Page(browser, url)
        try:
            open_square(p, SLOTS)
            tap_done_and_wait_for_the_request(p, SLOTS, 0)
            settle(p)
            assert len(done_events(store, SLOTS)) == 1
            assert dialogs(p.page) == 1, "the card stays open after a Done and says the change"
            assert wait_until(
                lambda: p.page.locator('[role="dialog"] [data-primary]').inner_text().strip() == "Done, Evening"
            ), "the key did not move on to the evening slot"
            tap_done_and_wait_for_the_request(p, SLOTS, 1)  # the evening slot: a second, different Done
            settle(p)
            keys = record_keys(p)
            assert len(keys) == 2, keys
            assert keys[0] != keys[1], f"two Dones that both got an answer shared a key: {keys}"
            assert len(done_events(store, SLOTS)) == 2, "the second Done was swallowed by the first one's key"
        finally:
            p.close()


def test_after_a_refusal_the_next_tap_sends_a_new_key(browser):
    with service_and_store() as (url, store):
        p = Page(browser, url)
        try:
            refusing = {"left": 1}

            def handler(route):
                if refusing["left"] > 0:
                    refusing["left"] -= 1
                    route.fulfill(
                        status=422,
                        content_type="application/json",
                        body=json.dumps({"ok": False, "error": {"code": "refused", "message": "This was refused."}}),
                    )
                else:
                    route.continue_()

            p.page.route(RECORD, handler)
            open_square(p, HABIT)
            tap_done_and_wait_for_the_request(p, HABIT, 0)
            wait_for_text(p, "This was refused.")  # the refusal's own words, not the connection's
            assert done_events(store, HABIT) == []
            tap_done_and_wait_for_the_request(p, HABIT, 1)
            settle(p)
            keys = record_keys(p)
            assert len(keys) == 2, keys
            assert keys[0] != keys[1], f"a refused tap kept its key: {keys}"
            assert len(done_events(store, HABIT)) == 1  # must-allow: the next tap went through
        finally:
            p.close()
