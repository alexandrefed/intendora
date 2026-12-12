"""Step 7e, the page half: the lines a Done that matters adds to `Recorded. Undo`, and `Even just:` on the suggested square's panel (decision 0010 points 3 to 5; the step 7 review, finding 12). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_notice_lines.py

The service half is tests/service/test_rewards.py: a Done that matters answers with `result.reward = {line, milestone, day_line}`, the day's header has `what_mattered_done`, and the suggested-next square's state has `even_just`. This file pins what the person SEES, word for word, at 390 and 1280:
  * the first Done that matters of the day that has a Milestone: `Recorded. Moves [Milestone] forward. [the friendly line] Undo` and, after the Undo key, the day's sentence `That was what mattered today. The rest is extra.`; the Undo key is still the one key of the notice;
  * any later Done that matters the same day, and every Done that does not matter: exactly `Recorded. Undo`;
  * the suggested-next square's panel says `Even just: [its minimum]`; another square's panel does not.
Every word of the friendly line comes from a PLACEHOLDER pool the test writes (never the real pool): `rewards.POOL_FILE` is a temporary file, `rewards.pick` takes its first line and `rewards.draw` is fixed, as in the service tests. The service runs in this process, so the patches reach it.
The grid is `mini_grid()` with the important Habit `h-a` (the suggested square, minimum `One minute.`), the not important Habit `h-b`, the Milestone `m-sail` ("The boat floats") under g-a and the important Steps `h-m` and `h-m2` (GR24: a Habit never hangs under a Milestone) under g-a that also serve `m-sail` by a second link with no position (the way 5.x gives "a thing that serves the nearest Milestone").
"""

import copy
import json
import os
import re
import socket
import tempfile
import threading
from contextlib import contextmanager

import pytest
from support_grid_pages import CLOCK, LOADED_AT, browser_only, chromium, open_page, open_panel, tap, wait_until
from support_polling import poll_until

from conftest import mini_grid, mod

pytestmark = browser_only

VIEWPORTS = [pytest.param("phone", id="390"), pytest.param("desktop", id="1280")]
POOL = ["Placeholder line one.", "Placeholder line two."]
DAY_LINE = "That was what mattered today. The rest is extra."
FIRST = f"Recorded. Moves The boat floats forward. {POOL[0]} Undo"  # a Done on a square that matters but is not the day's first: no day sentence
FIRST_SQUARE = f"Recorded. Undo {DAY_LINE}"  # the Done of the day's first square (h-a), after the Milestone was named


def grid():
    data = copy.deepcopy(mini_grid())
    base = {"important": False, "urgent": False, "owner": "person"}
    for n in data["nodes"]:
        if n["id"] == "h-a":
            n["important"] = True
    data["nodes"] += [
        {
            "id": "m-sail",
            "type": "Milestone",
            "title": "The boat floats",
            "test_of_done": "She floats.",
            "target_date": "2027-03-01",
            **base,
        },
        *[
            {"id": step, "type": "Step", "title": "Sand the hull", **{**base, "important": True}}
            for step in ("h-m", "h-m2")
        ],  # GR24: a Habit never hangs under a Milestone, so the things done that serve the Milestone are Steps (under the goal too, GR27)
    ]
    data["links"] += [
        {
            "type": "SUPPORTS",
            "from": "m-sail",
            "to": "g-a",
            "reason": "She has to float first.",
            "position": 4,
            "rank": 4,
        },
        *[
            link
            for at_, step in enumerate(("h-m", "h-m2"), 5)
            for link in (
                {
                    "type": "SUPPORTS",
                    "from": step,
                    "to": "g-a",
                    "reason": "Sanding is the daily part.",
                    "position": at_,
                    "rank": at_,
                },
                {"type": "SUPPORTS", "from": step, "to": "m-sail", "reason": "Sanding moves the boat on.", "rank": 1},
            )
        ],
    ]
    return data


@contextmanager
def serve(tmp_path, monkeypatch, lines=None, draw=0.99):
    uvicorn = pytest.importorskip("uvicorn")
    rewards = mod("ops.rewards")
    pool = tmp_path / "reward_lines.json"
    pool.write_text(
        json.dumps(
            {
                "config": {},
                "special": {},
                "arcs": [],
                "pool": [
                    {"id": f"p{i}", "category": "core_dry", "text": x, "safe_on_low_day": True, "min_seen": 0}
                    for i, x in enumerate(lines or POOL)
                ],
            }
        )
    )  # decision 0016's structured file, placeholder pool lines only
    monkeypatch.setattr(rewards, "POOL_FILE", pool)
    monkeypatch.setattr(rewards, "pick", lambda pool_lines: pool_lines[0])
    monkeypatch.setattr(rewards, "draw", lambda: draw)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(os.path.join(tempfile.mkdtemp(dir=tmp_path), "store"))
    mod("loader").load_grid(store, grid(), now=LOADED_AT)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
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


