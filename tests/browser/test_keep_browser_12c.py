"""Slice 12c: the Keep screen on the plain page, in a real browser at 390 by 844. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never
edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run on the browser test machine:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_keep_browser_12c.py

Pins acceptance checks 31, 33 (the screen), 38, 39 (its screen half), 70, 88, 90, 96, 117 and 126. The service runs `create_app` over a store seeded
through the operations' own functions (the invented person's drafts, saved through an approved AI named `Replay Helper`: its name differs from its
slug `replay-helper`, so a page that shows the slug fails), under uvicorn in a thread on a free port; every write is read back from the store.
Question texts, labels and dates are read from the SERVICE, never typed here, except the words the plan quotes. Ported to script 2.0.1: a session is a part
(`centre`, `ring`, `start`, `block:<goal>`, `routine:<goal>`, `first-day`), seeded through support_keepv2. Not ported, because the setup line only offers the NEXT part and the
weekly-review parts (`routine-after-a-week`: 6.7a versions, 6.7b; `two-weeks-in`: 3.8b) are not the next part of any store: the 3.8b date check (check 96) and the 6.7b check
(check 117) screens, and 6.7a itself; check 70's versions screen and check 39's adopted suggestion are pinned on the first sitting's parts instead.

What the builder must implement (the words are the plan's; the hooks marked "derived" are the tester's, because the plan gives none):
    #setup-line         inside #modules; `Continue your setup`, the next session's label (the header's `setup.label`) and a button `Keep these answers`
                        when the header's next session is a part with something to keep and its `drafts_waiting` has that part; nothing of the kind when nothing waits
    #keep               section inside #modules, hidden until the button is tapped; inside it exactly one button `Keep these answers`
    each answer         an element `[data-key="<draft key>"]` (derived) in #keep, in script order, holding the question's text with its placeholders
                        filled (a date as `31 August 2027`), the answer word for word, `through <AI name>` (the connection's name, not its slug) when
                        the draft came through an AI, and a button `Edit` for text, sentence and date answers (it opens ONE input or textarea in the
                        block holding the current words)
    each other version  an element `[data-version="<index into the draft's alts>"]` (derived) inside its answer, with its words and `Keep this one`
    a suggestion        in its answer block: the words, `Use these words` and, for an adopted one, `Suggested by <AI name>`
    the app's checks    the key the dry run gives for them, as `[data-key]` too: 1.4b with `Yes` and `Not quite, let me rewrite it` after 1.4a; 3.8b
                        with `Keep my date` and `Change my date` (the second opens a date input); 6.7b with `Keep all of these` and `start with fewer`
    a held-back line    the words `This stays a draft until it has <missing>.` from the dry run's `held_back`
    the Keep            sends keep_session with the lines changed on screen ({key, value}, {key, version}, {key, use_suggestion: true}), an
                        idempotency_key, and `time_zone` (the browser's) only while the store has no Settings; `Kept.` after; a refusal's message under the
                        button with every field as typed
    the grid            `#grid` is not visible while the day read has no square around the centre (cells other than 5-5 all empty) and drafts wait;
                        once it has one the grid is visible and `#setup-line` is above it. No session number is read.
"""

import json
import os
import re
import socket
import sys
import threading
import time
import urllib.request
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))

from support_2d import NOW_MON, NOW_TUE  # noqa: E402
from support_5c import (  # noqa: E402
    body,
    completion_store,
    connect_who,
    draft,
    open_,
    read,
    save,
    settings_of,
)
from support_12b import ai_store, centre, inner, keep, node_count, settings  # noqa: E402
from support_keepv2 import SEED_IDS, Sitting, entries, save_entries, seeded  # noqa: E402

from conftest import mod  # noqa: E402

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

