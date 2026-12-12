"""Today as the Today Tray, the layout the person chose: the board in the middle with the name, a sentence and the legend at its left and the
chain of why the next one matters at its right, and under all three the tray of the day's keys. On a phone the name with its count in the top
bar, the board, the keys as a list, then the legend.
BROWSER TEST MACHINE ONLY. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_today_tray_as_agreed.py

Fixture: a real `intendora demo --grid <name> --no-browser` child process on a faked clock, on both demo grids. Screens: 1280x800 and 390x844
(touch), each in the light and the dark scheme.

What is pinned:
  1. The tray is below the board; on a computer it runs under all three columns (the left column, the board, the why-column).
  2. The raised key and its Done are inside the first screen without scrolling, on both screens, with the board still a usable size: the
     board is sized for it, the tray never moves above the board.
  3. Each key holds its own square: the same face colour, drawing and contour as that square on the board, and a Milestone's fold.
  4. The count block reads "<n> of <m>" over "done today" with one small square for each thing of the day, a check on the done ones. On a
     phone it stands in the top bar beside the name.
  5. Today's squares on the board carry small numbered badges that match the order of the keys.
  6. The legend stands left of the board on a computer, as a vertical list, and under the keys on a phone. The sentence about the goal and its
     pillars is at the left of the board on a computer.
  7. The why-column is right of the board and lists the chain from the next thing up to the main goal.
  8. No two boxes in the tray intersect and no text in it is clipped or broken inside a word.
  9. Pressing Done on the raised key raises the next one and the board does not move.
"""

import json
import os
import pathlib
import re
import sys
import time
import urllib.request

import pytest

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

SCREENS = {"desktop-1280": (1280, 800), "phone-390": (390, 844)}
SCHEMES = ("light", "dark")
COMBOS = [(s, c) for s in SCREENS for c in SCHEMES]
FAKE = {"build": "2030-03-15T15:00:00+01:00", "doug": "2030-03-15T20:00:00+00:00"}
COUNTED = ("habit", "step", "quest", "milestone")
MIN_BOARD = {
    "desktop": 320,
    "phone": 220,
}  # the board is sized to leave the first screen to the raised key, but it stays a board a person can use


def _support():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "service"))
    import support_demo_clock

    return support_demo_clock


class Demo:
    def __init__(self, grid, tmp):
        self.grid = grid
        self.run = _support().Clocked(
            tmp / "home", FAKE[grid], "demo", "--no-browser", "--grid", grid, INTENDORA_DEMO_VAR=str(tmp / "var")
        )
        self.base = f"http://127.0.0.1:{self.run.wait_for_page()}"

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=10) as r:
            return json.load(r)

    def stop(self):
        self.run.kill()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture(scope="module", params=["doug", "build"])
def shared(request, tmp_path_factory):
    d = Demo(request.param, tmp_path_factory.mktemp(f"agreed-{request.param}"))
    yield d
    d.stop()


@pytest.fixture()
def fresh(tmp_path):
    """The build grid's day starts on a Quest with one Done, so one press raises the next key."""
    d = Demo("build", tmp_path)
    yield d
    d.stop()


@pytest.fixture(params=["doug", "build"])
def first_open(request, tmp_path):
    """A server of its own for each case: the morning strip is on show only the first time the day is opened, and the first screen is held with it."""
    d = Demo(request.param, tmp_path)
    yield d
    d.stop()


def open_page(browser, base, screen, scheme):
    w, h = SCREENS[screen]
    phone = screen.startswith("phone")
    context = browser.new_context(
        viewport={"width": w, "height": h}, color_scheme=scheme, has_touch=phone, is_mobile=phone
    )
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base + "/app")
    page.wait_for_selector("[data-tray] [data-tray-node]")
    page.wait_for_timeout(700)  # the keys have dropped in
    return context, page, errors


def poll(check, seconds=8):
    end = time.time() + seconds
    last = None
    while time.time() < end:
        last = check()
        if last:
            return last
        time.sleep(0.1)
    raise AssertionError(f"not reached within {seconds} s (last: {last!r})")


RECT = """(sel) => {
  const e = document.querySelector(sel);
  if (!e) return null;
  const r = e.getBoundingClientRect();
  return {l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height};
}"""


def rect(page, sel):
    return page.evaluate(RECT, sel)