@pytest.fixture
def service(tmp_path, monkeypatch):
    with serve(tmp_path, monkeypatch) as url:
        yield url


def notice(page):
    return re.sub(r"\s+", " ", page.evaluate("(document.getElementById('notice') || {}).textContent || ''")).strip()


def press_done(page, node_id, phone):
    """Open the square's panel, press Done, and return the notice once the write has been answered and shown."""
    open_panel(page, f'[data-view="overview"] [data-node="{node_id}"]', phone)
    key = page.locator('[role="dialog"] button[data-action="done"]')
    assert key.count() == 1, f"{node_id} has no single Done key"
    # An earlier Done leaves its own `Recorded. Undo` up for 10 seconds; mark its Undo key so only a notice drawn after this press counts.
    page.evaluate("window.__oldUndo = document.querySelector('#notice button[data-action=\"undo\"]')")
    with page.expect_response(lambda r: "/api/ops/record_event" in r.url and r.request.method == "POST", timeout=4000):
        tap(page, key.first, phone)
    fresh = "(() => { const u = document.querySelector('#notice button[data-action=\"undo\"]'); return !!u && u !== window.__oldUndo; })()"
    assert wait_until(lambda: page.evaluate(fresh) and notice(page).startswith("Recorded.")), (
        "the page shows no new Recorded notice after the write"
    )
    return notice(page)


# ---------------------------------------------------------------- the first Done that matters, with the Milestone
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_first_done_that_matters_says_the_milestone_the_friendly_line_and_the_days_sentence_word_for_word(
    browser, service, viewport
):
    phone = viewport == "phone"
    context, page = open_page(browser, service, viewport)
    try:
        assert press_done(page, "h-m", phone) == FIRST
        assert page.locator('#notice button[data-action="undo"]').count() == 1, "the notice lost its Undo key"
        assert press_done(page, "h-a", phone) == FIRST_SQUARE, (
            "the day's sentence did not come on the Done of the day's first square"
        )
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_later_done_that_matters_the_same_day_says_only_recorded_undo(
    browser, service, viewport
):  # the twin: no Milestone, no line, no sentence again
    phone = viewport == "phone"
    context, page = open_page(browser, service, viewport)
    try:
        assert press_done(page, "h-m", phone) == FIRST
        assert press_done(page, "h-m2", phone) == "Recorded. Undo"
        assert press_done(page, "h-a", phone) == FIRST_SQUARE  # the day's first square: the sentence comes once, here
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_done_that_does_not_matter_says_only_recorded_undo_and_leaves_the_firsts_for_the_one_that_does(
    browser, service, viewport
):
    phone = viewport == "phone"
    context, page = open_page(browser, service, viewport)
    try:
        # the store's very first Done carries its sentence whatever it is; it is the second, that does not matter, that says only this
        assert press_done(page, "h-a", phone) == f"Recorded. {POOL[0]} Undo {DAY_LINE}"
        assert press_done(page, "h-b", phone) == "Recorded. Undo"
        assert (
            press_done(page, "h-m", phone) == "Recorded. Moves The boat floats forward. Undo"
        )  # the line came once today, with the first Done
    finally:
        context.close()


def test_a_first_done_that_matters_with_no_milestone_says_the_line_and_the_sentence_but_no_milestone(browser, service):
    context, page = open_page(browser, service, "phone")
    try:
        assert press_done(page, "h-a", True) == f"Recorded. {POOL[0]} Undo {DAY_LINE}"
        assert press_done(page, "h-m", True) == "Recorded. Moves The boat floats forward. Undo", (
            "the Milestone is still named once the day has had a Done that matters without one"
        )
    finally:
        context.close()


def test_the_words_come_from_the_pool_file_and_not_from_the_page(browser, tmp_path, monkeypatch):
    with serve(tmp_path, monkeypatch, lines=["Another placeholder, only in the file."]) as url:
        context, page = open_page(browser, url, "phone")
        try:
            assert (
                press_done(page, "h-m", True)
                == "Recorded. Moves The boat floats forward. Another placeholder, only in the file. Undo"
            )
        finally:
            context.close()


# ---------------------------------------------------------------- Even just
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_suggested_squares_panel_says_even_just_its_minimum_and_no_other_panel_does(browser, service, viewport):
    phone = viewport == "phone"
    context, page = open_page(browser, service, viewport)
    try:
        panel = open_panel(page, '[data-view="overview"] [data-node="h-a"]', phone)
        text = re.sub(r"\s+", " ", panel.inner_text())
        assert "Even just: One minute." in text, text
        page.keyboard.press("Escape")
        wait_until(
            lambda: (
                page.locator('[role="dialog"]').count() == 0 or not page.locator('[role="dialog"]').first.is_visible()
            )
        )
        other = open_panel(page, '[data-view="overview"] [data-node="h-b"]', phone)
        assert "Even just" not in other.inner_text(), "a square that is not the suggested one offers its minimum"
    finally:
        context.close()
