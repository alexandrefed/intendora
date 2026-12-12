"""15d2, the calm question for a passed date and a research Step's yes or no, as a screen (Story 10.4; FR-43; A-6, A-15; views-2026-11-24/lists-and-states.html, view "6. A passed date"). BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/.

Run on the box:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_passed_date.py     (each test at 390 touch and at 1280)
No service test is needed: the page reads the node's `target_date`, `due_date`, `decision`, `decision_answer`, `date_question_for`, `archived_at` from `GET /api/node/<id>` and today from the day it already holds, and 15d1's two operations
and `note_shown` (15n) are on main. The tests read the store through the same door.

DOM contract (derived; the story names the words, the tests rely on exactly these names):
  * The question sits in the single square's details (the view `[data-view="square"]` that `Details` opens in the panel), in a block `[data-question="date"]` (a Goal or Milestone whose `target_date` has passed and whose `date_question_for` is not that date)
    or `[data-question="research"]` (a Step with a `decision` whose `due_date` has passed and no `decision_answer`). Its words are exactly the story's:
      Milestone  `The target date has passed. Change the plan, re-date with a reason, shrink it, or drop it?`
      centre     `The target date has passed. Change the plan, re-date with a reason, shrink it, or rethink the goal?`
      research   `Time is up: what is the yes or no?` (the Step's decision is shown with it)
  * The choices are `button[data-answer=<change_plan|redate|shrink|drop|rethink|yes|no>]`, in this order, labelled `Change the plan`, `Re-date`, `Shrink`, `Drop` (centre: ..., `Rethink the goal`), `Yes`, `No`.
  * `Re-date` opens `input[type=date]` and a `textarea` (the reason) and `button[data-action="save-redate"]`; saving without a reason shows `[role=alert]` `Write a reason before saving the new date.` and sends nothing.
  * Painting the question calls `note_shown` (what `date_question` or `research_question`, targets `[id]`) once; a choice sends `answer_date_question` or `answer_research` and the page shows `Recorded. Undo` in `#notice`, whose Undo reverses it.
  * The square keeps its look: its accessible name says nothing of a late date.
Today in the page is 2026-12-07. The grid is the 7b/7c/7d one (`support_grid_pages.edit_grid`) with these dates put on it in the store: the Milestone `m-cook-three` 2026-12-01 (passed), the centre `g-kitchen` 2026-12-02, the research Step `s-clean-out` due 2026-12-03 (a decision put on it),
beside two that must stay quiet: `m-dinner-party` (2027-01-31, not passed; on the overview) and `s-x7` (due 2026-12-05, passed, no decision).
"""

import json
import re
import socket
import threading
import time
import urllib.request
from contextlib import contextmanager
from datetime import date

import pytest
from support_grid_pages import (
    CLOCK,
    LOADED_AT,
    at_view,
    browser_only,
    choose,
    chromium,
    demo_grid,
    edit_grid,
    open_page,
    open_panel,
    tap,
)

from conftest import mod

pytestmark = browser_only

MILESTONE_Q = "The target date has passed. Change the plan, re-date with a reason, shrink it, or drop it?"
CENTRE_Q = "The target date has passed. Change the plan, re-date with a reason, shrink it, or rethink the goal?"
RESEARCH_Q = "Time is up: what is the yes or no?"
NEEDS_REASON = "Write a reason before saving the new date."
NEW_DATE = "2026-12-20"
REASON = "The supplier moved the delivery."


@contextmanager
def serve_dates(tmp_path):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, edit_grid(demo_grid()), now=LOADED_AT)
    for node_id, field, day in (
        ("m-cook-three", "target_date", date(2026, 12, 1)),
        ("g-kitchen", "target_date", date(2026, 12, 2)),
        ("s-clean-out", "due_date", date(2026, 12, 3)),
        ("s-x7", "due_date", date(2026, 12, 5)),
    ):
        rows = store.query(
            f"MATCH (n:Node {{id: $id}}) SET n.{field} = $d RETURN n.id AS id", {"id": node_id, "d": day}
        )
        assert len(rows) == 1, node_id
    store.query("MATCH (n:Node {id: 's-clean-out'}) SET n.decision = 'Is the shelf worth keeping?' RETURN n.id AS id")
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        thread.join(0.05)
    assert server.started, "the service did not start"
    try:
        yield url, store
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


@pytest.fixture(params=["phone", "desktop"])
def scene(request, tmp_path):
    with serve_dates(tmp_path) as (url, store), chromium() as browser:
        context, page = open_page(browser, url, request.param)
        page.posts = []
        page.on(
            "request",
            lambda r: (
                page.posts.append((r.url.split("/api/ops/")[-1].split("?")[0], json.loads(r.post_data or "{}")))
                if r.method == "POST" and "/api/ops/" in r.url
                else None
            ),
        )
        page.base = url
        yield page, store, request.param == "phone"
        context.close()


def pause(page, ms=50):
    page.evaluate("(ms) => new Promise((r) => setTimeout(r, ms))", ms)


def until(page, check, seconds=4.0):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        pause(page)
    return bool(check())


