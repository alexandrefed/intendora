# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""The panel's `Break this pillar down` on a goal of a finished setup leads to a question about that goal, never to an empty screen. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

The key sends the page's own signal `intendora:break-down` with the goal's id; the setup screen then reads `/api/setup/state?goal=<id>` and shows its `next`.

Run: INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_break_down_opens_a_question.py
"""

import contextlib
import os
import socket
import threading

import pytest
from support_g_after_setup import finished_world
from support_page_steps import Page, browser  # noqa: F401  (the fixture, by its exact name)
from support_polling import poll_until

from conftest import mod

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)


@contextlib.contextmanager
def served(tmp_path):
    uvicorn = pytest.importorskip("uvicorn")
    world = finished_world(tmp_path)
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
        yield url, world
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        world.close()


def test_the_break_down_key_asks_a_question_about_that_goal(browser, tmp_path):
    with served(tmp_path) as (url, world):
        page = Page(browser, url)
        try:
            ring = next(n for n in world.needs("person")["nodes"] if n["type"] == "Goal" and n.get("role") == "pillar")
            page.page.evaluate(
                "id => document.dispatchEvent(new CustomEvent('intendora:break-down', { detail: { node_id: id } }))",
                ring["id"],
            )
            page.need("#setup .stext")
            asked = [r.url for r in page.requests if "/api/setup/state" in r.url and f"goal={ring['id']}" in r.url]
            assert asked, [r.url for r in page.requests if "/api/setup/state" in r.url]
            said = page.page.locator("#setup .stext").first.inner_text().strip()
            assert said and said != "Your setup is done.", said  # a question, not the finished screen
            assert page.errors == []
        finally:
            page.close()
