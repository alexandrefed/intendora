# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""R1 of the first walk round, on a real store: tapping "Make this the main goal" asks, for each goal around, "How does <goal> help <new centre>?"; "It doesn't: set it aside for later" sets that goal to later and the old reason stays on the goal (`reason_was`). BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1)."""

import contextlib
import json
import os
import socket
import threading

import pytest
from support_page_steps import browser  # noqa: F401  (the fixture, by its exact name)
from support_polling import poll_until
from test_g_setup_screen import Screen
from test_start_with_another_goal import at_the_start_question

from conftest import mod

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)

NEW = "Run a half marathon"


def served():
    return served_with({"title": NEW, "role": "pillar"}, "A race gives the training a date.")


@contextlib.contextmanager
def served_with(fields, reason=None):
    uvicorn = pytest.importorskip("uvicorn")
    world = (
        at_the_start_question()
    )  # the main goal and two goals around it are saved, with their reasons; the setup is not finished
    world.ai({"type": "Goal", "fields": fields, **({"reason": reason} if reason else {})})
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


def goal(world, goal_id):
    return next(n for n in world.state()["nodes"] if n["id"] == goal_id)


def test_a_main_goal_change_asks_how_each_goal_helps_and_set_aside_keeps_the_old_reason(browser):
    with served() as (url, world):
        page = Screen(browser, url)
        try:
            reasons = {n["from"]: n["reason"] for n in world.state()["links"]}  # what each goal said before the change
            row = page.page.locator("#setup [data-goal-card]").filter(
                has=page.page.get_by_role("heading", name=NEW, exact=True)
            )
            page.tap(row.get_by_role("button", name="Make this the main goal"))
            assert poll_until(
                lambda: world.needs("page")["next"] and "help" in world.needs("page")["next"]["say"], 8
            ), world.needs("page")["next"]
            page.page.reload(wait_until="load")
            page.open_questions()
            page.page.wait_for_selector("#setup [data-say]")
            say = page.say()
            assert f"help {NEW}" in say and "set aside" in say, say
            asked = world.needs("page")["next"]["save"]["id"]
            old_reason = reasons[asked]
            assert old_reason, "the goal had a reason before"
            page.tap(page.page.locator("#setup [data-alternative]"))
            assert poll_until(lambda: goal(world, asked).get("role") == "later", 8)
            sent = json.loads(page.posts("save")[-1].post_data)
            assert sent["fields"] == {"role": "later"} and "reason" not in sent, sent
            assert goal(world, asked).get("reason_was") == old_reason, goal(world, asked)
            assert page.errors == []
        finally:
            page.close()
