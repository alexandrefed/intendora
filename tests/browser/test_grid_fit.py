"""How the grid, its notice and its panel sit on a phone and a computer, and what a screen reader says (the grid-fit page fix, from walk-6-7's layout faults).
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_grid_fit.py

Sources: the walk-6-7 findings 1 to 5 and 7; DESIGN.md (the sheet rests at a snap point; "Phone: a sheet from the bottom, full screen only for long content"; the 9x9 fits 390 px);
EXPERIENCE.md (the full accessible name is `type - title - state - count - priority - owner`; "Morning strip ... above the grid ... never covers the grid"; the empty position has an accessible name);
Story 5.5 (Space records a Step's Done and, on a Habit, the current time slot; on a Goal or Milestone it only opens the panel); decision 0013 (the 3x3's own Goal opens its panel from a small key beside the arrows).
Everything here is derived (nothing is a look or a wording the owner has to choose), except the one wording marked "derived wording".

THE DOM CONTRACT (all of it is in the page as it is today, except what is marked NEW):
  1. The notice is `#notice`; its Undo is the one `button[data-action="undo"]` inside it. Whatever the notice says, on one line or two, at 390 and at 1280: no text of the notice (every
     text node outside the key, measured with a Range) overlaps the Undo key's box; the Undo key is at least 44 by 44 px and is what a tap at its centre hits (nothing lies over it); the notice and
     all of its text stay inside the screen's width and inside the notice's own box (nothing is clipped).
  2. A panel on a phone (390 by 844, touch), once the sheet has stopped: no key is cut by the screen's bottom edge (each `[role=dialog] button:not(.x)` is wholly in view, or wholly below it);
     the grab handle `[role=dialog] .grab` is wholly in view; a short panel (5 keys or fewer, like a Step's `Done`, `Skip`, `Details`, `Why`, `History`: they come to well under 60% of the screen) rests with EVERY key wholly in view and covers no more
     than 60% of the screen (full screen only for long content). A drag up on the handle still raises the sheet (it never ends lower than it started; where a key was out of view it ends higher with more in view).
  3. In a 3x3 (`[data-view="block"]`) the small key `[data-action="goal_panel"]` (NEW place, same hook): at least 44 by 44 px, its box meets no `[role=gridcell]` of the block and no key of the arrows' row
     (`.moves`), it sits in that row (its middle is between the row's top and bottom), and tapping it still opens the Goal's panel. At 390 and at 1280, for three Goals' blocks.
  4. NEW, derived: a day that shows the morning strip `section#strip` AND the low-capacity suggestion `[data-banner="low-capacity-suggestion"]` (both still visible, still before `.board`, covering no square,
     the page not wider than the screen) paints the whole 9x9 inside the first screen at 390 by 844: the lowest square's bottom <= innerHeight, with no scroll, and Today's tray under the board with its raised key's Done on the same screen. The same day on a second opening (neither shows) holds the same.
  5. NEW, derived wording. Overview squares have names a screen reader can tell apart: an empty square is `Empty square, row R, column C` (R and C from its `data-cell`, 1 to 9, as words and digits), so no two
     empty squares share a name; every filled square's name keeps starting with the state's `label` (slice 7c) and ENDS with its owner as the single square's own fact words it (`Owner: You` for the person,
     `Owner: helper` for `agent:helper`), the last of `type, title, state, count, priority, owner` (EXPERIENCE.md, Story 5.5). The block view's empty squares keep `Empty square` (slice 10b2 pins that).
  4b. NEW, derived: on Sunday 13 Dec (the weekly review's day, two quiet days before it, so the strip and the banner both show), choosing `Weekly review` from the menu opens
     `[data-view="weekly-review"]` and, with the page not scrolled, its heading and its first key `button[data-action="next"]` are wholly inside the first screen at 390 by 844 (the strip and the banner
     do not push the review below the fold). EXPERIENCE.md and experience/04-daily-use.md only say the strip "never covers the grid and closes with one tap" and the banner is "unobtrusive": nothing says
     the strip comes before a review the person has chosen, so what the person asked for comes first. The same review on a day with neither shows `Next` in the first screen too.
  4c. (GR43: the first thing today is the tray's raised key now) NEW, derived (Story 10.1, 7a2's "a patch moves `suggested_next`"): after the tray's raised key's Done records its first-today square, the raised key never again offers that same
     square with a live `Done`: it names the new suggested square (the day's own `suggested_next`) or says the first thing is done.
  6. Space on a focused Habit that has no time slots sends ONE `record_event` (kind `done`, that node), opens no panel and keeps the focus on the square; Space on a Milestone or a Goal sends no write.
Waits are polls of 150 ms at most; nothing is measured while an animation runs or a box carries `aria-busy="true"`.
"""

import copy
import json
import os
import re
import socket
import tempfile
import threading
from contextlib import contextmanager

import pytest
from support_grid_pages import (
    CLOCK,
    LOADED_AT,
    Finger,
    at_view,
    browser_only,
    chromium,
    demo_grid,
    dialogs,
    edit_grid,
    get_day,
    open_page,
    open_panel,
    serve,
    tap,
    wait_until,
)
from support_page_steps import MONDAY, PHONE, SUNDAY, Page, service
from support_page_steps import browser as page_steps_browser  # noqa: F401  (fixture `browser` of the page-step files)
from support_writes import persons_writes

