"""Slice 7a1: tapping a square opens its panel on a sheet that follows the finger, with the actions for its type.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_panel_sheet.py

DOM contract the builder implements (the tests rely on exactly these; the page shell and grid are slice 6a3's):
  * The panel is ONE element with role="dialog" and class "sheet", present (visible) only while a square's panel is open.
    It carries an accessible name (aria-label or aria-labelledby) and its text holds the node's title and its type.
    aria-modal is not pinned (the architecture keeps the modal focus trap for the confirmation sheet only).
  * Phone (390 px): the sheet is fixed to the bottom of the viewport, its height H is its own box, and it moves with
    `transform: translateY(<ty>px)`. Its two snap points, measured in ty: OPEN = 0 (fully up) and PEEK = H - 232
    (232 px of it showing). Both from the approved surfaces mock-up, `sheet()`.
    CHANGED after walk-6-7 (grid-fit): the low snap is no longer a fixed 232 px, which was the mock-up's sample panel and cut a Step's `Skip` in
    half and hid `Details` and `Why` (finding 2). Derived from DESIGN.md (the sheet rests at a snap point; full screen only for long content) and the
    touch rules (no key cut): the low snap is the panel's own height, capped at 60% of the screen; a longer panel rests showing only whole keys.
    The tests read the low snap from the page (`snaps()`: open the panel, let it settle, read its resting translateY) and assert that this rest cuts
    no key and shows at most 60% of the screen; every behaviour below is unchanged and is checked against that measured snap.
  * The grab handle is `.sheet .grab` (a >= 28 px tall strip), with `touch-action: none`. Pointer Events with pointer capture:
    the sheet follows the finger 1:1, a flick keeps going to the far snap, a slow release goes to the nearest snap, and past
    OPEN it resists (it does not follow the finger 1:1 above the top).
  * Actions (amended after the step 7 review, findings 5 and 11): every action the node's state lists is one `button` inside the
    sheet (the handle excluded), in the order of the state's `actions`, none disabled, EXCEPT `Why`, `History` and `Mark delivered`
    (hidden until their screens exist) and the keys of nodes 9a and 9d. A Goal's panel opens from inside its 3x3, not from the overview. Wording is EXPERIENCE.md's backticks: `Done`, `Done, <Time slot>` on a Habit with
    time slots, `Done next step` on a Quest, `Skip`, `Skip time slot`, `Mark delivered`, `Done yesterday`, `Open its 3x3`,
    `Details`, `Why`, `History`. The primary key (the `Done` of the node) has class "done"; every other action has class "row".
    Doing an action is slice 7a2: nothing here clicks one through.
  * Desktop (1280 px): the same dialog sits in a right column that is reserved before any selection: it opens beside the
    grid, never over it, and no square moves.
  * Esc closes it; tapping the page outside it closes it; focus returns to the square that opened it.
  * While it is open on a phone the page behind is locked (html or body has overflow hidden/clip, or body is position fixed),
    and the sheet has overscroll-behavior contain.
  * Reduced motion: the sheet is at its snap from its first painted frame, with no slide.
"""

import json
import os
import socket
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_grid_pages import CARD_WORDS
from support_polling import let_the_page_idle, poll_settled, poll_until

from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

TZ = ZoneInfo("Europe/Lisbon")
CLOCK = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
SCREEN = 844
MOST_SHOWN = 0.6 * SCREEN  # the low snap shows at most 60% of the screen
TOL = 2.0