PHONE = (390, 844)
BROWSER_ZONE = "Europe/Lisbon"
AI = "Replay Helper"
CONTINUE, KEEP_BUTTON, USE, KEEP_ONE = "Continue your setup", "Keep these answers", "Use these words", "Keep this one"
REHEARSAL = "Rehearsal store: nothing here is kept for you."
TAP = "Tap a square to open it, then tap what you want to do."
NOT_QUITE = "Not quite, let me rewrite it"
REFUSED = re.compile(
    r"Failed to load resource.*\b4\d\d\b"
)  # Chromium logs each refusal the test itself causes; nothing else is let through
HELPER_A, HELPER_B = "new:4.1.1", "new:4.1.2"


# ---------------------------------------------------------------- the service
@pytest.fixture
def service(tmp_path):
    """`make(build, name="store", now=NOW_MON)` -> (url, store, built); `build(path)` makes the store (and may return more)."""
    uvicorn = pytest.importorskip("uvicorn")
    started = []

    def make(build, name="store", now=NOW_MON):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        folder = tmp_path / f"{name}-{len(started)}" / name  # the store's own folder is called `name`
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
        return url, store, built

    yield make
    for server, thread, store in started:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


def get_json(url, path):
    with urllib.request.urlopen(url + path) as r:  # noqa: S310 (a local test server)
        return json.load(r)


# ---------------------------------------------------------------- the page
class Page:
    """A page that records every request (method, path, query, body), console error and page error from before its first load."""

    def __init__(self, sync_api, url, size=PHONE, load=True):
        self.pw = sync_api.sync_playwright().start()
        self.browser = self.pw.chromium.launch()
        context = self.browser.new_context(
            viewport={"width": size[0], "height": size[1]}, has_touch=True, is_mobile=True, timezone_id=BROWSER_ZONE
        )
        self.page = context.new_page()
        self.page.set_default_timeout(10000)
        self.expect = sync_api.expect
        self.requests, self.console_errors = [], []
        self.page.on(
            "request",
            lambda r: self.requests.append(
                (r.method, r.url.split("?")[0].removeprefix(url), r.post_data, r.url.partition("?")[2])
            ),
        )
        self.page.on("console", lambda m: self.console_errors.append(m.text) if m.type == "error" else None)
        self.page.on("pageerror", lambda e: self.console_errors.append(str(e)))
        self.url = url
        if load:
            self.load()

    def load(self):
        self.page.goto(self.url + "/")
        self.page.wait_for_load_state("networkidle")

    def close(self):
        self.browser.close()
        self.pw.stop()

    def writes(self, operation):
        return [json.loads(b) for m, p, b, _q in self.requests if m == "POST" and p == f"/api/ops/{operation}"]

    def dry_runs(self):
        return [w for w in self.writes("keep_session") if w.get("dry_run")]

    def keeps(self):
        return [w for w in self.writes("keep_session") if not w.get("dry_run")]

    def script_reads(self):
        return [q for m, p, _b, q in self.requests if m == "GET" and p == "/api/setup/script"]

    @property
    def line(self):
        return self.page.locator("#setup-line")

    @property
    def keep_view(self):
        return self.page.locator("#keep")

    def block(self, key):
        return self.page.locator(f'#keep [data-key="{key}"]')

    def button(self, scope, name):
        return scope.get_by_role("button", name=name, exact=True)

    def open_keep(self):
        self.expect(self.line).to_be_visible()
        self.button(self.line, KEEP_BUTTON).click()
        self.expect(self.keep_view).to_be_visible()
        self.expect(self.keep_view.locator("[data-key]").first).to_be_visible()

    def saving(self, act):
        """Do `act` and wait for the page's `save_draft` to be answered (never a sleep)."""
        with self.page.expect_response(lambda r: r.url.endswith("/api/ops/save_draft")):
            act()

    def tap_keep(self):
        self.button(self.keep_view, KEEP_BUTTON).click()

    def field(self, scope):
        return scope.locator("input, textarea")

    def top(self, locator):
        box = locator.bounding_box()
        assert box is not None, "not shown"
        return box["y"]


@pytest.fixture
def pages():
    sync_api = pytest.importorskip("playwright.sync_api")
    made = []

    def open_page(url, **kw):
        p = Page(sync_api, url, **kw)
        made.append(p)
        return p

    yield open_page
    for p in made:
        p.close()


