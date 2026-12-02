"""The group-middle screen, in a real browser (Story 7.6; FR-7; flow on the review page "Group under a middle goal"). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.

Run on the box:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_group_middle_screen.py
Each test runs at 390 (touch) and 1280 wide.

The page event: `document.dispatchEvent(new CustomEvent("intendora:group-middle", {detail: {parent_id}}))` (exactly this, no `bubbles`) opens the screen on `g-kitchen`, whose eight positions are full in the
7b/7c/7d grid (`support_grid_pages.edit_grid`): in position order Cooking suppers, Pantry in order, Eating well for good, Hosting friends, First dinner for four, Learn the basic knife cuts, Wipe down the counters,
Sharpen the knives. DOM contract read from the build (`static/features/group_middle.js`): `[data-screen="group-middle"]` inside the page's dialog; `input[type=checkbox][data-child=<id>]`, `[data-field="title"]`,
`[data-field="reason"]`, `button[data-action="group"|"cancel"]`; the hint text `Tick two or more.`; the refusal text in `#problem`, the notice in `#notice`.
Pinned: the list and its order; Group disabled until two or more are ticked and both fields are filled (the hint until two are ticked); Group sends ONE `group_under` and the grid repaints (the grouped children leave the
parent's block, the middle Goal appears in one of the positions they freed, the others stay); `Recorded. Undo` and Undo puts everything back; a refusal keeps the typed text and the ticks and shows the server's own words
(a real refusal: one ticked child's link was ended after the screen opened); Cancel and Escape close with nothing written. Waits poll the page with `page.evaluate`, never a bare sleep.
The centre block's squares go clockwise from the top left: position 1 at 4-4, 2 at 4-5, 3 at 4-6, 4 at 5-6, 5 at 6-6, 6 at 6-5, 7 at 6-4, 8 at 5-4 (derived from the demo grid).
"""

import json
import socket
import threading
import time
from contextlib import contextmanager

import pytest
from support_grid_pages import CLOCK, DESKTOP, LOADED_AT, PHONE, browser_only, chromium, demo_grid, edit_grid
from support_polling import poll_quiet

from conftest import mod

pytestmark = browser_only

PARENT = "g-kitchen"
ORDER = [
    ("g-meals", "Cooking suppers"),
    ("g-pantry", "Pantry in order"),
    ("g-health", "Eating well, for good"),
    ("g-guests", "Hosting friends"),
    ("m-dinner-party", "First dinner for four"),
    ("q-knife", "Learn the basic knife cuts"),
    ("s-x7", "Wipe down the counters"),
    ("s-x8", "Sharpen the knives"),
]
TICKED = ["g-meals", "g-pantry"]  # positions 1 and 2
NAME = "Suppers and the pantry"
WHY = "Both are about having food ready before I need it."
SCREEN = '[data-screen="group-middle"]'
CENTRE_BLOCK = [f"{r}-{c}" for r in (4, 5, 6) for c in (4, 5, 6)]
OPEN = "document.dispatchEvent(new CustomEvent('intendora:group-middle', {detail: {parent_id: %s}}))"