# ------------------------------------------------------------------------------------------------ 1 and 2. where the tray stands


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_the_tray_is_below_the_board_and_on_a_computer_runs_under_all_three_columns(browser, shared, screen, scheme):
    context, page, _ = open_page(browser, shared.base, screen, scheme)
    try:
        board, tray = rect(page, '[role="grid"]'), rect(page, "[data-tray]")
        assert tray["t"] >= board["b"] - 1, f"the tray's top is not under the board's bottom: {tray} {board}"
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "the page scrolls sideways"
        if screen.startswith("desktop"):
            left = rect(page, "[data-c-left]")
            side = rect(page, "[data-why-column]") or rect(page, ".side")
            assert left["r"] <= board["l"] + 1, f"the left column is not left of the board: {left} {board}"
            assert side["l"] >= board["r"] - 1, f"the right column is not right of the board: {side} {board}"
            assert tray["l"] <= left["l"] + 2 and tray["r"] >= side["r"] - 2, (
                f"the tray does not run under all three columns: {tray} {left} {side}"
            )
        else:
            assert tray["l"] <= board["l"] + 1 and tray["r"] >= board["r"] - 1, (
                "on a phone the tray is as wide as the board at least",
                tray,
                board,
            )
    finally:
        context.close()


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_the_raised_key_and_its_done_are_on_the_first_screen_without_scrolling(browser, first_open, screen, scheme):
    context, page, _ = open_page(browser, first_open.base, screen, scheme)
    try:
        assert page.locator("#strip").count() == 1, (
            "the first opening of the day shows the morning strip: that is the case held here"
        )
        height = page.evaluate("innerHeight")
        assert page.evaluate("scrollY") == 0
        raised, done = rect(page, "[data-tray] .is-next"), rect(page, "[data-tray] .is-next .done")
        assert raised and done, "the raised key or its Done is missing"
        assert raised["b"] <= height + 0.5, f"the raised key ends below the first screen ({raised['b']} of {height})"
        assert done["b"] <= height + 0.5, f"its Done ends below the first screen ({done['b']} of {height})"
        assert done["h"] >= 44, f"the Done key is under 44 px: {done}"
        if screen.startswith("phone"):
            poll(lambda: page.is_visible("[data-why-line] [data-reason]"))
            line = rect(page, "[data-why-line]")
            assert line["t"] >= raised["b"] - 1 and line["b"] <= height + 0.5, (
                f"the why-line is not under the raised key on the first screen: {line}"
            )
        board = rect(page, '[role="grid"]')
        assert board["w"] >= MIN_BOARD[screen.split("-")[0]], f"the board was made too small to leave room: {board}"
        assert board["w"] == pytest.approx(board["h"], abs=40), board
    finally:
        context.close()


# ------------------------------------------------------------------------------------------------ 3. a key holds its own square

SQUARE = """(el) => {
  const cs = getComputedStyle(el);
  const after = getComputedStyle(el, '::after');
  const svg = el.querySelector('svg');
  return {
    face: cs.backgroundColor,
    classes: [...el.classList].filter((c) => ['goal', 'milestone', 'flat', 'resting', 'parked'].includes(c)).sort().join(' '),
    drawing: svg ? svg.innerHTML : '',
    border: after.borderTopStyle + ' ' + after.outlineStyle,
    fold: !!el.querySelector('.mk-fold') || cs.borderTopRightRadius === '0px',
    edge: el.style.getPropertyValue('--edge') || cs.getPropertyValue('--edge'),
  };
}"""


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_each_key_holds_its_own_square_with_its_colour_drawing_and_contour(browser, shared, screen, scheme):
    context, page, _ = open_page(browser, shared.base, screen, scheme)
    try:
        ids = page.evaluate("() => [...document.querySelectorAll('[data-tray-node]')].map((e) => e.dataset.trayNode)")
        assert ids
        for node in ids:
            key = page.locator(f'[data-tray-node="{node}"] [data-tray-key]')
            square = page.locator(f'.board [role="gridcell"][data-node="{node}"]').first
            assert key.count() == 1 and square.count() == 1, node
            a, b = key.evaluate(SQUARE), square.evaluate(SQUARE)
            for field in ("face", "classes", "drawing", "border", "fold", "edge"):
                if field == "drawing" and a[field].startswith("<circle"):
                    continue  # a Habit's key draws the plain closing ring, not the pencil loop (it reads as "edit")
                assert a[field] == b[field], (
                    f"{node}: the key's {field} is not its square's: {a[field]!r} vs {b[field]!r}"
                )
            box = key.bounding_box()
            cell = page.locator(f'[data-tray-node="{node}"]').bounding_box()
            assert box["x"] <= cell["x"] + cell["width"] / 2, f"{node}: the square is not at the key's left"
            assert box["width"] >= 44
    finally:
        context.close()


