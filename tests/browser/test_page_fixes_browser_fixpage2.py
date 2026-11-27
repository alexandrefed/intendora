"""fix-page-2: two things the orchestrator's walk of the hosted page found, in a real browser at 390 by 844. BROWSER TEST MACHINE ONLY. Written by the tester;
the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run on the browser test machine:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_page_fixes_browser_fixpage2.py

1. The setup line after a part that is done with the AI. While the setup is not complete, no drafts wait and the store is not empty, `#setup-line` says where to
   go on: `Next: <label>. Continue it with your AI.`, where <label> is the part's label from the service (the header's `setup.label`, the same text
   `/api/setup/script` names for `setup.next_session`). The module types no part id and no label. The wording is the lead's example: neither the plan (slice
   12c) nor EXPERIENCE.md gives a sentence for it (EXPERIENCE.md only says `Continue your setup` with the next session's name when something waits).
   Twins: drafts waiting -> `Continue your setup` with its button, no `Next:`; setup complete -> no line; empty store -> as today; a part with nothing to keep ->
   the tap line, no `Next:`.
2. The Connected AIs list writes `<time>` texts the `en-GB` way with the 24-hour time: `7 Dec 2026, 13:12` (day, abbreviated month, year, comma, hh:mm), whatever
   the browser's own locale (the context here is en-US). The `datetime` attribute keeps the stored ISO stamp.
"""

import json
import os
import re
import socket
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))

from support_2d import NOW_MON, NOW_TUE  # noqa: E402
from support_5c import open_, settings_of  # noqa: E402
from support_12b import ai_store  # noqa: E402
from support_keepv2 import Sitting, seeded  # noqa: E402

from conftest import mod  # noqa: E402

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

PHONE = (390, 844)
ZONE = ZoneInfo("Europe/Lisbon")  # UTC+0 in December
CONTINUE, KEEP_BUTTON = "Continue your setup", "Keep these answers"
TAP = "Tap a square to open it, then tap what you want to do."
NEXT_WITH_AI = "Continue it with your AI."
CONNECTED_AT = datetime(2026, 12, 7, 10, 0, tzinfo=ZONE)
WROTE = "2026-12-07T13:12:00+00:00"


# ---------------------------------------------------------------- the service
@pytest.fixture
def service(tmp_path):
    """`make(build, name="store", now=NOW_MON)` -> (url, store); `build(path)` makes the store (a store or `(store, more)`)."""
    uvicorn = pytest.importorskip("uvicorn")
    started = []

    def make(build, name="store", now=NOW_MON):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        folder = tmp_path / f"{name}-{len(started)}" / name
        folder.parent.mkdir(parents=True)
        built = build(folder)
        store = built[0] if isinstance(built, tuple) else built
        app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: now)
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
        thread.start()
        deadline = time.time() + 15
        while not server.started and time.time() < deadline:
            time.sleep(0.05)
        assert server.started, "the service did not start"
        started.append((server, thread, store))
        return url, store

    yield make
    for server, thread, store in started:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


class Page:
    def __init__(self, sync_api, url):
        self.pw = sync_api.sync_playwright().start()
        self.browser = self.pw.chromium.launch()
        context = self.browser.new_context(
            viewport={"width": PHONE[0], "height": PHONE[1]},
            has_touch=True,
            is_mobile=True,
            timezone_id="Europe/Lisbon",
            locale="en-US",  # the browser's own form is the American one: the page must not follow it
        )
        self.page = context.new_page()
        self.page.set_default_timeout(10000)
        self.expect = sync_api.expect
        self.requests, self.console_errors = [], []
        self.page.on(
            "request", lambda r: self.requests.append((r.method, r.url.split("?")[0].removeprefix(url), r.post_data))
        )
        self.page.on("console", lambda m: self.console_errors.append(m.text) if m.type == "error" else None)
        self.page.on("pageerror", lambda e: self.console_errors.append(str(e)))
        self.page.goto(url + "/")
        self.page.wait_for_load_state("networkidle")

    def close(self):
        self.browser.close()
        self.pw.stop()

    def writes(self, operation):
        return [json.loads(b) for m, p, b in self.requests if m == "POST" and p == f"/api/ops/{operation}"]

    @property
    def line(self):
        return self.page.locator("#setup-line")