@contextmanager
def serve_with_store(tmp_path):
    """The 7b/7c/7d grid under uvicorn on a thread, and its store (so a test can read what was written, and end a link behind the page's back)."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, edit_grid(demo_grid()), now=LOADED_AT)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        thread.join(0.05)
    assert server.started, "the service did not start"
    try:
        yield url, store
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


def pause(page, ms=50):
    """The wait between two polls, spent inside the page."""
    page.evaluate("(ms) => new Promise((r) => setTimeout(r, ms))", ms)


def until(page, check, seconds=4.0):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        pause(page)
    return bool(check())


@pytest.fixture(params=["phone", "desktop"])
def scene(request, tmp_path):
    with serve_with_store(tmp_path) as (url, store), chromium() as browser:
        phone = request.param == "phone"
        context = browser.new_context(viewport=PHONE if phone else DESKTOP, has_touch=phone, is_mobile=phone)
        context.set_default_timeout(4000)
        page = context.new_page()
        page.posts = []
        page.answers = []
        page.in_flight = set()
        page.sent = 0
        page.on(
            "request",
            lambda r: (
                page.in_flight.add(r),
                setattr(page, "sent", page.sent + 1),
                page.posts.append((r.url.split("/api/ops/")[-1].split("?")[0], json.loads(r.post_data or "{}")))
                if r.method == "POST" and "/api/ops/" in r.url
                else None,
            ),
        )
        page.on("requestfinished", lambda r: page.in_flight.discard(r))
        page.on("requestfailed", lambda r: page.in_flight.discard(r))
        page.on(
            "response",
            lambda r: (
                page.answers.append((r.url.split("/api/ops/")[-1].split("?")[0], r))
                if r.request.method == "POST" and "/api/ops/" in r.url
                else None
            ),
        )
        page.goto(url + "/app", wait_until="load")
        page.wait_for_selector('[role="gridcell"][data-node]')
        settle_load(
            page
        )  # the page's load-time notes (AD-21) are answered before a test counts what the person's writes leave
        page.posts.clear()
        page.answers.clear()
        yield page, store, phone
        context.close()


def settle_load(page, quiet=0.7, limit=10.0):
    """Idle after load: nothing in flight and nothing new sent for `quiet` seconds."""
    idle = poll_quiet(
        lambda: page.sent, quiet=quiet, seconds=limit, busy=lambda: page.in_flight, each=lambda: page.evaluate("true")
    )
    assert idle, "the page never became idle after load"


def click(page, phone, locator):  # noqa: ARG001
    locator.tap() if phone else locator.click()


def open_screen(page, parent=PARENT):
    page.evaluate(OPEN % json.dumps(parent))
    assert until(page, lambda: page.locator(SCREEN).count() == 1), "the event did not open the group-middle screen"
    return page.locator(SCREEN)


def box(page, child):
    return page.locator(f'{SCREEN} input[type="checkbox"][data-child="{child}"]')


def tick(page, phone, child):
    click(page, phone, box(page, child))


def fill(page, name=NAME, why=WHY):
    page.locator(f'{SCREEN} [data-field="title"]').fill(name)
    page.locator(f'{SCREEN} [data-field="reason"]').fill(why)


def group_button(page):
    return page.locator(f'{SCREEN} button[data-action="group"]')


def hint_visible(page):
    return page.locator(SCREEN).get_by_text("Tick two or more.").is_visible()


def centre_cells(page):
    """`{cell: node id or None}` of the nine squares of the kitchen's block in the overview, with the accessible name (`aria-label`, `<title>, Goal, ...`) of each."""
    rows = page.eval_on_selector_all(
        '[data-view="overview"] [role="gridcell"]',
        "els => els.map(e => ({cell: e.dataset.cell, node: e.dataset.node || null, text: (e.getAttribute('aria-label') || '').trim()}))",
    )
    return {r["cell"]: (r["node"], r["text"]) for r in rows if r["cell"] in CENTRE_BLOCK}


def links_under(store):
    """`{child id: position}` of the live SUPPORTS links into the kitchen."""
    rows = store.query(
        "MATCH (c:Node)-[r:SUPPORTS]->(:Node {id: $p}) WHERE r.ended_at IS NULL AND r.position IS NOT NULL RETURN c.id AS id, r.position AS pos",
        {"p": PARENT},
    )
    return {r["id"]: r["pos"] for r in rows}


def written(store):
    """What the person's writes left: the events and the newest sequence number among them. The page's own `note_shown` (AD-21: a note of what it showed, sent after load) is not a write by the person."""
    return (
        store.query("MATCH (e:Event) WHERE e.op <> 'note_shown' RETURN count(e) AS n")[0]["n"],
        store.query("MATCH (e:Event) WHERE e.op <> 'note_shown' RETURN coalesce(max(e.seq), 0) AS seq")[0]["seq"],
    )


def dialog_count(page):
    return page.evaluate(
        """() => [...document.querySelectorAll('[role="dialog"]')].filter((e) => {
  const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
  return !e.hidden && s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0;
}).length"""
    )


def group_posts(page):
    return [b for op, b in page.posts if op == "group_under"]


def do_group(page, phone):
    open_screen(page)
    for child in TICKED:
        tick(page, phone, child)
    fill(page)
    click(page, phone, group_button(page))


