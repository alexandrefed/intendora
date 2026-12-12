"""Step 16b: Traceability lists by name what is in the way, with no number (Story 11.2; EXPERIENCE.md `Traceability`: "One screen that lists by name, with no percentage, share or number: what blocks a
Milestone, the links that have no reason (a reason answered `Not yet known` included), and the things done today that trace to no pillar; today only, never compared across days"; view "3. Traceability" of
views-2026-11-24/lists-and-states.html). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.
Run: INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_traceability_page.py

Pins what a person sees at 390 and 1280 wide. Words in backticks are copied from the mock-up (verbatim); the hooks are derived (the story names the words, not the DOM):
  * the main menu has a row `Traceability`; choosing it shows `[data-view="traceability"]` with the heading `Traceability` and the line `Today only. Nothing here is compared with another day.`;
  * five lists, each a `[data-list="<name>"]` with its own heading and one `button[data-open="<node id>"]` per item, holding the item's NAME (its title), never an id: `blocks-milestone` (heading
    `What blocks a Milestone`; the item is the Milestone, with `Waiting on <the blockers' names>`), `no-reason` (heading `Links with no reason`; one item per link, `<name> to <parent's name>`, and `Reason: Not yet known`
    or `No reason written`), `carried`, `suggested` (the links whose reason is carried from an earlier position or suggested by an agent or Intendora; their headings are the product's own wording, so only their being
    there and not empty is pinned) and `done-no-goal` (heading `Done today that trace to no pillar`; the item with `Nothing above it in the grid`);
  * one low key per item, at least 44 px tall on a phone; tapping an item opens that node in the grid at its position;
  * the page's text has no digit, no `%` and no word of grading (it covers today only, so there is nothing to compare);
  * a carried or suggested reason the person rewrites (`edit_link`, as the person) is no longer listed when Traceability is read again; the links that were not touched stay;
  * opening it sends nothing but reads (no write), and the page adds no sideways scroll.
Fixture: support_grid_pages's grid (g-pantry `suggested:system`, g-meals `suggested:agent:orchestrator`, g-health `not_yet_known`, m-shop-list BLOCKS m-dinner-party), plus: h-review's link to the centre with an empty
reason, g-guests's link with a carried reason, and a Step `Tidy the desk` with no link at all, done today (a twin: `Clear out the shelf...` is done today too and traces to the centre, so it is not listed).
"""

import json
import re
import socket
import threading
import urllib.request
from contextlib import contextmanager

import pytest
import support_grid_pages
from support_grid_pages import (
    CLOCK,
    LOADED_AT,
    at_view,
    block_of,
    browser_only,
    chromium,
    demo_grid,
    get_day,
    open_page,
    sel,
    wait_until,
)
from support_polling import poll_until
from support_writes import is_persons_write

from conftest import mod

pytestmark = browser_only

SUB = "Today only. Nothing here is compared with another day."
VIEWPORTS = ["phone", "desktop"]
TIDY = "Tidy the desk"
TITLES = {n["id"]: n["title"] for n in demo_grid()["nodes"]}
CARRIED_SOURCE = "carried:older-link"


