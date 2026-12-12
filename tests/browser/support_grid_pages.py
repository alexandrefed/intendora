"""Shared pieces of the browser tests of slices 7b, 7c and 7d. Written by the tester; the builders never edit tests/.
Not a test file: it holds the server, the browser, the touch finger and the recorders those three files use.

The grid is the demo grid with four changes, so that the reasons, the waiting node and the eight full positions exist:
  * g-pantry's reason is `suggested:system`, g-meals's is `suggested:agent:orchestrator`, g-health's is `not_yet_known`
    (its text is `Not yet known`), g-guests's stays the person's own;
  * g-kitchen gets two more Steps in positions 7 and 8 (so its eight positions are full), and its positionless Habit
    h-plan-week is marked waiting (it has no square).

Cells are the projection's `"<row>-<col>"` (1-based) of the 9x9, so the block of cell r-c is 3*((r-1)//3) + (c-1)//3 + 1.
In the demo day: block 1 (top left) is centred on g-meals at 2-2, with m-cook-three 1-1, h-cook-supper 1-2, h-prep 1-3;
block 2 is centred on g-pantry at 2-5 with s-clean-out at 1-4; block 5 (the centre) holds g-meals 4-4, g-pantry 4-5, g-health 4-6,
g-kitchen 5-5, g-guests 5-6, q-knife 6-5, m-dinner-party 6-6.
"""

import copy
import json
import os
import re
import socket
import threading
import time
import urllib.request
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_polling import poll_settled, poll_until

from conftest import mod

TZ = ZoneInfo("Europe/Lisbon")
CLOCK = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
FIRST_LOAD_MS = 30000
PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1280, "height": 800}

browser_only = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

AGENT_HEADERS = {"Intendora-Agent": "helper"}


