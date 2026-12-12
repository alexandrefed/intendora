"""The page shows the graph as it is: a change made elsewhere (an AI through the connector) appears while the page is visible, with no click, no focus and no reload, within about two seconds. BROWSER TEST MACHINE ONLY.

Run:  INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests uv run --group browser pytest -q tests/browser/test_page_follows_the_graph.py

  1. The setup page moves to the question the graph now stands at and shows the saved answer.
  2. The grid and the tray show a square an AI added, while a card the person has open stays open.
  3. Words being typed in a box are never lost when the graph moves (the box is left as it is; the page moves on once it is empty).
"""

# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
import datetime
import os
import socket
import sys
import threading
import time
from zoneinfo import ZoneInfo

import pytest
from support_page_steps import browser  # noqa: F401  (the fixture, by its exact name)
from support_polling import poll_until
from test_g_setup_screen import Screen, served, state_say

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)
SECONDS = 2.5  # "about two seconds", with the machine's own slack


def ai_answers(world):
    world.ai({"type": "Goal", "fields": {"title": "Pass the bar exam", "role": "centre"}})


def test_the_setup_page_follows_an_ai_save_without_any_event(browser):
    with served() as (url, world):
        screen = Screen(browser, url)
        try:
            first = screen.say()
            screen.page.wait_for_timeout(
                4000
            )  # the page is settled: it has made its checks of the stamp and found nothing new
            ai_answers(world)
            saved_at = time.monotonic()
            assert poll_until(lambda: screen.say() != first, 6, page=screen.page), "the page kept the stale question"
            delay = time.monotonic() - saved_at
            sys.stderr.write(f"setup page followed the save in {delay:.2f} s" + "\n")
            assert delay <= SECONDS, delay
            assert screen.say() == " ".join(state_say(world).split())
            assert "Pass the bar exam" in screen.page.locator("#setup").inner_text(), "the saved answer is not shown"
        finally:
            screen.close()


def test_words_being_typed_survive_a_save_made_elsewhere(browser):
    with served() as (url, world):
        screen = Screen(browser, url)
        try:
            first = screen.say()
            box = screen.page.locator('#setup input[type="text"], #setup textarea, #setup [role="textbox"]').first
            box.fill("Half typed words")
            screen.page.wait_for_timeout(4000)
            ai_answers(world)
            screen.page.wait_for_timeout(int(SECONDS * 1000) + 1500)
            assert box.input_value() == "Half typed words", "the typed words were lost"
            assert screen.say() == first, "the question was redrawn over the words being typed"
            box.fill("")  # the person sends or clears their words: the page catches up by itself
            assert poll_until(lambda: screen.say() != first, 6, page=screen.page), "the page never caught up"
        finally:
            screen.close()


def test_the_grid_and_the_tray_show_a_square_an_ai_added_while_a_card_stays_open(tmp_path, monkeypatch, browser):
    from intendora import day as day_mod
    from intendora import demo
    from intendora.ops import connections, guide_graph, setup_save
    from intendora.store import open_store
    from intendora.web import app as web_app

    uvicorn = pytest.importorskip("uvicorn")
    zone = ZoneInfo("UTC")
    now = datetime.datetime(2026, 12, 9, 8, 30, tzinfo=zone)
    monkeypatch.setattr(day_mod, "now_in", lambda z: now.astimezone(ZoneInfo(z)))
    var = tmp_path / "var"
    store = open_store(str(demo.make_copy("doug", now.date(), var)))
    guide_graph.bind(store)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    app = web_app.create_app(
        store,
        allowed_origins=[url],
        allowed_hosts=["127.0.0.1"],
        backup_dir=tmp_path / "backups",
        local_peers=("127.0.0.1", "::1"),
        demo="doug",
        demo_var=var,
        clock=lambda: now,
    )
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    try:
        context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "/app")
        page.wait_for_selector("[data-tray] [data-tray-node]")
        title = "Check the payments page"
        assert page.locator("[data-tray-title]", has_text=title).count() == 0
        made = connections.connect_ai(
            store, {"name": "ChatGPT", "read_only": False}, actor="person", via="web", now=now
        )["result"]["connection"]
        page.locator("[data-tray-node]").first.locator(".tk").tap()  # a card is open
        page.wait_for_selector(".sheet:visible", timeout=8000)
        setup_save.save(
            store,
            {
                "type": "Habit",
                "fields": {"title": title, "schedule": "daily"},
                "under": "live-and-taking-payments",
                "reason": "A payment that fails silently costs a user.",
            },
            now=now,
            actor=f"agent:{made.get('slug') or connections.slug_of('ChatGPT')}",
            via=f"ai:{made['id']}",
            connection=made["id"],
        )
        saved_at = time.monotonic()
        assert poll_until(lambda: page.locator("[data-tray-title]", has_text=title).count() > 0, 8, page=page), (
            "the tray never showed the square the AI added"
        )
        delay = time.monotonic() - saved_at
        sys.stderr.write(f"tray followed the save in {delay:.2f} s" + "\n")
        assert delay <= SECONDS, delay
        assert page.locator(".sheet:visible").count() > 0, "the open card was closed by the change"
        assert not errors, errors
        context.close()
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()