# ------------------------------------------------------------------------------------------------ 4. the count block

TALLY = """() => {
  const t = document.querySelector('[data-tray-tally]');
  if (!t) return null;
  const dots = [...t.querySelectorAll('[data-tally-dot]')];
  const r = t.getBoundingClientRect();
  return {
    n: (t.querySelector('[data-tally-n]') || {}).textContent,
    label: (t.querySelector('[data-tally-label]') || {}).textContent,
    dots: dots.length,
    checked: dots.filter((d) => d.dataset.done === 'true' && d.querySelector('svg')).length,
    marked: dots.filter((d) => d.dataset.done === 'true').length,
    top: r.top, bottom: r.bottom, left: r.left, right: r.right,
    inTop: !!t.closest('header.top'),
    inTray: !!t.closest('[data-tray]'),
  };
}"""


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_the_count_block_reads_n_of_m_over_done_today_with_m_small_squares(browser, shared, screen, scheme):
    context, page, _ = open_page(browser, shared.base, screen, scheme)
    try:
        day = shared.get("/api/day")
        placed = []
        for c in day["cells"]:
            if c["node_id"] and c["node_id"] not in placed:
                placed.append(c["node_id"])
        nodes = {n["node_id"]: n for n in day["nodes"]}
        today = [
            nodes[i]
            for i in placed
            if nodes[i]["type"] in COUNTED
            and nodes[i]["target"] > 0
            and nodes[i]["state"] not in ("resting", "parked")
            and not nodes[i].get("later")
            and not nodes[i].get("held")
            and not nodes[i].get(
                "released"
            )  # the day's total is fixed at the day's start: a Step a Done released is a key, not part of it
        ]
        m, n = len(today), sum(1 for x in today if x["done_today"] >= x["target"])
        info = page.evaluate(TALLY)
        assert info, "no count block"
        assert info["n"].strip() == f"{n} of {m}", info
        assert "done today" in info["label"], info
        assert info["dots"] == m and info["marked"] == n and info["checked"] == n, info
        if screen.startswith("phone"):
            top = rect(page, "header.top")
            assert info["inTop"], "on a phone the count stands in the top bar"
            assert info["bottom"] <= top["b"] + 1 and info["top"] >= top["t"] - 1, (info, top)
            assert page.inner_text("header.top h1").strip() == "Intendora"
        else:
            assert info["inTray"], "on a computer the count is the left block of the tray"
            first = rect(page, "[data-tray] .tk-cell")
            assert info["right"] <= first["l"] + 1, "the count block is left of the keys"
    finally:
        context.close()


# ------------------------------------------------------------------------------------------------ 5. the badges


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_todays_squares_on_the_board_carry_badges_in_the_order_of_the_keys(browser, shared, screen, scheme):
    context, page, _ = open_page(browser, shared.base, screen, scheme)
    try:
        ids = page.evaluate("() => [...document.querySelectorAll('[data-tray-node]')].map((e) => e.dataset.trayNode)")
        badges = page.evaluate(
            """() => [...document.querySelectorAll('[data-badge-layer] [data-badge]')].map((b) => {
              const sq = document.querySelector(`.board [role="gridcell"][data-node="${b.dataset.node}"]`);
              const r = b.getBoundingClientRect(), s = sq.getBoundingClientRect();
              return {node: b.dataset.node, n: b.dataset.badge, inside: Math.abs((r.left + r.right) / 2 - s.left) < 12 && Math.abs((r.top + r.bottom) / 2 - s.top) < 12 && r.width <= 22 && r.height <= 16.5, outside: !sq.contains(b)};
            })"""
        )
        assert all(b["inside"] and b["outside"] for b in badges), (
            "each badge is at its square's corner and is no part of the square",
            badges,
        )
        assert [b["node"] for b in sorted(badges, key=lambda b: int(b["n"]))] == ids, (badges, ids)
        assert sorted(int(b["n"]) for b in badges) == list(range(1, len(ids) + 1)), badges
        assert len({b["node"] for b in badges}) == len(badges), "one badge for each square"
        # a key's own number is in its place: the key at index i is the square whose badge says i + 1
        by_node = {b["node"]: int(b["n"]) for b in badges}
        assert [by_node[i] for i in ids] == list(range(1, len(ids) + 1))
    finally:
        context.close()