from conftest import mini_grid, mod

pytestmark = browser_only

VIEWPORTS = [pytest.param("phone", id="390"), pytest.param("desktop", id="1280")]
POOL = [
    "PLACEHOLDER line one: the real words wait for the owner's strike list."
]  # the length the walk saw: it wraps over several lines on a phone
DAY_LINE = "That was what mattered today. The rest is extra."
TWO_LINES = f"Recorded. Moves The boat floats forward. {POOL[0]} Undo {DAY_LINE}"  # the Done of the day's first square, h-m (see notice_grid)

SETTLED = """() => document.getAnimations().filter((a) => a.playState === 'running' && a.effect
    && a.effect.getComputedTiming().iterations !== Infinity).length === 0 && !document.querySelector('[aria-busy="true"]')"""


def settle(page, seconds=4.0):
    """Wait until no finite animation runs and no box is busy (polled once per frame)."""
    try:
        page.wait_for_function(SETTLED, polling="raf", timeout=seconds * 1000)
    except Exception as e:  # the page's own timeout error becomes a plain failure
        raise AssertionError("the page never came to rest (an animation or an aria-busy box kept going)") from e


# ---------------------------------------------------------------- 1. the notice with two lines
def notice_grid():
    data = copy.deepcopy(mini_grid())
    base = {"important": False, "urgent": False, "owner": "person"}
    data["nodes"] += [  # h-a is not important here: h-m, the Step that serves the Milestone, is the day's first square
        {"id": "m-sail", "type": "Milestone", "title": "The boat floats", "test_of_done": "She floats.", "target_date": "2027-03-01", **base},
        {"id": "h-m", "type": "Step", "title": "Sand the hull", **{**base, "important": True}},  # GR24: a Habit never hangs under a Milestone
        {"id": "h-b2", "type": "Habit", "title": "Oil the winch", "minimum": "One drop.", "daily_target": 1, "mode": "count",
         "time_slots": [], "schedule": {"kind": "daily"}, **base},
    ]  # fmt: skip
    data["links"] += [
        {"type": "SUPPORTS", "from": "m-sail", "to": "g-a", "reason": "She has to float first.", "position": 4, "rank": 4},
        {"type": "SUPPORTS", "from": "h-m", "to": "g-a", "reason": "Sanding is the daily part.", "position": 5, "rank": 5},
        {"type": "SUPPORTS", "from": "h-m", "to": "m-sail", "reason": "Sanding moves the boat on.", "rank": 1},
        {"type": "SUPPORTS", "from": "h-b2", "to": "g-a", "reason": "A winch that turns.", "position": 6, "rank": 6},
    ]  # fmt: skip
    return data


@contextmanager
def serve_notice(tmp_path, monkeypatch):
    uvicorn = pytest.importorskip("uvicorn")
    rewards = mod("ops.rewards")
    pool = tmp_path / "reward_lines.json"
    pool.write_text(
        json.dumps(
            {
                "config": {},
                "special": {},
                "arcs": [],
                "pool": [
                    {"id": f"p{i}", "category": "core_dry", "text": x, "safe_on_low_day": True, "min_seen": 0}
                    for i, x in enumerate(POOL)
                ],
            }
        )
    )  # decision 0016's structured file, placeholder pool lines only
    monkeypatch.setattr(rewards, "POOL_FILE", pool)
    monkeypatch.setattr(rewards, "pick", lambda pool_lines: pool_lines[0])
    monkeypatch.setattr(rewards, "draw", lambda: 0.99)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(os.path.join(tempfile.mkdtemp(dir=tmp_path), "store"))
    mod("loader").load_grid(store, notice_grid(), now=LOADED_AT)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    assert wait_until(lambda: server.started, 15), "the service did not start"
    try:
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


def notice_text(page):
    return re.sub(r"\s+", " ", page.evaluate("(document.getElementById('notice') || {}).textContent || ''")).strip()


def press_done(page, node_id, phone):
    open_panel(page, f'[data-view="overview"] [data-node="{node_id}"]', phone)
    key = page.locator('[role="dialog"] button[data-action="done"]')
    assert key.count() == 1, f"{node_id} has no single Done key"
    with page.expect_response(lambda r: "/api/ops/record_event" in r.url and r.request.method == "POST", timeout=4000):
        tap(page, key.first, phone)
    assert wait_until(lambda: notice_text(page).startswith("Recorded.")), "no Recorded notice after the write"
    settle(page)
    return notice_text(page)


NOTICE_BOXES = """() => {
  const n = document.getElementById('notice');
  const u = n.querySelector('button[data-action="undo"]');
  const box = (r) => [r.left, r.top, r.right, r.bottom];
  const walker = document.createTreeWalker(n, NodeFilter.SHOW_TEXT);
  const texts = [];
  for (let t = walker.nextNode(); t; t = walker.nextNode()) {
    if (!t.textContent.trim() || u.contains(t)) continue;
    const range = document.createRange(); range.selectNodeContents(t);
    const part = u.compareDocumentPosition(t) & Node.DOCUMENT_POSITION_FOLLOWING ? 'after' : 'before';
    for (const r of range.getClientRects()) if (r.width > 0 && r.height > 0) texts.push({text: t.textContent.trim().slice(0, 30), box: box(r), part});
  }
  const lines = (part) => new Set(texts.filter((t) => t.part === part).map((t) => Math.round(t.box[1] / 4))).size;
  const ur = u.getBoundingClientRect();
  const hit = document.elementFromPoint(ur.left + ur.width / 2, ur.top + ur.height / 2);
  return {notice: box(n.getBoundingClientRect()), undo: box(ur), undoSize: [ur.width, ur.height], texts,
          hitUndo: !!hit && (hit === u || u.contains(hit)), width: innerWidth, before: lines('before'), after: lines('after')};
}"""


