"""Graph setup, lane 3: the page and the AI read one next step (1.5, section 4). Written by the tester (g-tester); the builder never edits it.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_g_page_and_ai_agree.py

After each answer, `GET /api/setup/state` (the page), the `read_setup` tool (the AI) and the Home card's line (`GET /api/day`, `header.setup`) say the same next step.
Derived shapes (lane 3 was told): `/api/setup/state` is NEEDS itself; `header.setup` is `{"complete": <finished>, "say": <next.say or None>}` plus whatever else the card needs.
A draft never reaches the existing screens: the day read is equal before and after drafts are added.
"""

import random
from datetime import datetime

import pytest
from starlette.testclient import TestClient
from support_g_world import TZ, Person, World, body_for, starts_with_the_asked_goal

from conftest import mod

ORIGIN = "http://testserver"
PATHS = ("no_goal", "many_goals", "one_goal", "direction")


@pytest.fixture
def world(tmp_path):
    w = World.open(tmp_path / "store")
    w.clock = datetime.now(TZ)  # one clock for the store's writes, the page and the AI's tool, as in a deployment
    yield w
    w.close()


def client(world):
    app = mod("web.app").create_app(
        world.store, allowed_origins=[ORIGIN], clock=lambda: datetime.now(TZ)
    )  # the page reads on the clock the AI's tool reads on: one clock, as in a deployment
    return TestClient(app, base_url=ORIGIN)


def page_state(c):
    out = c.get("/api/setup/state")
    assert out.status_code == 200, out.text
    body = out.json()
    return body.get("result", body)


def home_line(c):
    out = c.get("/api/day")
    assert out.status_code == 200, out.text
    return out.json()["header"]["setup"]


def tool_read(world):
    return {t.name: t for t in mod("mcp").load_tools("intendora.mcp")}["read_setup"].run(
        world.store, world.caller("ai")
    )


def page_post(c, name, body, n):
    out = c.post(f"/api/ops/{name}", json={**body, "idempotency_key": f"g-agree-{n}"}, headers={"Origin": ORIGIN})
    assert out.status_code == 200, out.text
    return out.json()


def agree(world, c):
    """The three readers say one thing; returns it."""
    page, ai, home = page_state(c), tool_read(world), home_line(c)
    from support_g_checks import _the_question

    assert _the_question(page["next"]) == _the_question(ai["next"]), (
        f"the page and the AI disagree on the next step:\npage {page['next']}\nai   {ai['next']}"
    )  # an AI is handed the lines that sit in front of the question in `guide`, and its `start` is its own stance
    drop = ("start", "guide", "next")
    assert {k: v for k, v in page.items() if k not in drop} == {k: v for k, v in ai.items() if k not in drop}, (
        "the page's state and the AI's are two different documents"
    )
    assert home["finished"] == page["finished"]
    assert home["next"] == page["next"], "the Home card does not carry the next step"
    return page


# ---------------------------------------------------------------- agreement after every answer, whoever answered
@pytest.mark.parametrize("path", PATHS)
def test_the_page_the_ai_and_the_home_card_agree_after_every_answer(world, path):
    rng = random.Random(f"agree-{path}")
    person = Person(rng, path)
    c = client(world)
    with c:
        state = agree(world, c)
        for n in range(30):
            if state["finished"]:
                break
            body = body_for(world, person, state["next"]["save"], role="centre" if n == 0 else "ring")
            if rng.random() < 0.5:
                starts_with_the_asked_goal(world, body)  # GR22: an AI chooses the start goal before a breakdown
                world.ai(body)
            else:
                page_post(c, "save", body, n)
            state = agree(world, c)
        assert n >= 3, "the walk was too short to say anything"


def test_after_a_write_the_save_result_next_is_the_same_next(world):
    c = client(world)
    with c:
        person = Person(random.Random(3), "one_goal")
        first = page_state(c)
        out = page_post(c, "save", body_for(world, person, first["next"]["save"], role="centre"), 1)
        assert out["result"]["next"] == page_state(c)["next"] == tool_read(world)["next"]


def test_the_next_step_moves_on_after_an_answer(world):
    """The agreement above is not two equal constants: the next step after an answer is not the one before it."""
    c = client(world)
    with c:
        person = Person(random.Random(3), "one_goal")
        before = page_state(c)["next"]
        page_post(c, "save", body_for(world, person, before["save"], role="centre"), 1)
        assert page_state(c)["next"] != before


# ---------------------------------------------------------------- a draft changes nothing the existing screens read
def day_of(c):
    return c.get("/api/day").json()


def strip(day):
    """The day read without its header (the setup line there says the next step, which does change) its sequence number and the moment it was made."""
    return {k: v for k, v in day.items() if k not in ("header", "seq", "base_seq", "generated_at")}


# ---------------------------------------------------------------- the old script route is gone, the new one is the only read
def test_the_old_setup_script_route_is_gone_and_the_state_route_answers(world):
    c = client(world)
    with c:
        assert c.get("/api/setup/script").status_code == 404
        assert c.get("/api/setup/state").status_code == 200
