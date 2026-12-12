"""Slice 7a2: Done, Skip, Plan for today and Undo from the panel change only that square, with the 10-second Undo.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_panel_done_skip_undo.py

Sources: architecture AD-10 and 9.3 (a write returns the exact difference; the page patches by id and never rebuilds the
grid); Story 5.3 of the epics; EXPERIENCE.md (`Recorded. Undo`, 10 seconds, the refusal and connection wordings, a second
change replaces the notice); the design skill (the notice is at the top, above the grid, never over the square that changed;
a 10 ms vibration where allowed; reduced motion is instant); the phone contract (every same-origin write sends
`Intendora-CSRF` from `<meta name="intendora-csrf">` when it is present; no polling).

The write API already exists and is used as it is (nothing new is asked of the service):
  POST /api/ops/record_event  {kind: "done" | "skipped" | "planned_today", node_id, time_slot?, idempotency_key}
  POST /api/ops/reverse_event {event_id, idempotency_key}
  answer {ok, result, events, undo: {operation, event_id}, patch: {base_seq, nodes, cells, header}, seq, day}; a refusal is
  {ok: false, error: {code, message, ...}}.

DOM contract the builder implements (the tests rely on exactly these; the sheet and panel are slice 7a1's):
  * The panel's keys carry `data-action`: `done`, `skip`, `skip_time_slot`, `plan_for_today` (the action names of the node
    state). `plan_for_today` is a `button.row` reading `Plan for today` (a resting square's panel; slice 7a1 left it out).
  * A tap on a key posts ONE write: `done` -> record_event kind done; `skip` -> kind skipped; `skip_time_slot` -> kind skipped
    with `time_slot` = the pending slot's name as the state gives it; `plan_for_today` -> kind planned_today. Each body
    carries a non-empty `idempotency_key`. Undo -> reverse_event with the `undo.event_id` the write returned.
  * The notice is `#notice` (role="status", aria-live="polite"), text exactly `Recorded. Undo`, the `Undo` being a
    `button[data-action="undo"]` inside it. It stays 10 seconds (9 s still there, 10.6 s gone). A second change replaces it.
    It sits above the grid and never over the square that changed.
  * The square that carries `suggested_next` has the attribute `data-suggested="true"`; no other square has it. A patch moves
    it (derived: the architecture says the hand-off is in the same patch, and the new shell has no marker yet).
  * AD-10: the `.board` element is never replaced; a write changes only squares (`[data-node]`) that the patch lists, and
    nothing in the board that is not inside such a square.
  * A square's `transition` is about 280 ms (`.sq`), none under reduced motion. `navigator.vibrate(10)` is requested on a Done
    where the browser has it; where it has not, nothing breaks.
  * When `<meta name="intendora-csrf">` is present the page sends its content as the `Intendora-CSRF` header on every write;
    when it is absent the header is not sent.
  * Failure words: a refusal shows its own message (`This Step is already done. Undo the last Done to change it.`); no
    answer at all shows `Intendora is not answering. It runs on your computer: wake it, or run intendora there again. Showing your last saved view; changes wait until then.`; a server error with no
    plain message shows no raw status, no `Recorded`; in all three the square is unchanged and nothing is called saved.
  * No polling: after a write's answer the page sends no request of its own (the patch is applied from the answer).
"""

import contextlib
import json
import os
import re
import socket
import threading
import time
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_polling import let_the_page_idle, poll_until, watch_for
from support_writes import persons_writes

from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

TZ = ZoneInfo("Europe/Lisbon")
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
BUSY_DAY = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)  # every demo node has its day: h-prep has two slots, nothing rests
REST_DAY = datetime(2026, 12, 8, 10, 0, tzinfo=TZ)  # h-prep rests (target 0, `plan_for_today` offered)
STEP, HABIT, SLOTS = "s-clean-out", "h-cook-supper", "h-prep"
NOTICE = "Recorded. Undo"
REFUSAL = "This Step is already done. Undo the last Done to change it."
OFFLINE = "Intendora is not answering. It runs on your computer: wake it, or run intendora there again. Showing your last saved view; changes wait until then."
KEPT_CLASSES = {"is-done", "flat", "goal", "milestone", "empty", "main", "sq"}