def block_of(cell):
    r, c = (int(x) for x in cell.split("-"))
    return 3 * ((r - 1) // 3) + (c - 1) // 3 + 1


def edit_grid(data):
    """The demo grid with the reason sources, the eight full positions and a node that waits."""
    data = copy.deepcopy(data)
    base = {"important": False, "urgent": False, "owner": "person"}
    for node_id, title in (("s-x7", "Wipe down the counters"), ("s-x8", "Sharpen the knives")):
        data["nodes"].append({"id": node_id, "type": "Step", "title": title, **base})
    for i, node_id in ((7, "s-x7"), (8, "s-x8")):
        data["links"].append(
            {
                "type": "SUPPORTS",
                "from": node_id,
                "to": "g-kitchen",
                "reason": f"It keeps the kitchen ready ({i}).",
                "position": i,
                "rank": 6 + i,
            }  # fmt: skip
        )
    sources = {"g-pantry": "suggested:system", "g-meals": "suggested:agent:orchestrator", "g-health": "not_yet_known"}
    for link in data["links"]:
        if link["type"] == "SUPPORTS" and link["to"] == "g-kitchen" and link["from"] in sources:
            link["reason_source"] = sources[link["from"]]
            if link["reason_source"] == "not_yet_known":
                link["reason"] = "Not yet known"
    return data


def demo_grid():
    path = os.path.join(os.path.dirname(__file__), "..", "fixtures", "demo-grid.json")
    with open(path) as f:
        return json.load(f)


def post(url, operation, body, headers, query=""):
    req = urllib.request.Request(
        f"{url}/api/ops/{operation}{query}", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", **headers},
    )  # fmt: skip
    return json.load(urllib.request.urlopen(req))


def get_day(url, centre=None):
    q = f"?centre={centre}" if centre else ""
    return json.load(urllib.request.urlopen(f"{url}/api/day{q}"))


@contextmanager
def serve(tmp_path, *, proposals=0, agent_done_on=None):
    """A running service on a loaded store. `proposals` waiting Proposals; `agent_done_on` a node an agent marked done."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, edit_grid(demo_grid()), now=LOADED_AT)
    rows = store.query(
        "MATCH (:Node {id:'h-plan-week'})-[r:SUPPORTS]->(:Node {id:'g-kitchen'}) SET r.waiting = true RETURN count(r) AS n"
    )
    assert rows[0]["n"] == 1
    # one Done on the day before: two quiet days would make the page offer a low-capacity day (15e), a write these tests do not mean to see
    ender = mod("ops.record").record_event(
        store, {"kind": "done", "node_id": "h-cook-supper", "idempotency_key": "quiet-run-ender"},
        actor="person", via="web", now=datetime(2026, 12, 6, 10, 0, tzinfo=TZ),
    )  # fmt: skip
    assert ender["ok"], ender
    for i in range(proposals):
        store.query("CREATE (p:Proposal {id:$id, status:'waiting', kind:'node'}) RETURN p.id AS id", {"id": f"p-{i}"})
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    if agent_done_on:
        out = post(
            url, "record_event", {"kind": "done", "node_id": agent_done_on, "idempotency_key": "agent-1"}, AGENT_HEADERS
        )
        assert out["ok"] is True, out
    try:
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


@contextmanager
def chromium():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        try:
            yield b
        finally:
            b.close()


def open_page(browser, url, viewport="phone", reduced=False, scheme="light", init_script=None):
    phone = viewport == "phone"
    context = browser.new_context(
        viewport=PHONE if phone else DESKTOP,
        has_touch=phone,
        is_mobile=phone,
        reduced_motion="reduce" if reduced else "no-preference",
        color_scheme=scheme,
    )
    if init_script:
        context.add_init_script(init_script)
    context.set_default_timeout(10000)
    page = context.new_page()
    page.goto(
        url + "/app", wait_until="load", timeout=FIRST_LOAD_MS
    )  # the first load only: a loaded box needs more than the 4 s of an interaction
    page.wait_for_selector('[role="gridcell"][data-node]', timeout=FIRST_LOAD_MS)
    return context, page


def wait_until(fn, seconds=3.0):
    return poll_until(fn, seconds)


VISIBLE_VIEWS = """() => [...document.querySelectorAll('[data-view]')].filter((e) => {
  const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
  return !e.hidden && s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0;
}).map((e) => ({view: e.dataset.view, block: e.dataset.block || null, node: e.dataset.node || null}))"""


def views(page):
    return page.evaluate(VISIBLE_VIEWS)


def at_view(page, view, block=None, seconds=3.0):
    """Wait until the one visible `[data-view]` is `view` (and, for a block, `data-block` is `block`)."""

    def ok():
        v = views(page)
        return len(v) == 1 and v[0]["view"] == view and (block is None or v[0]["block"] == str(block))

    assert wait_until(ok, seconds), f"expected the view {view} {block or ''}, the page shows {views(page)}"


def sel(view):
    return f'[data-view="{view}"]'


def cells_of(page, view="block"):
    return page.eval_on_selector_all(
        f'{sel(view)} [role="gridcell"]',
        "els => els.map(e => ({cell: e.dataset.cell, node: e.dataset.node || null, text: e.innerText.replace(/\\s+/g, ' ').trim()}))",
    )


def rects(page, selector):
    return page.eval_on_selector_all(
        selector,
        "els => els.map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })",
    )


def same_rects(a, b, tol=0.6):
    return len(a) == len(b) and all(
        all(abs(p - q) <= tol for p, q in zip(x, y, strict=True)) for x, y in zip(a, b, strict=True)
    )


def day_of(page):
    return json.loads(page.eval_on_selector("#day", "e => e.textContent"))


def node_state(page, node_id):
    return next(n for n in day_of(page)["nodes"] if n["node_id"] == node_id)


VISIBLE_DIALOGS = """() => [...document.querySelectorAll('[role="dialog"]')].filter((e) => {
  const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
  return !e.hidden && s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0
    && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth;
}).length"""


def dialogs(page):
    return page.evaluate(VISIBLE_DIALOGS)


def tap(page, locator, phone=True):
    locator.tap() if phone else locator.click()


BLOCK_CENTRES = {"2-2", "2-5", "2-8", "5-2", "5-5", "5-8", "8-2", "8-5", "8-8"}


def has_a_3x3(page, node_id):
    """A Goal has a 3x3 to travel to on the grid shown when the grid has a block centred on it (decision 0013)."""
    cells = page.eval_on_selector_all(
        f'[role="gridcell"][data-node="{node_id}"]', "els => els.map(e => e.dataset.cell)"
    )
    return any(c in BLOCK_CENTRES for c in cells)


def open_panel(page, selector, phone=True):
    """The panel of the square matching `selector`, as decision 0013 has a person reach it: a Goal with a 3x3 travels there and its panel opens
    from inside it; a Goal without one, and every other node, opens its panel from a plain tap."""
    from support_panel_and_notice_pages import open_panel_of  # built on this module, so imported when it is called

    return open_panel_of(page, selector, phone)


def plain_open_panel(page, selector, phone=True):
    """Tap the square matching `selector` (the first one), wait for its panel and for the sheet to come to rest."""
    sq = page.locator(selector)
    assert sq.count() >= 1, selector
    if dialogs(page) == 1:  # a card stays open after a Done: a person closes it (Esc) before pressing another square
        page.keyboard.press("Escape")
        assert wait_until(lambda: dialogs(page) == 0), "the open card did not close"
    tap(page, sq.first, phone)
    assert wait_until(lambda: dialogs(page) == 1), f"no panel opened for {selector}"
    poll_settled(  # the sheet has stopped moving
        lambda: page.evaluate(
            "(() => { const d = document.querySelector('[role=dialog]'); const t = getComputedStyle(d).transform;"
            " const r = d.getBoundingClientRect(); return (t && t !== 'none' ? new DOMMatrix(t).m42 : 0) + r.left; })()"
        ),
        hold=0.2, seconds=4, same=lambda a, b: abs(a - b) < 0.05,
    )  # fmt: skip
    return page.locator('[role="dialog"]')


def panel_buttons(page):
    return page.eval_on_selector_all(
        '[role="dialog"] button:not(.x)', "els => els.map(e => e.textContent.replace(/\\s+/g, ' ').trim())"
    )


def reveal(page, key):
    """A key that stands behind the card's `More` is reached as a person reaches it: press `More` first (it reads `Fewer` once open)."""
    if key.count() and key.first.is_visible():
        return
    more = page.locator('[role="dialog"] [data-more]')
    if more.count() and more.first.get_attribute("aria-expanded") == "false":
        more.first.tap() if page.context.browser and page.viewport_size["width"] < 700 else more.first.click()
        assert wait_until(lambda: key.first.is_visible()), "the key is still hidden after More"


# The words the card gives the keys that stood on the old sheet (the owner's table): a test that names the old word presses the same key.
CARD_WORDS = {
    "What comes next": "Add what comes after this",
    "Details": "Change the words or the date",
    "Why": "Why it matters",
    "History": "What was done",
    "Move": "Move to another place",
    "Retire": "Take it out of its place",
    "Archive": "Put it away",
}


def choose(page, word, phone=True):
    word = CARD_WORDS.get(word, word)
    btn = page.locator('[role="dialog"] button').filter(has_text=re.compile(rf"^\s*{re.escape(word)}\s*$"))
    assert btn.count() == 1, (word, panel_buttons(page))
    reveal(page, btn)
    tap(page, btn.first, phone)


def close_panel(page):
    page.keyboard.press("Escape")
    assert wait_until(lambda: dialogs(page) == 0)


class Finger:
    """A finger on the touch screen, through the browser's own input protocol."""

    def __init__(self, context, page):
        self.cdp = context.new_cdp_session(page)

    def send(self, kind, x=None, y=None):
        pts = [] if kind == "touchEnd" else [{"x": x, "y": y}]
        self.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": pts})

    def swipe(self, x0, y0, dx, dy, steps=8, gap=0.012):
        self.send("touchStart", x0, y0)
        for i in range(1, steps + 1):
            self.send("touchMove", x0 + dx * i / steps, y0 + dy * i / steps)
            time.sleep(gap)
        self.send("touchEnd")


def centre_of(page, selector):
    r = page.eval_on_selector(
        selector, "e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; }"
    )
    return r[0] + r[2] / 2, r[1] + r[3] / 2, r[2], r[3]


# Records, from before the click on, one sample per animation frame of: the relief height `--h` of every element that carries
# the node (the lowest of them, whatever view it is in), and the visible block view's width and effective opacity.
PRESS_RECORDER = """
(() => {
  window.__rec = {t0: null, frames: []};
  const id = () => window.__recId;
  document.addEventListener('pointerdown', () => { if (window.__rec.t0 === null && window.__armed) window.__rec.t0 = performance.now(); }, true);
  const opacityOf = (el) => { let o = 1; for (let e = el; e && e.nodeType === 1; e = e.parentElement) o *= parseFloat(getComputedStyle(e).opacity); return o; };
  const tick = () => {
    if (window.__armed) {
      const hs = [...document.querySelectorAll('[data-node="' + id() + '"]')]
        .map((e) => parseFloat(getComputedStyle(e).getPropertyValue('--h')))
        .filter((v) => !Number.isNaN(v));
      const v = [...document.querySelectorAll('[data-view="block"]')].find((e) => {
        const s = getComputedStyle(e); const r = e.getBoundingClientRect();
        return !e.hidden && s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0;
      });
      const r = v ? v.getBoundingClientRect() : null;
      window.__rec.frames.push({t: performance.now(), h: hs.length ? Math.min(...hs) : null, w: r ? r.width : null, o: v ? opacityOf(v) : null});
    }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
})();
"""


def arm_recorder(page, node_id):
    page.evaluate(
        f"window.__recId = {json.dumps(node_id)}; window.__armed = true; window.__rec.t0 = null; window.__rec.frames = [];"
    )


def read_recorder(page):
    rec = page.evaluate("window.__rec")
    t0 = rec["t0"]
    assert t0 is not None, "no pointerdown was recorded after the recorder was armed"
    return [{"t": f["t"] - t0, "h": f["h"], "w": f["w"], "o": f["o"]} for f in rec["frames"] if f["t"] >= t0 - 1]


def height_of(page, selector):
    return page.eval_on_selector(selector, "e => parseFloat(getComputedStyle(e).getPropertyValue('--h'))")
