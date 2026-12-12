"""GR37 (Q12): a Milestone's square works as a Quest's. BROWSER TEST MACHINE ONLY. Skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_k033a_milestone_square.py

The Milestone `m-hills` sits at the first square of its pillar's block, with its own Step, a Quest of two Steps and a last Step, and a daily number of 2.
In the block of its pillar its tile shows the next Step, the count for today and a Done key; Done counts that Step and the tile moves to the next one;
with no Step left the tile offers Confirm reached, which opens the confirmation sheet. At 390 and 1280 px.
"""

import socket
import threading

import pytest
from support_grid_pages import CLOCK, LOADED_AT, at_view, browser_only, chromium, open_page
from support_polling import poll_until
from test_k033a_pillar_kinds_and_milestone_square import GRID

from conftest import mod

pytestmark = browser_only

TILE = '[data-view="block"] [data-cell="1-1"]'


@pytest.fixture
def base_url(tmp_path_factory):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path_factory.mktemp("k033a") / "store"))
    mod("loader").load_grid(store, GRID, now=LOADED_AT)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started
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


def tile_text(page):
    return page.locator(TILE).inner_text().replace("\n", " ")


def wait_for(page, word):
    assert poll_until(lambda: word in tile_text(page), 5, page=page), (
        f"the tile reads {tile_text(page)!r}, not {word!r}"
    )


def press_until(page, press, ok):
    """Press the tile's key until `ok(tile text)`: a press that lands while the page repaints the tile is lost, and is pressed again."""
    for _ in range(4):
        press(page.locator(f"{TILE} button.done"))
        if poll_until(lambda: ok(tile_text(page)), 3, page=page):
            return
    raise AssertionError(f"the tile reads {tile_text(page)!r} after four presses")


@pytest.mark.parametrize("tall", [False, True], ids=["short-screen", "tall"])
@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_the_tile_counts_the_steps_in_order_then_offers_confirm_reached(browser, base_url, viewport, tall):
    """A tile names its next step, shows its count and offers one-line Done and Confirm, on a short screen (560 px) and a tall one."""
    context, page = open_page(browser, base_url, viewport=viewport)
    if tall:
        page.set_viewport_size({**page.viewport_size, "height": 1400})
    else:
        page.set_viewport_size({**page.viewport_size, "height": 560})
    touch = viewport == "phone"
    press = (lambda loc: loc.tap()) if touch else (lambda loc: loc.click())
    try:
        press(page.locator('[data-view="overview"] [data-cell="2-2"]'))
        at_view(page, "block", block=1)
        assert page.locator(TILE).get_attribute("data-node") == "m-hills"
        text = tile_text(page)
        narrow = (
            page.locator(TILE).bounding_box()["width"] < 100
        )  # a tile of about 90 px shows its title, count and key only: the Done key's own name says "Done next step"
        assert ("Pick a hill" in text or narrow) and "0/2" in text, text
        done = page.locator(f"{TILE} button.done")
        assert (
            done.inner_text() == "Done" and done.get_attribute("aria-label") == "Done next step"
        )  # one line on the key; the next step is the line above it
        for step, count in (
            ("Climb with a light pack", "1/2"),
            ("Climb with the full pack", "2/2"),
            ("Climb it for the test", "2+"),
        ):
            press_until(
                page, press, lambda text, step=step, count=count: (count in text) if narrow else (step in text)
            )  # a tile names its next step, tall screen or short; a tile of about 90 px shows its count instead
            assert count in tile_text(page), tile_text(page)
        press_until(page, press, lambda text: "Climb it for the test" not in text and (not narrow or "Confirm" in text))
        reached = page.locator(f"{TILE} button.done")
        assert reached.inner_text() == "Confirm" and reached.get_attribute("aria-label") == "Confirm reached"
        press(reached)
        assert poll_until(lambda: page.locator('[role="dialog"][data-sheet="confirm"]').is_visible(), 8, page=page)
    finally:
        context.close()