OBSERVE = """
(() => {
  const board = document.querySelector('.board');
  board.__same = true;
  window.__board = board;
  window.__muts = [];
  new MutationObserver((list) => {
    for (const m of list) {
      if (m.type === 'attributes' && m.attributeName === 'tabindex') continue;
      const sq = (m.target.nodeType === 1 ? m.target : m.target.parentElement).closest('[data-node]');
      window.__muts.push({ node: sq ? sq.dataset.node : null, type: m.type, name: m.attributeName,
        target: m.target.nodeType === 1 ? m.target.className : '#text' });
    }
  }).observe(board, { subtree: true, childList: true, attributes: true, characterData: true });
})();
"""

SNAP = """(id) => {
  const e = document.querySelector(`.board [data-node="${id}"]`);
  return { style: e.getAttribute('style'), label: e.getAttribute('aria-label'), html: e.innerHTML,
    suggested: e.dataset.suggested || null, cls: [...e.classList] };
}"""

STUBS = "window.__vib = []; navigator.vibrate = (p) => { window.__vib.push(p); return true; };"
NO_VIBRATE = "Object.defineProperty(Navigator.prototype, 'vibrate', { value: undefined, configurable: true });"


@contextlib.contextmanager
def service(clock=BUSY_DAY, days_unsaid=()):
    uvicorn = pytest.importorskip("uvicorn")
    import tempfile

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(os.path.join(tempfile.mkdtemp(), "store"))
    with open(os.path.join(os.path.dirname(__file__), "..", "fixtures", "demo-grid.json")) as f:
        mod("loader").load_grid(store, json.load(f), now=LOADED_AT)
    # one Done on the day before: two quiet days would make the page offer a low-capacity day (15e), a write these tests do not mean to see
    done = mod("ops.record").record_event(
        store,
        {"kind": "done", "node_id": "h-plan-week", "idempotency_key": "quiet-run-ender"},
        actor="person", via="web", now=datetime(2026, 12, 6, 10, 0, tzinfo=TZ),
    )  # fmt: skip
    assert done["ok"], done
    for (
        habit_id
    ) in days_unsaid:  # a Habit with no days said rests without a schedule, so it still offers Plan for today
        store.query("MATCH (h:Habit {id: $id}) SET h.schedule_kind = NULL", {"id": habit_id})
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: clock)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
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


