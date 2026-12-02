"""Shared pieces of the browser tests of the page steps 10a2 (edit a node's fields from its details) and 10c (keep or rewrite a reason that is not yet his). Written by the tester; the builders never edit tests/.
Not a test file. It builds on support_grid_pages (the demo grid with its reason sources, the browser, the panel and the views) and adds a server that hands back its store, so a test can read what was written.

What the page already does (merged, slice 7b): the panel's `Details` row opens the single square `[data-view="square"]`; every reason link is one `[data-reason]` element holding its text and, when the source is not the person's, `Suggested by [name]`
(`Intendora` for the setup's) or `Carried from [predecessor]`; the successor of a node is listed under `Comes next` with its placement reason in a `[data-reason]` too.

What the steps add (the contract the tests rely on; "derived" from Stories 9.1 and 9.3 and the UX line "Reason not yet the person's", EXPERIENCE.md 195):
  10a2  In the single square an `Edit` key (`button[data-action="edit_details"]`) turns the details into a form. Each editable field is one input, textarea or select with `data-field="<property>"`, prefilled with the node's value:
        every node `title`, `important`, `urgent` (checkboxes); a Goal or Milestone `test_of_done`; a Habit `minimum`, `daily_target`, `when_where`. A `Save` key (`button[data-action="save_details"]`) posts ONE `edit_node`
        with `node_id`, `version` (the `seq` of the node's state as the page read it), `fields` holding only what changed, and `idempotency_key`. A refusal or a conflict shows the server's own words in `[role="alert"]` inside the single square,
        keeps every typed value in its field and changes nothing else.
  10c   Beside every reason whose source is `suggested:*` or `carried:*` a key `Use these words` (`button[data-action="keep_reason"]`); beside every reason that is not the person's own, `Edit` (`button[data-action="edit_reason"]`), which shows
        `[data-field="reason"]` prefilled with the words and a `Save` key (`button[data-action="save_reason"]`). `Use these words` posts `keep_reason` with `link_id` (or `node_id` for a waiting successor's placement reason) and
        `idempotency_key`; `Save` posts `edit_link` with `link_id`, `reason`, `idempotency_key`. Afterwards the reason shows no source note and no `Use these words`.
"""

import json
import os
import socket
import tempfile
import threading
from contextlib import contextmanager

import pytest
from support_grid_pages import (  # noqa: F401  (re-exported to the test files)
    CLOCK,
    DESKTOP,
    LOADED_AT,
    PHONE,
    at_view,
    browser_only,
    choose,
    chromium,
    day_of,
    demo_grid,
    dialogs,
    edit_grid,
    get_day,
    node_state,
    open_page,
    open_panel,
    post,
    sel,
    tap,
    views,
    wait_until,
)
from support_panel_and_notice_pages import open_panel_of
from support_polling import poll_until
from support_writes import persons_writes

from conftest import mod

VIEWPORTS = [pytest.param("phone", id="390"), pytest.param("desktop", id="1280")]


@contextmanager
def serve_store(tmp_path, tweak=None):
    """A running service on the loaded demo grid (with the reason sources of support_grid_pages); yields `(url, store)`. `tweak(store)` runs before the service starts."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(os.path.join(tempfile.mkdtemp(dir=tmp_path), "store"))
    mod("loader").load_grid(store, edit_grid(demo_grid()), now=LOADED_AT)
    if tweak:
        tweak(store)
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


def read_node(url, node_id):
    return json.load(__import__("urllib.request").request.urlopen(f"{url}/api/node/{node_id}"))


def link_id(url, from_id, to_id):
    return next(
        lk["id"]
        for lk in read_node(url, from_id)["links"]
        if lk["type"] == "SUPPORTS" and lk["from"] == from_id and lk["to"] == to_id
    )


def link_props(store, lid):
    rows = store.query("MATCH (:Node)-[r {id: $id}]->(:Node) RETURN properties(r) AS p", {"id": lid})
    assert len(rows) == 1, lid
    return rows[0]["p"]


def node_props(store, node_id):
    rows = store.query("MATCH (n:Node {id: $id}) RETURN properties(n) AS p", {"id": node_id})
    assert len(rows) == 1, node_id
    return rows[0]["p"]


def events(store, op):
    return store.query(
        "MATCH (e:Event) WHERE e.op = $op RETURN e.kind AS kind, e.link_id AS link_id, e.actor AS actor, e.via AS via, "
        "e.before_json AS before, e.after_json AS after ORDER BY e.seq",
        {"op": op},
    )


def back_to_overview(page, phone=True):
    """A Goal opened the decided way leaves the page inside its 3x3 (or on its single square): go back out the way a person does, so the next node is reached from the overview as before."""
    for _ in range(4):
        shown = [v for v in views(page)]
        if len(shown) == 1 and shown[0]["view"] == "overview":
            return
        if len(shown) == 1 and shown[0]["view"] == "square":
            tap(page, page.get_by_role("button", name="Back"), phone)
        else:
            # the block's own Goal, the middle square of its 3x3: pressing it goes back
            tap(page, page.locator('[data-view="block"] [role="gridcell"]').nth(4), phone)
        wait_until(lambda: len(views(page)) == 1 and views(page)[0]["view"] in ("overview", "block"))
    at_view(page, "overview")


def open_details(page, node_id, phone=True):
    """From the overview: the panel of a square, `Details`, and the single square. A Goal is pressed the decided way (decision 0013): the press travels to its 3x3 and its panel opens from inside it."""
    back_to_overview(page, phone)
    selector = f'[data-view="overview"] [data-node="{node_id}"]'
    if page.locator(selector).first.get_attribute("data-type") == "goal":
        open_panel_of(page, selector, phone)
    else:
        open_panel(page, selector, phone)
    details = page.locator('[role="dialog"] button[data-action="details"]')
    assert details.count() == 1, "the panel has no single Details key"
    try:
        tap(page, details.first, phone) if phone else details.first.click(timeout=1500)
    except Exception:  # noqa: BLE001 - at 390 px a Habit's panel is taller than the screen and its lower rows are out of reach of a finger (seen on the box, 7b's page): the key is pressed from script so the step under test is still reached
        details.first.evaluate("e => e.click()")
    at_view(page, "square")
    return page.locator(sel("square"))


def writes(page_requests):
    return persons_writes(page_requests)


def capture_requests(page):
    seen = []
    page.on("request", lambda r: seen.append(r))
    return seen


def body_of(request):
    return json.loads(request.post_data)


def expect_write(page, operation, action):
    """Run `action()` (a tap) and return the answer of the write it sends to `operation`; fails with what happened when none is sent."""
    try:
        with page.expect_response(
            lambda r: f"/api/ops/{operation}" in r.url and r.request.method == "POST", timeout=4000
        ) as info:
            action()
    except Exception as exc:  # noqa: BLE001
        raise AssertionError(f"no {operation} was sent: {type(exc).__name__}") from None
    return info.value


def press(page, locator, phone=True, what="the key"):
    """Tap a key that must be there exactly once; says so when the feature has not put it on the page."""
    assert locator.count() == 1, f"{what} is not on the page"
    tap(page, locator.first, phone)


def press_write(page, locator, operation, phone=True, what="the key"):
    """Tap a key and return the answer of the write it sends to `operation`."""
    assert locator.count() == 1, f"{what} is not on the page"
    return expect_write(page, operation, lambda: tap(page, locator.first, phone))
