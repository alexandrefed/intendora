"""Shared pieces of the browser checks that open the shell at `/` (the shell-swap ports). Written by the tester; the builder never edits tests/.

Not a test file (pytest does not collect it). Browser tests are skipped unless INTENDORA_BROWSER=1.

    serve_moving(tmp_path, grid=None, empty=False, now=START, **app)   context manager -> (url, store, clock): the real app over the demo grid
        (or `grid`, or a store with its schema and nothing else when `empty`), on a free loopback port; `clock.at` can be moved by the test
        (`clock.advance(days=1)`); one Done on the day before, so two quiet days do not make the page offer a low-capacity day
    open_root(browser, url, path="/", viewport="phone", csrf=None)      -> (context, page, log): a page at `path` with its first squares
        painted; `log` records every request `(method, path, status or None)` and every console error, from before the first load
    SQUARES            selector of the 81 squares of the overview
    marks(page, node_id, mark="check")   how many `[data-mark=<mark>]` the overview square of `node_id` holds
"""

import contextlib
import json
import os
import re
import socket
import threading
from datetime import datetime, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import pytest
from support_polling import poll_until

from conftest import mod

TZ = ZoneInfo("Europe/Lisbon")
START = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)  # a Monday: h-prep has two slots, every demo node has its day
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
SQUARES = '[role="grid"][data-view="overview"] [role="gridcell"]'
PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1280, "height": 800}


class MovingClock:
    def __init__(self, at):
        self.at = at

    def __call__(self):
        return self.at

    def advance(self, **delta):
        self.at = self.at + timedelta(**delta)


def demo_grid():
    here = os.path.dirname(__file__)
    with open(os.path.join(here, "..", "fixtures", "demo-grid.json")) as f:
        return json.load(f)


@contextlib.contextmanager
def serve_moving(tmp_path, grid=None, empty=False, now=START, **app):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    if empty:
        mod("schema").ensure(store)
    else:
        mod("loader").load_grid(store, grid or demo_grid(), now=LOADED_AT)
        quiet = mod("ops.record").record_event(
            store,
            {"kind": "done", "node_id": "h-plan-week", "idempotency_key": "quiet-run-ender"},
            actor="person", via="web", now=datetime(2026, 12, 6, 10, 0, tzinfo=TZ),
        )  # fmt: skip
        assert quiet["ok"], quiet
    clock = MovingClock(now)
    server_app = mod("web.app").create_app(store, allowed_origins=[url], clock=clock, **app)
    server = uvicorn.Server(uvicorn.Config(server_app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    try:
        yield url, store, clock
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


class Log:
    def __init__(self, page):
        self.requests, self.statuses, self.console_errors = [], [], []
        page.on("request", lambda r: self.requests.append((r.method, urlsplit(r.url).path, r.url)))
        page.on("response", lambda r: self.statuses.append((r.request.method, urlsplit(r.url).path, r.status)))
        page.on("console", lambda m: self.console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: self.console_errors.append(str(e)))

    def after_the_last_post(self, path):
        seen = self.requests
        last = max(i for i, (m, p, _u) in enumerate(seen) if m == "POST" and p == path)
        return [(m, p) for m, p, _u in seen[last + 1 :]]

    def refused(self):
        return [(m, p, s) for m, p, s in self.statuses if s >= 400]


def open_root(browser, url, path="/", viewport="phone", csrf=None, wait=True):
    phone = viewport == "phone"
    context = browser.new_context(
        viewport=PHONE if phone else DESKTOP, has_touch=phone, is_mobile=phone, timezone_id="Europe/Lisbon"
    )
    context.set_default_timeout(10000)
    page = context.new_page()
    log = Log(page)
    if csrf is not None:

        def inject(route):
            resp = route.fetch()
            body = resp.text().replace("</head>", f'<meta name="intendora-csrf" content="{csrf}"></head>', 1)
            headers = {k: v for k, v in resp.headers.items() if k.lower() != "content-length"}
            route.fulfill(status=resp.status, headers=headers, body=body)

        page.route(re.compile(r".*/(app)?(\?.*)?$"), inject)
    page.goto(url + path, wait_until="load", timeout=30000)
    if wait:
        page.wait_for_selector(SQUARES, timeout=30000)
    return context, page, log


def marks(page, node_id, mark="check"):
    return page.locator(f'[data-view="overview"] [data-node="{node_id}"] [data-mark="{mark}"]').count()