class Page:
    def __init__(self, browser, url, reduced=False, csrf=None, vibrate="stub"):
        self.url = url
        self.context = browser.new_context(
            viewport={"width": 390, "height": 844},
            has_touch=True,
            is_mobile=True,
            reduced_motion="reduce" if reduced else "no-preference",
        )
        if vibrate == "stub":
            self.context.add_init_script(STUBS)
        elif vibrate == "none":
            self.context.add_init_script(NO_VIBRATE)
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.requests = []
        self.page.on("request", lambda r: self.requests.append(r))
        if csrf is not None:

            def inject(route):
                resp = route.fetch()
                body = resp.text().replace(
                    '<meta name="color-scheme"',
                    f'<meta name="intendora-csrf" content="{csrf}"><meta name="color-scheme"',
                    1,
                )
                headers = {k: v for k, v in resp.headers.items() if k.lower() != "content-length"}
                route.fulfill(status=resp.status, headers=headers, body=body)

            self.page.route(re.compile(r".*/app(\?.*)?$"), inject)
        self.page.goto(url + "/app", wait_until="load")
        self.page.wait_for_selector('[role="gridcell"][data-node]')
        self.day = json.loads(self.page.eval_on_selector("#day", "e => e.textContent"))

    def close(self):
        self.context.close()

    def state(self, node_id):
        return next(n for n in self.day["nodes"] if n["node_id"] == node_id)

    def writes(self):
        # the page's own note that the morning strip was painted is not a write by the person
        return persons_writes(self.requests)

    def others_after_load(self):
        # the page's own note that the morning strip was painted is not a request the person asked for
        return [
            r
            for r in self.requests
            if not (r.method == "GET" and "/app" in r.url)
            and "/static/" not in r.url
            and not r.url.endswith("/api/ops/note_shown")
        ]

    def snap(self, node_id):
        s = self.page.evaluate(SNAP, node_id)
        s["cls"] = sorted(c for c in s["cls"] if c in KEPT_CLASSES)
        return s

    def open_panel(self, node_id):
        self.page.locator(f'.board [data-node="{node_id}"]').first.tap()
        self.page.wait_for_selector('[role="dialog"]', state="visible")
        return self.page.locator('[role="dialog"]')

    def observe(self):
        self.page.evaluate(OBSERVE)

    def muts(self):
        return self.page.evaluate("window.__muts")

    def press(self, action, body_wait=True):
        """Tap the panel key `action`; return the write's answer (None when no answer is waited for)."""
        key = self.page.locator(f'[role="dialog"] button[data-action="{action}"]')
        wait_until(lambda: key.count() == 1)  # the panel fills a moment after it opens
        assert key.count() == 1, f"the panel has no single key {action!r}"
        from support_grid_pages import reveal

        reveal(self.page, key)  # a key that stands behind `More` is reached through it
        if not body_wait:
            key.tap()
            return None
        try:
            with self.page.expect_response(
                lambda r: (
                    "/api/ops/" in r.url
                    and not r.url.endswith(
                        "/api/ops/note_shown"
                    )  # the page's own note-shown ping can land first on a slow machine: it is no write of the person's
                    and r.request.method == "POST"
                ),
                timeout=15000,
            ) as info:
                key.tap()
        except Exception as exc:
            raise AssertionError(f"tapping {action!r} sent no write: {type(exc).__name__}") from None
        return info.value.json()

    def tap_notice_undo(self):
        undo = self.page.locator('#notice button[data-action="undo"]')
        wait_until(lambda: undo.count() == 1)  # the notice draws a moment after the write answers
        assert undo.count() == 1, "there is no Undo in the notice"
        try:
            with self.page.expect_response(
                lambda r: "/api/ops/reverse_event" in r.url and r.request.method == "POST", timeout=15000
            ) as info:
                undo.tap()
        except Exception as exc:
            raise AssertionError(f"tapping Undo sent no reverse_event: {type(exc).__name__}") from None
        return info.value.json()

    def notice_text(self):
        return self.page.evaluate("(document.getElementById('notice') || {}).textContent || ''").strip()

    def visible_text(self):
        return self.page.evaluate("document.body.innerText")


def body_of(request):
    return json.loads(request.post_data)


def wait_until(fn, seconds=12.0):
    return poll_until(fn, seconds)


def assert_only_patched(p, out, tapped, must_change=True):
    """AD-10: the board was not rebuilt; the squares that changed are the tapped one and the ones the patch lists."""
    assert p.page.evaluate("window.__board === document.querySelector('.board') && window.__board.__same"), (
        "the board was replaced"
    )
    patch_ids = {n["node_id"] for n in out["patch"]["nodes"]}
    assert tapped in patch_ids
    if must_change:  # the patch is painted a moment after the write answers: wait for the tapped square's change, never for the others
        wait_until(lambda: tapped in {m["node"] for m in p.muts()})
        let_the_page_idle(p.page)
    muts = p.muts()
    changed = {m["node"] for m in muts}
    assert None not in changed, f"something outside a square changed: {[m for m in muts if m['node'] is None]}"
    if must_change:
        assert tapped in changed, "the tapped square did not change"
    assert changed <= patch_ids, f"squares the patch does not list changed: {sorted(changed - patch_ids)}"


# --------------------------------------------------------------------------------------------- Done and the patch