def clean(p, allowed=None):
    """No console error, but the Chromium lines for a refusal the test caused (at most `allowed` of them)."""
    other = [e for e in p.console_errors if not REFUSED.match(e)]
    assert other == [], p.console_errors
    assert len(p.console_errors) - len(other) <= (allowed or 0), p.console_errors
    assert "None" not in p.page.locator("body").inner_text()


# ---------------------------------------------------------------- stores (script 2.0: a session is a part, `centre`, `ring`, `start`, `block`, `routine`...)
def answer(qid, part="centre"):
    """The invented person's answer to one question of one part: the last main-run entry of the fixture (the one that stands)."""
    return [e for e in entries(part) if e["id"] == qid and "value" in e][-1]["value"]


def day1(path, skip=()):
    """An empty store with the invented person's `centre` drafts, saved through the AI `Replay Helper` (1.4b is the page's: not saved here)."""
    store, who = ai_store(path, AI)
    save_entries(store, entries("centre", skip=set(skip)), {}, who)
    return store, who


def day1_checked(path, skip=()):
    store, who = day1(path, skip)
    save(store, body("1.4b", "Yes"))  # the page's own answer to the check
    return store, who


def centre_kept_ring_waiting(path):
    """The centre is kept and the `ring` drafts wait: no related goal is on the grid yet."""
    sitting = Sitting(path)
    sitting.save("centre")
    save(sitting.store, body("1.4b", "Yes"))
    sitting.keep("centre")
    sitting.save("ring")
    return sitting.store, sitting.who


def block_waiting(path):
    """The ring and the start are kept (related goals around the centre, one live); the hull's `block` drafts wait."""
    store, who = seeded(path, "start")
    save_entries(store, entries("block", scope="new:4.1.1"), SEED_IDS, who)
    return store, who


def routine_waiting(path):
    store, who = seeded(path, "block")
    save_entries(store, entries("routine", scope="new:4.1.1"), SEED_IDS, who)
    return store, who


def first_day_next(path):
    """One goal's sitting kept and `Go to my grid` said: the next part is `first-day`; not yet opened."""
    store = completion_store(path)
    save(store, body("4.11", {"choice": "Go to my grid"}, item="1"))
    return store


def long_date(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B} {d.year}"


def placeholders(store, part, scope="centre"):
    return read(store, part, scope)["placeholders"]


def questions_of(store, part, scope="centre"):
    return {q["id"]: q for q in read(store, part, scope)["questions"]}


def refusal_message(store, part, **more):
    with pytest.raises(mod("ops").Refused) as caught:
        keep(store, part, **more)
    return caught.value.message


def cell_of_centre(url):
    day = get_json(url, "/api/day")
    return {c["cell"]: c["node_id"] for c in day["cells"]}


def around(url):
    """The squares of the day read other than the centre's own."""
    return [n for c, n in cell_of_centre(url).items() if n and c != "5-5"]


# ================================================================ the setup line (checks 88, 126)
def test_drafts_waiting_on_an_empty_store_show_the_setup_line_above_the_empty_state(service, pages):
    url, store, _ = service(day1)
    p = pages(url)
    p.expect(p.line).to_be_visible()
    p.expect(p.line).to_contain_text(CONTINUE)
    label = get_json(url, "/api/day")["header"]["setup"]["label"]
    assert label and label in p.line.inner_text(), (
        label,
        p.line.inner_text(),
    )  # the next part's name, from the service
    p.expect(p.button(p.line, KEEP_BUTTON)).to_have_count(1)
    p.expect(p.page.locator("#empty-state")).to_be_visible()  # the 3f sentence still stands, below the line
    assert p.top(p.line) <= p.top(p.page.locator("#empty-state")), "the setup line is above the empty state"
    assert p.keep_view.is_hidden(), "nothing opens before the tap"
    assert p.dry_runs() == [] and p.keeps() == [], "no Keep is tried before the person asks"
    clean(p)


