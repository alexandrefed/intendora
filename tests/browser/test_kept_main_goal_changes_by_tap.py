# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""R1b of the first walk round, on a real store: a kept main goal changes by the person's own tap. The key "Make this the main goal" is on the card of a goal set aside for later; tapping it moves the centre, and R1's question follows. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1)."""

import contextlib
import os
import socket
import threading

import pytest
from support_g_after_setup import finished_world
from support_page_steps import browser  # noqa: F401  (the fixture, by its exact name)
from support_polling import poll_until
from test_g_setup_screen import Screen

from conftest import mod

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)


@contextlib.contextmanager
def served(tmp_path):
    uvicorn = pytest.importorskip("uvicorn")
    world = finished_world(tmp_path)
    later = next(n for n in world.state()["nodes"] if n["type"] == "Goal" and n.get("role") in ("ring", "basic"))
    world.page({"id": later["id"], "fields": {"role": "later"}})
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    clock = world.clock
    app = mod("web.app").create_app(world.store, allowed_origins=[url], clock=lambda: clock)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    try:
        yield url, world, later
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        world.close()


def centre_of(world):
    return next(n["id"] for n in world.state()["nodes"] if n["type"] == "Goal" and n.get("role") == "centre")


def test_a_goal_set_aside_for_later_can_become_the_main_goal_of_a_kept_setup(browser, tmp_path):
    with served(tmp_path) as (url, world, later):
        screen = Screen.__new__(Screen)
        screen.context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
        screen.page = screen.context.new_page()
        screen.page.set_default_timeout(12000)
        screen.errors, screen.requests = [], []
        screen.page.on("pageerror", lambda e: screen.errors.append(str(e)))
        screen.page.on("request", lambda r: screen.requests.append(r))
        try:
            screen.page.goto(url + "/app", wait_until="load")
            screen.page.get_by_role("button", name="Menu").first.tap()
            screen.page.locator('#main-menu [data-item="setup"]').tap()
            card = screen.page.locator(f'#setup [data-goal-card="{later["id"]}"]')
            card.wait_for(state="visible")
            old = centre_of(world)
            card.get_by_role("button", name="Make this the main goal").tap()
            assert poll_until(lambda: centre_of(world) == later["id"], 8), centre_of(world)
            nxt = world.needs("page")["next"]
            assert nxt and "help" in nxt["say"] and old != later["id"], nxt
            assert nxt["alternatives"][0]["save"]["fields"] == {"role": "later"}, nxt
            assert screen.errors == []
        finally:
            screen.close()