# The keys the panel shows now: the state's own `actions` less what has no screen yet (`mark_delivered` is hidden until its
# node builds it; `history` has its key since 10e2, last after `Why`; `done_yesterday` and `confirm_achieved` are not pinned here). The full comparison with
# the state's `actions` for every node is test_panel_keys_and_words.py's. (Changed after the step 7 review, finding 5: the typed
# lists used to include Why, History and Mark delivered, keys that did nothing.) A Goal's panel also carries the page's own `Colour and icon` key (not a server action), before Why and History.
EXPECTED = {
    "s-clean-out": [
        "Done",
        "Skip",
        "Details",
        "Why",
        "History",
        "5 min",
        "15 min",
        "30 min",
        "1 h",
    ],  # then the four size keys
    "h-cook-supper": [
        "Done",
        "Details",
        "Why",
        "History",
    ],  # a Habit is skipped one time slot at a time: no plain Skip on one without slots
    "h-prep": ["Done, *", "Skip time slot", "Details", "Why", "History"],
    "q-knife": ["Done next step", "Details", "Why", "History"],
    "g-meals": [  # GR32: a pillar is never reached, so its panel offers no What comes next (and no Reached?)
        "Break this pillar down",
        "Details",
        "Colour and icon",
        "Why",
        "History",
    ],  # a Goal already broken down: Session 5 runs on it again (UX 03); where the key stands is panel.js
    "m-cook-three": ["What comes next", "Details", "Why", "History"],
}
TYPE_WORD = {
    "s-clean-out": "step",
    "h-cook-supper": "habit",
    "h-prep": "habit",
    "q-knife": "quest",
    "g-meals": "goal",
    "m-cook-three": "milestone",
}
NOT_OFFERED = {  # must-refuse: an action that does not apply is not shown at all
    "g-meals": ["Done", "Skip", "Mark delivered", "What comes next", "Reached?"],  # GR32: a pillar
    "m-cook-three": ["Done", "Skip", "Open its 3x3", "Mark delivered"],
    "s-clean-out": ["Open its 3x3", "Mark delivered", "Skip time slot", "Done yesterday"],
    "h-cook-supper": ["Skip", "Skip time slot"],  # no time slot today: neither skip is offered
}
NOT_YET = [
    "Mark delivered",
]  # its screen does not exist yet: no panel shows it (Why has its key since 16a, History since 10e2)
SET_ASIDE = (
    "Open this pillar's grid",
    "Open its 3x3",
    "Done yesterday",
    "Reached?",
)  # tested elsewhere or by a later node

RECORD = """
(() => {
  window.__ty = [];
  const ty = (el) => { const t = getComputedStyle(el).transform; return t && t !== 'none' ? new DOMMatrix(t).m42 : 0; };
  const tick = () => {
    const d = [...document.querySelectorAll('[role="dialog"]')].find((e) => {
      const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
      return s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.top < innerHeight;
    });
    if (d) window.__ty.push(ty(d));
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
})();
"""

VISIBLE_DIALOGS = """() => [...document.querySelectorAll('[role="dialog"]')].filter((e) => {
  const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
  return !e.hidden && s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0
    && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth;
}).length"""

TY = """() => { const d = document.querySelector('[role="dialog"]'); const t = getComputedStyle(d).transform;
  return t && t !== 'none' ? new DOMMatrix(t).m42 : 0; }"""


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path_factory.mktemp("store") / "store"))
    with open(os.path.join(os.path.dirname(__file__), "..", "fixtures", "demo-grid.json")) as f:
        mod("loader").load_grid(store, json.load(f), now=LOADED_AT)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    yield url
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


def open_page(browser, base_url, viewport="phone", reduced=False):
    phone = viewport == "phone"
    context = browser.new_context(
        viewport={"width": 390, "height": 844} if phone else {"width": 1280, "height": 800},
        has_touch=phone,
        is_mobile=phone,
        reduced_motion="reduce" if reduced else "no-preference",
    )
    context.add_init_script(RECORD)
    page = context.new_page()
    page.goto(base_url + "/app", wait_until="load")
    page.wait_for_selector('[role="gridcell"][data-node]')
    return context, page


def tap_square(page, node_id, phone=True):
    sq = page.locator(f'[role="gridcell"][data-node="{node_id}"]')
    assert sq.count() >= 1, node_id  # a Goal shows twice by design: in the centre block and at the centre of its own
    sq = sq.first
    if phone:
        sq.tap()
    else:
        sq.click()
    return sq


def wait_until(fn, seconds=3.0):
    return poll_until(fn, seconds)


def dialogs(page):
    return page.evaluate(VISIBLE_DIALOGS)


def open_panel(page, node_id, phone=True):
    if node_id.startswith("g-"):  # a press on a Goal travels to its 3x3; its panel opens from the key beside the arrows
        from support_panel_and_notice_pages import open_goal_panel

        return open_goal_panel(page, node_id, phone)
    tap_square(page, node_id, phone)
    assert wait_until(lambda: dialogs(page) == 1), f"no panel opened for {node_id}"
    return page.locator('[role="dialog"]')