def test_done_sends_one_write_and_changes_only_the_squares_the_patch_lists(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            before = p.snap(STEP)
            p.open_panel(STEP)
            p.observe()
            out = p.press("done")
            assert out["ok"] is True
            writes = p.writes()
            assert len(writes) == 1, f"{len(writes)} writes were sent, one was wanted"
            body = body_of(writes[0])
            assert writes[0].url.endswith("/api/ops/record_event")
            assert body["kind"] == "done" and body["node_id"] == STEP and body["idempotency_key"]
            assert wait_until(lambda: p.snap(STEP) != before), "the square never changed"
            let_the_page_idle(p.page)
            assert_only_patched(p, out, STEP)
            after = p.snap(STEP)
            assert after["style"] != before["style"], "the face and the height did not move"
            assert after["label"] != before["label"], "the square's name still says it is not done"
            # a Step done once takes no second Done: the panel is closed or has no Done key left (derived)
            assert wait_until(lambda: p.page.locator('[role="dialog"] button[data-action="done"]:visible').count() == 0)
        finally:
            p.close()


def not_the_stamp(requests):
    """The one light check of the store's stamp (`GET /api/health`) runs while the page is visible: it is the only request a page at rest makes."""
    return [r for r in requests if not r.url.endswith("/api/health")]


def test_a_done_sends_no_request_of_its_own_after_the_answer(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_panel(STEP)
            p.press("done")
            seen = len(not_the_stamp(p.requests))
            watch_for(
                p.page, lambda: len(not_the_stamp(p.requests)) != seen, 2.5, 0.1
            )  # the window is the subject: no request of its own
            assert len(not_the_stamp(p.requests)) == seen, [(r.method, r.url) for r in not_the_stamp(p.requests)[seen:]]
            assert len(p.writes()) == 1
        finally:
            p.close()


def test_suggested_next_moves_in_the_same_patch_and_nothing_else_is_marked(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            marked = p.page.eval_on_selector_all(".board [data-suggested]", "els => els.map(e => e.dataset.node)")
            assert marked == [HABIT], f"the square that carries Suggested next is not marked: {marked}"
            p.open_panel(HABIT)
            p.observe()
            out = p.press("done")
            let_the_page_idle(p.page)
            assert_only_patched(p, out, HABIT)
            expected = sorted(n["node_id"] for n in out["patch"]["nodes"] if n.get("suggested_next"))
            now = sorted(p.page.eval_on_selector_all(".board [data-suggested]", "els => els.map(e => e.dataset.node)"))
            assert HABIT not in now, "the finished square still carries Suggested next"
            assert now == expected, f"the marker is on {now}, the patch says {expected}"
        finally:
            p.close()


# --------------------------------------------------------------------------------------------- the notice and Undo


def test_the_notice_says_recorded_undo_at_the_top_above_the_grid_and_not_over_the_square(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            assert p.notice_text() == "", "a notice shows before anything was done"
            p.open_panel(STEP)
            p.press("done")
            assert wait_until(lambda: p.notice_text() == NOTICE), f"the notice reads {p.notice_text()!r}"
            notice = p.page.locator("#notice")
            assert notice.get_attribute("role") == "status" and notice.get_attribute("aria-live") == "polite"
            n = notice.bounding_box()
            sq = p.page.locator(f'.board [data-node="{STEP}"]').first.bounding_box()
            board = p.page.locator(".board").bounding_box()
            assert n["y"] < board["y"], "the notice is not above the grid"
            assert n["y"] + n["height"] <= sq["y"], "the notice covers the square that changed"
            assert p.page.locator('#notice button[data-action="undo"]').count() == 1
            assert p.page.evaluate("document.activeElement && document.activeElement.closest('#notice') === null"), (
                "focus was moved into the notice"
            )
        finally:
            p.close()


def test_undo_in_the_notice_restores_the_square_exactly_and_changes_only_that_square(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            before = p.snap(STEP)
            p.open_panel(STEP)
            done = p.press("done")
            assert wait_until(lambda: p.notice_text() == NOTICE)
            let_the_page_idle(p.page)
            p.observe()
            out = p.tap_notice_undo()
            assert out["ok"] is True
            undo_write = p.writes()[-1]
            assert undo_write.url.endswith("/api/ops/reverse_event")
            body = body_of(undo_write)
            assert body["event_id"] == done["undo"]["event_id"] and body["idempotency_key"]
            assert wait_until(lambda: p.snap(STEP) == before), f"{p.snap(STEP)} != {before}"
            let_the_page_idle(p.page)
            assert_only_patched(p, out, STEP)
            assert wait_until(lambda: p.page.locator("#notice button").count() == 0), (
                "the notice is still there after Undo"
            )
            assert len(p.writes()) == 2
        finally:
            p.close()


def test_the_undo_is_there_for_ten_seconds_and_not_after(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_panel(STEP)
            p.press("done")
            t0 = time.time()
            assert wait_until(lambda: p.notice_text() == NOTICE)
            seen = len(not_the_stamp(p.requests))
            assert not wait_until(lambda: p.notice_text() != NOTICE, 8.5 - (time.time() - t0)), (
                "the notice left before 10 seconds"
            )
            assert p.page.locator('#notice button[data-action="undo"]').count() == 1
            wait_until(lambda: p.notice_text() == "", 10.7 - (time.time() - t0))
            assert p.notice_text() == "", f"the notice is still there after 10 seconds: {p.notice_text()!r}"
            assert p.page.locator('#notice button[data-action="undo"]').count() == 0
            assert len(not_the_stamp(p.requests)) == seen, "the page read more than the stamp while the notice ran"
        finally:
            p.close()


def test_a_second_change_replaces_the_notice_and_undo_reverses_the_latest_only(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_panel(STEP)
            p.press("done")
            # the first Done ever may carry the reward line of 7e (decision 0010): what this test is about is that a notice with its Undo shows, not its words
            assert wait_until(lambda: p.notice_text().startswith("Recorded."))
            assert p.page.locator('#notice button[data-action="undo"]').count() == 1
            first_notice = p.notice_text()
            step_after = p.snap(STEP)
            p.page.keyboard.press("Escape")
            p.open_panel(HABIT)
            habit_before_done = p.snap(HABIT)
            latest_done = p.press("done")
            assert wait_until(lambda: p.page.locator("#notice button").count() == 1)
            assert p.page.locator("#notice").count() == 1 and p.page.locator("#notice button").count() == 1
            # the second Done may end the day's important squares (7e: `That was what mattered today. The rest is extra.`): a NEW notice that starts `Recorded.`, with its one Undo, and not the first one
            assert p.notice_text().startswith("Recorded.") and p.notice_text() != first_notice, (
                f"the notice reads {p.notice_text()!r}"
            )
            second = p.writes()[-1]
            assert body_of(second)["node_id"] == HABIT
            p.tap_notice_undo()
            assert body_of(p.writes()[-1])["event_id"] == latest_done["undo"]["event_id"]
            assert wait_until(lambda: p.snap(HABIT) == habit_before_done), "Undo did not restore the later change"
            let_the_page_idle(p.page)
            assert p.snap(STEP) == step_after, "Undo reached the earlier change"
        finally:
            p.close()


# --------------------------------------------------------------------------------------------- Skip and Plan for today


def test_skip_on_a_step_records_a_skip_touches_nothing_outside_the_patch_and_shows_the_notice(browser):
    # EXPERIENCE.md says a skipped Step counts as resolved and the colour does not move; it does not say the square looks
    # different today, so the square itself is not required to change (derived).
    with service() as url:
        p = Page(browser, url)
        try:
            p.open_panel(STEP)
            p.observe()
            out = p.press("skip")
            body = body_of(p.writes()[0])
            assert body["kind"] == "skipped" and body["node_id"] == STEP and body["idempotency_key"]
            assert "time_slot" not in body or body["time_slot"] is None
            let_the_page_idle(p.page)
            assert_only_patched(p, out, STEP, must_change=False)
            assert wait_until(lambda: p.notice_text() == NOTICE), f"the notice reads {p.notice_text()!r}"
            assert len(p.writes()) == 1
        finally:
            p.close()


def test_skip_time_slot_names_the_pending_slot_and_changes_only_that_square(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            slot = next(s["name"] for s in p.state(SLOTS)["time_slots"] if s["status"] == "pending")
            before = p.snap(SLOTS)
            p.open_panel(SLOTS)
            p.observe()
            out = p.press("skip_time_slot")
            body = body_of(p.writes()[0])
            assert body["kind"] == "skipped" and body["node_id"] == SLOTS and body["time_slot"] == slot
            assert wait_until(lambda: p.snap(SLOTS) != before)
            let_the_page_idle(p.page)
            assert_only_patched(p, out, SLOTS)
            assert wait_until(lambda: p.notice_text() == NOTICE)
        finally:
            p.close()


def test_plan_for_today_wakes_a_resting_square_changes_only_it_and_undo_puts_it_back(browser):
    with service(REST_DAY, days_unsaid=(SLOTS,)) as url:
        p = Page(browser, url)
        try:
            assert p.state(SLOTS)["target"] == 0, "the day chosen has no resting square"
            before = p.snap(SLOTS)
            dlg = p.open_panel(SLOTS)
            key = dlg.locator('button[data-action="plan_for_today"]')
            assert (
                key.count() == 1
                and key.inner_text().strip() == "Plan for today"
                and "row" in key.get_attribute("class")
            )
            p.observe()
            out = p.press("plan_for_today")
            body = body_of(p.writes()[0])
            assert body["kind"] == "planned_today" and body["node_id"] == SLOTS and body["idempotency_key"]
            woken = next(n for n in out["patch"]["nodes"] if n["node_id"] == SLOTS)
            assert woken["target"] > 0
            assert wait_until(lambda: p.snap(SLOTS) != before)
            let_the_page_idle(p.page)
            assert_only_patched(p, out, SLOTS)
            assert wait_until(lambda: p.notice_text() == NOTICE)
            p.observe()
            back = p.tap_notice_undo()
            assert wait_until(lambda: p.snap(SLOTS) == before)
            let_the_page_idle(p.page)
            assert_only_patched(p, back, SLOTS)
        finally:
            p.close()


def test_a_square_that_is_not_resting_does_not_offer_plan_for_today(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            dlg = p.open_panel(STEP)
            assert dlg.locator('button[data-action="plan_for_today"]').count() == 0
            assert "Plan for today" not in dlg.inner_text()
        finally:
            p.close()


# --------------------------------------------------------------------------------------------- failures


def api_post(url, op, body):
    req = urllib.request.Request(
        f"{url}/api/ops/{op}",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Origin": url},
        method="POST",
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def test_a_refused_write_changes_nothing_and_says_the_refusals_own_words(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            api_post(url, "record_event", {"kind": "done", "node_id": STEP, "idempotency_key": "other-door"})
            p.open_panel(STEP)
            p.page.wait_for_load_state(
                "networkidle"
            )  # opening a panel asks for the day, so the square shows the other door's Done before the press
            before = p.snap(STEP)
            p.observe()
            p.press("done")
            assert wait_until(lambda: REFUSAL in p.visible_text()), p.visible_text()
            assert NOTICE not in p.visible_text()
            assert p.notice_text() == ""
            assert p.snap(STEP) == before, "the square shows a change that was refused"
            assert [m for m in p.muts() if m["node"] is not None] == []
            assert "Something went wrong" not in p.visible_text()
        finally:
            p.close()


def test_no_answer_at_all_says_the_server_is_unavailable_and_saves_nothing(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            before = p.snap(STEP)
            p.page.route("**/api/ops/**", lambda route: route.abort())
            p.open_panel(STEP)
            p.press("done", body_wait=False)
            assert wait_until(lambda: OFFLINE in p.visible_text(), 6), p.visible_text()
            assert p.notice_text() != NOTICE and NOTICE not in p.visible_text()
            assert p.snap(STEP) == before
        finally:
            p.close()


def test_a_server_error_without_a_message_shows_no_raw_status_and_saves_nothing(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            before = p.snap(STEP)
            p.page.route(
                "**/api/ops/**",
                lambda route: route.fulfill(status=500, content_type="text/plain", body="Internal Server Error"),
            )
            p.open_panel(STEP)
            p.press("done", body_wait=False)
            # The sync Playwright API only hands over a request event while some Playwright call is running, so the
            # wait must make one each round; reading the list alone never sees a request that was sent after the tap.
            assert wait_until(lambda: p.page.evaluate("true") and len(p.writes()) >= 1)
            let_the_page_idle(p.page)
            text = p.visible_text()
            assert NOTICE not in text and p.notice_text() == ""
            for raw in ("500", "Internal Server Error", "Unexpected token", "undefined", "[object", "JSON"):
                assert raw not in text, f"raw {raw!r} on the page"
            assert p.snap(STEP) == before
            assert p.errors == [], p.errors
        finally:
            p.close()


# --------------------------------------------------------------------------------------------- phone contract, motion, touch


def test_a_write_sends_the_csrf_header_when_the_meta_is_present(browser):
    with service() as url:
        p = Page(browser, url, csrf="tok-7a2")
        try:
            p.open_panel(STEP)
            done = p.press("done")
            assert p.writes()[0].headers.get("intendora-csrf") == "tok-7a2"
            assert wait_until(lambda: p.notice_text() == NOTICE)
            p.tap_notice_undo()
            assert [w.headers.get("intendora-csrf") for w in p.writes()] == ["tok-7a2", "tok-7a2"]
            assert done["ok"] is True
        finally:
            p.close()


def test_a_write_sends_no_csrf_header_when_there_is_no_meta(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            assert p.page.locator('meta[name="intendora-csrf"]').count() == 0
            p.open_panel(STEP)
            p.press("done")
            assert "intendora-csrf" not in {k.lower() for k in p.writes()[0].headers}
        finally:
            p.close()


def test_the_square_rises_in_about_280_ms_and_a_vibration_of_10_ms_is_asked(browser):
    with service() as url:
        p = Page(browser, url)
        try:
            dur = p.page.evaluate("getComputedStyle(document.querySelector('.board [data-node]')).transitionDuration")
            assert "0.28s" in dur, dur
            p.open_panel(STEP)
            p.press("done")
            assert wait_until(lambda: len(p.page.evaluate("window.__vib")) >= 1)
            assert p.page.evaluate("window.__vib")[0] in (10, [10])
        finally:
            p.close()


def test_without_vibration_in_the_browser_a_done_still_works(browser):
    with service() as url:
        p = Page(browser, url, vibrate="none")
        try:
            assert p.page.evaluate("typeof navigator.vibrate") != "function"
            before = p.snap(STEP)
            p.open_panel(STEP)
            p.press("done")
            assert wait_until(lambda: p.snap(STEP) != before)
            assert p.errors == [], p.errors
        finally:
            p.close()


def test_under_reduced_motion_the_square_has_no_transition_and_changes_at_once(browser):
    with service() as url:
        p = Page(browser, url, reduced=True)
        try:
            dur = p.page.evaluate(
                "[...document.querySelectorAll('.board [data-node]')].map(e => getComputedStyle(e).transitionDuration)"
            )
            assert dur and all(set(d.replace(" ", "").split(",")) <= {"0s"} for d in dur), dur
            before = p.snap(STEP)
            p.open_panel(STEP)
            p.press("done")
            assert wait_until(lambda: p.snap(STEP) != before, 1.0)
            start = p.page.evaluate(
                "getComputedStyle(document.querySelector('.board [data-node=\"s-clean-out\"]')).backgroundColor"
            )
            colour = "getComputedStyle(document.querySelector('.board [data-node=\"s-clean-out\"]')).backgroundColor"
            watch_for(
                p.page, lambda: p.page.evaluate(colour) != start, 0.15, 0.03
            )  # the window is the subject: the face may not move
            now = p.page.evaluate(colour)
            assert start == now, "the face was still moving under reduced motion"
        finally:
            p.close()
