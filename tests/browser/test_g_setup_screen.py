"""Graph setup, lane 4: the one small setup screen on a 390-wide page. BROWSER TEST MACHINE ONLY. Written by the tester (g-tester); the builder never edits it.

Skipped unless INTENDORA_BROWSER=1. Run: lockf -k /tmp/intendora-mac-tests.lock env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest -q -p no:cacheprovider tests/browser/test_g_setup_screen.py

The DOM contract (derived: the brief gives the screen's content in words, not its hooks; lane 4 was told these):
  * `#setup` holds the screen. `#setup [data-say]` holds `next.say`, word for word, and nothing else on the screen says a question.
  * the input of the field's kind: a text field (role textbox), tiles for a choice (buttons with aria-pressed), a date field; one primary key named `Next` sends the answer.
  * each saved thing in words: `#setup [data-node="<node id>"]` with the node's title (there is no Keep key, no group and no draft word: see test_k_setup_screen.py).
  * a Goal row has the key `Make this the main goal`; a Habit row has `Move under another pillar`.
  * every write is `POST /api/ops/<save|remove>`; after each answer the page reads `GET /api/setup/state` again; the page also checks the store's stamp (`GET /api/health`) every second or two while it is visible and reads the state again when it moved.
"""

# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
import contextlib
import json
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
PHONE = (390, 844)


@contextlib.contextmanager
def served(seed=None):
    """A blank store (setup not started) under uvicorn on a free port; `seed(world)` runs before the page is served."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    world = World.open(os.path.join(tempfile.mkdtemp(), "store"))
    if seed:
        seed(world)
    app = mod("web.app").create_app(world.store, allowed_origins=[url], clock=lambda: NOW)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started
    try:
        yield url, world
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        world.close()


class Screen:
    def __init__(self, browser, url):
        self.context = browser.new_context(
            viewport={"width": PHONE[0], "height": PHONE[1]}, has_touch=True, is_mobile=True
        )
        self.page = self.context.new_page()
        self.page.set_default_timeout(12000)
        self.errors, self.requests = [], []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("request", lambda r: self.requests.append(r))
        self.page.goto(url + "/app", wait_until="load")
        self.open_questions()

    def open_questions(self):
        """Saved things are on the grid at once, so the questions are under Menu; an empty store shows them first."""
        self.page.wait_for_selector(
            "#setup:visible, .board:visible, .block:visible"
        )  # the board, or the pillar's 3x3 the page starts in
        if not self.page.locator("#setup").is_visible():
            self.page.get_by_role("button", name="Menu").first.tap()
            self.page.locator('#main-menu [data-item="setup"]').tap()
        self.page.wait_for_selector("#setup", state="visible")

    def close(self):
        self.context.close()

    def posts(self, op):
        return [r for r in self.requests if r.method == "POST" and r.url.endswith(f"/api/ops/{op}")]

    def say(self):
        return " ".join(self.page.locator("#setup [data-say]").first.inner_text().split())

    def tap(self, locator):
        loc = self.page.locator(locator) if isinstance(locator, str) else locator
        loc.first.wait_for(state="visible")
        loc.first.tap()

    def answer_with(self, words):
        """Fill what the screen asks for (a textbox with `words`, the first tile of a choice), then tap Next."""
        box = self.page.locator('#setup input[type="text"], #setup textarea, #setup [role="textbox"]')
        if box.count():
            box.first.fill(words)
        tiles = self.page.locator("#setup button[aria-pressed]")
        if tiles.count():
            tiles.first.tap()
        self.tap(self.page.get_by_role("button", name="Next", exact=True))

    def no_sideways_scroll(self):
        return self.page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def state_say(world):
    nxt = world.needs("page")["next"]
    return nxt["say"] if nxt else None


# ---------------------------------------------------------------- the question and the answer
def test_the_screen_shows_the_next_question_word_for_word_fits_390_and_an_answer_moves_it_on(browser):
    with served() as (url, world):
        screen = Screen(browser, url)
        try:
            first = state_say(world)
            assert first and screen.say() == " ".join(first.split()), (
                "the screen does not show next.say as the store says it"
            )
            assert screen.no_sideways_scroll() and screen.errors == []
            for _ in range(6):  # a create may take its title and its choice on two screens
                screen.answer_with("Pass the bar exam in the spring")
                if screen.posts("save"):
                    break
            sent = json.loads(screen.posts("save")[0].post_data)
            assert sent.get("type") == "Goal" or sent.get("id"), sent
            assert poll_until(
                lambda: any(n["title"] == "Pass the bar exam in the spring" for n in world.state()["nodes"]), 6
            ), "the words were not stored"
            assert poll_until(lambda: screen.say() != " ".join(first.split()), 6), (
                "the screen did not move on to the next question"
            )
            assert any(r.url.endswith("/api/setup/state") for r in screen.requests), (
                "the page did not read the state again"
            )
            assert screen.errors == []
        finally:
            screen.close()


# ---------------------------------------------------------------- what is saved, in words
def seed_two_goals(world):
    centre = world.ai({"type": "Goal", "fields": {"title": "Pass the bar exam", "role": "centre"}})["result"]["node"][
        "id"
    ]
    ring = world.ai({"type": "Goal", "fields": {"title": "Learn to steam-bend wood", "role": "pillar"}})["result"][
        "node"
    ]["id"]
    world.ai({"id": ring, "square": "top right", "reason": "It rests my mind"})
    world.ai(
        {"type": "Goal", "fields": {"title": "Walk the coast path", "role": "pillar"}}
    )  # no square: listed, never drawn
    return centre, ring


# ---------------------------------------------------------------- the person's own keys
def test_the_main_goal_key_moves_the_centre_from_the_page(browser):
    with served(seed_two_goals) as (url, world):
        screen = Screen(browser, url)
        try:
            row = screen.page.locator('#setup [data-node="learn-to-steam-bend"]')
            screen.tap(row.get_by_role("button", name="Make this the main goal"))
            assert poll_until(lambda: len(screen.posts("save")) >= 1, 6)
            sent = json.loads(screen.posts("save")[-1].post_data)
            assert sent["id"] == "learn-to-steam-bend" and "centre" in json.dumps(sent)

            def centres():
                return [n["id"] for n in world.state()["nodes"] if n["type"] == "Goal" and n.get("role") == "centre"]

            assert poll_until(lambda: centres() == ["learn-to-steam-bend"], 6), centres()
        finally:
            screen.close()


def test_the_main_goal_key_is_on_a_draft_goal_row_and_not_on_the_rows_of_other_drafts(browser):
    def seed(world):
        centre, _ = seed_two_goals(world)
        world.ai({"type": "Habit", "under": centre, "fields": {"title": "Read ten pages"}})

    with served(seed) as (url, world):
        screen = Screen(browser, url)
        try:
            habit = screen.page.locator('#setup [data-node="read-ten-pages"]')
            assert habit.get_by_role("button", name="Make this the main goal").count() == 0
            assert habit.get_by_role("button", name="Move under another pillar").count() == 1
            goal = screen.page.locator('#setup [data-node="learn-to-steam-bend"]')
            assert goal.get_by_role("button", name="Make this the main goal").count() == 1
            assert goal.get_by_role("button", name="Move under another pillar").count() == 0
        finally:
            screen.close()