def test_nothing_waiting_on_an_empty_store_shows_no_setup_line_and_no_button(service, pages):
    url, _store, _ = service(lambda path: ai_store(path, AI))  # must-refuse twin of the test above: no drafts at all
    p = pages(url)
    p.expect(p.page.locator("#empty-state")).to_be_visible()
    assert (
        KEEP_BUTTON not in p.page.locator("body").inner_text() and CONTINUE not in p.page.locator("body").inner_text()
    )
    assert p.script_reads() == [] and p.writes("keep_session") == []
    clean(p)


def test_while_no_related_goal_is_kept_the_setup_line_takes_the_grids_place_and_after_it_the_grid_is_back(
    service, pages
):
    url, store, _ = service(centre_kept_ring_waiting)
    assert node_count(store) == 1 and around(url) == [], (
        "a centre and no square around it: a grid exists, and has nothing around the centre"
    )
    p = pages(url)
    p.expect(p.line).to_contain_text(CONTINUE)
    p.expect(
        p.page.locator("#grid")
    ).to_be_hidden()  # check 88: in place of the grid while the day read has no square around the centre
    p.open_keep()
    p.tap_keep()
    p.expect(p.page.locator("body")).to_contain_text("Kept.")
    assert around(url), "the Keep put related goals around the centre"
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    p.expect(p.page.locator("#grid")).to_be_visible()
    clean(p)


def test_once_related_goals_are_kept_the_grid_lands_with_one_continue_line_above_it(service, pages):
    url, store, _ = service(block_waiting)
    assert around(url), "related goals are around the centre"
    p = pages(url)
    p.expect(p.page.locator("#grid .cell").first).to_be_visible()
    p.expect(p.line).to_be_visible()
    assert p.line.inner_text().count(CONTINUE) == 1, "one quiet line, said once"
    assert p.top(p.line) <= p.top(p.page.locator("#grid")), "the line is above the grid, not instead of it"
    p.button(p.line, KEEP_BUTTON).click()
    p.expect(p.keep_view).to_be_visible()
    assert p.script_reads() and "session=block" in p.script_reads()[-1] and "scope=g-a" in p.script_reads()[-1], (
        p.script_reads()
    )
    assert p.dry_runs() and p.dry_runs()[-1]["session"] == "block" and p.dry_runs()[-1]["scope"] == "g-a", p.dry_runs()
    shown = inner(keep(store, "block", scope="g-a", dry_run=True))["held_back"]
    assert shown, "the fixture's block leaves a held-back item: the line says so"
    p.expect(p.keep_view).to_contain_text(f"This stays a draft until it has {shown[0]['missing']}.")
    p.tap_keep()
    p.expect(p.page.locator("body")).to_contain_text("Kept.")
    assert "block:g-a" in [str(k) for k in settings_of(store)["setup_kept"]]
    (sent,) = p.keeps()
    assert sent["scope"] == "g-a" and "time_zone" not in sent, (
        sent
    )  # the store has Settings: the zone is not sent again
    held = [d for d in read(store, "block", "g-a")["drafts"] if d["key"] == shown[0]["key"]]
    assert held and held[0]["status"] == "open", "the held-back item stays a draft"
    clean(p)


def test_a_complete_setup_shows_no_line_and_a_grid_and_never_opens_first_day_again(service, pages):
    def build(path):
        store = first_day_next(path)
        open_(store, "first-day")
        assert settings_of(store).get("setup_complete_on"), "the setup completed when first-day was opened (Monday)"
        return store

    url, _store, _ = service(build)
    p = pages(url)
    p.expect(p.page.locator("#grid .cell").first).to_be_visible()
    p.expect(p.line).to_be_hidden()  # check 126
    assert (
        CONTINUE not in p.page.locator("body").inner_text() and KEEP_BUTTON not in p.page.locator("body").inner_text()
    )
    assert p.writes("open_session") == [] and p.writes("keep_session") == []
    clean(p)


