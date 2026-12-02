# ruff: noqa: F811  (the fixture `browser` comes from support_page_steps and is used by name)
"""Step 9a: he acknowledges or reopens what his agent did, with its evidence, from the square or the list (Story 8.1; EXPERIENCE.md `Awaiting your acknowledgement`; the mock-up view
"8. Marked through your AI, and work awaiting acknowledgement"). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_acknowledge_page.py

Spec wording tested (Story 8.1): "a square with an agent's `done` waiting, when its panel opens, then it reads `Done by [agent]. Awaiting your acknowledgement.`, offers `Review evidence`,
`Acknowledge` as the primary key and `Reopen`, and the evidence is one tap away"; "`Acknowledge` ... one `acknowledged` event with `outcome: accepted` is written with an ACKNOWLEDGES link, the square
rises one level and exactly one event is credited"; "`Reopen` ... one `acknowledged` event with `outcome: reopened` is written, the agent's done never counts, and the square stays where it was"; "an AI
disconnected while its work waits ... the work is marked `from [AI name], disconnected` and can still be acknowledged or reopened"; EXPERIENCE.md: the menu row `Awaiting your acknowledgement` "shows how many
are waiting; it opens the list of agent work, each with its evidence, `Acknowledge` and `Reopen`"; the check of the node: "the menu count drops by one".

The service side is used as it is: POST /api/ops/acknowledge {event_id, outcome: "accept" | "reopen", idempotency_key}; the day's header `agent_work_waiting` and each square's `waiting_ack`.

DOM contract the builder implements (derived: the spec names the words, not the hooks; the tests rely on exactly these):
  * The panel of a square whose state has `waiting_ack` reads `Done by <agent name>. Awaiting your acknowledgement.` (the name is the part of the actor after `agent:` for the command line, the
    connection's name for an AI) and holds `button[data-action="acknowledge"]` (`Acknowledge`, the first key and the primary one), `button[data-action="review_evidence"]` (`Review evidence`) and
    `button[data-action="reopen"]` (`Reopen`), each at least 44 px high. It has no `Done` key. The evidence text is NOT visible until Review evidence is tapped; then it is, in the panel
    (`[data-evidence]`), and nothing is sent.
  * A tap on Acknowledge or Reopen sends ONE `acknowledge` whose `event_id` is the agent's done and whose `outcome` is `accept` or `reopen`, a non-empty `idempotency_key`, and nothing else; the answer's
    patch repaints the square and the menu (`.board` is never replaced); the square rises one level on Acknowledge, stays where it was on Reopen, and in both the hourglass and `waiting_ack` are gone.
  * Menu row `[data-item="awaiting"]` with its count `.count`; choosing it opens `[data-list="awaiting"]` (role region, named `Awaiting your acknowledgement`), one `[data-ack-event="<event id>"]` row per
    waiting piece of work holding the square's title, `Done by <agent>`, the evidence text (shown), and the same two keys `acknowledge` and `reopen`; acting on a row sends the same ONE write, the
    row leaves, the count drops; with none left the list reads `Nothing is waiting for you.` (derived wording).
  * A refusal (`This was already acknowledged.`) shows its own words, the square is as it was, nothing is called saved.
  * Work whose AI was disconnected reads `from <AI name>, disconnected` in the panel and in the list, and can still be acknowledged.
"""

import re

import pytest
from support_page_steps import (  # noqa: F401  (`browser` is a fixture used by name)
    BROWSER,
    DESKTOP,
    MONDAY,
    PHONE,
    VIEWPORTS,
    Page,
    browser,
    node_state,
    record,
    service,
    tall_enough,
)

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

STEP, STEP_TITLE, STEP_EVIDENCE = "s-clean-out", "Clear out the shelf of expired jars", "Counted 14 jars and binned 6."
HABIT, HABIT_TITLE, HABIT_EVIDENCE = "h-cook-supper", "Cook supper", "Cooked the two-pan supper on Tuesday."
AGENT = "scribe"
LIST = '[data-list="awaiting"]'
ROW = f"{LIST} [data-ack-event]"
WAITING_WORDS = f"Done by {AGENT}. Awaiting your acknowledgement."


def seeded(store):
    ids = {}
    ids[STEP] = record(store, STEP, actor=f"agent:{AGENT}", via="cli", evidence=STEP_EVIDENCE)
    ids[HABIT] = record(store, HABIT, actor=f"agent:{AGENT}", via="cli", evidence=HABIT_EVIDENCE)
    seeded.ids = ids


def events_of(store, kind="acknowledged"):
    return store.query(
        "MATCH (a:Event {kind:$k})-[:ON]->(n:Node) OPTIONAL MATCH (a)-[:ACKNOWLEDGES]->(d:Event) "
        "RETURN a.outcome AS outcome, n.id AS node, d.id AS done ORDER BY a.seq",
        {"k": kind},
    )


