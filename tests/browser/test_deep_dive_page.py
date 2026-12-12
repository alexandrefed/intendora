"""16c, the deep dive screen, in a real browser (Story 11.3; FR-44; decision 46: One material). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.

Run on the box:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_deep_dive_page.py     (each test at 390 touch and at 1280)
The server reads this screen needs (`read_graph`, a history read, the audits) are pinned in tests/service/test_deep_dive_reads.py: the page has no door to them today.

DOM contract (derived; the story has no mock-up, the tests rely on exactly these names):
  * The menu row `Deep dive` (a `[role=menuitem]` whose text is exactly `Deep dive`, before `Waiting for your harvest`, as 7d orders the rows) opens the view `[data-view="deep-dive"]`, the one visible view.
  * Inside it each node is a row `[data-deep-node="<node id>"]` carrying `data-parent` (the parent's id, empty for the centre goal), in the server's order (a parent, then its children), page by page: the first page holds at most one page of rows; `button[data-action="next-page"]`
    is present while there is a next page and gone on the last, and `button[data-action="prev-page"]` goes back; there is no query field (no input, textarea, searchbox or search role).
  * A row holds its links as `[data-link-to="<target id>"]` (the reason text inside) and its event history as `[data-history] li` (the server's wording, which names the node's title); a row with `button[data-action="open-in-grid"]` opens that node in the grid at its position
    (the view becomes the block that holds it, and the node's `[data-node]` square is visible there).
  * `[data-audits]` lists every audit of the server by its name, each `[data-audit]` saying what it found by name, or `found nothing`.
The grid is the 7b/7c/7d grid (`support_grid_pages.edit_grid`) plus sixty orphan Steps, so that the list has more than one page whatever the page size; an agent's Done on `s-clean-out` gives that Step an event.
"""

import socket
import threading
import time
from contextlib import contextmanager

import pytest
from support_grid_pages import (
    CLOCK,
    LOADED_AT,
    at_view,
    browser_only,
    chromium,
    demo_grid,
    edit_grid,
    open_page,
    post,
    tap,
)

from conftest import mod

pytestmark = browser_only

SCREEN = '[data-view="deep-dive"]'
PARENTS = {  # the demo grid's: node -> parent
    "g-kitchen": "", "g-meals": "g-kitchen", "g-pantry": "g-kitchen", "g-health": "g-kitchen", "g-guests": "g-kitchen",
    "m-dinner-party": "g-kitchen", "q-knife": "g-kitchen", "m-cook-three": "g-meals", "h-cook-supper": "g-meals",
    "s-clean-out": "g-pantry", "m-shop-list": "m-cook-three", "h-market": "g-meals",
}  # fmt: skip
AGENT = {"Intendora-Agent": "helper"}


@contextmanager
def serve_deep(tmp_path):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, edit_grid(demo_grid()), now=LOADED_AT)
    for n in range(60):
        store.query(
            "CREATE (s:Node:Step {id: $id, title: $t, owner: 'person', important: false, urgent: false}) RETURN s.id AS id",
            {"id": f"s-extra-{n:02d}", "t": f"Extra step {n:02d}"},
        )
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        thread.join(0.05)
    assert server.started, "the service did not start"
    out = post(url, "record_event", {"kind": "done", "node_id": "s-clean-out", "idempotency_key": "agent-1"}, AGENT)
    assert out["ok"] is True, out
    try:
        yield url, store
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


@pytest.fixture(params=["phone", "desktop"])
def scene(request, tmp_path):
    with serve_deep(tmp_path) as (url, store), chromium() as browser:
        context, page = open_page(browser, url, request.param)
        yield page, store, request.param == "phone"
        context.close()


def pause(page, ms=50):
    page.evaluate("(ms) => new Promise((r) => setTimeout(r, ms))", ms)


def until(page, check, seconds=4.0):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        pause(page)
    return bool(check())


def menu_rows(page):
    return page.locator('[role="menu"]:visible [role="menuitem"]').evaluate_all(
        "els => els.map(e => e.textContent.trim())"
    )


def open_menu(page, phone):
    button = page.locator('button[aria-haspopup="menu"]')
    button.tap() if phone else button.click()
    assert until(page, lambda: page.locator('[role="menu"]:visible').count() == 1), "the menu did not open"


def open_deep_dive(page, phone):
    open_menu(page, phone)
    row = page.get_by_role("menuitem", name="Deep dive", exact=True)
    assert row.count() == 1, f"no `Deep dive` row in the menu: {menu_rows(page)}"
    tap(page, row, phone)
    at_view(page, "deep-dive")


def rows_on_page(page):
    return page.eval_on_selector_all(
        f"{SCREEN} [data-deep-node]", "els => els.map(e => [e.dataset.deepNode, e.dataset.parent || ''])"
    )