# ================================================================ the last part of the first sitting (story 7.9)
def test_when_the_last_part_is_next_the_page_opens_it_once_and_says_what_to_do(service, pages):
    url, store, _ = service(
        first_day_next, now=NOW_TUE
    )  # Tuesday: no square has a target today, so opening it does not complete the setup
    header = get_json(url, "/api/day")["header"]["setup"]
    last = str(header["next_session"])
    assert last == "first-day" and not header["complete"], header
    assert last not in [str(x) for x in settings_of(store).get("setup_opened") or []]
    p = pages(url)
    p.expect(p.line).to_be_visible()
    p.expect(p.line).to_contain_text(TAP)
    sent = p.writes("open_session")
    assert len(sent) == 1 and str(sent[0]["session"]) == last and sent[0].get("idempotency_key"), sent
    assert last in [str(x) for x in settings_of(store)["setup_opened"]], settings_of(store)
    assert KEEP_BUTTON not in p.line.inner_text(), "this part has nothing to keep"
    p.page.reload()  # twin: a second visit does not open it again
    p.page.wait_for_load_state("networkidle")
    assert len(p.writes("open_session")) == 1, "once, not once per visit"
    clean(p)


# ================================================================ the rehearsal line
@pytest.mark.parametrize("name,shown", [("store-rehearsal", True), ("store", False)])
def test_the_page_says_when_a_rehearsal_store_is_served_and_only_then(service, pages, name, shown):
    def build(path):
        store = first_day_next(path)
        open_(store, "first-day")  # the setup is complete, so the rehearsal line is the only thing the line could say
        return store

    url, _store, _ = service(build, name=name)
    assert get_json(url, "/api/health")["rehearsal"] is shown
    p = pages(url)
    if shown:
        p.expect(p.line).to_be_visible()
        assert p.line.inner_text().strip().startswith(REHEARSAL), p.line.inner_text()
        assert CONTINUE not in p.line.inner_text()
    else:
        p.expect(p.line).to_be_hidden()
        assert REHEARSAL not in p.page.locator("body").inner_text()
    clean(p)


def test_the_rehearsal_line_comes_first_when_the_setup_is_not_complete_either(service, pages):
    url, _store, _ = service(day1, name="store-rehearsal")
    p = pages(url)
    p.expect(p.line).to_be_visible()
    assert p.line.inner_text().strip().startswith(REHEARSAL), p.line.inner_text()
    p.expect(p.line).to_contain_text(CONTINUE)
    p.expect(p.button(p.line, KEEP_BUTTON)).to_have_count(1)
    clean(p)


# ================================================================ the Keep view: every answer word for word (checks 31, 90)
def test_the_keep_view_lists_every_answer_in_script_order_word_for_word_with_the_ai_it_came_through(service, pages):
    url, store, (_s, who) = service(day1)
    p = pages(url)
    p.open_keep()
    asked = questions_of(store, "centre")
    drafts = [d for d in read(store, "centre")["drafts"] if d["status"] == "open" and d["value"] is not None]
    placed = []
    for d in drafts:
        block = p.block(d["key"])
        p.expect(block).to_have_count(1)
        text = block.inner_text()
        if isinstance(d["value"], str) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d["value"]):
            assert d["value"] in text, (d["key"], text)  # word for word (a date is shown the long way: see test_keep_screen_values_fixreh1)
        question = asked[d["question"]]["text"] or ""
        if question and "[" not in question:
            assert question in text, (d["key"], text)  # the question's own words, from the script
        if str(d["written_via"]).startswith("ai:"):
            assert f"through {AI}" in text and "replay-helper" not in text, (d["key"], text)  # the name, not the slug
        placed.append((p.top(block), d["question"]))
    shown = [q for _top, q in sorted(placed, key=lambda t: t[0])]  # the order the blocks sit ON THE PAGE, top to bottom
    assert len(shown) >= 8, shown
    ids = [q["id"] for q in read(store, "centre")["questions"]]
    assert [ids.index(q) for q in shown] == sorted(ids.index(q) for q in shown), "answers come in script order"
    assert p.keep_view.locator("button", has_text="Edit").count() >= 5, "text, sentence and date answers can be edited"
    assert p.dry_runs() and p.dry_runs()[0]["dry_run"] is True and p.dry_runs()[0]["session"] == "centre"
    clean(p)