# ------------------------------------------------------------------------------------------------ 6. the legend and the sentence


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_the_legend_is_left_of_the_board_on_a_computer_and_under_the_keys_on_a_phone(browser, shared, screen, scheme):
    context, page, _ = open_page(browser, shared.base, screen, scheme)
    try:
        board, legend = rect(page, '[role="grid"]'), rect(page, ".legend")
        assert legend and legend["w"] > 0
        if screen.startswith("desktop"):
            assert legend["r"] <= board["l"] + 1, f"the legend is not left of the board: {legend} {board}"
            tops = page.evaluate(
                "() => [...document.querySelectorAll('.legend .lg-item')].map((e) => e.getBoundingClientRect().top)"
            )
            assert len(tops) >= 3 and tops == sorted(tops) and len(set(round(t) for t in tops)) == len(tops), (
                f"the legend is not one vertical list: {tops}"
            )
            sentence = page.inner_text("[data-intro]")
            day = shared.get("/api/day")
            goal = next(n for n in day["nodes"] if n.get("goal_kind") == "main")
            assert sentence.startswith(f"Your main goal is {goal['title']}"), sentence
            assert re.search(r"(One|Two|Three|Four|Five|Six|Seven|Eight|\d) pillars? hold", sentence), sentence
            assert "each with its own block of small squares" in sentence, sentence
            assert rect(page, "[data-intro]")["r"] <= board["l"] + 1
        else:
            last = page.evaluate(
                "() => Math.max(...[...document.querySelectorAll('[data-tray-node]')].map((e) => e.getBoundingClientRect().bottom))"
            )
            assert legend["t"] >= last - 1, f"the legend is not under the keys: {legend} {last}"
            assert not page.is_visible("[data-intro]"), "the sentence is the computer's"
    finally:
        context.close()


# ------------------------------------------------------------------------------------------------ 7. the why-column


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_the_why_column_is_right_of_the_board_and_lists_the_chain_up_to_the_main_goal(browser, shared, screen, scheme):
    if screen.startswith("phone"):
        pytest.skip("a phone says it in one line under the keys (pinned in test_today_tray.py)")
    context, page, _ = open_page(browser, shared.base, screen, scheme)
    try:
        poll(lambda: page.query_selector("[data-why-column] [data-why-chain]"))
        board, column = rect(page, '[role="grid"]'), rect(page, "[data-why-column]")
        assert column["l"] >= board["r"] - 1, "the why-column is not right of the board"
        next_id = page.get_attribute("[data-tray] .is-next", "data-tray-node")
        assert next_id
        items = page.evaluate(
            "() => [...document.querySelectorAll('[data-why-chain] [data-chain-node]')].map((e) => e.dataset.chainNode)"
        )
        assert len(items) >= 2, items
        goal = [n for n in shared.get("/api/day")["nodes"] if n.get("goal_kind") == "main"][0]["node_id"]
        assert items[-1] == goal, "the chain ends at the main goal"
        heading = page.inner_text("[data-why-column] .why-heading")
        assert heading.strip().lower().startswith("why"), heading
        # the next thing's own square leads the column, each link has its small square, title and reason
        assert page.locator("[data-why-column] .wc-item .wc-sq").count() == len(items)
        assert page.locator("[data-why-column] .wc-item .wc-reason").count() == len(items)
    finally:
        context.close()


# ------------------------------------------------------------------------------------------------ 8. nothing meets, nothing is cut

