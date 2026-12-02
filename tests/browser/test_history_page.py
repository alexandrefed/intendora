# ruff: noqa: F811  (the fixture `browser` comes from support_page_steps and is used by name)
"""Step 10e2: he reads History for a day and reverses a row (Story 9.5; the mock-up view "1. History for a day"; EXPERIENCE.md menu row `History`; architecture 8.4). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never
edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_history_page.py

Spec wording tested (Story 9.5): "each row is one low key with the actor, `through [AI name]` where it applies, the time, the action and the node"; "a reversible event, when `Reverse` is chosen ... a compensating event"; "an achieved Goal or Milestone
offers `Reopen`, which shows its effect on the successor before running the reopen of Story 8.5"; "a `changed` event ... if the title was changed again since, the reversal is refused with `This was changed again since. Reverse the later change
first.`"; "`note_shown` bookkeeping is hidden unless the person asks for it"; the node's check: "History for a day lists actor, door and wording; Reverse and Reopen rows work". EXPERIENCE.md: reachable from the menu (`History`) and from a
square's panel (`History`, one of the node's own actions).

The reads and writes: `GET /api/history?day=YYYY-MM-DD` (or `?node_id=`), each event `{id, seq, kind, op, actor, via, day, at, node_id, wording, reversed_by, cannot_reverse}` (the last two are asked of the server by `tests/service/test_history_day.py`),
`POST /api/ops/reverse_event {event_id, idempotency_key}`, `POST /api/ops/reopen {node_id, idempotency_key}`, `GET /api/connections` (an `ai:<id>` door is shown as the AI's name).

DOM contract the builder implements (derived: the spec names the words, not the hooks):
  * Menu row `[data-item="history"]` (`History`); choosing it opens `[data-view="history"]` (role region, named `History`) with a day field `input[data-field="day"]` (type date, today's day), and one low-key
    `[data-history-event="<event id>"]` per event of that day, newest first, `note_shown` bookkeeping never listed. A row's text holds the actor as the server's wording gives it, `through <AI name>` where the door is an AI, the time `HH:MM`
    in the person's time zone, and the wording. Changing the day field reads that day.
  * A row that can be reversed (`cannot_reverse` null) has one `button[data-action="reverse"]` (`Reverse`, at least 44 px high). A tap sends ONE `reverse_event` `{event_id, idempotency_key}` and nothing else; the row then reads reversed
    (`data-reversed="true"`, the word `Reversed`, no key) and the answer's event is listed at the top.
  * A row that cannot be reversed shows the server's own sentence from `cannot_reverse` and offers no key: `This was already undone.` for a reversed event, `Record it again instead.` for an undo, and `This was changed again since. Reverse the
    later change first.` for a change that changed again; it carries `data-reversed="true"` when it was reversed.
  * A confirmed (achieved) Milestone's row offers `button[data-action="reopen"]` (`Reopen`) instead of Reverse. A tap shows what it does to the successor (the successor's title) and `button[data-action="confirm-reopen"]`; that sends ONE `reopen`
    `{node_id, idempotency_key}`; the row then reads reversed.
  * A square's panel has its `History` key (`button[data-action="history"]`): it opens the same view for that square's events (`?node_id=`), listing that square's rows and no other square's.
  * No sideways scroll at 390 px; a read sends no write.
"""

import re
from datetime import datetime

import pytest
from support_page_steps import (  # noqa: F401  (`browser` is a fixture used by name)
    BROWSER,
    MONDAY,
    PHONE,
    TZ,
    VIEWPORTS,
    Page,
    browser,
    record,
    service,
    tall_enough,
)

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

VIEW = '[data-view="history"]'
ROW = f"{VIEW} [data-history-event]"
AGAIN = "This was changed again since. Reverse the later change first."
ALREADY = "This was already undone."
RECORD_AGAIN = "Record it again instead."
SUCCESSOR_TITLE = "Second dinner, for six"
IDS = {}


def at(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=TZ)