def test_a_question_with_no_draft_is_not_shown_and_no_empty_answer_is_invented(service, pages):
    url, store, _ = service(lambda path: day1(path, skip=("1.9",)))
    assert not [d for d in read(store, "centre")["drafts"] if d["question"] == "1.9"], "no draft for 1.9"
    p = pages(url)
    p.open_keep()
    p.expect(p.block("centre|1.9|0")).to_have_count(0)
    p.expect(p.block("centre|1.1|0")).to_have_count(1)  # twin: an answered one is there
    clean(p)


def test_the_check_1_4b_reads_its_file_text_with_the_date_and_the_test_of_done_and_comes_after_1_4a(service, pages):
    url, store, _ = service(day1)
    p = pages(url)
    p.open_keep()
    check = p.block("centre|1.4b|0")
    p.expect(check).to_have_count(1)
    text = check.inner_text()
    assert "If this line is true on 31 August 2027, is it done?" in text, text  # check 90, the fixture's date
    assert answer("1.4a") in text, "the test of done, word for word"
    p.expect(p.button(check, "Yes")).to_have_count(1)
    p.expect(p.button(check, NOT_QUITE)).to_have_count(1)
    assert p.top(check) > p.top(p.block("centre|1.4a|0")), "1.4b is asked after 1.4a"
    clean(p)


def test_a_not_quite_returns_to_1_4a_and_keep_waits_until_1_4a_is_edited_and_1_4b_is_yes(service, pages):
    url, store, _ = service(day1)
    p = pages(url)
    p.open_keep()
    first = answer("1.4a")
    p.saving(lambda: p.button(p.block("centre|1.4b|0"), NOT_QUITE).click())
    p.expect(p.field(p.block("centre|1.4a|0"))).to_have_count(1)  # the second answer opens 1.4a's field
    assert p.field(p.block("centre|1.4a|0")).input_value() == first
    assert draft(store, "centre|1.4b|0")["value"] == NOT_QUITE  # saved with save_draft from the page
    sent = [w for w in p.writes("save_draft") if w["question"] == "1.4b"]
    assert (
        len(sent) == 1 and sent[0]["value"] == NOT_QUITE and sent[0]["item"] == "0" and sent[0].get("idempotency_key")
    ), sent
    expected = refusal_message(store, "centre")  # the service's own refusal, word for word
    p.tap_keep()
    p.expect(p.keep_view).to_contain_text(expected)
    assert node_count(store) == 0 and settings_of(store) is None, "a refused Keep writes nothing"
    p.field(p.block("centre|1.4a|0")).fill(first + " And I have the photograph.")
    p.saving(lambda: p.button(p.block("centre|1.4b|0"), "Yes").click())
    p.tap_keep()
    p.expect(p.page.locator("body")).to_contain_text("Kept.")
    assert centre(store)["test_of_done"] == first + " And I have the photograph.", (
        "the person's rewrite, kept as his words"
    )
    clean(p, allowed=1)


# ================================================================ the Keep: edits, the zone, the next line (checks 31 and 88)
@pytest.mark.parametrize("edit", [True, False])
def test_edit_2_2_then_keep_stores_the_edited_words_and_the_grid_shows_the_centre(service, pages, edit):
    """Check 31 on script 2.0: 1.5 (the year) lives in `morning-1` now, not in the first part; the same edit is made on 2.2, a text answer of `centre`."""
    url, store, _ = service(day1)
    original = answer("2.2")
    p = pages(url)
    p.open_keep()
    p.page.evaluate(
        "() => { window.__refetched = 0; window.addEventListener('intendora:refetch', () => { window.__refetched += 1; }); }"
    )
    p.saving(lambda: p.button(p.block("centre|1.4b|0"), "Yes").click())
    sent = [w for w in p.writes("save_draft") if w["question"] == "1.4b"]
    assert (
        len(sent) == 1 and sent[0]["value"] == "Yes" and sent[0]["session"] == "centre" and sent[0]["scope"] == "centre"
    ), sent
    assert draft(store, "centre|1.4b|0")["value"] == "Yes"
    new = original + " (changed on the page)"
    if edit:
        p.button(p.block("centre|2.2|0"), "Edit").click()
        p.field(p.block("centre|2.2|0")).fill(new)
    p.tap_keep()
    p.expect(p.page.locator("body")).to_contain_text("Kept.")
    (sent,) = p.keeps()
    assert (
        sent.get("idempotency_key")
        and sent["time_zone"] == BROWSER_ZONE
        and sent["session"] == "centre"
        and sent["scope"] == "centre"
    ), sent
    lines = {line["key"]: line for line in sent["lines"]}
    if edit:
        assert lines["centre|2.2|0"]["value"] == new, lines
    else:
        assert "centre|2.2|0" not in lines, "an answer left alone sends no line"  # must-refuse twin
    assert settings(store)["time_zone"] == BROWSER_ZONE
    assert centre(store)["purpose_for_me_uncounted"] == (new if edit else original)
    cells = cell_of_centre(url)
    assert cells.get("5-5") == centre(store)["id"], cells  # the grid has the centre at 5-5
    assert p.page.evaluate("() => window.__refetched") >= 1, "the page repaints through intendora:refetch"
    clean(p)


