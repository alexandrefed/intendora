# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Slice 10b2: he places, moves and retires things on the grid, with `Add here` on an empty position (Story 9.2, the screens of its criteria).
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_place_move_page.py

The step's check: "browser test: Add here on an empty position creates a node with its reason; a move repaints two squares".
The server side (create_node, move_position, swap_positions, retire_link, archive_node, place_waiting, set_live) is step 10b1 and is on main; this file
pins what a browser sees and what the page sends. Every refusal is checked in the stored state (counts, positions, `ended_at`, `archived_at`), because a refused
save is not a save, and each sits beside the allowed twin that proves the screen does not refuse everything.

Words pinned verbatim (Story 9.2 and EXPERIENCE.md): `Add here`, `Empty position`, `How does this help [goal]?`, `Some of these belong under a new middle Goal.`,
`This position is already used under this Goal. Choose another position.`, `That makes 4 live goals. Keep it, or park one?`,
`Waiting for a position`, `Recorded.` and `Undo` (the existing notice). `Something still supports this node. Move or archive that first.` is the server's own sentence.

DOM contract (every item marked "derived" is the tester's: no source gives the hook or the word; the builder may ask to change it, never the test):
  * The grid is the 7b grid (support_grid_pages): block 1 is centred on g-meals with positions 1 to 3 used (the eight positions run clockwise from the top left:
    1 top left, 2 top, 3 top right, 4 right, 5 bottom right, 6 bottom, 7 bottom left, 8 left, which is the demo's own data), block 2 on g-pantry with
    position 1 used, block 5 on g-kitchen whose eight positions are full and under which h-plan-week waits. Three related Goals are live and g-guests is parked.
  * An empty position in a block is a `[role=gridcell][data-cell]` with no `data-node`, accessible name `Empty square` (as main and slice 6c have it), at least 44 px tall, whose own words
    are `Add here` (the mock-up's tile). A filled square never says `Add here`.
  * Tapping it opens the panel `[role=dialog]` with the title `Empty position` and the key `Add here` (at least 44 px). That key shows, in the same dialog:
    the type choices (radio or button or a select named `Type`) for Step, Habit, Quest, Milestone and Goal, a field named `Title`, a field named
    `How does this help [the block's Goal]?` and the key `Add`. A type with required fields shows them (a Milestone shows a field whose name holds `test of done`). (derived)
  * `Add` sends ONE `create_node` with `parent_id`, `position` (the tapped cell's), `reason`, `title`, `type`; no `later_idea`. The dialog closes, the cell holds the node.
  * A Goal whose eight positions are full has no empty position, so its panel (derived) offers `Add here` itself, with the same form and no position; a Goal with
    free positions does not (its empty squares do). The ninth is refused in the dialog with the sentence and three keys whose names hold `group`, `off the grid` and
    `swap` (words of the story, derived), the node and its link are not made, and the keys act as the story says.
  * A placed node's panel has the rows `Move`, `Retire` and `Archive` (derived). `Move` closes the panel; the next tap on an empty square of the same block is the
    destination and sends ONE `move_position` (`node_id`, `parent_id` = the block's Goal, `position`). The tap on a used square opens the panel with the refusal
    sentence and a key `Swap`; nothing moves until `Swap` is tapped (derived).
  * `Retire` sends `retire_link` for the node under this block's Goal; `Archive` sends `archive_node`; each leaves the notice `Recorded.` with `Undo`, which reverses it.
  * A move repaints exactly the two squares: the block's root element and every other cell keep their DOM identity.
  * A parked Goal's panel offers `Make live` (derived). When that passes the limit the one sentence `That makes 4 live goals. Keep it, or park one?` appears with the keys
    `Keep it` and `Park one` (derived); `Park one` lists the live related Goals as keys named by their titles.
  * A parent whose position freed while a node waits offers it in its panel as a key named `Place <title> here` (derived); tapping it sends `place_waiting`.
  * The later-ideas seam: `Place it now` (the tile of L.1) opens the same dialog, `Title` already holding the idea's words, with `Which goal does this serve?` as the choice of
    live related Goal, a key named by that Goal; then `How does this help [goal]?` and `Add`. The tile alone writes nothing. `Add` sends `create_node` with `later_idea` = the idea's key. (derived)
    That seam needs the later-ideas page (branch later-park-page): until it is merged this one fails for the missing tile.
"""

import re
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest
from support_grid_pages import (
    PHONE,
    browser_only,
    chromium,
    demo_grid,
    dialogs,
    edit_grid,
    get_day,
    open_panel,
    panel_buttons,
    post,
    wait_until,
)
from support_polling import poll_until
from test_move_between_blocks import goal_block, open_details

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
from support_keepv2 import TITLES as SETUP_TITLES  # noqa: E402
from support_keepv2 import seeded  # noqa: E402
from support_place_move_retire import (  # noqa: E402
    NINTH,
    USED,
    link_count,
    live_link,
    node_count,
    node_props,
    positions,
    set_live_limit,
    supports,
)
from support_setup_app import body, draft, eventually, pages, save, service  # noqa: E402, F401
from test_setup_sitting_b_app import open_part  # noqa: E402

pytestmark = browser_only

LIVE_SENTENCE = "That makes 4 live goals. Keep it, or park one?"
STILL_SUPPORTS = "Something still supports this node. Move or archive that first."
CLOCKWISE = {
    1: (0, 0),
    2: (0, 1),
    3: (0, 2),
    4: (1, 2),
    5: (2, 2),
    6: (2, 1),
    7: (2, 0),
    8: (1, 0),
}  # (row, column) from the block's top left
TITLES = {n["id"]: n["title"] for n in demo_grid()["nodes"]}
BLOCK_ORIGIN = {1: (1, 1), 2: (1, 4), 5: (4, 4)}  # the block's first row and column on the 9x9


def cell_of(block, position):
    r0, c0 = BLOCK_ORIGIN[block]
    dr, dc = CLOCKWISE[position]
    return f"{r0 + dr}-{c0 + dc}"


@pytest.fixture
def browser():  # one browser for each test: the later-ideas seam test starts its own, and two at once cannot share a thread
    with chromium() as b:
        yield b


# ------------------------------------------------------------------ the service with its store in hand
@contextmanager
def served(tmp_path, live_limit=None, before=None):
    """The 7b grid on a running service; yields (url, store). `before(url, store)` runs once the service is up and before any page opens."""
    import socket
    import threading
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from conftest import mod

    uvicorn = pytest.importorskip("uvicorn")
    zone = ZoneInfo("Europe/Lisbon")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, edit_grid(demo_grid()), now=datetime(2026, 11, 30, 9, 0, tzinfo=zone))
    rows = store.query(
        "MATCH (:Node {id:'h-plan-week'})-[r:SUPPORTS]->(:Node {id:'g-kitchen'}) SET r.waiting = true RETURN count(r) AS n"
    )
    assert rows[0]["n"] == 1
    if live_limit is not None:
        set_live_limit(store, live_limit)
    clock = datetime(2026, 12, 7, 10, 0, tzinfo=zone)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: clock)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    try:
        if before:
            before(url, store)
        yield url, store
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


def api(url, operation, body):
    """A write as the person, through the page's own door (the Origin header)."""
    out = post(url, operation, {**body, "idempotency_key": uuid.uuid4().hex}, {"Origin": url})
    assert out["ok"] is True, out
    return out


class Sent:
    """Every write the page sends, from before its first load."""

    def __init__(self, page):
        self.items = []
        page.on(
            "request",
            lambda r: (
                self.items.append((r.url.rsplit("/", 1)[-1], r.post_data_json))
                if r.method == "POST" and "/api/ops/" in r.url and r.post_data
                else None
            ),
        )

    def of(self, operation):
        return [body for name, body in self.items if name == operation]


@contextmanager
def session(browser, tmp_path, **options):
    with served(tmp_path, **options) as (url, store):
        context = browser.new_context(
            viewport=PHONE, has_touch=True, is_mobile=True, reduced_motion="no-preference", color_scheme="light"
        )
        context.set_default_timeout(4000)
        page = context.new_page()
        sent = Sent(page)
        page.goto(url + "/app", wait_until="load")
        page.wait_for_selector('[role="gridcell"][data-node]')
        try:
            yield page, store, url, sent
        finally:
            context.close()


# ------------------------------------------------------------------ small helpers on the screen
def dlg(page):
    return page.locator('[role="dialog"]')


def block_cell(page, cell):
    return page.locator(f'[data-view="block"] [data-cell="{cell}"]')


def open_block(page, goal_id, block):
    goal_block(page, goal_id)
    assert wait_until(lambda: page.locator(f'[data-view="block"][data-block="{block}"]').is_visible())


def tap(locator):
    locator.tap()


def key(page, name):
    return dlg(page).get_by_role("button", name=name, exact=True)


def pick_type(page, word):
    d = dlg(page)
    for role in ("radio", "button"):
        found = d.get_by_role(role, name=word, exact=True)
        if found.count() == 1:
            found.tap()
            return
    d.get_by_label(re.compile(r"^Type$")).select_option(label=word)


def title_field(page):
    return dlg(page).get_by_label(re.compile(r"^Title$"))


def reason_field(page, goal_title):
    return dlg(page).get_by_label(re.compile(rf"^How does this help {re.escape(goal_title)}\?$"))


def add_here_form(page, cell):
    """Tap the empty square, then `Add here`: the form is open."""
    open_panel(page, f'[data-view="block"] [data-cell="{cell}"]')
    assert "Add here" in panel_buttons(page), panel_buttons(page)
    tap(key(page, "Add here"))
    assert wait_until(lambda: title_field(page).count() == 1), "Add here did not open a form with a Title"


def cells_state(page):
    return page.evaluate(
        """() => [...document.querySelectorAll('[data-view="block"] [role="gridcell"]')]
          .filter((e) => e.getBoundingClientRect().width > 0)
          .map((e) => ({cell: e.dataset.cell, node: e.dataset.node || null, name: e.getAttribute('aria-label') || '',
                        text: e.innerText.replace(/\\s+/g, ' ').trim(), h: e.getBoundingClientRect().height}))"""
    )


def overflow(page):
    return page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")


def height(locator):
    return locator.bounding_box()["height"]


def day_cells(url, node_id):
    return {c["cell"] for c in get_day(url)["cells"] if c.get("node_id") == node_id}


def node_by_title(store, title):
    rows = store.query("MATCH (n:Node {title:$t}) RETURN n.id AS id", {"t": title})
    return [r["id"] for r in rows]


def totals(store):
    return node_count(store), link_count(store)


def notice_undo(page):
    return page.locator("#notice").get_by_role("button", name="Undo")


MARK = """() => {
  const root = [...document.querySelectorAll('[data-view="block"]')].find((e) => e.getBoundingClientRect().width > 0);
  root.__m = 'root';
  for (const c of root.querySelectorAll('[role="gridcell"]')) c.__m = 'c:' + c.dataset.cell;
  return root.querySelectorAll('[role="gridcell"]').length;
}"""
READ_MARKS = """() => {
  const root = [...document.querySelectorAll('[data-view="block"]')].find((e) => e.getBoundingClientRect().width > 0);
  return {root: root.__m === 'root', cells: [...root.querySelectorAll('[role="gridcell"]')].map((c) => (
    {cell: c.dataset.cell, kept: c.__m === 'c:' + c.dataset.cell, node: c.dataset.node || null}))};
}"""


# ================================================================ 1. an empty position offers Add here
def test_an_empty_position_says_add_here_and_a_filled_square_never_does(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        open_block(page, "g-meals", 1)
        cells = {c["cell"]: c for c in cells_state(page)}
        assert len(cells) == 9
        used = {cell_of(1, p) for p in (1, 2, 3)} | {"2-2"}
        for cell, c in cells.items():
            if cell in used:  # must-allow: a filled square is a square, not an invitation
                assert c["node"] and "Add here" not in c["text"] and c["name"] != "Empty square", c
            else:
                assert c["node"] is None and c["name"] == "Empty square", c
                assert "Add here" in c["text"], c
                assert c["h"] >= 44, f"the empty square at {cell} is {c['h']} px tall"
        assert overflow(page) <= 1


def test_the_panel_of_an_empty_position_offers_add_here_and_a_placed_node_does_not(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        open_block(page, "g-meals", 1)
        open_panel(page, f'[data-view="block"] [data-cell="{cell_of(1, 5)}"]')
        assert "Empty position" in dlg(page).inner_text()
        assert panel_buttons(page).count("Add here") == 1, panel_buttons(page)
        assert height(key(page, "Add here")) >= 44
        assert "Move" not in panel_buttons(page) and "Retire" not in panel_buttons(page), (
            "an empty position has nothing to move"
        )
        page.keyboard.press("Escape")
        assert wait_until(lambda: dialogs(page) == 0)
        open_panel(page, '[data-view="block"] [data-node="h-prep"]')
        names = panel_buttons(page)
        assert "Add here" not in names and {"Move", "Retire", "Archive"} <= set(names), names


def test_a_goal_with_free_positions_offers_its_empty_squares_not_add_here_in_its_own_panel(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        open_panel(page, '[data-view="overview"] [data-node="g-meals"]')
        assert "Add here" not in panel_buttons(page), panel_buttons(page)


# ================================================================ 2. what Add here asks, and what it makes
def test_add_here_asks_the_type_the_title_and_how_it_helps_with_44_px_keys_and_no_sideways_overflow(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        open_block(page, "g-meals", 1)
        add_here_form(page, cell_of(1, 5))
        d = dlg(page)
        for word in ("Step", "Habit", "Quest", "Milestone", "Goal"):
            pick_type(page, word)  # each of the five is a choice
        pick_type(page, "Step")
        assert title_field(page).count() == 1
        assert reason_field(page, TITLES["g-meals"]).count() == 1, (
            "the field is named `How does this help Cooking suppers?`"
        )
        assert "test of done" not in d.inner_text().lower(), "a Step asks for no test of done"
        pick_type(page, "Milestone")  # must-allow beside the Step: a type with required fields shows them
        assert wait_until(lambda: d.get_by_label(re.compile("test of done", re.I)).count() >= 1), d.inner_text()
        pick_type(page, "Step")
        assert wait_until(lambda: d.get_by_label(re.compile("test of done", re.I)).count() == 0)
        assert height(key(page, "Add")) >= 44
        assert overflow(page) <= 1
        assert not sent.of("create_node"), "asking writes nothing"


def test_add_here_creates_the_node_and_its_link_with_the_persons_reason_on_the_tapped_position(browser, tmp_path):
    reason = "It gives me one more supper to count on."
    with session(browser, tmp_path) as (page, store, url, sent):
        open_block(page, "g-meals", 1)
        cell = cell_of(1, 5)
        before = totals(store)
        add_here_form(page, cell)
        pick_type(page, "Step")
        title_field(page).fill("Roast a chicken")
        reason_field(page, TITLES["g-meals"]).fill(reason)
        tap(key(page, "Add"))
        assert wait_until(lambda: node_by_title(store, "Roast a chicken")), "no node was made"
        (node_id,) = node_by_title(store, "Roast a chicken")
        link = live_link(store, node_id, "g-meals")
        assert link["reason"] == reason and link["reason_source"] == "person", link
        assert link["position"] == 5 and not link.get("waiting"), link
        assert totals(store) == (before[0] + 1, before[1] + 1)
        (call,) = sent.of("create_node")
        assert (
            call["parent_id"] == "g-meals"
            and call["position"] == 5
            and call["reason"] == reason
            and call["type"] == "Step"
        ), call
        assert "later_idea" not in call, "an ordinary add names no idea set aside"
        assert wait_until(lambda: dialogs(page) == 0)
        assert wait_until(lambda: block_cell(page, cell).get_attribute("data-node") == node_id)
        assert "Roast a chicken" in block_cell(page, cell).inner_text()
        assert cell in day_cells(url, node_id)


def test_a_blank_reason_is_not_a_save_and_the_words_typed_stay_until_the_reason_is_given(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        open_block(page, "g-meals", 1)
        before = totals(store)
        add_here_form(page, cell_of(1, 5))
        pick_type(page, "Step")
        title_field(page).fill("Roast a chicken")
        reason_field(page, TITLES["g-meals"]).fill("   ")
        tap(key(page, "Add"))
        # the window is the test's subject: nothing may happen in it (a blank reason makes nothing)
        poll_until(lambda: totals(store) != before or node_by_title(store, "Roast a chicken"), 0.7)
        assert totals(store) == before and not node_by_title(store, "Roast a chicken"), "a blank reason made something"
        assert dialogs(page) == 1 and title_field(page).input_value() == "Roast a chicken", "the typed words were lost"
        reason_field(page, TITLES["g-meals"]).fill(
            "It is a supper I can repeat."
        )  # must-allow: the same form with a reason
        tap(key(page, "Add"))
        assert wait_until(lambda: len(node_by_title(store, "Roast a chicken")) == 1)
        assert totals(store) == (before[0] + 1, before[1] + 1)


def test_a_position_taken_meanwhile_is_refused_in_the_panel_with_the_words_and_nothing_is_made(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        open_block(page, "g-meals", 1)
        add_here_form(page, cell_of(1, 5))
        api(
            url,
            "create_node",
            {
                "type": "Step",
                "title": "Beat me to it",
                "parent_id": "g-meals",
                "position": 5,
                "reason": "Someone else.",
            },
        )
        before = totals(store)
        pick_type(page, "Step")
        title_field(page).fill("Roast a chicken")
        reason_field(page, TITLES["g-meals"]).fill("It is a supper.")
        tap(key(page, "Add"))
        assert wait_until(lambda: USED in dlg(page).inner_text()), dlg(page).inner_text()
        assert totals(store) == before and not node_by_title(store, "Roast a chicken")
        assert positions(store, "g-meals")[node_by_title(store, "Beat me to it")[0]] == 5
        assert title_field(page).input_value() == "Roast a chicken"


# ================================================================ 3. the ninth, the eight full positions
def test_a_ninth_node_under_a_full_goal_is_refused_with_the_words_and_three_choices_and_nothing_is_made(
    browser, tmp_path
):
    with session(browser, tmp_path) as (page, store, url, sent):
        before = totals(store)
        open_panel(page, '[data-view="overview"] [data-cell="5-5"]')  # g-kitchen: eight positions, all used
        assert "Add here" in panel_buttons(page), panel_buttons(page)
        tap(key(page, "Add here"))
        assert wait_until(lambda: title_field(page).count() == 1)
        pick_type(page, "Step")
        title_field(page).fill("A ninth thing")
        reason_field(page, TITLES["g-kitchen"]).fill("It helps the kitchen.")
        tap(key(page, "Add"))
        assert wait_until(lambda: NINTH in dlg(page).inner_text()), dlg(page).inner_text()
        names = panel_buttons(page)
        for word in ("group", "off the grid", "swap"):
            assert sum(word in n.lower() for n in names) == 1, (word, names)
        assert totals(store) == before and not node_by_title(store, "A ninth thing"), (
            "a refused ninth must leave no node behind"
        )
        assert len(positions(store, "g-kitchen")) == 8
        (asked,) = sent.of(
            "create_node"
        )  # the page does not count positions: it asks the server, which refuses and says the three choices
        assert "position" not in asked and "waiting" not in asked and "swap" not in asked, asked


def test_the_ninth_may_be_kept_off_the_grid_it_waits_and_is_listed_under_waiting_for_a_position(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        open_panel(page, '[data-view="overview"] [data-cell="5-5"]')
        tap(key(page, "Add here"))
        assert wait_until(lambda: title_field(page).count() == 1)
        pick_type(page, "Step")
        title_field(page).fill("A ninth thing")
        reason_field(page, TITLES["g-kitchen"]).fill("It helps the kitchen.")
        tap(key(page, "Add"))
        assert wait_until(lambda: NINTH in dlg(page).inner_text())
        before = totals(store)
        off = [n for n in panel_buttons(page) if "off the grid" in n.lower()]
        assert len(off) == 1
        tap(key(page, off[0]))
        assert wait_until(lambda: node_by_title(store, "A ninth thing"))
        waits = [c for c in sent.of("create_node") if c.get("waiting") is True]
        assert len(waits) == 1 and "position" not in waits[0] and "swap" not in waits[0], sent.of("create_node")
        assert not sent.of("link") and not sent.of("retire_link") and not sent.of("place_waiting"), (
            "off the grid is one create_node"
        )
        (node_id,) = node_by_title(store, "A ninth thing")
        link = live_link(store, node_id, "g-kitchen")
        assert link["waiting"] is True and link.get("position") is None and link["reason"] == "It helps the kitchen.", (
            link
        )
        assert totals(store) == (before[0] + 1, before[1] + 1)
        assert len(positions(store, "g-kitchen")) == 8, "a waiting node never counts toward the eight"
        assert wait_until(lambda: dialogs(page) == 0)
        view = open_details(page, '[data-view="overview"] [data-cell="5-5"]')
        listed = view.inner_text().split("Waiting for a position", 1)[1]
        assert "A ninth thing" in listed and TITLES["h-plan-week"] in listed, listed


def test_the_ninth_may_swap_with_one_placed_in_one_create_node_with_position_and_swap(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        open_panel(page, '[data-view="overview"] [data-cell="5-5"]')
        tap(key(page, "Add here"))
        assert wait_until(lambda: title_field(page).count() == 1)
        pick_type(page, "Step")
        title_field(page).fill("A ninth thing")
        reason_field(page, TITLES["g-kitchen"]).fill("It helps the kitchen.")
        tap(key(page, "Add"))
        assert wait_until(lambda: NINTH in dlg(page).inner_text())
        before_link = live_link(store, "s-x7", "g-kitchen")
        before = totals(store)
        swap = [n for n in panel_buttons(page) if "swap" in n.lower()]
        assert len(swap) == 1
        tap(key(page, swap[0]))  # it lists the placed nodes, each a key named by its title
        pick = dlg(page).get_by_role("button", name="Wipe down the counters", exact=True)  # s-x7, added by the 7b grid
        assert wait_until(lambda: pick.count() == 1), panel_buttons(page)
        assert totals(store) == before, "choosing the kind of answer writes nothing"
        tap(pick)
        assert wait_until(lambda: node_by_title(store, "A ninth thing"))
        (node_id,) = node_by_title(store, "A ninth thing")
        assert live_link(store, node_id, "g-kitchen")["position"] == 7
        waiting = live_link(store, "s-x7", "g-kitchen")
        assert waiting["waiting"] is True and waiting.get("position") is None, waiting
        assert (waiting["id"], waiting["reason"], waiting["reason_source"]) == (
            before_link["id"],
            before_link["reason"],
            before_link["reason_source"],
        )
        assert len(positions(store, "g-kitchen")) == 8 and node_props(store, "s-x7").get("archived_at") is None
        swaps = [c for c in sent.of("create_node") if c.get("swap") is True]
        assert len(swaps) == 1 and swaps[0]["position"] == 7 and "waiting" not in swaps[0], sent.of("create_node")
        assert not sent.of("link") and not sent.of("retire_link") and not sent.of("place_waiting"), (
            "a swap is one create_node"
        )


# ================================================================ 4. a freed position offers the waiting node
def free_seven(url, store):
    api(url, "retire_link", {"link_id": live_link(store, "s-x7", "g-kitchen")["id"]})


def test_a_parent_with_no_free_position_does_not_offer_the_waiting_node(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        open_panel(page, '[data-view="overview"] [data-cell="5-5"]')
        assert not [n for n in panel_buttons(page) if n.startswith("Place ")], panel_buttons(page)


def test_a_freed_position_is_offered_to_the_waiting_node_and_placing_it_takes_that_position(browser, tmp_path):
    waiting = TITLES["h-plan-week"]
    with served(tmp_path, before=free_seven) as (url, store):  # noqa: SIM117
        with browser.new_context(viewport=PHONE, has_touch=True, is_mobile=True) as context:
            context.set_default_timeout(4000)
            page = context.new_page()
            sent = Sent(page)
            page.goto(url + "/app", wait_until="load")
            page.wait_for_selector('[role="gridcell"][data-node]')
            open_panel(page, '[data-view="overview"] [data-cell="5-5"]')
            offered = [n for n in panel_buttons(page) if n.startswith("Place ") and waiting in n]
            assert len(offered) == 1, panel_buttons(page)
            before = totals(store)
            tap(key(page, offered[0]))
            assert wait_until(lambda: not live_link(store, "h-plan-week", "g-kitchen").get("waiting"))
            link = live_link(store, "h-plan-week", "g-kitchen")
            assert link["position"] == 7, link
            assert totals(store) == before, "placing a waiting node makes nothing new"
            (call,) = sent.of("place_waiting")
            assert call["node_id"] == "h-plan-week" and call["parent_id"] == "g-kitchen" and call["position"] == 7, call
            assert wait_until(lambda: "6-4" in day_cells(url, "h-plan-week"))


# ================================================================ 5. a move repaints two squares
def test_a_move_to_a_free_position_repaints_exactly_two_squares_and_the_board_is_not_replaced(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        open_block(page, "g-pantry", 2)
        old, new = cell_of(2, 1), cell_of(2, 7)
        assert (
            block_cell(page, old).get_attribute("data-node") == "s-clean-out"
            and block_cell(page, new).get_attribute("data-node") is None
        )
        assert page.evaluate(MARK) == 9
        open_panel(page, '[data-view="block"] [data-node="s-clean-out"]')
        assert "Move" in panel_buttons(page)
        tap(key(page, "Move"))
        assert wait_until(lambda: dialogs(page) == 0), "Move closes the panel so a position can be chosen"
        tap(block_cell(page, new))
        assert wait_until(lambda: live_link(store, "s-clean-out", "g-pantry")["position"] == 7)
        (call,) = sent.of("move_position")
        assert call["node_id"] == "s-clean-out" and call["parent_id"] == "g-pantry" and call["position"] == 7, call
        assert wait_until(lambda: block_cell(page, new).get_attribute("data-node") == "s-clean-out")
        seen = page.evaluate(READ_MARKS)
        assert seen["root"], "the block was replaced, not repainted"
        by_cell = {c["cell"]: c for c in seen["cells"]}
        assert by_cell[old]["node"] is None and by_cell[new]["node"] == "s-clean-out"
        replaced = sorted(c["cell"] for c in seen["cells"] if not c["kept"])
        assert set(replaced) <= {old, new}, f"squares replaced beyond the two that changed: {replaced}"
        assert by_cell["2-5"]["node"] == "g-pantry"
        assert new in day_cells(url, "s-clean-out") and old not in day_cells(url, "s-clean-out")
        assert len(sent.of("move_position")) == 1 and not sent.of("swap_positions")


def test_a_move_to_a_used_position_is_refused_in_the_panel_and_swaps_only_when_the_person_chooses_swap(
    browser, tmp_path
):
    with session(browser, tmp_path) as (page, store, url, sent):
        open_block(page, "g-meals", 1)
        before = positions(store, "g-meals")
        assert before["h-prep"] == 3 and before["h-cook-supper"] == 2
        open_panel(page, '[data-view="block"] [data-node="h-prep"]')
        tap(key(page, "Move"))
        assert wait_until(lambda: dialogs(page) == 0)
        tap(block_cell(page, cell_of(1, 2)))  # the square of h-cook-supper
        assert wait_until(lambda: dialogs(page) == 1 and USED in dlg(page).inner_text()), (
            dialogs(page),
            dlg(page).inner_text(),
        )
        # the window is the test's subject: nothing may happen in it (nothing is swapped silently)
        poll_until(lambda: positions(store, "g-meals") != before, 0.5)
        assert positions(store, "g-meals") == before, "nothing is swapped silently"
        assert not sent.of("swap_positions")
        assert "Swap" in panel_buttons(page), panel_buttons(page)
        tap(key(page, "Swap"))  # must-allow: the person chooses it
        assert wait_until(lambda: positions(store, "g-meals")["h-prep"] == 2)
        after = positions(store, "g-meals")
        assert after["h-cook-supper"] == 3 and after["m-cook-three"] == 1
        (call,) = sent.of("swap_positions")
        assert {call["node_id"], call["other_id"]} == {"h-prep", "h-cook-supper"} and call["parent_id"] == "g-meals", (
            call
        )
        assert wait_until(lambda: block_cell(page, cell_of(1, 2)).get_attribute("data-node") == "h-prep")
        assert block_cell(page, cell_of(1, 3)).get_attribute("data-node") == "h-cook-supper"


# ================================================================ 6. retire and archive, each undone through the notice
def test_retiring_a_link_frees_the_position_keeps_the_link_and_the_notice_undoes_it(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        open_block(page, "g-meals", 1)
        before = totals(store)
        link_id = live_link(store, "h-prep", "g-meals")["id"]
        open_panel(page, '[data-view="block"] [data-node="h-prep"]')
        tap(key(page, "Retire"))
        assert wait_until(
            lambda: (
                [x for x in supports(store, "h-prep", "g-meals") if x["id"] == link_id][0].get("ended_at") is not None
            )
        )
        kept = [x for x in supports(store, "h-prep", "g-meals") if x["id"] == link_id][0]
        assert kept["position_was"] == 3 and kept.get("position") is None, kept
        assert totals(store) == before, "nothing is deleted"
        (call,) = sent.of("retire_link")
        assert call["link_id"] == link_id
        assert "h-prep" not in positions(store, "g-meals") and positions(store, "g-meals")["h-cook-supper"] == 2, (
            "the others stay where they are"
        )
        assert wait_until(lambda: block_cell(page, cell_of(1, 3)).get_attribute("data-node") is None)
        assert "Recorded." in page.locator("#notice").inner_text()
        tap(notice_undo(page))
        assert wait_until(lambda: positions(store, "g-meals").get("h-prep") == 3), positions(store, "g-meals")
        assert len([x for x in supports(store, "h-prep", "g-meals") if x.get("ended_at") is None]) == 1
        assert wait_until(lambda: block_cell(page, cell_of(1, 3)).get_attribute("data-node") == "h-prep")


def test_archiving_takes_the_node_off_the_grid_deletes_nothing_and_the_notice_undoes_it(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        open_block(page, "g-pantry", 2)
        before = totals(store)
        open_panel(page, '[data-view="block"] [data-node="s-clean-out"]')
        tap(key(page, "Archive"))
        assert wait_until(lambda: node_props(store, "s-clean-out").get("archived_at") is not None)
        assert totals(store) == before, "nothing is deleted"
        (call,) = sent.of("archive_node")
        assert call["node_id"] == "s-clean-out"
        assert wait_until(lambda: block_cell(page, cell_of(2, 1)).get_attribute("data-node") is None)
        assert "s-clean-out" not in {c["node_id"] for c in get_day(url)["cells"]}
        assert "Recorded." in page.locator("#notice").inner_text()
        tap(notice_undo(page))
        assert wait_until(lambda: node_props(store, "s-clean-out").get("archived_at") is None)
        assert wait_until(lambda: block_cell(page, cell_of(2, 1)).get_attribute("data-node") == "s-clean-out")
        assert positions(store, "g-pantry").get("s-clean-out") == 1


def test_a_node_something_still_supports_is_not_archived_and_the_refusal_is_in_the_panel(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        open_block(page, "g-meals", 1)
        before = totals(store)
        open_panel(page, '[data-view="block"] [data-node="m-cook-three"]')  # m-shop-list supports it
        tap(key(page, "Archive"))
        assert wait_until(lambda: STILL_SUPPORTS in dlg(page).inner_text()), dlg(page).inner_text()
        assert node_props(store, "m-cook-three").get("archived_at") is None and totals(store) == before
        assert block_cell(page, cell_of(1, 1)).get_attribute("data-node") == "m-cook-three"


# ================================================================ 7. the live limit
def make_live_guests(page):
    open_panel(page, '[data-view="overview"] [data-node="g-guests"]')
    assert "Make live" in panel_buttons(page), panel_buttons(page)
    tap(key(page, "Make live"))


def test_the_fourth_live_goal_is_said_once_and_keeping_it_is_an_answer(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        make_live_guests(page)
        assert wait_until(lambda: node_props(store, "g-guests").get("live") is True)
        assert wait_until(lambda: page.get_by_text(LIVE_SENTENCE).count() >= 1)
        assert page.get_by_text(LIVE_SENTENCE).count() == 1, "the sentence is said once"
        assert {"Keep it", "Park one"} <= set(panel_buttons(page)), panel_buttons(page)
        tap(key(page, "Keep it"))
        assert wait_until(lambda: page.get_by_text(LIVE_SENTENCE).count() == 0)
        assert node_props(store, "g-guests")["live"] is True, "keeping it parks nothing"
        assert all(node_props(store, g)["live"] is True for g in ("g-meals", "g-pantry", "g-health"))
        assert len(sent.of("set_live")) == 1


def test_the_fourth_live_goal_may_be_answered_by_parking_one_and_below_the_limit_nothing_is_said(browser, tmp_path):
    with session(browser, tmp_path) as (page, store, url, sent):
        make_live_guests(page)
        assert wait_until(lambda: page.get_by_text(LIVE_SENTENCE).count() == 1)
        tap(key(page, "Park one"))
        pick = dlg(page).get_by_role("button", name=TITLES["g-meals"], exact=True)
        assert wait_until(lambda: pick.count() == 1), panel_buttons(page)
        tap(pick)
        assert wait_until(lambda: node_props(store, "g-meals").get("live") is False)
        assert node_props(store, "g-guests")["live"] is True and node_props(store, "g-pantry")["live"] is True
    (tmp_path / "limit4").mkdir()
    with session(browser, tmp_path / "limit4", live_limit=4) as (
        page,
        store,
        url,
        sent,
    ):  # must-allow: room for a fourth
        make_live_guests(page)
        assert wait_until(lambda: node_props(store, "g-guests").get("live") is True)
        # the window is the test's subject: nothing may happen in it (nothing is said below the limit)
        poll_until(lambda: page.get_by_text(LIVE_SENTENCE).count() > 0 or "Keep it" in panel_buttons(page), 0.6)
        assert page.get_by_text(LIVE_SENTENCE).count() == 0 and "Keep it" not in panel_buttons(page), (
            "nothing is said below the limit"
        )


# ================================================================ 8. the later-ideas seam
def test_place_it_now_leads_to_the_same_add_here_form_and_the_node_made_removes_the_idea(service, pages):
    weld = "Learn to weld"
    no_answer = {"moved_most": None, "make_live": None, "park": None, "reason": None}

    def build(path):
        store, who = seeded(path, "start")
        save(store, body("4.9", no_answer))
        save(store, {"question": "L.0", "scope": "centre", "item": "1", "value": weld})
        return store, who

    url, store, _ = service(build)
    goal_title = SETUP_TITLES["new:4.1.1"]
    p = pages(url)
    open_part(p, "month-choice")
    p.expect(p.q("L.1")).to_be_visible()
    nodes_before = node_count(store)
    p.tap(p.button("Place it now", p.q("L.1")))
    form = p.page.locator('[role="dialog"]')
    p.expect(form).to_be_visible()
    assert form.get_by_label(re.compile(r"^Title$")).input_value() == weld, "the idea's own words open in the Title"
    assert node_count(store) == nodes_before and not p.writes("create_node"), "choosing the tile writes nothing"
    assert "Which goal does this serve?" in form.inner_text()
    form.get_by_role("button", name=goal_title, exact=True).tap()
    form.get_by_label(re.compile(rf"^How does this help {re.escape(goal_title)}\?$")).fill(
        "A thing the boat will need."
    )
    form.get_by_role("button", name="Add", exact=True).tap()
    assert eventually(lambda: p.writes("create_node")), "Add sent no create_node"
    (call,) = p.writes("create_node")
    assert call["later_idea"] == "centre|L.0|1" and call["title"] == weld and call["parent_id"] == "g-a", call
    assert eventually(lambda: node_by_title(store, weld))
    (node_id,) = node_by_title(store, weld)
    link = live_link(store, node_id, "g-a")
    assert link["reason"] == "A thing the boat will need." and link["reason_source"] == "person", link
    assert node_count(store) == nodes_before + 1
    assert eventually(lambda: draft(store, "centre|L.0|1") is None), "the idea is still set aside after it was placed"