def meets(a, b, slack=1.0):
    return min(a[2], b[2]) - max(a[0], b[0]) > slack and min(a[3], b[3]) - max(a[1], b[1]) > slack


def assert_the_notice_sits_right(page, lines):
    d = page.evaluate(NOTICE_BOXES)
    # each of the notice's two sentences reads as lines, not as a squeezed column: what comes before Undo in at most 3 lines, the day's sentence in at most 2
    assert d["before"] <= (3 if lines == "two lines" else 1), (
        f"the words before Undo wrap over {d['before']} lines ({lines})"
    )
    assert d["after"] <= 2, f"the day's sentence wraps over {d['after']} lines"
    assert d["texts"], "the notice has no text outside its Undo key"
    assert d["undoSize"][0] >= 43.5 and d["undoSize"][1] >= 43.5, f"Undo is {d['undoSize']}"
    assert d["hitUndo"], "something lies over the middle of the Undo key"
    for t in d["texts"]:
        assert not meets(t["box"], d["undo"]), (
            f"the text {t['text']!r} {t['box']} runs under Undo {d['undo']} ({lines})"
        )
        assert t["box"][0] >= -0.5 and t["box"][2] <= d["width"] + 0.5, f"{t['text']!r} leaves the screen's width"
        n = d["notice"]
        assert (
            n[0] - 1 <= t["box"][0] and t["box"][2] <= n[2] + 1 and n[1] - 1 <= t["box"][1] and t["box"][3] <= n[3] + 1
        ), f"{t['text']!r} {t['box']} sticks out of the notice {n}"
    assert d["notice"][0] >= -0.5 and d["notice"][2] <= d["width"] + 0.5, "the notice is wider than the screen"


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_notice_with_two_lines_keeps_undo_clear_of_its_words_and_inside_the_screen(
    browser, tmp_path, monkeypatch, viewport
):
    phone = viewport == "phone"
    with serve_notice(tmp_path, monkeypatch) as url:
        context, page = open_page(browser, url, viewport)
        try:
            assert press_done(page, "h-m", phone) == TWO_LINES, "this day does not show the two-line notice"
            assert_the_notice_sits_right(page, "two lines")
        finally:
            context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_notice_with_one_line_is_as_clear_as_the_two_line_one(browser, tmp_path, monkeypatch, viewport):
    """The twin: a Done that does not matter says only `Recorded. Undo`; a check that refuses every notice cannot pass both."""
    phone = viewport == "phone"
    with serve_notice(tmp_path, monkeypatch) as url:
        context, page = open_page(browser, url, viewport)
        try:
            press_done(
                page, "h-a", phone
            )  # the store's first Done carries its sentence; the one after it that does not matter says only this
            assert press_done(page, "h-b2", phone) == "Recorded. Undo"
            assert_the_notice_sits_right(page, "one line")
        finally:
            context.close()


# ---------------------------------------------------------------- 2. the panel at rest on a phone
READ_PANEL = """() => {
  const d = document.querySelector('[role="dialog"]'); const dr = d.getBoundingClientRect();
  const keys = [...d.querySelectorAll('button:not(.x):not(.stile)')].map((e) => { const r = e.getBoundingClientRect();
    return {action: e.dataset.action || e.textContent.trim(), top: r.top, bottom: r.bottom}; });
  const g = d.querySelector('.grab'); const gr = g ? g.getBoundingClientRect() : null;
  return {top: dr.top, bottom: dr.bottom, ih: innerHeight, keys, grab: gr ? [gr.top, gr.bottom, gr.width, gr.height] : null};
}"""


def read_panel(page):
    settle(page)
    rest(page)  # the sheet's spring is script, not an animation: wait until its box stands still
    return page.evaluate(READ_PANEL)


def in_view(k, ih, slack=0.5):
    return k["top"] >= -slack and k["bottom"] <= ih + slack


def out_of_view(k, ih, slack=0.5):
    return k["top"] >= ih - slack


def assert_no_key_is_cut(p, who):
    cut = [k for k in p["keys"] if not (in_view(k, p["ih"]) or out_of_view(k, p["ih"]))]
    assert not cut, f"{who}: the screen's bottom edge cuts {cut} (screen {p['ih']} px)"
    assert p["grab"] and p["grab"][0] >= -0.5 and p["grab"][1] <= p["ih"] + 0.5, (
        f"{who}: the grab handle is not in view: {p['grab']}"
    )


PANELS = [
    pytest.param("s-clean-out", id="step"),
    pytest.param("h-prep", id="habit-with-slots"),
    pytest.param("h-cook-supper", id="habit"),
    pytest.param("q-knife", id="quest"),
    pytest.param("m-dinner-party", id="milestone"),
]


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    with serve(tmp_path_factory.mktemp("sgridfit")) as url:
        yield url