# ---------------------------------------------------------------- the square's panel
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_panel_of_a_square_with_agent_work_waiting_says_who_and_offers_review_acknowledge_and_reopen(
    browser, viewport
):
    with service(seed=seeded) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            dialog = p.open_panel(STEP)
            text = " ".join(dialog.inner_text().split())
            assert WAITING_WORDS in text, text
            keys = {
                a: dialog.locator(f'button[data-action="{a}"]') for a in ("acknowledge", "review_evidence", "reopen")
            }
            assert all(k.count() == 1 for k in keys.values()), {a: k.count() for a, k in keys.items()}
            assert [keys[a].inner_text().strip() for a in keys] == ["Acknowledge", "Review evidence", "Reopen"]
            assert all(tall_enough(k.bounding_box()) for k in keys.values())
            assert dialog.locator('button[data-action="done"]').count() == 0, (
                "a Done is not offered while the work waits"
            )
            first = dialog.locator("button").evaluate_all("els => els.map(e => e.dataset.action).filter(Boolean)")
            assert first[0] == "acknowledge", f"Acknowledge is the primary key, first: {first}"
            assert STEP_EVIDENCE not in text, "the evidence shows before it was asked for"
            p.settle()
            assert p.writes() == [] and p.errors == []
            p.hit(keys["review_evidence"])
            p.need("[data-evidence]")
            assert STEP_EVIDENCE in " ".join(p.page.locator("[data-evidence]").first.inner_text().split())
            p.settle()
            assert p.writes() == [], "reading the evidence wrote something"
            if p.phone:
                assert p.no_sideways_scroll()
        finally:
            p.close()


def test_a_square_with_nothing_waiting_offers_none_of_the_three_keys_and_the_menu_says_zero(browser):
    with service() as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            dialog = p.open_panel(STEP)
            for action in ("acknowledge", "review_evidence", "reopen"):
                assert dialog.locator(f'button[data-action="{action}"]').count() == 0, action
            assert "Awaiting your acknowledgement" not in " ".join(dialog.inner_text().split())
            p.page.keyboard.press("Escape")
            assert p.menu_count("awaiting") == 0
        finally:
            p.close()


# ---------------------------------------------------------------- acknowledge and reopen from the square
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_acknowledge_writes_one_accepted_event_the_square_rises_and_the_menu_count_drops_by_one(browser, viewport):
    with service(seed=seeded) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            assert p.menu_count("awaiting") == 2
            before = node_state(p.day(), STEP)
            assert (before["waiting_ack"], before["done_today"]) == (True, 0)
            p.open_panel(STEP)
            answer = p.hit_and_wait_for('[role="dialog"] button[data-action="acknowledge"]', "acknowledge")
            assert answer["ok"] is True, answer
            p.settle()
            assert len(p.writes()) == 1
            sent = p.body_of(p.posts("acknowledge")[0])
            assert sent["event_id"] == seeded.ids[STEP] and sent["outcome"] == "accept" and sent["idempotency_key"], (
                sent
            )
            assert set(sent) == {"event_id", "outcome", "idempotency_key"}, sent
            assert events_of(svc.store) == [{"outcome": "accepted", "node": STEP, "done": seeded.ids[STEP]}]
            after = node_state(p.day(), STEP)
            assert (after["waiting_ack"], after["done_today"], after["level"]) == (False, 1, 1.0), after
            assert p.menu_count("awaiting") == 1
            assert p.board_same() and p.errors == []
            assert "Awaiting your acknowledgement" not in p.page.locator(
                f'.board [data-node="{STEP}"]'
            ).first.get_attribute("aria-label")
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_reopen_writes_one_reopened_event_the_square_stays_where_it_was_and_the_menu_count_drops(browser, viewport):
    with service(seed=seeded) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            p.open_panel(HABIT)
            answer = p.hit_and_wait_for('[role="dialog"] button[data-action="reopen"]', "acknowledge")
            assert answer["ok"] is True, answer
            p.settle()
            assert len(p.writes()) == 1
            sent = p.body_of(p.posts("acknowledge")[0])
            assert sent["event_id"] == seeded.ids[HABIT] and sent["outcome"] == "reopen", sent
            assert events_of(svc.store) == [{"outcome": "reopened", "node": HABIT, "done": seeded.ids[HABIT]}]
            after = node_state(p.day(), HABIT)
            assert (after["waiting_ack"], after["done_today"], after["level"]) == (False, 0, 0), (
                "the agent's done never counts"
            )
            assert p.menu_count("awaiting") == 1
            assert p.board_same() and p.errors == []
        finally:
            p.close()