def seed(store):
    walker = mod("ops.connections").connect_ai(store, {"name": "Walker"}, actor="person", via="web", now=at(7, 9))[
        "result"
    ]["connection"]
    IDS["clean"] = record(
        store, "s-clean-out", via=f"ai:{walker['id']}", connection=walker["id"], now=at(7, 9, 5), key="h-clean"
    )
    mod("ops.shown").note_shown(
        store, {"what": "morning_strip", "idempotency_key": "h-note"}, actor="person", via="web", now=at(7, 9, 30)
    )
    IDS["supper"] = record(store, "h-cook-supper", now=at(7, 9, 40), key="h-supper")
    out = mod("ops.record").reverse_event(
        store, {"event_id": IDS["supper"], "idempotency_key": "h-rev"}, actor="person", via="web", now=at(7, 9, 45)
    )
    IDS["undone"] = out["result"]["event_id"]
    IDS["agent"] = record(store, "s-buy-knife", actor="agent:scribe", via="cli", now=at(7, 9, 50), key="h-agent")
    for n, (title, minute) in enumerate((("Three suppers, one week", 55), ("Three suppers in a week", 56)), 1):
        version = next(
            s["seq"]
            for s in mod("ops.day").read_day(store, now=at(7, 9, minute))["nodes"]
            if s["node_id"] == "m-cook-three"
        )
        made = mod("ops.nodes").edit_node(
            store,
            {
                "node_id": "m-cook-three",
                "version": version,
                "fields": {"title": title},
                "idempotency_key": f"h-edit{n}",
            },
            actor="person",
            via="web",
            now=at(7, 9, minute),
        )
        IDS[f"edit{n}"] = (
            made["result"]["event_id"] if "result" in made and "event_id" in made["result"] else made["events"][0]["id"]
        )
    mod("ops.confirm").confirm_achieved(
        store,
        {"node_id": "m-dinner-party", "outcome": "yes", "idempotency_key": "h-conf"},
        actor="person",
        via="web",
        now=at(7, 9, 59),
    )
    IDS["achieved"] = store.query(
        "MATCH (e:Event {kind:'achieved'})-[:ON]->(:Node {id:'m-dinner-party'}) RETURN e.id AS id"
    )[0]["id"]
    IDS["yesterday"] = record(store, "h-cook-supper", now=at(6, 18), key="h-yesterday")


def open_history(p):
    p.choose("history")
    p.need(ROW)


def row(p, event_id):
    return p.page.locator(f'{VIEW} [data-history-event="{event_id}"]')


def text_of(p, event_id):
    return " ".join(row(p, event_id).inner_text().split())


def order(p):
    return p.page.eval_on_selector_all(ROW, "els => els.map(e => e.dataset.historyEvent)")


# ---------------------------------------------------------------- the day, from the menu
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_menu_opens_history_for_today_newest_first_with_actor_door_time_and_wording_and_no_bookkeeping(
    browser, viewport
):
    with service(seed=seed) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            open_history(p)
            region = p.page.locator(VIEW)
            assert region.get_attribute("role") == "region"
            assert p.page.locator(f'{VIEW} input[data-field="day"]').input_value() == "2026-12-07"
            ids = order(p)
            assert IDS["yesterday"] not in ids, "an event of another day is listed"
            listed = [IDS[k] for k in ("achieved", "edit2", "edit1", "agent", "undone", "supper", "clean")]
            assert [i for i in ids if i in listed] == listed, f"not newest first: {ids}"
            clean = text_of(p, IDS["clean"])
            assert "through Walker" in clean and "09:05" in clean and "s-clean-out" not in clean, (
                clean
            )  # the AI's name, the time, the wording (the node's title)
            assert "Clear out the shelf of expired jars" in clean
            agent = text_of(p, IDS["agent"])
            assert "scribe" in agent and "09:50" in agent, agent
            assert not [t for t in p.page.locator(ROW).all_inner_texts() if "changed the settings" in t], (
                "the page's own note is listed"
            )
            if p.phone:
                assert p.no_sideways_scroll()
            p.settle()
            assert p.writes() == [] and p.errors == []
        finally:
            p.close()


def test_a_chosen_day_reads_that_day(browser):
    with service(seed=seed) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            open_history(p)
            p.page.locator(f'{VIEW} input[data-field="day"]').fill("2026-12-06")
            assert p.poll(lambda: order(p) == [IDS["yesterday"]]), order(p)
        finally:
            p.close()