def all_rows(page, phone, limit=40):
    """Follow `next-page` to the end; returns the rows in order and the number of pages."""
    seen, pages = [], 0
    for _ in range(limit):
        pages += 1  # noqa: SIM113
        seen += [tuple(r) for r in rows_on_page(page)]
        nxt = page.locator(f'{SCREEN} button[data-action="next-page"]')
        if nxt.count() == 0:
            return seen, pages
        first = rows_on_page(page)[0][0]
        tap(page, nxt, phone)
        assert until(page, lambda first=first: rows_on_page(page) and rows_on_page(page)[0][0] != first), (
            "the next page did not come"
        )
    raise AssertionError("the pages never ended")


def test_the_menu_has_a_deep_dive_row_before_the_acknowledgement_row_and_it_opens_the_screen(scene):
    page, _, phone = scene
    open_menu(page, phone)
    rows = menu_rows(page)
    waiting = next(i for i, r in enumerate(rows) if r.startswith("Waiting for your harvest"))  # it carries its count
    assert "Deep dive" in rows and rows.index("Deep dive") < waiting, rows
    page.keyboard.press("Escape")
    open_deep_dive(page, phone)
    assert page.locator(f"{SCREEN} [data-deep-node]").count() >= 1


def test_every_node_is_listed_page_by_page_each_after_its_parent_and_there_is_no_query_field(scene):
    page, store, phone = scene
    open_deep_dive(page, phone)
    assert page.locator(f'{SCREEN} button[data-action="prev-page"]').count() == 0  # the first page has no way back
    rows, pages = all_rows(page, phone)
    ids = [r[0] for r in rows]
    everything = {r["id"] for r in store.query("MATCH (n:Node) RETURN n.id AS id")}
    assert (
        pages >= 2 and len(everything) == len(edit_grid(demo_grid())["nodes"]) + 60
    )  # the grid's 21 nodes and the 60 orphan Steps: the deep dive lists every node, none left out
    assert sorted(ids) == sorted(everything) and len(ids) == len(set(ids)), "each node once, every node"
    for node, parent in rows:
        if node in PARENTS:
            assert parent == PARENTS[node], node
            if parent:
                assert ids.index(parent) < ids.index(node), f"{node} comes before its parent {parent}"
    assert (
        page.locator(
            f'{SCREEN} input, {SCREEN} textarea, {SCREEN} [role="searchbox"], {SCREEN} [role="search"]'
        ).count()
        == 0
    )


def test_a_node_shows_its_links_with_their_reasons_and_its_event_history(scene):
    page, _, phone = scene
    open_deep_dive(page, phone)
    row = page.locator(f'{SCREEN} [data-deep-node="s-clean-out"]')
    assert row.count() == 1
    link = row.locator('[data-link-to="g-pantry"]')
    assert link.count() == 1 and "The shelf has to be empty before it is sorted." in link.inner_text()
    assert until(page, lambda: row.locator("[data-history] li").count() >= 1), "no event history on the row"
    assert "Clear out the shelf of expired jars" in row.locator("[data-history]").inner_text()
    other = page.locator(
        f'{SCREEN} [data-deep-node="m-dinner-party"]'
    )  # the twin: its links of other kinds are listed too
    assert (
        other.locator('[data-link-to="m-cook-three"]').count() == 1
        and other.locator('[data-link-to="g-kitchen"]').count() == 1
    )


def test_the_audits_are_listed_by_name_each_saying_what_it_found_or_found_nothing(scene):
    page, _, phone = scene
    open_deep_dive(page, phone)
    names = [name for _, name in mod("ops.audits").AUDITS]
    audits = page.locator(f"{SCREEN} [data-audits]")
    assert audits.count() == 1
    text = audits.inner_text()
    for name in names:
        assert name in text, name
    shown = page.locator(f"{SCREEN} [data-audit]")
    assert shown.count() == len(names)
    for i in range(shown.count()):
        said = shown.nth(i).inner_text().strip()
        assert said and ("found nothing" in said.lower() or len(said) > 10), said


def test_tapping_a_node_opens_it_in_the_grid_at_its_position(scene):
    page, _, phone = scene
    open_deep_dive(page, phone)
    tap(page, page.locator(f'{SCREEN} [data-deep-node="s-clean-out"] button[data-action="open-in-grid"]'), phone)
    at_view(page, "block", 2)  # the block centred on g-pantry, where the Step sits
    assert until(page, lambda: page.locator('[data-view="block"] [data-node="s-clean-out"]').first.is_visible())
    assert page.locator(SCREEN).count() == 0 or not page.locator(SCREEN).first.is_visible()


def test_each_open_key_names_the_square_it_opens(scene):
    page, _, phone = scene
    open_deep_dive(page, phone)
    keys = page.locator(f'{SCREEN} button[data-action="open-in-grid"]')
    assert keys.count() > 1
    names = [keys.nth(i).inner_text().strip() for i in range(keys.count())]
    assert len(set(names)) == len(names), f"two keys read the same: {names}"
    assert all(
        n.startswith("Open ") and n.endswith(" in the grid") and len(n) > len("Open  in the grid") for n in names
    ), names