# ---------------------------------------------------------------- 3. the small Goal key in a 3x3
READ_BLOCK = """() => {
  const v = document.querySelector('[data-view="block"]'); const box = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  const key = v.querySelector('[data-action="goal_panel"]');
  const moves = v.querySelector('.moves');
  return {key: key && !key.hidden ? box(key) : null,
          cells: [...v.querySelectorAll('[role="gridcell"]')].map((c) => ({cell: c.dataset.cell, box: box(c)})),
          arrows: moves ? [...moves.querySelectorAll('button')].filter((b) => b !== key).map((b) => ({what: b.dataset.move || b.dataset.action, box: box(b)})) : [],
          row: moves ? box(moves) : null, width: innerWidth};
}"""


@pytest.mark.parametrize("viewport", VIEWPORTS)
@pytest.mark.parametrize("goal", ["g-meals", "g-pantry", "g-kitchen"])
def test_the_small_goal_key_covers_no_tile_and_sits_with_the_arrows_and_still_opens_the_goals_panel(
    browser, base_url, viewport, goal
):
    phone = viewport == "phone"
    context, page = open_page(browser, base_url, viewport)
    try:
        tap(page, page.locator(f'[data-view="overview"] [data-node="{goal}"]').first, phone)
        at_view(page, "block")
        settle(page)
        d = page.evaluate(READ_BLOCK)
        assert d["key"], "the 3x3 shows no `Open this Goal's panel` key"
        k = d["key"]
        assert k[2] - k[0] >= 43.5 and k[3] - k[1] >= 43.5, f"the Goal key is {k[2] - k[0]:.0f} by {k[3] - k[1]:.0f} px"
        covered = [c["cell"] for c in d["cells"] if meets(k, c["box"])]
        assert not covered, f"the Goal key {k} covers the squares {covered}"
        bumped = [a["what"] for a in d["arrows"] if meets(k, a["box"])]
        assert not bumped, f"the Goal key covers the arrows' keys {bumped}"
        assert d["row"] and d["row"][1] <= (k[1] + k[3]) / 2 <= d["row"][3], (
            f"the Goal key {k} is not in the arrows' row {d['row']}"
        )
        assert k[0] >= -0.5 and k[2] <= d["width"] + 0.5
        # must-allow: the key does what it is for
        tap(page, page.locator('[data-view="block"] [data-action="goal_panel"]'), phone)
        assert wait_until(lambda: dialogs(page) == 1), "the Goal key opens no panel"
    finally:
        context.close()


# ---------------------------------------------------------------- 4. Today's keys on the first screen with the strip and the banner
READ_BOARD = """() => {
  const grid = document.querySelector('[data-view="overview"]'); const gr = grid.getBoundingClientRect();
  const cells = [...grid.querySelectorAll('[role="gridcell"]')].map((c) => { const r = c.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; });
  const sh = (s) => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
    return cs.display === 'none' || cs.visibility === 'hidden' || r.height === 0 ? null : [r.left, r.top, r.right, r.bottom]; };
  return {cells, bottom: Math.max(...cells.map((c) => c[3])), gridBottom: gr.bottom, ih: innerHeight, strip: sh('section#strip'),
          banner: sh('[data-banner="low-capacity-suggestion"]'), board: sh('.board'), tray: sh('[data-tray]'), done: sh('[data-tray] .is-next .done'),
          wide: document.documentElement.scrollWidth > document.documentElement.clientWidth};
}"""


def test_with_the_strip_and_the_banner_showing_the_whole_9x9_and_todays_raised_key_with_its_done_are_on_the_first_screen_and_nothing_is_hidden_to_make_it_so(
    browser,
):
    with service(MONDAY) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            assert p.poll(
                lambda: (
                    p.page.locator("section#strip").count() == 1
                    and p.page.locator('[data-banner="low-capacity-suggestion"]').count() == 1
                )
            ), "this day does not show both the morning strip and the low-capacity suggestion"
            settle(p.page)
            d = p.page.evaluate(READ_BOARD)
            assert d["strip"] and d["banner"], (
                f"the strip {d['strip']} or the banner {d['banner']} is not visible"
            )  # must-refuse: hiding them is no fix
            assert d["strip"][3] <= d["board"][1] + 1 and d["banner"][3] <= d["board"][1] + 1, (
                "the strip or the banner is not above the board"
            )
            for name in ("strip", "banner"):
                assert not [c for c in d["cells"] if meets(d[name], c)], f"the {name} covers a square"
            assert not d["wide"], "the page is wider than the screen"
            assert d["bottom"] <= d["ih"] + 0.5, (
                f"the 9x9 ends at {d['bottom']:.0f} px on a screen {d['ih']} px high: it needs a scroll"
            )
            # The tray stands under the board, and the board is sized so the day's raised key with its Done is on the same screen
            assert d["tray"] and d["tray"][1] >= d["board"][3] - 1, "today's keys are not under the board"
            assert d["done"] and d["done"][3] <= d["ih"] + 0.5, (
                f"the raised key's Done ends at {d['done'][3]:.0f} px on a screen {d['ih']} px high: it needs a scroll"
            )
        finally:
            p.close()


NOTES_ANSWERED = """() => performance.getEntriesByType('resource')
  .filter((e) => e.name.endsWith('/api/ops/note_shown') && e.responseEnd > 0).length"""