def test_after_a_keep_the_next_part_shows_its_own_line_and_its_zone_is_not_sent_again(service, pages):
    def build(path):
        sitting = Sitting(path)
        sitting.save("centre")
        save(sitting.store, body("1.4b", "Yes"))
        sitting.save("ring")
        return sitting.store, sitting.who

    url, store, _ = service(build)
    p = pages(url)
    p.open_keep()
    p.tap_keep()
    p.expect(p.page.locator("body")).to_contain_text("Kept.")
    p.expect(p.line).to_contain_text(mod("ops.setup_read").label("ring"))  # the next line: the ring's
    p.expect(p.line).to_contain_text(CONTINUE)
    p.button(p.line, KEEP_BUTTON).click()
    p.expect(p.block("centre|4.1|1")).to_have_count(1)
    p.tap_keep()
    p.expect(p.keep_view).to_contain_text("Kept.")
    first, second = p.keeps()
    assert first["time_zone"] == BROWSER_ZONE and "time_zone" not in second, (first, second)
    assert second["session"] == "ring" and [str(k) for k in settings(store)["setup_kept"]] == ["centre", "ring"]
    clean(p)


# ================================================================ the refusal and the fields (the draft-only line)
def test_without_a_1_4a_draft_the_view_says_it_stays_a_draft_and_keep_is_refused_with_fields_as_typed(service, pages):
    url, store, _ = service(lambda path: day1_checked(path, skip=("1.4a",)))
    p = pages(url)
    p.open_keep()
    p.expect(p.keep_view).to_contain_text("This stays a draft until it has a test of done.")
    p.button(p.block("centre|2.2|0"), "Edit").click()
    p.field(p.block("centre|2.2|0")).fill("A line I typed and did not keep.")
    before_events = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    p.tap_keep()
    expected = refusal_message(store, "centre")
    assert expected == "This stays a draft until it has a test of done.", expected
    p.expect(p.keep_view).to_contain_text(expected)
    assert p.field(p.block("centre|2.2|0")).input_value() == "A line I typed and did not keep.", (
        "every field stays as typed"
    )
    assert node_count(store) == 0 and store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"] == before_events
    assert p.keeps(), "the Keep was really tried"
    clean(p, allowed=1)