@pytest.fixture
def pages():
    sync_api = pytest.importorskip("playwright.sync_api")
    made = []

    def open_page(url):
        p = Page(sync_api, url)
        made.append(p)
        return p

    yield open_page
    for p in made:
        p.close()


def get_json(url, path):
    import urllib.request

    with urllib.request.urlopen(url + path) as r:  # noqa: S310 (a local test server)
        return json.load(r)


def squash(text):
    return " ".join(text.split())


# ---------------------------------------------------------------- stores
def centre_kept(path):
    """The centre part is kept through the page's own route (1.4b answered `Yes`); the next part, the ring, is the AI's and nothing waits."""
    sitting = Sitting(path)
    sitting.centre()
    return sitting.store


def ring_kept(path):
    """The ring is kept too (related goals around the centre): the next part is `start`, and nothing waits for it."""
    store, _who = seeded(path, "ring")
    return store


# ================================================================ 1. the setup line says what comes next
@pytest.mark.parametrize("build", [centre_kept, ring_kept], ids=["after-centre", "after-ring"])
def test_when_the_next_part_is_the_ais_and_nothing_waits_the_line_says_where_to_go_on_in_the_services_words(
    service, pages, build
):
    url, store = service(build)
    setup = get_json(url, "/api/day")["header"]["setup"]
    assert not setup["complete"] and setup["drafts_waiting"] == [], setup
    next_part = setup["next_session"]
    label = get_json(url, f"/api/setup/script?session={next_part}")["session"]["label"]
    assert label and label == setup["label"], (
        label,
        setup,
    )  # the label the line must show comes from the service, twice
    p = pages(url)
    p.expect(p.line).to_be_visible()
    text = squash(p.line.inner_text())
    assert text == f"Next: {label}. {NEXT_WITH_AI}", text
    assert CONTINUE not in text and KEEP_BUTTON not in p.page.locator("body").inner_text(), "nothing waits to be kept"
    assert p.writes("open_session") == [] and p.writes("keep_session") == [], "saying it changes nothing"
    assert "None" not in p.page.locator("body").inner_text()
    assert p.console_errors == [], p.console_errors


def test_the_two_stores_name_different_parts_so_a_typed_label_cannot_pass(service):
    first, _ = service(centre_kept)
    second, _ = service(ring_kept)
    a = get_json(first, "/api/day")["header"]["setup"]
    b = get_json(second, "/api/day")["header"]["setup"]
    assert a["next_session"] != b["next_session"] and a["label"] != b["label"], (a, b)


def test_twin_drafts_waiting_keep_the_continue_line_with_its_button_and_no_next_line(service, pages):
    def build(path):
        sitting = Sitting(path)
        sitting.centre()
        sitting.save("ring")
        return sitting.store

    url, _store = service(build)
    p = pages(url)
    p.expect(p.line).to_be_visible()
    p.expect(p.line).to_contain_text(CONTINUE)
    p.expect(p.line.get_by_role("button", name=KEEP_BUTTON, exact=True)).to_have_count(1)
    assert "Next:" not in p.line.inner_text() and NEXT_WITH_AI not in p.line.inner_text()
    assert p.console_errors == [], p.console_errors


def test_twin_a_complete_setup_has_no_line(service, pages):
    def build(path):
        from support_5c import body, completion_store, save

        store = completion_store(path)
        save(store, body("4.11", {"choice": "Go to my grid"}, item="1"))
        open_(store, "first-day")
        assert settings_of(store).get("setup_complete_on")
        return store

    url, _store = service(build)
    assert get_json(url, "/api/day")["header"]["setup"]["complete"] is True
    p = pages(url)
    p.expect(p.page.locator("#grid .cell").first).to_be_visible()
    p.expect(p.line).to_be_hidden()
    assert "Next:" not in p.page.locator("body").inner_text()