def test_the_same_day_on_a_second_opening_fits_without_the_strip_and_the_banner(browser):
    """The twin: nothing to hide, and the 9x9 and the raised key's Done are on the first screen."""
    with service(MONDAY) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            assert p.poll(lambda: p.page.locator("section#strip").count() == 1)
            # The page tells the server it showed the strip and the banner (two note_shown writes, the banner's a tick after the strip's):
            # the second opening is only the second one once both have been answered.
            assert p.poll(lambda: p.page.evaluate(NOTES_ANSWERED) >= 2), (
                "the page did not note the strip and the banner as shown"
            )
            p.reload()
            settle(p.page)
            d = p.page.evaluate(READ_BOARD)
            assert d["strip"] is None and d["banner"] is None
            assert d["bottom"] <= d["ih"] + 0.5, d["bottom"]
            assert d["tray"] and d["tray"][1] >= d["board"][3] - 1, "today's keys are not under the board"
            assert d["done"] and d["done"][3] <= d["ih"] + 0.5, d["done"]
        finally:
            p.close()


# ---------------------------------------------------------------- 5. what a screen reader reads
OVERVIEW_NAMES = """() => [...document.querySelectorAll('[data-view="overview"] [role="gridcell"]')].map((c) =>
  ({cell: c.dataset.cell, node: c.dataset.node || null, name: c.getAttribute('aria-label') || ''}))"""


def test_each_empty_square_of_the_overview_is_named_with_its_row_and_column_and_no_two_share_a_name(browser, base_url):
    context, page = open_page(browser, base_url, "desktop")
    try:
        cells = page.evaluate(OVERVIEW_NAMES)
        empties = [c for c in cells if c["node"] is None]
        assert len(empties) >= 20, f"only {len(empties)} empty squares: this grid does not test the names"
        wrong = [
            (c["cell"], c["name"])
            for c in empties
            if c["name"] != "Empty square, row {}, column {}".format(*c["cell"].split("-"))
        ]
        assert not wrong, f"empty squares not named `Empty square, row R, column C`: {wrong[:4]}"
        names = [c["name"] for c in empties]
        assert len(set(names)) == len(names), "two empty squares have the same name"
        assert any(c["node"] for c in cells), "must-allow: filled squares exist beside the empty ones"
    finally:
        context.close()


def test_each_filled_square_of_the_overview_ends_its_name_with_its_owner(browser, base_url):
    owners = {n["id"]: n.get("owner", "person") for n in edit_grid(demo_grid())["nodes"]}
    label_of = {n["node_id"]: n["label"] for n in get_day(base_url)["nodes"]}
    context, page = open_page(browser, base_url, "desktop")
    try:
        filled = [c for c in page.evaluate(OVERVIEW_NAMES) if c["node"]]
        assert len(filled) >= 10
        seen = set()
        for c in filled:
            owner = owners[c["node"]]
            words = "You" if owner == "person" else owner.removeprefix("agent:")
            seen.add(words)
            want = label_of[c["node"]]
            assert any(
                c["name"].startswith(want.replace(", Goal", f", {w}")) for w in ("Goal", "Pillar", "Main goal")
            ), (c["node"], c["name"])  # slice 7c still holds; a pillar is named a pillar, the main goal the main goal
            assert c["name"].endswith(f"Owner: {words}"), f"{c['node']} is owned by {words} and is named {c['name']!r}"
            if words != "You":
                assert "Owner: You" not in c["name"], c[
                    "name"
                ]  # must-refuse: an agent's square never reads as the person's
        assert seen >= {"You", "helper"}, (
            f"this grid has to hold both a person's and an agent's square, it holds {seen}"
        )
    finally:
        context.close()


# ---------------------------------------------------------------- 6. Space on a Habit with no time slots
def focus_cell(page, cell):
    page.locator(f'[role="grid"]:visible [data-cell="{cell}"]').focus()


def test_space_on_a_habit_without_time_slots_records_one_done_and_opens_no_panel(browser, tmp_path):
    with serve(tmp_path) as url:
        context, page = open_page(browser, url, "desktop")
        sent = []
        page.on("request", lambda r: sent.append(r))
        try:
            assert next(n for n in get_day(url)["nodes"] if n["node_id"] == "h-cook-supper")["done_today"] == 0
            focus_cell(page, "1-2")  # h-cook-supper: a Habit, daily, no time slots
            page.keyboard.press(" ")
            assert wait_until(
                lambda: next(n for n in get_day(url)["nodes"] if n["node_id"] == "h-cook-supper")["done_today"] == 1
            ), "Space on the Habit recorded nothing (the panel opened instead)"
            writes = persons_writes(sent)
            assert [w.url.rsplit("/", 1)[-1] for w in writes] == ["record_event"], [w.url for w in writes]
            body = json.loads(writes[0].post_data)
            assert body["kind"] == "done" and body["node_id"] == "h-cook-supper" and body.get("idempotency_key"), body
            assert dialogs(page) == 0, "Space opened the panel as well"
            assert page.evaluate("document.activeElement.dataset.cell") == "1-2", "the focus left the square"
        finally:
            context.close()


