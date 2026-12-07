# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""R3 of the first walk round: on the question "The one to start with", a key "Start with <goal> instead" makes the next question about that goal (the save is Settings.start_goal). BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1)."""

import contextlib
import json
import os
import random
import socket
import tempfile
import threading

import pytest
from support_g_after_setup import D0, at
from support_g_world import Person, World, answer_next, body_for
from support_page_steps import Page, browser  # noqa: F401  (the fixture, by its exact name)
from support_polling import poll_until

from conftest import mod

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)


def at_the_start_question():
    """A setup run as the AI and the person run it, with two goals around the main one, stopped on the question that picks the one to start with."""
    world = World.open(os.path.join(tempfile.mkdtemp(), "store"))
    world.clock = at(D0)
    rng, person = random.Random("r3"), Person(random.Random("r3"), "many_goals")
    added = False
    for _ in range(300):
        needs = world.needs("page")
        rings = [n for n in needs["nodes"] if n["type"] == "Goal" and n.get("role") == "pillar"]
        if rings and not added:
            added = True
            body = body_for(world, person, {"type": "Goal", "role": "pillar"}, role="pillar")
            body["reason"] = person.unique("it helps the main goal")
            world.ai(body)
            continue
        nxt = needs["next"]
        if nxt and any(a["say"].startswith("Start with") for a in nxt.get("alternatives") or []):
            return world
        assert nxt is not None, "the start question was never asked"
        answer_next(world, rng, person)
    raise AssertionError("the start question was never reached")


@contextlib.contextmanager
def served():
    uvicorn = pytest.importorskip("uvicorn")
    world = at_the_start_question()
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


def test_start_with_another_goal_makes_the_next_question_about_that_goal(browser):
    with served() as (url, world):
        page = Page(browser, url)
        try:
            page.choose("setup")
            other = world.needs("page")["next"]["alternatives"][0]
            key = page.page.get_by_role("button", name=other["say"], exact=True)
            page.need("#setup [data-alternative]")
            assert key.count() == 1
            page.hit(key)
            assert page.poll(lambda: len(page.posts("save")) >= 1)
            sent = json.loads(page.posts("save")[-1].post_data)
            assert sent["id"] == "settings" and sent["fields"] == {
                "start_goal": other["save"]["fields"]["start_goal"]
            }, sent  # GR10: the start goal is Settings.start_goal, no rank
            title = other["say"].removeprefix(
                "Start with "
            )  # GR32: 4.7 is answered, so the breakdown names that pillar
            assert page.poll(lambda: title in world.needs("page")["next"]["say"]), world.needs("page")["next"]
            nxt = world.needs("page")["next"]
            assert title in nxt["say"], nxt
            assert page.errors == []
        finally:
            page.close()