# ---------------------------------------------------------------- the screen and its list
def test_the_event_opens_the_screen_listing_the_goals_positioned_children_in_position_order(scene):
    page, _, phone = scene
    assert page.locator(SCREEN).count() == 0  # the twin: nothing is open before the event
    open_screen(page)
    kids = page.eval_on_selector_all(
        f'{SCREEN} input[type="checkbox"]',
        "els => els.map(e => [e.dataset.child, e.closest('label').innerText.trim()])",
    )
    assert [tuple(k) for k in kids] == ORDER
    assert page.eval_on_selector_all(f'{SCREEN} input[type="checkbox"]', "els => els.every(e => !e.checked)")
    assert dialog_count(page) == 1
    # it closes with Escape (the twin of the opening)
    page.keyboard.press("Escape")
    assert until(page, lambda: dialog_count(page) == 0)


def test_group_waits_for_two_ticks_a_name_and_a_reason(scene):
    page, _, phone = scene
    open_screen(page)
    assert group_button(page).is_disabled() and hint_visible(page)
    tick(page, phone, "g-meals")
    fill(page)
    assert group_button(page).is_disabled() and hint_visible(page), "one tick is not enough, whatever is typed"
    tick(page, phone, "g-pantry")
    assert until(page, lambda: group_button(page).is_enabled()) and not hint_visible(page)
    page.locator(f'{SCREEN} [data-field="reason"]').fill("")
    assert until(page, lambda: group_button(page).is_disabled()), "no reason, no Group"
    page.locator(f'{SCREEN} [data-field="reason"]').fill(WHY)
    page.locator(f'{SCREEN} [data-field="title"]').fill("   ")
    assert until(page, lambda: group_button(page).is_disabled()), "a name of spaces is no name"
    page.locator(f'{SCREEN} [data-field="title"]').fill(NAME)
    assert until(page, lambda: group_button(page).is_enabled())
    tick(page, phone, "g-pantry")  # unticked again
    assert until(page, lambda: group_button(page).is_disabled()) and hint_visible(page)
    assert group_posts(page) == []


def test_group_can_be_reached_with_eight_rows_listed(scene):
    """The eight rows, the two fields and the hint must not push Group out of reach: scrolled to, it lies inside the viewport (390 wide as well as 1280)."""
    page, _, phone = scene
    open_screen(page)
    for child in TICKED:
        tick(page, phone, child)
    fill(page)
    group_button(page).scroll_into_view_if_needed()
    rect = group_button(page).bounding_box()
    height = page.evaluate("window.innerHeight")
    assert rect and rect["y"] >= 0 and rect["y"] + rect["height"] <= height, (rect, height)


# ---------------------------------------------------------------- Group, the repaint, the notice and Undo
def test_group_sends_one_write_and_the_grid_repaints(scene):
    page, store, phone = scene
    before_cells, before_links = centre_cells(page), links_under(store)
    assert [before_cells[c][0] for c in ("4-4", "4-5")] == TICKED and len(before_links) == 8
    do_group(page, phone)
    assert until(page, lambda: len(group_posts(page)) == 1)
    sent = group_posts(page)[0]
    assert sent["parent_id"] == PARENT and sorted(sent["child_ids"]) == sorted(TICKED)
    assert sent["title"] == NAME and sent["reason"] == WHY
    assert until(page, lambda: dialog_count(page) == 0), "the screen closes once it is recorded"
    assert [op for op, _ in page.posts].count("group_under") == 1
    after_links = links_under(store)  # the store: the grouped children left the kitchen, the middle Goal sits there
    assert not set(TICKED) & set(after_links)
    middle = next(i for i in after_links if i not in before_links)
    assert after_links[middle] in (1, 2) and len(after_links) == 7
    for child, position in before_links.items():
        if child not in TICKED:
            assert after_links[child] == position, "a goal that was not ticked did not move"
    painted = {"4-4": 1, "4-5": 2}
    assert until(page, lambda: any(centre_cells(page)[c][0] == middle for c in painted)), (
        "the middle Goal did not appear in a position the children freed"
    )
    cells = centre_cells(page)
    assert not [c for c, (node, _) in cells.items() if node in TICKED], cells
    assert cells[next(c for c in painted if cells[c][0] == middle)][1].startswith(
        f"{NAME},"
    )  # the square is named for the new Goal
    for cell, (node, _) in before_cells.items():
        if node not in TICKED and cell not in painted and node:
            assert cells[cell][0] == node, f"{cell} was not ticked and changed"