# ---------------------------------------------------------------- reversing a row
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_reverse_sends_one_reverse_event_and_the_row_then_reads_as_reversed(browser, viewport):
    with service(seed=seed) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            open_history(p)
            key = row(p, IDS["clean"]).locator('button[data-action="reverse"]')
            assert key.count() == 1 and key.inner_text().strip() == "Reverse" and tall_enough(key.bounding_box())
            answer = p.hit_and_wait_for(key, "reverse_event")
            assert answer["ok"] is True, answer
            p.settle()
            assert len(p.writes()) == 1
            sent = p.body_of(p.posts("reverse_event")[0])
            assert (
                sent["event_id"] == IDS["clean"]
                and sent["idempotency_key"]
                and set(sent) == {"event_id", "idempotency_key"}
            ), sent
            assert p.poll(lambda: row(p, IDS["clean"]).get_attribute("data-reversed") == "true")
            assert "Reversed" in text_of(p, IDS["clean"]) and row(p, IDS["clean"]).locator("button").count() == 0
            assert order(p)[0] == answer["events"][0]["id"], "the compensating event is listed at the top"
            assert p.board_same() and p.errors == []
        finally:
            p.close()


def test_a_row_that_cannot_be_reversed_says_why_in_the_servers_words_and_offers_nothing(browser):
    with service(seed=seed) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            open_history(p)
            for key, words in (("supper", ALREADY), ("undone", RECORD_AGAIN), ("edit1", AGAIN)):
                assert words in text_of(p, IDS[key]), (key, text_of(p, IDS[key]))
                assert row(p, IDS[key]).locator("button").count() == 0, f"{key} offers a key it cannot use"
            assert row(p, IDS["supper"]).get_attribute("data-reversed") == "true"
            assert row(p, IDS["edit2"]).locator('button[data-action="reverse"]').count() == 1, (
                "the later change can be reversed (the twin)"
            )
            p.settle()
            assert p.writes() == []
        finally:
            p.close()


# ---------------------------------------------------------------- reopening a confirmation
def test_reopen_shows_its_effect_on_the_successor_then_sends_one_reopen_and_the_row_reads_reversed(browser):
    with service(seed=seed) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            open_history(p)
            assert row(p, IDS["achieved"]).locator('button[data-action="reverse"]').count() == 0, (
                "a confirmation is reopened, not just reversed"
            )
            key = row(p, IDS["achieved"]).locator('button[data-action="reopen"]')
            assert key.count() == 1 and key.inner_text().strip() == "Reopen"
            p.hit(key)
            p.need(f'{VIEW} button[data-action="confirm-reopen"]')
            assert SUCCESSOR_TITLE in p.visible_text(VIEW), "the effect on the successor is not shown first"
            p.settle()
            assert p.writes() == [], "reopening ran before it was confirmed"
            answer = p.hit_and_wait_for(f'{VIEW} button[data-action="confirm-reopen"]', "reopen")
            assert answer["ok"] is True, answer
            sent = p.body_of(p.posts("reopen")[0])
            assert sent["node_id"] == "m-dinner-party" and sent["idempotency_key"] and len(p.writes()) == 1, sent
            assert p.poll(lambda: row(p, IDS["achieved"]).get_attribute("data-reversed") == "true")
            assert svc.store.query("MATCH (n:Node {id:'m-dinner-party'}) RETURN n.status AS s")[0]["s"] != "achieved"
        finally:
            p.close()


# ---------------------------------------------------------------- from a square's panel
def test_a_squares_panel_opens_the_history_of_that_square_only(browser):
    with service(seed=seed) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            p.open_panel("s-clean-out")
            key = p.page.locator('[role="dialog"] button[data-action="history"]')
            p.need('[role="dialog"] button[data-action="history"]')
            assert key.count() == 1
            from support_panel_and_notice_pages import press_key, settle

            settle(
                p.page
            )  # the sheet is still sliding in when the panel appears: wait for its peek before reaching for its handle
            # the panel opens at its peek and History stands below the fold: the sheet is lifted the way a person does
            press_key(p.page, "history", p.phone)
            p.need(ROW)
            ids = order(p)
            assert IDS["clean"] in ids and IDS["supper"] not in ids and IDS["agent"] not in ids, ids
            assert re.search(r"Clear out the shelf", p.visible_text(VIEW))
        finally:
            p.close()