@contextmanager
def serve_with_store(tmp_path):
    """support_grid_pages's service, but the store is handed out so the fixture can say what the grid file cannot."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    data = support_grid_pages.edit_grid(demo_grid())
    data["nodes"].append(
        {"id": "s-tidy", "type": "Step", "title": TIDY, "important": False, "urgent": False, "owner": "person"}
    )
    data["links"].append(
        {
            "type": "SUPPORTS",
            "from": "s-tidy",
            "to": "g-meals",
            "reason": "A clear desk helps.",
            "position": 8,
            "rank": 30,
        }
    )  # the loader wants every node linked: the link is ended below, so the Step traces to no goal
    mod("loader").load_grid(store, data, now=LOADED_AT)
    store.query(
        "MATCH (:Node {id:'h-review'})-[r:SUPPORTS]->(:Node {id:'g-kitchen'}) SET r.reason = '' RETURN count(r) AS n"
    )
    store.query(
        "MATCH (:Node {id:'g-guests'})-[r:SUPPORTS]->(:Node {id:'g-kitchen'}) SET r.reason_source = $s RETURN count(r) AS n",
        {"s": CARRIED_SOURCE},
    )
    record = mod("ops.record").record_event
    for node in ("s-tidy", "s-clean-out"):
        out = record(
            store, {"kind": "done", "node_id": node, "idempotency_key": f"done-{node}"},
            actor="person", via="web", now=CLOCK,
        )  # fmt: skip
        assert out["ok"], out
    store.query(
        "MATCH (:Node {id:'s-tidy'})-[r:SUPPORTS]->() SET r.ended_at = $at RETURN count(r) AS n",
        {"at": LOADED_AT.isoformat()},
    )
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    try:
        yield url, store
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


@pytest.fixture
def served(tmp_path):
    with serve_with_store(tmp_path) as both:
        yield both


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


def open_traceability(browser, url, viewport):
    phone = viewport == "phone"
    context, page = open_page(browser, url, viewport)
    writes = []  # the person's writes only (the page's own `note_shown` is not one), counted from when the load has settled: open_page returned
    page.on("request", lambda r: writes.append(r.url) if is_persons_write(r.method, r.url) else None)
    page.get_by_role("button", name=re.compile(r"^Menu")).click()
    row = page.get_by_role("menuitem", name="Traceability", exact=True)
    assert row.count() == 1, "the menu has no `Traceability` row"
    row.tap() if phone else row.click()
    at_view(page, "traceability")
    return context, page, writes


LISTS = """() => Object.fromEntries([...document.querySelectorAll('[data-view="traceability"] [data-list]')].map((s) =>
  [s.dataset.list, {heading: (s.querySelector('h2, h3, h4') || {innerText: ''}).innerText.trim(),
    items: [...s.querySelectorAll('button[data-open]')].map((b) => ({open: b.dataset.open, text: b.innerText.replace(/\\s+/g, ' ').trim()}))}]))"""


def lists(page):
    assert wait_until(lambda: page.locator('[data-view="traceability"] [data-list]').count() >= 1), "no list shown"
    return page.evaluate(LISTS)


def names(items):
    return [i["text"] for i in items]


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_traceability_opens_from_the_menu_with_its_heading_and_says_it_is_today_only(browser, served, viewport):
    url, _ = served
    context, page, writes = open_traceability(browser, url, viewport)
    try:
        view = page.locator(sel("traceability"))
        text = view.inner_text()
        assert text.splitlines()[0].strip() == "Traceability" and SUB in text, text[:200]
        assert [w for w in writes if "/api/" in w and "/api/ops/" in w] == [], "opening Traceability wrote something"
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_what_is_in_the_way_is_listed_by_name_under_its_heading(browser, served, viewport):
    url, _ = served
    context, page, _ = open_traceability(browser, url, viewport)
    try:
        got = lists(page)
        assert got["blocks-milestone"]["heading"] == "What blocks a Milestone"
        assert got["no-reason"]["heading"] == "Links with no reason"
        assert got["done-no-goal"]["heading"] == "Done today that trace to no pillar"
        blocks = got["blocks-milestone"]["items"]
        assert [i["open"] for i in blocks] == ["m-dinner-party"], blocks
        assert (
            TITLES["m-dinner-party"] in blocks[0]["text"] and f"Waiting on {TITLES['m-shop-list']}" in blocks[0]["text"]
        )
        no_reason = {i["open"]: i["text"] for i in got["no-reason"]["items"]}
        assert set(no_reason) == {"h-review", "g-health"}, no_reason
        assert "No reason written" in no_reason["h-review"] and TITLES["h-review"] in no_reason["h-review"]
        assert "Reason: Not yet known" in no_reason["g-health"] and f"to {TITLES['g-kitchen']}" in no_reason["g-health"]
        done = got["done-no-goal"]["items"]
        assert [i["open"] for i in done] == ["s-tidy"], done
        assert TIDY in done[0]["text"] and "Nothing above it in the grid" in done[0]["text"]
        assert all(re.fullmatch(r"[a-z]-[a-z-]+", i["text"]) is None for g in got.values() for i in g["items"]), (
            "an id shown for a name"
        )
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_carried_and_a_suggested_reason_are_listed_by_name_and_the_persons_own_are_not(browser, served, viewport):
    url, _ = served
    context, page, _ = open_traceability(browser, url, viewport)
    try:
        got = lists(page)
        assert [i["open"] for i in got["carried"]["items"]] == ["g-guests"], got["carried"]
        assert got["carried"]["heading"] and got["suggested"]["heading"]
        suggested = sorted(i["open"] for i in got["suggested"]["items"])
        assert suggested == ["g-meals", "g-pantry"], suggested
        assert TITLES["g-pantry"] in names(got["suggested"]["items"])[suggested.index("g-pantry")]
        listed = {i["open"] for g in got.values() for i in g["items"]}
        for own in (
            "s-clean-out",
            "m-cook-three",
            "q-knife",
        ):  # the twin: the person's own reasons and a Done that traces up
            assert own not in listed, f"{own} is listed and should not be"
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_each_item_is_one_low_key_and_the_page_shows_no_number_no_percentage_and_no_grade(browser, served, viewport):
    url, _ = served
    context, page, _ = open_traceability(browser, url, viewport)
    try:
        lists(page)
        text = page.locator(sel("traceability")).inner_text()
        assert not re.search(r"\d", text), f"a number on the page: {re.findall(r'.{0,20}\\d.{0,20}', text)}"
        assert "%" not in text and not re.search(r"score|grade|share|rating|streak", text, re.I), text
        heights = page.eval_on_selector_all(
            '[data-view="traceability"] button[data-open]', "els => els.map(e => e.getBoundingClientRect().height)"
        )
        assert heights and (viewport != "phone" or min(heights) >= 44), heights
        over = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert over <= 0, f"sideways scroll of {over}px"
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_tapping_an_item_opens_that_node_in_the_grid_at_its_position(browser, served, viewport):
    url, _ = served
    cell_of = {c["node_id"]: c["cell"] for c in get_day(url)["cells"] if c["node_id"]}
    for target in ("g-pantry", "m-dinner-party"):
        context, page, _ = open_traceability(browser, url, viewport)
        try:
            button = page.locator(f'{sel("traceability")} button[data-open="{target}"]')
            assert button.count() >= 1, f"{target} is not listed"
            button.first.tap() if viewport == "phone" else button.first.click()
            at_view(page, "block", block_of(cell_of[target]))
        finally:
            context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_suggested_reason_the_person_rewrites_is_no_longer_listed_and_the_others_stay(browser, served, viewport):
    url, store = served
    context, page, _ = open_traceability(browser, url, viewport)
    try:
        before = {i["open"] for i in lists(page)["suggested"]["items"]}
        assert before == {"g-meals", "g-pantry"}, before  # the twin: both are listed before the rewrite
    finally:
        context.close()
    link_id = store.query("MATCH (:Node {id:'g-pantry'})-[r:SUPPORTS]->(:Node {id:'g-kitchen'}) RETURN r.id AS id")[0][
        "id"
    ]
    req = urllib.request.Request(
        f"{url}/api/ops/edit_link",
        data=json.dumps(
            {"link_id": link_id, "reason": "I keep this for my own reason.", "idempotency_key": "own-words"}
        ).encode(),
        headers={"Content-Type": "application/json", "Origin": url},
        method="POST",
    )
    assert json.load(urllib.request.urlopen(req))["ok"] is True
    context, page, _ = open_traceability(browser, url, viewport)
    try:
        after = {i["open"] for g in lists(page).values() for i in g["items"] if g is not None}
        suggested = {i["open"] for i in lists(page)["suggested"]["items"]}
        assert suggested == {"g-meals"}, suggested
        assert "g-pantry" not in after, "the rewritten link is still listed"
    finally:
        context.close()