def test_space_on_a_milestone_or_a_goal_sends_no_write(browser, tmp_path):
    """The must-refuse beside the one above: only a Step and a Habit are safe to record by a key."""
    with serve(tmp_path) as url:
        context, page = open_page(browser, url, "desktop")
        sent = []
        page.on("request", lambda r: sent.append(r))
        try:
            focus_cell(page, "1-1")  # m-cook-three, a Milestone: it opens its panel
            page.keyboard.press(" ")
            assert wait_until(lambda: dialogs(page) == 1), "Space on a Milestone did not open its panel"
            page.keyboard.press("Escape")
            assert wait_until(lambda: dialogs(page) == 0)
            focus_cell(page, "2-2")  # g-meals, a Goal: it travels or opens, and never records
            page.keyboard.press(" ")
            page.evaluate("new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")
            page.wait_for_load_state("networkidle")  # nothing more is sent
            assert persons_writes(sent) == [], [w.url for w in persons_writes(sent)]
        finally:
            context.close()


# ---------------------------------------------------------------- 4b. the review is not pushed below the fold
def open_weekly_review(p):
    p.choose("weekly-review")
    p.need('[data-view="weekly-review"]')
    p.settle()
    settle(p.page)
    return p.page.evaluate(
        """() => { const v = document.querySelector('[data-view="weekly-review"]');
          const h = v.querySelector('h1, h2, h3, [data-heading]') || v; const k = v.querySelector('[data-step] button[data-action="next"], button[data-action="next"]');
          const r = (e) => { const b = e.getBoundingClientRect(); return [b.top, b.bottom]; };
          return {scrollY: scrollY, ih: innerHeight, heading: r(h), next: k ? r(k) : null, strip: !!document.querySelector('section#strip') && getComputedStyle(document.querySelector('section#strip')).display !== 'none',
                  banner: !!document.querySelector('[data-banner="low-capacity-suggestion"]')}; }"""
    )


def test_with_the_strip_and_the_banner_showing_the_weekly_review_opens_with_its_first_key_in_the_first_screen(browser):
    with service(SUNDAY) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            assert p.poll(
                lambda: (
                    p.page.locator("section#strip").count() == 1
                    and p.page.locator('[data-banner="low-capacity-suggestion"]').count() == 1
                )
            ), "this day does not show both the morning strip and the low-capacity suggestion"
            d = open_weekly_review(p)
            assert d["next"], "the weekly review shows no `Next` key"
            assert d["scrollY"] == 0, "the page scrolled to the review: the first view is not the first screen"
            assert d["heading"][0] >= 0 and d["next"][1] <= d["ih"] + 0.5, (
                f"the review's heading {d['heading']} and `Next` {d['next']} are not inside the first screen ({d['ih']} px)"
            )
        finally:
            p.close()


def test_the_weekly_review_on_a_day_with_neither_strip_nor_banner_has_its_first_key_in_the_first_screen(browser):
    """The twin: nothing above it but Today folded to its first key, so it sits in the first screen."""
    with service(SUNDAY) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            assert p.poll(lambda: p.page.locator("section#strip").count() == 1)
            # both notes that say "shown" must have been sent, or the second opening would still show what was not yet noted as shown
            shown = lambda: {p.body_of(r).get("what") for r in p.posts("note_shown")}  # noqa: E731
            assert p.poll(lambda: {"morning_strip", "low_capacity_suggestion"} <= shown(), 6.0), shown()
            p.settle()
            p.reload()
            d = open_weekly_review(p)
            assert d["next"] and not d["strip"] and not d["banner"]
            assert d["scrollY"] == 0 and d["next"][1] <= d["ih"] + 0.5, (
                d
            )  # Today folds to its first key while the review is open
        finally:
            p.close()


# ---------------------------------------------------------------- 4c. the tray's raised key after its Done (GR43: the strip no longer carries the first thing)
def raised_words(p):
    return p.page.evaluate(
        "(() => { const e = document.querySelector('[data-tray] .is-next'); return e ? e.dataset.trayNode + ' ' + (e.querySelector('[data-tray-title]')?.textContent || '') : ''; })()"
    )


def raised_done_is_live(p):
    return p.page.evaluate(
        "(() => { const k = document.querySelector('[data-tray] .is-next .done'); "
        "return !!k && !k.disabled && k.getAttribute('aria-disabled') !== 'true' && getComputedStyle(k).display !== 'none'; })()"
    )


def test_after_the_trays_done_it_no_longer_offers_the_same_square_with_a_live_done(browser):
    first = "Cook supper"
    with service(MONDAY) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            assert p.poll(lambda: first in raised_words(p)), raised_words(p)
            assert raised_done_is_live(p), "must-allow: before the Done the raised key offers it"
            p.hit_and_wait_for("[data-tray] .is-next .done", "record_event")
            assert [r for r in p.writes() if r.url.endswith("record_event")], "the tray's Done wrote nothing"
            day = p.day()
            nxt = next((n for n in day["nodes"] if n.get("suggested_next")), None)

            def moved_on():
                return first not in raised_words(p)

            assert p.poll(moved_on, 4.0), f"the tray still raises `{raised_words(p)}` after the Done"
            words = raised_words(p)
            if (
                nxt and nxt["title"] and words
            ):  # it raises the next one, the day's own; a key names its next step when it has one
                said = (nxt.get("next_step") or {}).get("title") or nxt["title"]
                assert words.startswith(nxt["node_id"]) and said in words and "Cook supper" not in words, (words, said)
        finally:
            p.close()


