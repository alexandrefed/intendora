"""Shared pieces of the browser checks of step 12's screens in the `/app` shell (slices 12b5, 12b6, 12d-app, 12e, 12c3, 12a2).
Written by the tester; the builder never edits tests/. It holds no assertion of its own beyond what a helper must check to work.

Not a test file (pytest does not collect it). Browser tests are skipped unless INTENDORA_BROWSER=1.

What it gives:
    service            fixture: `make(build, name="store", now=NOW_MON, **app)` -> (url, store, built); `build(path)` makes the store (and may return
                       `(store, more)`); the service is `create_app` over it on a free port in a thread; `**app` goes to `create_app`
    pages              fixture: `open_page(url, size=PHONE, load=True, path="/app", csrf=None)` -> AppPage; closed after the test
    AppPage            a 390 by 844 touch page (or `size`) that records every request (method, path, query, body, headers), console error and page error
                       from before its first load; `.writes(op)`, `.reads(path)`, `.q(qid)`, `.tap(locator)`, `.offline(flag)`
    stores             `blank(path)`, `first_question(path)`, `through_questions(part, before)(path)`, `centre_kept(path)`, `ring_waiting(path)`
    served(url, part), question_text(url, part, qid), part_label(url, part)   what the service says: the tests never type a question
    long_date("2027-08-31") -> "31 August 2027"

The DOM contract the screens share (hooks marked "derived" are the tester's, because the plan gives none; every word in backticks is product copy):
    entry              `/app` on a store with no goal and nothing answered: a primary key `Start with your main Goal` and no grid at all (no visible
                       element role="grid", no square). With answers waiting or a part kept but the first sitting not done: a key `Continue your setup`
                       with the next part's label (`header.setup.label` of the day read) and the grid, once a related goal is kept, below it.
                       `Menu` is a button; it opens the main menu with `Settings` and `Setup questions` (derived).
    setup area         `#setup` (derived) holds the open screen. One question per screen: exactly one visible `[data-question="<question id>"]` (derived),
                       holding the question's text VERBATIM from the served script (a `[date]` or `[centre goal]` placeholder filled, a date as
                       `31 August 2027`) and a field named by that text (role textbox) or a choice as a row of tiles (buttons with aria-pressed). The only
                       progress mark is the part's label (`First sitting · 1 of 6`, the served `session.label`): no timer, no score, no percentage.
    keys               one primary key per screen (the one wide key in the end green, 56 px tall at least: `Next`, or `Keep these answers`), every other
                       key at least 44 px tall; `Back`, `Skip` (an optional question), `Not yet known` (a button with aria-pressed, only where the served
                       question accepts it), `Earlier answers` (aria-expanded; it lists the earlier answers of the part, each with `through <AI name>`
                       when an AI wrote it), `Add another` and `That is all` on a repeated question.
    a draft            saved when the person pauses typing: `POST /api/ops/save_draft` with `base_rev` once the draft has a revision, an
                       `idempotency_key`, and the status `Saved as a draft.` (role status) beside the field; offline: `Offline · this answer is not saved yet`
                       and `Retry`, the text kept in the field, nothing shown as saved before the save answers.
    draft block        `#draft-block` (the id of slice 12b4) inside `#setup` while drafts that place goals wait: the centre square and eight places
                       `[data-place="1".."8"]` (derived; 1 top left, then clockwise); a place that holds a draft goal carries `data-draft="true"` and its
                       title; an empty place carries `data-empty="true"`, an svg and no words.
    Keep               `#keep` (derived) with the primary key `Keep these answers`; each answer `[data-key="<draft key>"]`, each other version
                       `[data-version="<index>"]` with `Keep this one`, `Edit` on text, sentence and date answers (one input or textarea), `Use these words`
                       on a suggestion; `Kept.` after (the contract of the old page's Keep, `test_keep_browser_12c.py`).
    settings           `Menu` then `Settings`: the heading `Connect your AI` (see the 12a2 file).
Every write is `POST /api/ops/<operation>` with an `idempotency_key`; when the shell carries `<meta name="intendora-csrf">`, every write also sends the
header `Intendora-CSRF` with its content; nothing is polled (a page at rest makes no request).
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

from support_keep_session import ai_store  # noqa: E402
from support_keepv2 import Sitting, entries, save_entries  # noqa: E402
from support_polling import poll_until, poll_value
from support_record_and_patch import NOW_MON  # noqa: E402
from support_setup_drafts_and_tools import all_drafts, blank_store, body, draft, read, save, settings_of  # noqa: E402
from support_writes import is_persons_write  # noqa: E402

from conftest import mod  # noqa: E402

BROWSER = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1",
    reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
)
PHONE, DESKTOP = (390, 844), (1280, 800)
BROWSER_ZONE = "Europe/Lisbon"
AI = "Replay Helper"
START, CONTINUE, KEEP_BUTTON = "Start with your main Goal", "Continue your setup", "Keep these answers"
SAVED, OFFLINE = "Saved as a draft.", "Offline · this answer is not saved yet"
NOT_YET, NEXT = "Not yet known", "Next"
REFUSED = re.compile(
    r"Failed to load resource.*\b4\d\d\b"
)  # Chromium logs a refusal the test itself caused; nothing else is let through


def long_date(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B} {d.year}"


def squash(text):
    return " ".join(text.split())


def get_json(url, path):
    with urllib.request.urlopen(url + path) as r:  # noqa: S310 (a local test server)
        return json.load(r)


def served(url, part, scope=None):
    return get_json(url, f"/api/setup/script?session={part}" + (f"&scope={scope}" if scope else ""))


def question_text(url, part, qid, scope=None):
    for q in served(url, part, scope)["questions"]:
        if q["id"] == qid:
            return q["text"]
    raise KeyError((part, qid))


def part_label(url, part):
    return served(url, part)["session"]["label"]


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
# The gap card the page puts up for a few milliseconds while it reads the next question (`aria-busy="true"`, no keys, still naming the question being left) is no screen:
# every reader of "the question on show" leaves it out, so it reads as "moving on".
NOT_BUSY = ':not([aria-busy="true"])'
QUESTION = "[data-question]" + NOT_BUSY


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
            self.page.set_default_timeout(5000)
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
            self.url + self.path, timeout=15000
        )  # the first load only; every interaction after keeps the default
        self.page.wait_for_load_state("networkidle", timeout=15000)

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
    def q(self, qid):
        return self.page.locator(f'[data-question="{qid}"]{NOT_BUSY}')

    @property
    def shown(self):
        return self.page.locator(f"[data-question]{NOT_BUSY}:visible")

    def button(self, name, scope=None):
        return (scope or self.page).get_by_role("button", name=name, exact=True)

    def field(self, scope=None):
        return (scope or self.page).locator("input:not([type=hidden]):visible, textarea:visible")

    def tap(self, locator):
        locator.tap()

    def offline(self, flag):
        self.context.set_offline(flag)

    def saving(self, act):
        """Do `act` and wait for the page's `save_draft` to be answered (never a sleep)."""
        with self.page.expect_response(lambda r: r.url.endswith("/api/ops/save_draft")):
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