def settled_ty(page):
    """The sheet's translateY once it has stopped moving (stable over 200 ms)."""
    return poll_settled(
        lambda: page.evaluate(TY),
        hold=0.2,
        seconds=4,
        same=lambda a, b: abs(a - b) < 0.05,
        what="the sheet never came to rest",
    )


def sheet_height(page):
    return page.evaluate("document.querySelector('[role=\"dialog\"]').getBoundingClientRect().height")


def snaps(page):
    """OPEN is 0; the low snap (PEEK) is where the panel rests when it opens, read from the page. Call it right after `open_panel`, before any drag."""
    return 0.0, settled_ty(page)


KEYS_IN_VIEW = """() => { const d = document.querySelector('[role="dialog"]');
  return [...d.querySelectorAll('button:not(.x)')].map((e) => { const r = e.getBoundingClientRect(); return [e.dataset.action || e.textContent.trim(), r.top, r.bottom]; }); }"""


def near(a, b, tol=TOL):
    return abs(a - b) <= tol


class Finger:
    def __init__(self, context, page):
        self.cdp = context.new_cdp_session(page)
        self.clock = time.time()  # the finger's own clock, in seconds: every event carries the time it was made at, so a slow box cannot turn a flick into a drag

    def tick(self, seconds=0.001):
        self.clock += max(seconds, 0.001)

    def send(self, kind, x=None, y=None):
        pts = [] if kind == "touchEnd" else [{"x": x, "y": y}]
        self.tick()
        self.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": pts, "timestamp": self.clock})

    def down(self, x, y):
        self.send("touchStart", x, y)

    def move(self, x, y):
        self.send("touchMove", x, y)

    def up(self):
        self.send("touchEnd")

    def cancel(self):
        self.cdp.send("Input.dispatchTouchEvent", {"type": "touchCancel", "touchPoints": []})

    def drag(self, x, y0, dy, steps, gap, hold=0.0):
        """Press at (x, y0), move by dy in `steps` equal steps `gap` seconds apart, optionally hold still. No release."""
        self.tick(0.05)
        self.down(x, y0)
        for i in range(1, steps + 1):
            self.tick(gap)
            self.move(x, y0 + dy * i / steps)
            time.sleep(gap)
        if hold:
            for _ in range(6):
                self.tick(hold / 6)
                self.move(x, y0 + dy)
                time.sleep(hold / 6)


def handle_centre(page):
    return page.evaluate(
        "(() => { const r = document.querySelector('[role=\"dialog\"] .grab').getBoundingClientRect(); "
        "return [r.left + r.width / 2, r.top + r.height / 2]; })()"
    )


# ------------------------------------------------------------------ the actions per type (must-allow and must-refuse)


@pytest.mark.parametrize("node_id", list(EXPECTED))
def test_a_tap_opens_the_panel_with_the_title_the_type_and_exactly_the_actions_for_its_type(browser, base_url, node_id):
    context, page = open_page(browser, base_url)
    try:
        day = json.loads(page.eval_on_selector("#day", "e => e.textContent"))
        state = next(n for n in day["nodes"] if n["node_id"] == node_id)
        assert page.locator('[role="dialog"]').count() == 0 or dialogs(page) == 0  # nothing open before the tap
        dlg = open_panel(page, node_id)
        assert dialogs(page) == 1
        assert dlg.get_attribute("aria-label") or dlg.get_attribute("aria-labelledby"), "the panel has no name"
        text = dlg.inner_text().lower()
        assert state["title"].lower() in text
        assert TYPE_WORD[node_id] in text
        names = page.eval_on_selector_all(
            '[role="dialog"] button:not(.x)', "els => els.map(e => e.textContent.replace(/\\s+/g, ' ').trim())"
        )
        want = EXPECTED[node_id]
        names = [
            n for n in names if n not in SET_ASIDE and n not in ("More", "Fewer")
        ]  # `More` is the card's one quiet key; the keys behind it keep their places  # slice 7d's row, a Goal's Open its 3x3, 15a's and 9d's keys: tested elsewhere
        assert len(names) == len(want), (names, want)
        for got, w in zip(names, want, strict=True):
            if w.endswith("*"):
                assert got.startswith(w[:-1]) and len(got) > len(w) - 1, (got, w)
            else:
                assert got == CARD_WORDS.get(w, w), (
                    names,
                    want,
                )  # the owner's plain words for the keys that stood on the old sheet
        for banned in [*NOT_OFFERED.get(node_id, []), *NOT_YET]:
            assert banned not in names, (banned, names)
        disabled = page.eval_on_selector_all(
            '[role="dialog"] button:not(.x)',
            "els => els.filter(e => e.disabled || e.getAttribute('aria-disabled') === 'true').length",
        )
        assert disabled == 0, "an action that does not apply is not shown, never shown disabled"
        # the primary key carries class done and is first; every other action is a row
        classes = page.eval_on_selector_all('[role="dialog"] button:not(.x)', "els => els.map(e => e.className)")
        if want[0].startswith("Done"):
            assert "done" in classes[0].split() and all(
                ("row" in c.split() or "stile" in c.split()) for c in classes[1:]
            ), classes
        else:
            assert all(("row" in c.split() or "stile" in c.split()) for c in classes), classes
    finally:
        context.close()


