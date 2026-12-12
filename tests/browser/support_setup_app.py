"""Shared pieces of the browser checks of step 12's screens in the `/app` shell (slices 12b5, 12b6, 12d-app, 12e, 12c3, 12a2).
Written by the tester; the builder never edits tests/. It holds no assertion of its own beyond what a helper must check to work.

Not a test file (pytest does not collect it). Browser tests are skipped unless INTENDORA_BROWSER=1.

What it gives:
    service            fixture: `make(build, name="store", now=NOW_MON, **app)` -> (url, store, built); `build(path)` makes the store (and may return
                       `(store, more)`); the service is `create_app` over it on a free port in a thread; `**app` goes to `create_app`
    pages              fixture: `open_page(url, size=PHONE, load=True, path="/app", csrf=None)` -> AppPage; closed after the test
    AppPage            a 390 by 844 touch page (or `size`) that records every request (method, path, query, body, headers), console error and page error
                       from before its first load; `.writes(op)`, `.reads(path)`, `.q(qid)`, `.tap(locator)`, `.offline(flag)`
    stores             `blank(path)`
    long_date("2027-08-31") -> "31 August 2027"

Every write is `POST /api/ops/<operation>` with an `idempotency_key`; when the shell carries `<meta name="intendora-csrf">`, every write also sends the
header `Intendora-CSRF` with its content; a page at rest makes only the light check of the store's stamp (`GET /api/health`).
"""

import json
import os
import re
import socket
import sys
import threading
import urllib.request
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))

from support_polling import poll_until, poll_value
from support_record_and_patch import NOW_MON
from support_store import blank_store, settings_of
from support_writes import is_persons_write

from conftest import mod

BROWSER = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1",
    reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
)
PHONE, DESKTOP = (390, 844), (1280, 800)
BROWSER_ZONE = "Europe/Lisbon"
REFUSED = re.compile(
    r"Failed to load resource.*\b4\d\d\b"
)  # Chromium logs a refusal the test itself caused; nothing else is let through


def long_date(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B} {d.year}"


def squash(text):
    return " ".join(text.split())


def get_json(url, path):
    with urllib.request.urlopen(url + path) as r:
        return json.load(r)


# ---------------------------------------------------------------- the service
@pytest.fixture
def service(tmp_path):
    uvicorn = pytest.importorskip("uvicorn")
    started = []

    def make(build, name="store", now=NOW_MON, **app):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        folder = tmp_path / f"{name}-{len(started)}" / name
        folder.parent.mkdir(parents=True)
        built = build(folder)
        store = built[0] if isinstance(built, tuple) else built
        server_app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: now, **app)
        server = uvicorn.Server(uvicorn.Config(server_app, log_level="warning"))
        thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
        thread.start()
        poll_until(lambda: server.started, 15)
        assert server.started, "the service did not start"
        started.append((server, thread, store))
        return url, store, built

    yield make
    for server, thread, store in started:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


# ---------------------------------------------------------------- the page

LOAD_MS = 10000  # a loaded machine (the box runs at load 16 to 22) is slow to show a control: the wait is on state, up to this, and a pass is as fast as ever


class AppPage:
    def __init__(self, sync_api, url, size=PHONE, load=True, path="/app", csrf=None):
        self.pw = sync_api.sync_playwright().start()
        try:
            self.browser = self.pw.chromium.launch()
            self.context = self.browser.new_context(
                viewport={"width": size[0], "height": size[1]},
                has_touch=True,
                is_mobile=size == PHONE,
                timezone_id=BROWSER_ZONE,
            )
            self.page = self.context.new_page()
            self.page.set_default_timeout(LOAD_MS)
            sync_api.expect.set_options(
                timeout=LOAD_MS
            )  # this version sets the one shared default, and returns nothing
            self.expect = sync_api.expect
            self.requests, self.console_errors = [], []
            self.page.on(
                "request",
                lambda r: self.requests.append(
                    (
                        r.method,
                        r.url.split("?")[0].removeprefix(url),
                        r.post_data,
                        r.url.partition("?")[2],
                        dict(r.headers),
                    )
                ),
            )
            self.page.on("console", lambda m: self.console_errors.append(m.text) if m.type == "error" else None)
            self.page.on("pageerror", lambda e: self.console_errors.append(str(e)))
            self.url, self.path, self.csrf = url, path, csrf
            if (
                csrf is not None
            ):  # the shell as a signed-in phone gets it: the meta the server adds just before `</head>`

                def add_meta(route):
                    response = route.fetch()
                    text = response.text().replace("</head>", f'<meta name="intendora-csrf" content="{csrf}"></head>')
                    route.fulfill(response=response, body=text)

                self.page.route("**/app", add_meta)
            if load:
                self.load()
        except BaseException:  # a page that cannot open must not leave its Playwright running in this worker
            self.pw.stop()
            raise

    def load(self):
        self.page.goto(
            self.url + self.path, timeout=30000
        )  # the first load only; every interaction after keeps the default
        self.page.wait_for_load_state("networkidle", timeout=30000)

    def close(self):
        try:
            self.browser.close()
        finally:
            self.pw.stop()

    # what was sent
    def writes(self, operation):
        return [json.loads(b) for m, p, b, _q, _h in self.requests if m == "POST" and p == f"/api/ops/{operation}"]

    def write_requests(self):
        return [(p, json.loads(b) if b else None, h) for m, p, b, _q, h in self.requests if is_persons_write(m, p)]

    def reads(self, path):
        return [q for m, p, _b, q, _h in self.requests if m == "GET" and p == path]

    def api_gets(self):
        return [p for m, p, _b, _q, _h in self.requests if m == "GET" and p.startswith("/api/")]

    # what is shown
    def button(self, name, scope=None):
        return (scope or self.page).get_by_role("button", name=name, exact=True)

    def field(self, scope=None):
        return (scope or self.page).locator("input:not([type=hidden]):visible, textarea:visible")

    def tap(self, locator):
        locator.tap()

    def offline(self, flag):
        self.context.set_offline(flag)

    def saving(self, act):
        """Do `act` and wait for the page's `save` to be answered (never a sleep)."""
        with self.page.expect_response(lambda r: r.url.endswith("/api/ops/save")):
            act()

    def text(self):
        return squash(self.page.locator("body").inner_text())


@pytest.fixture
def pages():
    sync_api = pytest.importorskip("playwright.sync_api")
    made = []

    def open_page(url, **kw):
        p = AppPage(sync_api, url, **kw)
        made.append(p)
        return p

    yield open_page
    for p in made:
        p.close()


def clean(p, allowed=0):
    """No console error beyond the Chromium lines for a refusal the test caused (at most `allowed`), and no `None` on the screen."""
    other = [e for e in p.console_errors if not REFUSED.match(e)]
    assert other == [], p.console_errors
    assert len(p.console_errors) - len(other) <= allowed, p.console_errors
    assert "None" not in p.page.locator("body").inner_text()


# ---------------------------------------------------------------- stores
def blank(path):
    """Nothing in it: no goal, no Settings, no draft (what `serve` makes)."""
    return blank_store(path)


def eventually(fn, seconds=5.0):
    """Poll `fn()` until it returns something true (the store is read from outside the page); returns it, or the last value."""
    return poll_value(fn, seconds)


__all__ = [
    "BROWSER", "BROWSER_ZONE", "DESKTOP", "NOW_MON", "PHONE", "AppPage",
    "eventually", "blank", "clean", "get_json", "long_date", "mod", "pages", "service", "settings_of", "squash",
]  # fmt: skip