def node(page, node_id):
    return json.load(urllib.request.urlopen(f"{page.base}/api/node/{node_id}"))["node"]


def open_details(page, phone, node_id):
    open_panel(page, f'[role="gridcell"][data-node="{node_id}"]', phone)
    choose(page, "Details", phone)
    at_view(page, "square")
    assert page.locator('[data-view="square"]').get_attribute("data-node") == node_id
    return page.locator('[data-view="square"]')


def back(page, phone):
    tap(page, page.get_by_role("button", name="Back"), phone)
    at_view(page, "overview")


def question(view, kind="date"):
    return view.locator(f'[data-question="{kind}"]')


def shown(page, what):
    return [b for op, b in page.posts if op == "note_shown" and b.get("what") == what]


def answers(page, op):
    return [b for op_, b in page.posts if op_ == op]


def undo(page, phone):
    button = page.locator('#notice button[data-action="undo"]')
    assert until(page, lambda: button.count() == 1), "no Undo in the notice"
    assert page.locator("#notice").inner_text().startswith("Recorded.")
    tap(page, button, phone)


# ---------------------------------------------------------------- the question and who gets it
def test_a_milestone_whose_date_passed_asks_once_calmly_with_four_choices_in_order_and_the_quiet_ones_ask_nothing(
    scene,
):
    page, _, phone = scene
    view = open_details(page, phone, "m-cook-three")
    asked = question(view)
    assert until(page, lambda: asked.count() == 1), "no question on a Milestone whose date passed"
    assert MILESTONE_Q in asked.inner_text()
    buttons = asked.locator("button[data-answer]")
    assert buttons.evaluate_all("els => els.map(e => [e.dataset.answer, e.textContent.trim()])") == [
        ["change_plan", "Change the plan"], ["redate", "Re-date"], ["shrink", "Shrink"], ["drop", "Drop"],
    ]  # fmt: skip
    label = page.locator('[role="gridcell"][data-node="m-cook-three"]').first.get_attribute("aria-label") or ""
    assert not any(w in label.lower() for w in ("late", "overdue", "passed", "missed")), label
    back(page, phone)
    quiet = open_details(page, phone, "m-dinner-party")  # its date (31 Jan) has not passed: the twin
    assert question(quiet).count() == 0 and question(quiet, "research").count() == 0
    back(page, phone)
    plain = open_details(page, phone, "s-x7")  # a Step with a passed date and no decision is not asked
    assert question(plain).count() == 0 and question(plain, "research").count() == 0


def test_the_question_is_noted_when_it_is_painted_and_never_asked_a_second_time(scene):
    page, _, phone = scene
    assert node(page, "m-cook-three").get("date_question_for") is None
    view = open_details(page, phone, "m-cook-three")
    assert until(page, lambda: question(view).count() == 1)
    assert until(page, lambda: len(shown(page, "date_question")) == 1)
    assert shown(page, "date_question")[0]["targets"] == ["m-cook-three"]
    assert until(page, lambda: str(node(page, "m-cook-three").get("date_question_for"))[:10] == "2026-12-01")
    back(page, phone)  # dismissed without an answer
    again = open_details(page, phone, "m-cook-three")
    pause(page, 300)
    assert question(again).count() == 0, "asked a second time"
    assert len(shown(page, "date_question")) == 1 and answers(page, "answer_date_question") == []


def test_the_centre_goal_is_asked_with_rethink_in_place_of_drop(scene):
    page, _, phone = scene
    view = open_details(page, phone, "g-kitchen")
    asked = question(view)
    assert until(page, lambda: asked.count() == 1)
    assert CENTRE_Q in asked.inner_text()
    assert asked.locator("button[data-answer]").evaluate_all("els => els.map(e => e.textContent.trim())") == [
        "Change the plan", "Re-date", "Shrink", "Rethink the goal",
    ]  # fmt: skip
    tap(page, asked.locator('button[data-answer="rethink"]'), phone)
    assert until(page, lambda: len(answers(page, "answer_date_question")) == 1)
    assert (
        answers(page, "answer_date_question")[0]["answer"] == "rethink"
        and answers(page, "answer_date_question")[0]["node_id"] == "g-kitchen"
    )


# ---------------------------------------------------------------- the answers, each recorded and undoable
def test_redate_needs_a_reason_then_sets_the_date_and_undo_puts_it_back(scene):
    page, _, phone = scene
    view = open_details(page, phone, "m-cook-three")
    asked = question(view)
    assert until(page, lambda: asked.count() == 1)
    tap(page, asked.locator('button[data-answer="redate"]'), phone)
    save = view.locator('button[data-action="save-redate"]')
    assert until(page, lambda: save.count() == 1)
    view.locator('input[type="date"]').fill(NEW_DATE)
    tap(page, save, phone)  # no reason: refused on the page, nothing sent
    assert until(page, lambda: view.locator('[role="alert"]').count() == 1)
    assert NEEDS_REASON in view.locator('[role="alert"]').inner_text() and answers(page, "answer_date_question") == []
    view.locator("textarea").fill(REASON)  # the twin: with a reason it is sent
    tap(page, save, phone)
    assert until(page, lambda: len(answers(page, "answer_date_question")) == 1)
    assert answers(page, "answer_date_question")[0] == {
        "node_id": "m-cook-three", "answer": "redate", "reason": REASON, "date": NEW_DATE,
        "idempotency_key": answers(page, "answer_date_question")[0]["idempotency_key"],
    }  # fmt: skip
    assert until(page, lambda: str(node(page, "m-cook-three")["target_date"])[:10] == NEW_DATE)
    undo(page, phone)
    assert until(page, lambda: str(node(page, "m-cook-three")["target_date"])[:10] == "2026-12-01")
    assert [op for op, _ in page.posts].count("reverse_event") == 1