def test_a_work_already_acknowledged_elsewhere_shows_the_refusal_and_calls_nothing_saved(browser):
    with service(seed=seeded) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            p.open_panel(STEP)
            mod("ops.acknowledge").acknowledge(
                svc.store, {"event_id": seeded.ids[STEP], "outcome": "accept", "idempotency_key": "elsewhere-1"},
                actor="person", via="web", now=MONDAY,
            )  # fmt: skip
            p.hit('[role="dialog"] button[data-action="acknowledge"]')
            assert p.poll(lambda: "This was already acknowledged." in p.text(), 4.0), p.text()
            assert len(p.posts("acknowledge")) == 1
            assert len(events_of(svc.store)) == 1, "a second acknowledgement was written"
        finally:
            p.close()


# ---------------------------------------------------------------- the list from the menu
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_menu_opens_the_list_of_waiting_work_with_its_evidence_and_the_two_keys(browser, viewport):
    with service(seed=seeded) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            p.choose("awaiting")
            p.need(LIST)
            region = p.page.locator(LIST)
            assert region.get_attribute("role") == "region"
            name = p.page.evaluate(
                """() => { const d = document.querySelector('[data-list="awaiting"]');
                  const ids = (d.getAttribute('aria-labelledby') || '').split(' ').filter(Boolean);
                  return d.getAttribute('aria-label') || ids.map(i => (document.getElementById(i) || {}).textContent).join(' '); }"""
            )
            assert "Awaiting your acknowledgement" in (name or ""), name
            rows = p.page.locator(ROW)
            assert rows.count() == 2
            for node_id, title, evidence in ((STEP, STEP_TITLE, STEP_EVIDENCE), (HABIT, HABIT_TITLE, HABIT_EVIDENCE)):
                row = p.page.locator(f'{ROW}[data-ack-event="{seeded.ids[node_id]}"]')
                text = " ".join(row.inner_text().split())
                assert title in text and f"Done by {AGENT}" in text and evidence in text, text
                for action, word in (("acknowledge", "Acknowledge"), ("reopen", "Reopen")):
                    key = row.locator(f'button[data-action="{action}"]')
                    assert key.count() == 1 and key.inner_text().strip() == word
                    assert tall_enough(key.bounding_box()), key.bounding_box()
            if p.phone:
                assert p.no_sideways_scroll()
            p.settle()
            assert p.writes() == [] and p.errors == []
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_acting_on_a_row_sends_the_same_one_write_the_row_leaves_and_the_count_drops(browser, viewport):
    with service(seed=seeded) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            p.choose("awaiting")
            row = f'{ROW}[data-ack-event="{seeded.ids[STEP]}"]'
            p.need(row)
            answer = p.hit_and_wait_for(f'{row} button[data-action="acknowledge"]', "acknowledge")
            assert answer["ok"] is True, answer
            assert p.poll(lambda: p.page.locator(row).count() == 0), "the row did not leave"
            sent = p.body_of(p.posts("acknowledge")[0])
            assert (sent["event_id"], sent["outcome"]) == (seeded.ids[STEP], "accept")
            assert len(p.writes()) == 1
            assert p.page.locator(ROW).count() == 1
            second = p.hit_and_wait_for(f'{ROW} button[data-action="reopen"]', "acknowledge")
            assert second["ok"] is True
            assert p.poll(lambda: p.page.locator(ROW).count() == 0)
            assert "Nothing is waiting for you." in p.visible_text(LIST)
            assert [e["outcome"] for e in events_of(svc.store)] == ["accepted", "reopened"]
            assert p.menu_count("awaiting") == 0
        finally:
            p.close()


# ---------------------------------------------------------------- an AI that was disconnected while its work waits
def test_work_from_a_disconnected_ai_is_marked_and_can_still_be_acknowledged(browser):
    def seed(store):
        made = mod("ops.connections").connect_ai(store, {"name": "Walker"}, actor="person", via="web", now=MONDAY)[
            "result"
        ]["connection"]
        record(
            store,
            STEP,
            actor=f"agent:{made['slug']}",
            via=f"ai:{made['id']}",
            evidence=STEP_EVIDENCE,
            connection=made["id"],
        )
        mod("ops.connections").revoke_ai(store, {"connection_id": made["id"]}, actor="person", via="web", now=MONDAY)

    with service(seed=seed) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            dialog = p.open_panel(STEP)
            text = " ".join(dialog.inner_text().split())
            assert re.search(r"from Walker, disconnected", text), text
            answer = p.hit_and_wait_for('[role="dialog"] button[data-action="acknowledge"]', "acknowledge")
            assert answer["ok"] is True, answer
            assert events_of(svc.store)[0]["outcome"] == "accepted"
        finally:
            p.close()