BOXES = """() => {
  const tray = document.querySelector('[data-tray]');
  const shown = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !e.closest('[hidden]'); };
  const sel = ['[data-tray-tally]', '.tk-cell', '.tk-cell > .tk', '.tk-cell .tk-label', '.tk-cell .done', '.tk-cell .tk-aged button',
    '.tray-prepare', '.tray-prepare button', '.tray-guided', '.tk-also', '.tray-coming-key', '.tray-more'];
  const els = [...tray.querySelectorAll(sel.join(','))].filter(shown);
  const tally = document.querySelector('[data-tray-tally]');
  if (tally && !tray.contains(tally) && shown(tally)) els.push(tally);
  const out = [];
  for (let i = 0; i < els.length; i++) for (let j = i + 1; j < els.length; j++) {
    const a = els[i], b = els[j];
    if (a.contains(b) || b.contains(a)) continue;
    const p = a.getBoundingClientRect(), q = b.getBoundingClientRect();
    const w = Math.min(p.right, q.right) - Math.max(p.left, q.left), h = Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top);
    if (w > 1 && h > 1) out.push([a.className || a.tagName, b.className || b.tagName, Math.round(w), Math.round(h)]);
  }
  return out;
}"""

TEXT = """() => {
  const tray = document.querySelector('[data-tray]');
  const roots = [tray, ...document.querySelectorAll('[data-tray-tally]')];
  const bad = [];
  const seen = new Set();
  for (const root of roots) for (const el of root.querySelectorAll('*')) {
    if (seen.has(el)) continue;
    seen.add(el);
    if (el.closest('[hidden]') || el.closest('svg')) continue;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const texts = [...el.childNodes].filter((n) => n.nodeType === 3 && n.textContent.trim());
    if (!texts.length) continue;
    const box = el.getBoundingClientRect();
    if (box.width <= 2 || box.height <= 2) continue; // the heading read only by a screen reader
    const capped = cs.webkitLineClamp !== 'none' && cs.overflow === 'hidden'; // a key's title and quiet lines are capped on a phone: the browser ends the last line in three dots
    if (el.clientHeight > 0 && ((!capped && el.scrollHeight > el.clientHeight + 1) || el.scrollWidth > el.clientWidth + 1)) {
      bad.push(['clipped by its box', el.textContent.trim().slice(0, 40), el.scrollWidth, el.clientWidth, el.scrollHeight, el.clientHeight]);
    }
    const cell = el.closest('.tk-cell') || el.closest('[data-tray-tally]') || el.closest('.tray-prepare') || el.parentElement;
    let cb = cell.getBoundingClientRect();
    if (cb.width === 0) cb = tray.getBoundingClientRect(); // a row laid out as part of the tray's own grid has no box of its own
    for (const t of texts) {
      const range = document.createRange();
      range.selectNodeContents(t);
      const r = range.getBoundingClientRect();
      if (r.left < cb.left - 1 || r.right > cb.right + 1 || r.right > innerWidth + 1 || r.left < -1) {
        bad.push(['outside its box', t.textContent.trim().slice(0, 40), Math.round(r.left), Math.round(r.right), Math.round(cb.left), Math.round(cb.right)]);
      }
      const text = t.textContent;
      for (const m of text.matchAll(/\\S+/g)) {
        const w = document.createRange();
        w.setStart(t, m.index);
        w.setEnd(t, m.index + m[0].length);
        const tops = new Set([...w.getClientRects()].map((q) => Math.round(q.top)));
        if (tops.size > 1) bad.push(['word broken across lines', m[0]]);
      }
    }
  }
  return bad;
}"""


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_no_two_boxes_in_the_tray_intersect_and_no_text_is_clipped_or_broken(browser, shared, screen, scheme):
    context, page, _ = open_page(browser, shared.base, screen, scheme)
    try:
        boxes = page.evaluate(BOXES)
        assert boxes == [], boxes
        bad = page.evaluate(TEXT)
        assert bad == [], bad
        for text in page.evaluate(
            "() => [...document.querySelectorAll('[data-tray-title]')].map((e) => e.textContent)"
        ):
            assert text.strip()
    finally:
        context.close()