def test_drop_archives_the_milestone_and_undo_brings_it_back(scene):
    page, _, phone = scene
    view = open_details(page, phone, "m-cook-three")
    asked = question(view)
    assert until(page, lambda: asked.count() == 1)
    assert node(page, "m-cook-three").get("archived_at") is None
    tap(page, asked.locator('button[data-answer="drop"]'), phone)
    assert until(page, lambda: len(answers(page, "answer_date_question")) == 1)
    assert answers(page, "answer_date_question")[0]["answer"] == "drop"
    assert until(page, lambda: node(page, "m-cook-three").get("archived_at") is not None)
    undo(page, phone)
    assert until(page, lambda: node(page, "m-cook-three").get("archived_at") is None)


def test_change_the_plan_records_the_answer_and_opens_the_milestones_breakdown(scene):
    page, _, phone = scene
    view = open_details(page, phone, "m-cook-three")
    asked = question(view)
    assert until(page, lambda: asked.count() == 1)
    tap(page, asked.locator('button[data-answer="change_plan"]'), phone)
    assert until(page, lambda: len(answers(page, "answer_date_question")) == 1)
    assert answers(page, "answer_date_question")[0]["answer"] == "change_plan"
    at_view(page, "block")  # its breakdown: the block around it holds its own Steps
    assert until(page, lambda: page.locator('[data-view="block"] [data-node="m-shop-list"]').first.is_visible())


def test_shrink_records_the_answer(scene):
    page, _, phone = scene
    view = open_details(page, phone, "m-cook-three")
    asked = question(view)
    assert until(page, lambda: asked.count() == 1)
    tap(page, asked.locator('button[data-answer="shrink"]'), phone)
    assert until(page, lambda: len(answers(page, "answer_date_question")) == 1)
    assert answers(page, "answer_date_question")[0]["answer"] == "shrink"
    assert until(page, lambda: str(node(page, "m-cook-three").get("date_question_for"))[:10] == "2026-12-01")


# ---------------------------------------------------------------- the research Step
def test_a_research_step_asks_yes_or_no_and_the_answer_is_done_and_undo_keeps_the_question_asked(scene):
    page, _, phone = scene
    view = open_details(page, phone, "s-clean-out")
    asked = question(view, "research")
    assert until(page, lambda: asked.count() == 1), "no research question on a Step whose time limit passed"
    assert RESEARCH_Q in asked.inner_text() and "Is the shelf worth keeping?" in asked.inner_text()
    assert asked.locator("button[data-answer]").evaluate_all("els => els.map(e => [e.dataset.answer, e.textContent.trim()])") == [
        ["yes", "Yes"], ["no", "No"],
    ]  # fmt: skip
    assert until(page, lambda: len(shown(page, "research_question")) == 1)
    assert shown(page, "research_question")[0]["targets"] == ["s-clean-out"]
    assert question(view).count() == 0  # it is not a date question
    tap(page, asked.locator('button[data-answer="yes"]'), phone)
    assert until(page, lambda: len(answers(page, "answer_research")) == 1)
    assert (
        answers(page, "answer_research")[0]["node_id"] == "s-clean-out"
        and answers(page, "answer_research")[0]["answer"] == "yes"
    )
    assert until(page, lambda: node(page, "s-clean-out").get("decision_answer") == "yes")
    undo(page, phone)
    assert until(page, lambda: node(page, "s-clean-out").get("decision_answer") is None)
    assert str(node(page, "s-clean-out").get("date_question_for"))[:10] == "2026-12-03"  # B5: the question was asked
    back(page, phone)
    again = open_details(page, phone, "s-clean-out")
    pause(page, 300)
    assert question(again, "research").count() == 0, "asked again after the Undo"


def test_opening_a_milestone_whose_date_has_passed_asks_the_calm_question_in_its_card_and_one_key_goes_to_the_choices(
    scene,
):
    page, _, phone = scene
    open_panel(page, '[role="gridcell"][data-node="m-cook-three"]', phone)
    block = page.locator('[role="dialog"] [data-card-question="date"]')
    assert until(page, lambda: block.count() == 1), "the card does not ask"
    assert MILESTONE_Q in block.inner_text()
    assert not re.search(r"overdue|late|missed", block.inner_text(), re.I)
    tap(page, block.get_by_role("button", name="Answer it"), phone)
    at_view(page, "square")
    assert question(page.locator('[data-view="square"]')).count() == 1