def test_twin_an_empty_store_is_as_today_no_line_and_no_next(service, pages):
    url, _store = service(lambda path: ai_store(path, "Replay Helper"))
    p = pages(url)
    p.expect(p.page.locator("#empty-state")).to_be_visible()
    body_text = p.page.locator("body").inner_text()
    assert NEXT_WITH_AI not in body_text and CONTINUE not in body_text and "Next:" not in body_text
    p.expect(p.line).to_be_hidden()


def test_twin_a_part_with_nothing_to_keep_still_says_to_tap_a_square_and_no_next_line(service, pages):
    def build(path):
        from support_5c import body, completion_store, save

        store = completion_store(path)
        save(store, body("4.11", {"choice": "Go to my grid"}, item="1"))
        return store

    url, _store = service(build, now=NOW_TUE)  # the last part is next and has nothing to keep (as in the 12c test)
    p = pages(url)
    p.expect(p.line).to_be_visible()
    p.expect(p.line).to_contain_text(TAP)
    assert NEXT_WITH_AI not in p.line.inner_text()


# ================================================================ 2. the Connected AIs list writes its dates the British way
def connected_ais(path):
    store = mod("store").open_store(str(path))
    mod("schema").ensure(store)
    ops = mod("ops.connections")
    walker = ops.connect_ai(store, {"name": "walker", "read_only": False}, actor="person", via="web", now=CONNECTED_AT)[
        "result"
    ]["connection"]
    quiet = ops.connect_ai(store, {"name": "quiet", "read_only": False}, actor="person", via="web", now=CONNECTED_AT)[
        "result"
    ]["connection"]
    store.transaction(lambda tx: ops.mark_write(tx, walker["id"], WROTE))
    return store, walker, quiet


def en_gb(iso):
    d = datetime.fromisoformat(iso).astimezone(ZONE)
    return re.compile(rf"^{d.day} {d:%b}\.? {d.year},? {d:%H:%M}$")


def test_the_connected_list_writes_connected_and_last_write_times_en_gb_with_the_24_hour_clock(service, pages):
    url, store = service(connected_ais)
    p = pages(url)
    stored = {c["name"]: c for c in mod("ops.connections").list_connections(store)}
    assert stored["walker"]["last_write_at"] == WROTE and not stored["quiet"].get("last_write_at")
    row = p.page.locator(f'#connections [data-connection="{stored["walker"]["id"]}"]')
    p.expect(row.locator("time")).to_have_count(2)
    connected = row.locator(f'time[datetime="{stored["walker"]["created_at"]}"]')
    wrote = row.locator(f'time[datetime="{WROTE}"]')  # twin: the attribute keeps the stored ISO stamp
    p.expect(connected).to_have_count(1)
    p.expect(wrote).to_have_count(1)
    shown_connected, shown_wrote = connected.inner_text().strip(), wrote.inner_text().strip()
    assert en_gb(stored["walker"]["created_at"]).match(shown_connected), shown_connected  # e.g. `7 Dec 2026, 10:00`
    assert en_gb(WROTE).match(shown_wrote), shown_wrote  # e.g. `7 Dec 2026, 13:12`: 13, not 1 PM
    for text in (shown_connected, shown_wrote):
        assert not re.search(r"\b[AP]M\b", text, re.I), text


def test_twin_a_connection_that_never_wrote_has_one_time_in_the_same_form(service, pages):
    url, store = service(connected_ais)
    p = pages(url)
    quiet = {c["name"]: c for c in mod("ops.connections").list_connections(store)}["quiet"]
    row = p.page.locator(f'#connections [data-connection="{quiet["id"]}"]')
    p.expect(row.locator("time")).to_have_count(1)
    shown = row.locator("time").inner_text().strip()
    assert en_gb(quiet["created_at"]).match(shown), shown
    assert row.locator("time").get_attribute("datetime") == quiet["created_at"]