# ------------------------------------------------------------------------------------------------ the keys' shape


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_the_raised_key_is_bigger_than_the_others_and_the_keys_stand_as_the_screen_asks(
    browser, shared, screen, scheme
):
    context, page, _ = open_page(browser, shared.base, screen, scheme)
    try:
        cells = page.evaluate(
            """() => [...document.querySelectorAll('[data-tray-node]')].map((e) => {
              const r = e.getBoundingClientRect();
              return {id: e.dataset.trayNode, next: e.dataset.next === 'true', done: e.classList.contains('is-done'), l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height,
                sub: !!e.querySelector('[data-tray-sub]') && e.querySelector('[data-tray-sub]').textContent.trim() !== '',
                off: !!e.querySelector('[data-tray-off]'), sq: e.querySelector('.tk').getBoundingClientRect().width, doneKey: !!e.querySelector('.done')};
            })"""
        )
        assert cells and cells[0]["next"], cells
        others = [c for c in cells if not c["next"]]
        assert all(
            cells[0]["sq"] > c["sq"]
            and (cells[0]["h"] > c["h"] or cells[0]["w"] > c["w"] or screen.startswith("phone"))
            for c in others
        ), "the raised key is not the biggest (its square is larger, and on a computer its box too)"
        assert cells[0]["doneKey"], "the raised key carries the wide Done"
        for c in cells:
            if not c["done"]:
                assert c["sub"], f"{c['id']}: no quiet line (its priority in words, or its time)"
        if screen.startswith("desktop"):
            top = min(c["t"] for c in cells)
            first_row = [c for c in cells if c["t"] < top + 40]
            assert cells[0] in first_row and len(first_row) >= min(2, len(cells)), (
                "the raised key stands first in the first row"
            )
            assert [c["l"] for c in first_row] == sorted(c["l"] for c in first_row), "the keys do not run left to right"
            assert all(c["w"] >= 150 for c in cells), "a key is squeezed under 150 px"
            assert cells[0]["w"] > max(c["w"] for c in first_row[1:]) if len(first_row) > 1 else True, (
                "the raised key is wider"
            )
        else:
            assert all(abs(c["l"] - cells[0]["l"]) < 12 for c in cells), "a phone lists the keys one under the other"
            tops = [c["t"] for c in cells]
            assert tops == sorted(tops)
        for c in cells:
            if not c["done"]:
                assert c["doneKey"], f"{c['id']}: an open key has its own Done"
        for c in others:
            if not c["done"]:
                assert c["off"], f"{c['id']}: no Not today on a key that is not the raised one"
        done_cells = [c for c in cells if c["done"]]
        if done_cells:
            assert done_cells == cells[len(cells) - len(done_cells) :], "the done ones come last"
    finally:
        context.close()


# ------------------------------------------------------------------------------------------------ 9. Done raises the next one


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_done_on_the_raised_key_raises_the_next_one_and_the_board_does_not_move(browser, fresh, screen, scheme):
    context, page, errors = open_page(browser, fresh.base, screen, scheme)
    try:
        before_ids = page.evaluate(
            "() => [...document.querySelectorAll('[data-tray-node]')].map((e) => [e.dataset.trayNode, e.dataset.next, e.classList.contains('is-done')])"
        )
        raised = next(i for i, nxt, _ in before_ids if nxt == "true")
        board = rect(page, '[role="grid"]')
        band = rect(page, ".notices")
        count = page.inner_text("[data-tray-tally] [data-tally-n]").strip()
        # A Milestone with three Steps stays the raised key until its three are done: press the raised key's Done until the raised key is another.
        for _ in range(4):
            if page.get_attribute("[data-tray] .is-next", "data-tray-node") != raised:
                break
            done = page.locator("[data-tray] .is-next .done")
            done.tap() if screen.startswith("phone") else done.click()
            page.wait_for_timeout(500)
        poll(lambda: page.get_attribute("[data-tray] .is-next", "data-tray-node") != raised)
        page.wait_for_timeout(600)
        # Only the band of notices may move the board (a notice of three lines is taller than the band's own height): the tray adds nothing above it.
        grown = rect(page, ".notices")["h"] - band["h"]
        after_board = rect(page, '[role="grid"]')
        assert page.evaluate("scrollY") == 0, "pressing a key that is on the first screen scrolled the page"
        shift = after_board["t"] - board["t"]
        assert 0 <= shift <= grown + 0.5, (
            f"the board moved by {shift}, the notice band grew by {grown}: {board} {after_board}"
        )
        assert after_board["l"] == pytest.approx(board["l"], abs=0.5) and after_board["w"] == pytest.approx(
            board["w"], abs=0.5
        )
        assert "is-done" in page.locator(f'[data-tray-node="{raised}"]').get_attribute("class")
        after = page.inner_text("[data-tray-tally] [data-tally-n]").strip()
        assert int(after.split()[0]) == int(count.split()[0]) + 1, (count, after)
        assert page.locator("[data-tray] .is-next .done").count() == 1
        assert errors == []
    finally:
        context.close()