# ---------------------------------------------------------------- 6b. Today folds while a 3x3 is open on a phone
def test_on_a_phone_a_3x3_folds_today_to_its_first_key_and_an_and_n_more_line_and_the_block_is_not_pushed_down(
    browser, base_url
):
    context = browser.new_context(viewport=PHONE, has_touch=True, is_mobile=True)
    page = context.new_page()
    try:
        page.goto(base_url + "/app", wait_until="load", timeout=15000)
        page.wait_for_selector('[role="gridcell"][data-node]', timeout=15000)
        total = page.locator("[data-tray-node]").count()
        assert total >= 2, "the day needs at least two keys to fold"
        assert page.locator("[data-tray-node]:visible").count() == total, "unfolded on the overview"
        assert not page.locator("[data-tray-more]").is_visible()
        tap(page, page.locator('[data-view="overview"] [data-node="g-pantry"]').first, True)
        at_view(page, "block")
        settle(page)
        assert page.locator("[data-tray-node]:visible").count() == 1, "Today folds to its first key"
        assert page.locator("[data-tray-more]").inner_text().strip() == f"and {total - 1} more"
        assert page.locator("[data-tray-more]").is_visible()
        d = page.evaluate(
            "(() => { const b = document.querySelector('[data-view=\"block\"]').getBoundingClientRect(); return {top: b.top, bottom: b.bottom, ih: innerHeight, sy: scrollY}; })()"
        )
        assert d["sy"] == 0 and d["bottom"] <= d["ih"] + 0.5, f"the opened block is pushed down: {d}"
        page.locator('[data-view="block"] [data-action="goal_panel"], .moves button:has-text("Overview")').last.tap()
        at_view(page, "overview")
        settle(page)
        assert page.locator("[data-tray-node]:visible").count() == total, "Today unfolds on the overview"
    finally:
        context.close()


# ---------------------------------------------------------------- 7. a panel taller than the screen can be scrolled to its last key
EXTRA_ACTIONS = (
    "skip",
    "plan_for_today",
    "do_it_anyway",
    "skip_time_slot",
    "done_yesterday",
)  # real keys of the page, added to the node's state so the panel is built tall the way it really is
SCROLLER = """() => { const d = document.querySelector('[role="dialog"]'); const keys = [...d.querySelectorAll('button:not(.x)')];
  let e = keys[keys.length - 1]; while (e && e !== d.parentElement) { const o = getComputedStyle(e).overflowY; if ((o === 'auto' || o === 'scroll') && e.scrollHeight > e.clientHeight + 1) return {found: true, tall: e.scrollHeight - e.clientHeight}; e = e.parentElement; }
  return {found: false, tall: 0}; }"""
REACH = """(i) => { const d = document.querySelector('[role="dialog"]'); const k = [...d.querySelectorAll('button:not(.x)')][i]; k.scrollIntoView({block: 'nearest'});
  const r = k.getBoundingClientRect(); const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return {top: r.top, bottom: r.bottom, ih: innerHeight, hit: !!hit && (hit === k || k.contains(hit)), scrollY: scrollY, action: k.dataset.action || k.textContent.trim(), tag: hit ? hit.tagName + '.' + hit.className : null}; }"""
RECORD_CLICKS = """() => { window.__clicks = []; document.addEventListener('click', (e) => { const b = e.target.closest('button'); window.__clicks.push(b ? (b.dataset.action || b.textContent.trim()) : null); }, true); }"""


SHEET_STILL = """() => { const d = document.querySelector('[role="dialog"]'); if (!d) return true;
  const y = d.getBoundingClientRect().top; const still = window.__sheetY !== undefined && Math.abs(window.__sheetY - y) < 0.2;
  window.__sheetStill = still ? (window.__sheetStill || 0) + 1 : 0; window.__sheetY = y; return window.__sheetStill >= 30; }"""  # 30 frames, about half a second


def rest(page, seconds=5.0):
    """The sheet's own spring runs in script, not as an animation: wait until its box has stood still for about half a second."""
    page.evaluate("window.__sheetY = undefined; window.__sheetStill = 0")
    try:
        page.wait_for_function(SHEET_STILL, polling="raf", timeout=seconds * 1000)
    except Exception as e:
        raise AssertionError("the sheet never came to rest") from e


def make_tall(page, node_id):
    """Give `node_id` more keys in the day the page embeds, so its panel is built tall by the page's own code."""

    def handler(route):
        resp = route.fetch()
        body = resp.text()
        m = re.search(r'(<script[^>]*id="day"[^>]*>)(.*?)(</script>)', body, re.S)
        assert m, "the page embeds no day"
        day = json.loads(m.group(2))
        for n in day["nodes"]:
            if n["node_id"] == node_id:
                n["actions"] = list(n["actions"]) + [a for a in EXTRA_ACTIONS if a not in n["actions"]]
        body = body[: m.start(2)] + json.dumps(day) + body[m.end(2) :]
        headers = {k: v for k, v in resp.headers.items() if k.lower() != "content-length"}
        route.fulfill(status=resp.status, headers=headers, body=body)

    page.route(re.compile(r".*/app(\?.*)?$"), handler)


def pull_up(page, context):
    x, y = page.evaluate(
        "(() => { const r = document.querySelector('[role=\"dialog\"] .grab').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()"
    )
    Finger(context, page).swipe(x, y, 0, -600, steps=12, gap=0.03)
    rest(page)