def through_questions(part, before, scope=None):
    """`build(path)`: an empty store with an approved AI and the invented person's answers of `part` up to, not including, question `before`."""

    def build(path):
        store, who = ai_store(path, AI)
        ents = entries(part, scope=scope)
        cut = next((i for i, e in enumerate(ents) if e["id"] == before), len(ents))
        save_entries(store, ents[:cut], {}, who)
        return store, who

    return build


def centre_kept(path):
    """The centre kept for real (its check answered `Yes`): the next part is `ring`. Returns `(store, sitting)`."""
    sitting = Sitting(path)
    sitting.centre()
    return sitting.store, sitting


def ring_waiting(path):
    """The centre kept and the ring's answers saved as drafts through the AI: the next part is `ring`, every question answered."""
    store, sitting = centre_kept(path)
    sitting.save("ring")
    return store, sitting


def waiting_after_centre(part, upto, scope=None):
    """`build(path)`: the centre kept for real, then `part`'s answers saved through the AI up to, not including, question `upto`."""

    def build(path):
        store, sitting = centre_kept(path)
        ents = entries(part, scope=scope)
        cut = next((i for i, e in enumerate(ents) if e["id"] == upto), len(ents))
        save_entries(store, ents[:cut], sitting.ids, sitting.who)
        return store, sitting

    return build


def eventually(fn, seconds=5.0):
    """Poll `fn()` until it returns something true (the store is read from outside the page); returns it, or the last value."""
    return poll_value(fn, seconds)


__all__ = [
    "AI", "BROWSER", "BROWSER_ZONE", "CONTINUE", "DESKTOP", "KEEP_BUTTON", "NEXT", "NOT_YET", "NOW_MON", "OFFLINE", "PHONE", "SAVED",
    "START", "AppPage", "NOT_BUSY", "QUESTION", "eventually", "waiting_after_centre", "Sitting", "all_drafts", "blank", "body", "draft", "centre_kept", "clean", "entries", "get_json", "long_date", "mod", "pages",
    "part_label", "question_text", "read", "ring_waiting", "save", "save_entries", "served", "settings_of", "service", "squash", "through_questions",
]  # fmt: skip
