"""GR32 (release 0.3.2): the path is the setup's pick. On the page, the question shows each path's line and a key to take it, never an empty box. BROWSER TEST MACHINE ONLY.

Run: lockf -k /tmp/intendora-mac-tests.lock env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest -q -p no:cacheprovider tests/browser/test_k032_path_line.py
"""

# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
import os
import socket
import tempfile
import threading

import pytest
from support_g_world import NOW, World
from support_page_steps import browser  # noqa: F401  (the fixture, by its exact name)
from support_polling import poll_until

from conftest import mod

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)


def _to_the_path_question(world, kept=False):
    world.page({"type": "Goal", "fields": {"title": "Pass the bar exam", "role": "centre"}})
    world.page({"id": "pass-the-bar-exam", "fields": {"told_as": "Pass the bar exam in the spring"}})
    assert world.needs("page")["next"]["save"]["field"] == "path"
    if kept:  # GR37: the path chosen, the question to keep or change it is next
        world.ai({"id": "settings", "fields": {"path": "kept_as_it_is"}})
        assert world.needs("page")["next"]["save"]["field"] == "path_kept_on"


@pytest.mark.parametrize("kept", [False, True])
@pytest.mark.parametrize("size", [(390, 844), (1280, 800)])
def test_the_path_question_shows_each_path_line_and_a_key_to_take_it_and_no_empty_box(browser, size, kept):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    world = World.open(os.path.join(tempfile.mkdtemp(), "store"))
    _to_the_path_question(world, kept)
    app = mod("web.app").create_app(world.store, allowed_origins=[url], clock=lambda: NOW)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    context = browser.new_context(viewport={"width": size[0], "height": size[1]}, has_touch=size[0] < 600)
    try:
        page = context.new_page()
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "/app", wait_until="load")
        page.wait_for_selector(
            "#setup:visible, .board:visible, .block:visible"
        )  # the board, or the pillar's 3x3 the page starts in
        if not page.locator("#setup").is_visible():
            page.get_by_role("button", name="Menu").first.click()
            page.locator('#main-menu [data-item="setup"]').click()
        page.wait_for_selector("#setup [data-path-line]", state="visible")
        assert "this path" in page.locator("#setup [data-say]").first.inner_text()
        assert page.locator("#setup textarea:not([data-paste-area])").count() == 0, "an empty box under the path line"
        assert page.locator("#setup [data-path-line]").count() == (3 if kept else 4)
        assert page.locator("#setup [data-alternative]").count() == 4
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        if kept:  # the first key keeps the path: the day is recorded and the question is not asked again
            page.locator("#setup [data-alternative]").nth(0).click()
            assert poll_until(lambda: world.state()["settings"].get("path_kept_on"), 8)
        else:
            page.locator("#setup [data-alternative]").nth(2).click()
            assert poll_until(lambda: world.state()["settings"].get("path") == "kept_as_it_is", 8)
        assert errors == []
    finally:
        context.close()
        server.should_exit = True
        thread.join(timeout=10)
        world.close()