def open_tall_panel(browser, url, node_id, from_block, tall=True):
    context = browser.new_context(viewport=PHONE, has_touch=True, is_mobile=True)
    page = context.new_page()
    if tall:
        make_tall(page, node_id)
    page.goto(url + "/app", wait_until="load", timeout=15000)
    page.wait_for_selector('[role="gridcell"][data-node]', timeout=15000)
    if from_block:
        goal = {"m-dinner-party": "g-kitchen", "s-clean-out": "g-pantry"}[node_id]  # the Goal whose 3x3 holds the node
        tap(page, page.locator(f'[data-view="overview"] [data-node="{goal}"]').first, True)
        at_view(page, "block")
        settle(page)
        page.locator(f'[data-view="block"] [data-node="{node_id}"]').first.tap()
    else:
        tap(page, page.locator(f'[data-view="overview"] [data-node="{node_id}"]').first, True)
    assert wait_until(lambda: dialogs(page) == 1), "no panel opened"
    rest(page)
    return context, page


# ---------------------------------------------------------------- 2 (the card). The card on a phone: its one key and `More` are wholly on the screen; a long card scrolls
def card_geometry(page):
    return page.evaluate(
        """() => { const d = document.querySelector('[role="dialog"]').getBoundingClientRect(); const w = document.querySelector('.cardlayer .walk');
          const box = (s) => { const e = document.querySelector('[role="dialog"] ' + s); if (!e) return null; const r = e.getBoundingClientRect(); return [r.top, r.bottom, r.height]; };
          return {top: d.top, bottom: d.bottom, ih: innerHeight, primary: box('[data-primary]'), more: box('[data-more]'), scrolls: [w, ...document.querySelectorAll('[role="dialog"] .in')].some((e) => e.scrollHeight > e.clientHeight + 1), scrollY}; }"""
    )


@pytest.mark.parametrize("node_id", PANELS)
def test_a_card_on_a_phone_shows_its_one_key_and_more_wholly_on_the_screen(browser, base_url, node_id):
    context, page = open_page(browser, base_url, "phone")
    try:
        open_panel(page, f'[data-view="overview"] [data-node="{node_id}"]', True)
        page.wait_for_timeout(700)  # the card has grown and the cards around it have come
        g = card_geometry(page)
        assert g["top"] >= -0.5 and g["bottom"] <= g["ih"] + 0.5, f"{node_id}: the card is cut by the screen: {g}"
        for name in ("primary", "more"):
            k = g[name]
            assert k and k[0] >= -0.5 and k[1] <= g["ih"] + 0.5 and k[2] >= 44, (
                f"{node_id}: {name} is not wholly in view and 44 px tall: {g}"
            )
        assert g["scrollY"] == 0
    finally:
        context.close()


@pytest.mark.parametrize("node_id", ["m-dinner-party", "s-clean-out"])
def test_a_card_taller_than_the_screen_scrolls_to_every_key_and_the_last_is_reached(browser, base_url, node_id):
    context, page = open_page(browser, base_url, "phone")
    try:
        make_tall(page, node_id)
        page.goto(base_url + "/app", wait_until="load", timeout=15000)
        page.wait_for_selector('[role="gridcell"][data-node]', timeout=15000)
        tap(page, page.locator(f'[data-view="overview"] [data-node="{node_id}"]').first, True)
        assert wait_until(lambda: dialogs(page) == 1), "no card opened"
        page.wait_for_timeout(700)
        page.locator('[role="dialog"] [data-more]').tap()
        page.wait_for_timeout(300)
        n = page.evaluate("document.querySelectorAll('[role=\"dialog\"] button:not(.x)').length")
        assert n >= 7, f"the card is not tall enough to test ({n} keys)"
        assert card_geometry(page)["scrolls"], "the card is taller than the screen and nothing scrolls"
        for i in range(n):  # bring each key in turn into view by scrolling the card's own layer
            d = page.evaluate(
                """(i) => { const k = [...document.querySelectorAll('[role="dialog"] button:not(.x)')][i]; k.scrollIntoView({block: 'nearest'});
                  const r = k.getBoundingClientRect(); const at = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                  return {action: k.dataset.action || k.textContent.trim(), top: r.top, bottom: r.bottom, ih: innerHeight, hit: !!at && (at === k || k.contains(at)), scrollY}; }""",
                i,
            )
            assert d["top"] >= -0.5 and d["bottom"] <= d["ih"] + 0.5, f"`{d['action']}` stays outside the screen: {d}"
            assert d["hit"], f"a tap on `{d['action']}` would land on something else"
            assert d["scrollY"] == 0, "the page scrolled instead of the card"
        page.evaluate(RECORD_CLICKS)
        page.route("**/api/ops/**", lambda route: route.abort())
        last = page.locator('[role="dialog"] button:not(.x)').last
        want = last.get_attribute("data-action") or last.inner_text().strip()
        last.tap()
        assert wait_until(lambda: want in page.evaluate("window.__clicks")), (
            f"a tap on the last key `{want}` did not reach it"
        )
    finally:
        context.close()


def test_a_short_card_needs_no_scrolling(browser, base_url):
    context, page = open_page(browser, base_url, "phone")
    try:
        open_panel(page, '[data-view="overview"] [data-node="s-clean-out"]', True)
        page.wait_for_timeout(700)
        assert not card_geometry(page)["scrolls"], "a short card scrolls"
    finally:
        context.close()