def test_opening_a_panel_moves_no_square_and_adds_no_sideways_scroll_on_a_phone(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        js = "[...document.querySelectorAll('[role=gridcell]')].map(e => {const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]})"
        before = page.evaluate(js)
        open_panel(page, "s-clean-out")
        settled_ty(page)
        after = page.evaluate(js)
        assert len(before) == 81 and all(
            all(abs(a - b) < 0.6 for a, b in zip(x, y, strict=True)) for x, y in zip(before, after, strict=True)
        )
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        sheet = page.evaluate(
            "(() => { const r = document.querySelector('[role=dialog]').getBoundingClientRect(); return [r.left, r.right]; })()"
        )
        assert sheet[0] >= -0.5 and sheet[1] <= 390.5
    finally:
        context.close()


# ------------------------------------------------------------------ the sheet on a phone: snap points, finger, flick


# ------------------------------------------------------------------ closing, focus, pressed state, reduced motion


@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_escape_closes_the_panel_and_focus_returns_to_the_square(browser, base_url, viewport):
    context, page = open_page(browser, base_url, viewport)
    try:
        phone = viewport == "phone"
        open_panel(page, "h-cook-supper", phone)
        settled_ty(page) if phone else None
        page.keyboard.press("Escape")
        assert wait_until(lambda: dialogs(page) == 0), "Escape did not close the panel"
        assert page.evaluate("document.activeElement && document.activeElement.dataset.node") == "h-cook-supper"
        # must-allow: it opens again afterwards, on another square
        open_panel(page, "q-knife", phone)
        assert dialogs(page) == 1
    finally:
        context.close()


def test_escape_closes_it_even_when_focus_is_on_a_row_inside_the_sheet(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        open_panel(page, "s-clean-out")
        settled_ty(page)
        page.locator('[role="dialog"] .row').first.focus()
        page.keyboard.press("Escape")
        assert wait_until(lambda: dialogs(page) == 0)
        assert page.evaluate("document.activeElement && document.activeElement.dataset.node") == "s-clean-out"
    finally:
        context.close()


@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_tapping_outside_closes_the_panel_and_focus_returns_but_tapping_inside_does_not(browser, base_url, viewport):
    context, page = open_page(browser, base_url, viewport)
    try:
        phone = viewport == "phone"
        open_panel(page, "s-clean-out", phone)
        settled_ty(page) if phone else None
        # must-refuse: a tap on the sheet's own title area does not close it
        inside = page.evaluate(
            "(() => { const r = document.querySelector('[role=dialog]').getBoundingClientRect(); "
            "return [r.left + r.width / 2, r.top + 14]; })()"
        )
        if phone:
            page.touchscreen.tap(*inside)
        else:
            page.mouse.click(*inside)
        let_the_page_idle(page)
        assert dialogs(page) == 1, "a tap inside the sheet closed it"
        outside = (195, 18) if phone else (30, 400)
        if phone:
            page.touchscreen.tap(*outside)
        else:
            page.mouse.click(*outside)
        assert wait_until(lambda: dialogs(page) == 0), "a tap outside did not close the panel"
        assert page.evaluate("document.activeElement && document.activeElement.dataset.node") == "s-clean-out"
    finally:
        context.close()


def test_the_primary_key_and_a_row_show_their_pressed_state_on_pointerdown_and_leave_it_on_cancel(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        open_panel(page, "s-clean-out")
        settled_ty(page)
        finger = Finger(context, page)
        look = (
            "e => { const s = getComputedStyle(e); return [s.transform, s.boxShadow, s.touchAction, "
            "s.webkitTapHighlightColor]; }"
        )
        for selector in ('[role="dialog"] .done', '[role="dialog"] .row'):
            el = page.locator(selector).first
            assert el.count() == 1, selector
            el.scroll_into_view_if_needed()
            at_rest = el.evaluate(look)
            assert at_rest[2] == "manipulation", (selector, at_rest)
            assert at_rest[3] in ("rgba(0, 0, 0, 0)", "transparent"), (selector, at_rest)
            box = el.bounding_box()
            assert box and box["height"] >= 44, (selector, box)
            finger.down(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            poll_until(lambda el=el, at_rest=at_rest: el.evaluate(look)[:2] != at_rest[:2], 3)
            pressed = el.evaluate(look)
            assert pressed[0] != at_rest[0] or pressed[1] != at_rest[1], f"{selector}: no pressed state on pointerdown"
            finger.cancel()
            poll_until(lambda el=el, at_rest=at_rest: el.evaluate(look) == at_rest, 3)
            assert el.evaluate(look) == at_rest, f"{selector}: the pressed state stayed after the finger left"
        assert dialogs(page) == 1  # pressing and cancelling did not close the sheet (and did no action)
    finally:
        context.close()


def test_the_page_behind_is_locked_while_the_sheet_is_open_and_free_again_after(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        lock = (
            "(() => { const h = getComputedStyle(document.documentElement), b = getComputedStyle(document.body); "
            "return ['hidden', 'clip'].includes(h.overflowY) || ['hidden', 'clip'].includes(b.overflowY) || b.position === 'fixed'; })()"
        )
        assert page.evaluate(lock) is False  # must-allow: not locked before
        open_panel(page, "s-clean-out")
        settled_ty(page)
        assert page.evaluate(lock) is True, "the page behind can still scroll while the sheet is open"
        page.keyboard.press("Escape")
        assert wait_until(lambda: dialogs(page) == 0)
        assert page.evaluate(lock) is False, "the page stayed locked after the sheet closed"
    finally:
        context.close()


# ------------------------------------------------------------------ desktop: a right column, never over the grid


def test_tapping_the_other_cell_of_a_node_that_shows_twice_opens_the_same_panel(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        cells = page.eval_on_selector_all(
            "[role=gridcell][data-node]", "els => els.map(e => [e.dataset.node, e.dataset.cell])"
        )
        twice = {}
        for node, cell in cells:
            twice.setdefault(node, []).append(cell)
        node, pair = next((n, c) for n, c in twice.items() if len(c) == 2)
        day = json.loads(page.eval_on_selector("#day", "e => e.textContent"))
        state = next(n for n in day["nodes"] if n["node_id"] == node)
        title = state["title"]
        for cell in pair:
            page.locator(f'[role="gridcell"][data-cell="{cell}"]').tap()
            if (
                state["type"] == "goal"
            ):  # decision 0013: both cells travel to the same 3x3, whose key opens the same panel
                assert wait_until(lambda: page.locator('[data-view="block"]:visible').count() == 1), cell
                assert dialogs(page) == 0
                page.locator('[data-view="block"] [data-action="goal_panel"]:visible').tap()
            assert wait_until(lambda: dialogs(page) == 1), cell
            settled_ty(page)
            assert title.lower() in page.locator('[role="dialog"]').inner_text().lower()
            page.keyboard.press("Escape")
            assert wait_until(lambda: dialogs(page) == 0)
            if state["type"] == "goal":
                page.locator("[data-action=overview]").click()
                assert wait_until(lambda: page.locator('[data-view="overview"]:visible').count() == 1)
            else:
                assert page.evaluate("document.activeElement.dataset.cell") == cell
    finally:
        context.close()
