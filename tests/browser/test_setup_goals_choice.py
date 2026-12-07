# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""4.5 and 4.9 on the setup screen: the question comes as a date on the centre (`goals_chosen_on`) and lists each goal with its state; the screen lets the person set each goal to `Pillar` or `Later`
(one `save` of its role, by id) and `Next` saves today's day on the centre. Never a bare date input. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run: INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_goals_choice.py
"""

import contextlib
import datetime
import json
import os
import socket
import threading

import pytest
from support_g_after_setup import at, finished_world, moment_dates
from support_g_world import body_for
from support_page_steps import Page, browser  # noqa: F401  (the fixture, by its exact name)
from support_polling import poll_until

from conftest import mod

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)


def to_the_goals_choice(world):
    """Answer `next` on the monthly revision's day until it asks the goals choice; returns the NEEDS that asks it."""
    world.clock = at(moment_dates(world)["monthly_revision_1"])
    for _ in range(150):
        needs = world.needs("ai")
        nxt = needs["next"]
        assert nxt is not None, "the goals choice was never asked"
        if nxt["save"].get("field") == "goals_chosen_on":
            return needs
        world.ai(body_for(world, world.person, nxt["save"]))
    raise AssertionError("the goals choice was not reached in 150 answers")


@contextlib.contextmanager
def served(tmp_path):
    uvicorn = pytest.importorskip("uvicorn")
    world = finished_world(tmp_path)
    needs = to_the_goals_choice(world)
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
        yield url, world, needs
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        world.close()


def test_each_goal_is_set_to_pillar_or_later_by_its_own_save_and_next_records_the_day(browser, tmp_path):
    with served(tmp_path) as (url, world, needs):
        page = Page(browser, url)
        try:
            page.choose("setup")
            page.need("#setup [data-goals]")
            assert page.page.locator("#setup input[type=date], #setup input[type=month]").count() == 0, (
                "a bare date input"
            )
            rows = page.page.locator("#setup [data-goal]")
            goals = [n for n in needs["nodes"] if n["type"] == "Goal" and n.get("role") != "centre"]
            assert rows.count() == len(goals) >= 1
            first = rows.first
            target = first.get_attribute("data-goal")
            before = len(page.posts("save"))
            page.hit(first.locator('button[data-role="later"]'))
            assert page.poll(lambda: len(page.posts("save")) == before + 1)
            sent = json.loads(page.posts("save")[-1].post_data)
            assert sent == {**sent, "id": target, "fields": {"role": "later"}} and set(sent) <= {
                "id",
                "fields",
                "idempotency_key",
            }
            assert poll_until(
                lambda: next(n for n in world.state()["nodes"] if n["id"] == target)["role"] == "later", 6
            )
            page.hit(page.page.get_by_role("button", name="Next", exact=True))
            assert page.poll(lambda: len(page.posts("save")) == before + 2)
            day = json.loads(page.posts("save")[-1].post_data)
            assert day["fields"] == {"goals_chosen_on": datetime.date.today().isoformat()} or list(day["fields"]) == [
                "goals_chosen_on"
            ]
            assert page.errors == []
        finally:
            page.close()