# ================================================================ suggestions (check 38)
@pytest.mark.parametrize("use_it", [False, True])
def test_a_suggestion_sits_beside_the_answer_and_only_use_these_words_makes_it_the_test_of_done(service, pages, use_it):
    suggestion = (
        "The club's launch log shows the Wren leaving the slip with one person aboard on or before 31 August 2027."
    )

    def build(path):
        store, who = day1_checked(path)
        save(store, body("1.4a", suggestion=suggestion), who)
        return store, who

    url, store, _ = service(build)
    p = pages(url)
    p.open_keep()
    block = p.block("centre|1.4a|0")
    assert suggestion in block.inner_text() and answer("1.4a") in block.inner_text()
    p.expect(p.button(block, USE)).to_have_count(1)
    mine = "Me in the boat at Cawsand, with the log and a photograph."
    if use_it:
        p.button(block, USE).click()
    else:
        p.button(block, "Edit").click()
        p.field(block).fill(mine)
    p.tap_keep()
    p.expect(p.page.locator("body")).to_contain_text("Kept.")
    (sent,) = p.keeps()
    line = {x["key"]: x for x in sent["lines"]}["centre|1.4a|0"]
    if use_it:
        assert line == {"key": "centre|1.4a|0", "use_suggestion": True}, line
        assert centre(store)["test_of_done"] == suggestion
    else:
        assert line == {"key": "centre|1.4a|0", "value": mine}, line  # the person's rewrite, never the suggestion
        assert centre(store)["test_of_done"] == mine != suggestion
    clean(p)


# ================================================================ versions (check 70, on a question of the first part)
def test_both_versions_are_listed_and_keep_this_one_on_version_2_keeps_version_2(service, pages):
    """Check 70 on script 2.0: 6.7a lives in `routine-after-a-week` (offered at the first weekly review, not by the setup line); the same screen is pinned on 2.1 of `centre`."""
    second = "Typed on the page at the same time: the boat that floats and that I can launch and sail alone."

    def build(path):
        store, who = day1_checked(path)
        save(store, body("2.1", second, base_rev=0))  # the page's own version, typed at the same base revision
        return store, who

    url, store, _ = service(build)
    key = "centre|2.1|0"
    assert len(draft(store, key)["alts"]) == 1, "version 2 sits beside version 1"
    p = pages(url)
    p.open_keep()
    block = p.block(key)
    v1 = draft(store, key)["value"]
    assert v1 in block.inner_text() and f"through {AI}" in block.inner_text()
    version = block.locator('[data-version="0"]')
    p.expect(version).to_have_count(1)
    assert second in version.inner_text() and "through" not in version.inner_text(), (
        version.inner_text()
    )  # typed on the page
    p.button(version, KEEP_ONE).click()
    p.tap_keep()
    p.expect(p.page.locator("body")).to_contain_text("Kept.")
    (real,) = p.keeps()
    lines = {line["key"]: line for line in real["lines"]}
    assert lines[key] == {"key": key, "version": 0}, lines  # version 2 is the first alt
    assert centre(store)["purpose_for_me_counted"] == second  # kept as the person's words
    clean(p)


# ================================================================ an adopted suggestion (check 39's screen half, on the `routine` part)
def test_the_adopted_suggestion_is_shown_as_suggested_and_use_these_words_keeps_it(service, pages):
    suggestion = "Open the shed and do five minutes."
    item = "draft:g-a|5.1|3"
    key = f"g-a|6.3|{item}"

    def build(path):
        store, _who = routine_waiting(path)
        helper = connect_who(store, AI)
        one = {"session": "routine", "question": "6.3", "item": item, "scope": "g-a"}
        save(store, {**one, "suggestion": suggestion}, helper)
        save(store, {**one, "use_suggestion": True}, helper)  # adopted in the chat: his only at Keep
        return store, helper

    url, store, _ = service(build)
    assert draft(store, key)["value_source"] == "suggested_adopted"
    p = pages(url)
    p.open_keep()
    block = p.block(key)
    text = block.inner_text()
    assert f"Suggested by {AI}" in text and suggestion in text, text
    p.expect(p.button(block, USE)).to_have_count(1)
    assert (
        p.field(block).count() == 1 or p.button(block, "Edit").count() == 1
    )  # the edit field is there to write his own words
    p.button(block, USE).click()
    p.tap_keep()
    p.expect(p.page.locator("body")).to_contain_text("Kept.")
    (real,) = p.keeps()
    lines = {line["key"]: line for line in real["lines"]}
    assert lines[key] == {"key": key, "use_suggestion": True}, lines
    habits = store.query("MATCH (h:Habit) WHERE h.minimum = $m RETURN h.id AS id", {"m": suggestion})
    assert len(habits) == 1, "the kept minimum is the suggestion, word for word"
    clean(p)