def test_the_notice_offers_undo_and_undo_puts_everything_back(scene):
    page, store, phone = scene
    before_cells, before_links, before_written = centre_cells(page), links_under(store), written(store)
    do_group(page, phone)
    undo = page.locator('#notice button[data-action="undo"]')
    assert until(page, lambda: undo.count() == 1), "no Undo in the notice"
    assert page.locator("#notice").inner_text().startswith("Recorded.")
    assert written(store)[0] > before_written[0]
    click(page, phone, undo)
    assert until(page, lambda: links_under(store) == before_links), links_under(store)
    assert until(page, lambda: centre_cells(page) == before_cells), "the grid did not come back as it was"
    assert until(page, lambda: page.locator('#notice button[data-action="undo"]').count() == 0)
    assert [op for op, _ in page.posts].count("reverse_event") == 1


# ---------------------------------------------------------------- a refusal, Cancel and Escape
def test_a_refusal_keeps_what_was_typed_and_shows_the_servers_words_and_the_twin_goes_through(scene):
    page, store, phone = scene
    open_screen(page)
    for child in ("g-meals", "g-health"):
        tick(page, phone, child)
    fill(page)
    # behind the page's back one ticked goal leaves the kitchen: the server refuses a child that is not under the parent
    store.query(
        "MATCH (:Node {id:'g-health'})-[r:SUPPORTS]->(:Node {id:$p}) SET r.ended_at = r.created_at RETURN count(r) AS n",
        {"p": PARENT},
    )
    events = written(store)
    click(page, phone, group_button(page))
    # the answer to the Group tap, by its operation: the page's own `note_shown` (AD-21) can be answered after it
    grouped = lambda: [a for a in page.answers if a[0] == "group_under"]  # noqa: E731
    assert until(page, lambda: len(grouped()) >= 1)
    op, response = grouped()[-1]
    assert op == "group_under" and response.status in (409, 422)
    words = response.json()["error"]["message"].strip()
    assert words
    assert until(page, lambda: page.locator("#problem").inner_text().strip() == words), page.locator(
        "#problem"
    ).inner_text()
    assert page.locator(SCREEN).count() == 1, "the screen stays after a refusal"
    assert page.locator(f'{SCREEN} [data-field="title"]').input_value() == NAME
    assert page.locator(f'{SCREEN} [data-field="reason"]').input_value() == WHY
    assert box(page, "g-meals").is_checked() and box(page, "g-health").is_checked()
    assert written(store) == events, "a refusal writes nothing"
    # the twin: untick the goal that left, tick another, and the same screen records it
    tick(page, phone, "g-health")
    tick(page, phone, "g-pantry")
    assert until(page, lambda: group_button(page).is_enabled())
    click(page, phone, group_button(page))
    assert until(page, lambda: page.locator(SCREEN).count() == 0), "the second try was not recorded"
    assert not {"g-meals", "g-pantry"} & set(links_under(store))


@pytest.mark.parametrize("how", ["cancel", "escape"])
def test_cancel_and_escape_close_the_screen_and_write_nothing(scene, how):
    page, store, phone = scene
    before_links, before_written = links_under(store), written(store)
    open_screen(page)
    for child in TICKED:
        tick(page, phone, child)
    fill(page)
    if how == "cancel":
        click(page, phone, page.locator(f'{SCREEN} button[data-action="cancel"]'))
    else:
        page.keyboard.press("Escape")
    assert until(page, lambda: page.locator(SCREEN).count() == 0 and dialog_count(page) == 0)
    assert group_posts(page) == [] and written(store) == before_written and links_under(store) == before_links
    open_screen(page)  # the twin: it opens again, empty
    assert not box(page, "g-meals").is_checked()
    assert page.locator(f'{SCREEN} [data-field="title"]').input_value() == ""
