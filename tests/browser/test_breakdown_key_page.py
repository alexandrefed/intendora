"""`Break this pillar down` on the panel, in a real browser (brief T3): offered on a goal around the centre, not on a Goal nested below one. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.

Run on the box:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_breakdown_key_page.py     (390 by 844 with touch)
The demo grid plus `g-inside` (`Knife skills`) supporting `g-meals` at position 4. A Goal's panel opens the decided way (decision 0013, `support_grid_pages.open_panel`): a Goal with a 3x3 (`g-pantry`) travels there and its panel opens from the key beside the arrows; a Goal without one (`g-inside`) opens its panel from a plain tap. Pinned: the panel of `g-inside`
(reached through `g-meals`'s 3x3) has no `[data-action="break_down"]`; the panel of `g-pantry` has one (the twin). One read of the page at a time, `settle` after each sheet.
"""

import copy
import socket
import threading
import time
from contextlib import contextmanager

import pytest
from support_grid_pages import CLOCK, LOADED_AT, browser_only, chromium, demo_grid, edit_grid, open_page, open_panel
from support_panel_and_notice_pages import settle

from conftest import mod

pytestmark = browser_only


def inside_grid():
    grid = copy.deepcopy(edit_grid(demo_grid()))
    grid["nodes"].append(
        {"role": "later", 
            "id": "g-inside", "type": "Goal", "title": "Knife skills", "test_of_done": "I dice an onion without looking up.",
            "important": False, "urgent": False, "owner": "person",
        }
    )  # fmt: skip
    grid["links"].append(
        {
            "type": "SUPPORTS", "from": "g-inside", "to": "g-meals", "reason": "Knife skills make suppers quick.",
            "position": 5, "rank": 5,
        }
    )  # fmt: skip
    return grid


@contextmanager
def serve_inside(tmp_path):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, inside_grid(), now=LOADED_AT)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        thread.join(0.05)
    assert server.started, "the service did not start"
    try:
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


@pytest.fixture
def phone(tmp_path):
    with serve_inside(tmp_path) as url, chromium() as browser:
        context, page = open_page(browser, url, "phone")
        yield page
        context.close()


def keys_of(page):
    """The `data-action` of every key of the open panel, read once."""
    return page.eval_on_selector_all('[role="dialog"] button', "els => els.map(e => e.dataset.action || null)")


def test_the_panel_of_a_goal_around_the_centre_has_break_this_goal_down(phone):
    # it has a 3x3: the press travels there and its panel opens from the goal key
    open_panel(phone, '[data-view="overview"] [data-node="g-pantry"]')
    settle(phone)
    assert "break_down" in keys_of(phone), keys_of(phone)


def test_the_panel_of_a_goal_nested_below_one_has_no_break_this_goal_down(phone):
    # a Goal with no 3x3 of its own opens its panel from a plain tap on its square
    open_panel(phone, '[data-view="overview"] [data-node="g-inside"]')
    settle(phone)
    got = keys_of(phone)
    assert got and "details" in got, (
        f"the panel of g-inside did not open: {got}"
    )  # it is a real panel, with its other keys
    assert "break_down" not in got, got
