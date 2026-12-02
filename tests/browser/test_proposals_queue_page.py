# ruff: noqa: F811  (the fixture `browser` comes from support_page_steps and is used by name)
"""Step 10d: he decides on each waiting proposal in the Proposals queue with his own reason (Story 9.4; EXPERIENCE.md menu row `Proposals` "its row shows how many are waiting"; the mock-up view
"2. Proposals queue"; Story 7.3's `Use these words`). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_proposals_queue.py

Spec wording tested (Story 9.4): "two proposals waiting, when `Proposals` is opened from the menu (whose row shows 2), then they show one at a time, each marked `Proposed`, as one low key per item, and none appears on the grid
or in a count"; "a proposal, when it opens, then its reason field is empty with the suggested reason beside it and `Use these words`; and `Confirm` with an empty reason is refused"; "`Use these words` ... the link's
`reason_source` is `suggested:<actor>`"; "a proposed Milestone with no date, when it is confirmed, then the app asks for the date and says `This stays a draft until it has a date.` until it is given"; "`Reject` ... every proposal that
builds on it is marked `Depends on a rejected proposal`, to re-link or reject"; "a proposal that waits with `waits_for: session_4`, when the queue lists it, then it shows that it waits for the related Goals and offers to confirm
it once a parent is chosen". The node's check: "outside a session a confirmed proposal creates the node and link; browser: the queue view shows waiting proposals with an empty reason field".

The reads and writes are the ones on main plus what `test_proposals_queue.py` (service) asks of the server: GET /api/proposals?status=waiting (and `depends_on_rejected`), POST /api/ops/decide_proposal
{proposal_id, decision: "confirm" | "reject" | "edit", reason?, use_suggested_reason?, fields?, parent_id?, idempotency_key}. The page's side of the decisions that the server half does not yet have is pinned here by what the page SENDS.

DOM contract the builder implements (derived: the same hooks as the setup screen's proposals, 12c2/12c3, so one component serves both):
  * Menu row `[data-item="proposals"]` (`Proposals`) with its `.count`, the number of waiting proposals; choosing it opens `[data-list="proposals"]` (role region, named `Proposals`) showing ONE
    `[data-proposal="<id>"]` at a time, the oldest first, holding the mark `Proposed`, its title, the suggested reason (as text), ONE empty text field for the person's reason, and the keys `Use these words`, `Confirm`,
    `Edit`, `Reject` (buttons, at least 44 px high, none green and primary). With nothing waiting the region reads `No proposals are waiting.` A decided proposal never shows. No proposal's title is on the grid.
  * `Confirm` with an empty field shows `Say why, in your own words, or use the suggested ones.` and changes nothing in the store. With words it sends ONE `decide_proposal` `{proposal_id, decision: "confirm", reason, idempotency_key}`
    and goes on to the next proposal; the menu count drops by one. `Use these words` puts the suggestion in the field; then `Confirm` sends `use_suggested_reason: true` and NO `reason`.
  * `Reject` sends ONE `decide_proposal` with decision `reject` (and no reason needed). A proposal that builds on a rejected one shows `Depends on a rejected proposal`, offers `Reject` and no `Confirm`.
  * `Edit` turns the title into a field; saving it sends ONE `decide_proposal` `{decision: "edit", fields: {title}}`; the proposal stays waiting and shows the new title.
  * A proposed Milestone with no date: `Confirm` (with words) shows `This stays a draft until it has a date.` and a date field (`input[type="date"]`); once a date is picked `Confirm` sends `fields: {target_date: "YYYY-MM-DD"}`.
  * A proposal with `waits_for: session_4` says it waits for the related Goals (the words `related Goals`) and offers a chooser of parents (`select`, one option per related Goal); `Confirm` sends `parent_id`.
  * No sideways scroll at 390 px; the board is never replaced.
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
    service,
    tall_enough,
)
from support_panel_and_notice_pages import open_panel_of

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

PARENT = "g-pantry"
TITLE_A, TITLE_B = "Order the varnish", "Walk the shelves weekly"
REASON_A, REASON_B, REASON_LINK = (
    "The hull cannot be finished without it.",
    "A small look finds a leak early.",
    "Ordering is what lets this branch move.",
)
OWN = "Because I will not start without it."
REFUSAL = "Say why, in your own words, or use the suggested ones."
DATE_WORDS = "This stays a draft until it has a date."
LIST = '[data-list="proposals"]'
ONE = f"{LIST} [data-proposal]"


def keep_part(store, *keys):
    store.query("MATCH (s:Settings {key:'settings'}) SET s.setup_kept = $k RETURN s.key AS k", {"k": list(keys)})


def who(store):
    made = mod("ops.connections").connect_ai(store, {"name": "Walker"}, actor="person", via="web", now=MONDAY)[
        "result"
    ]["connection"]
    return {"actor": f"agent:{made['slug']}", "via": f"ai:{made['id']}", "connection": made["id"]}


def propose(store, who_, nodes, links=(), session="block", question="5.2", scope=PARENT):
    out = mod("ops.proposals").propose(
        store,
        {"session": session, "question": question, "scope": scope, "nodes": nodes, "links": list(links)},
        now=MONDAY,
        **who_,
    )
    return [p["id"] for p in out["result"]["proposals"]]


def batch(store):
    """A Step, a Habit, and the link of the Step under g-pantry at position 4; the part is kept (outside a session)."""
    keep_part(store, f"block:{PARENT}")
    ids = propose(
        store,
        who(store),
        [
            {"handle": "a", "type": "Step", "title": TITLE_A, "suggested_reason": REASON_A},
            {"handle": "b", "type": "Habit", "title": TITLE_B, "suggested_reason": REASON_B},
        ],
        [{"type": "SUPPORTS", "from": "a", "to": PARENT, "position": 4, "suggested_reason": REASON_LINK}],
    )
    batch.ids = ids
    return ids


def only_step_and_link(store):
    keep_part(store, f"block:{PARENT}")
    batch.ids = propose(
        store,
        who(store),
        [{"handle": "a", "type": "Step", "title": TITLE_A, "suggested_reason": REASON_A}],
        [{"type": "SUPPORTS", "from": "a", "to": PARENT, "position": 4, "suggested_reason": REASON_LINK}],
    )


def milestone(store):
    keep_part(store, f"block:{PARENT}")
    batch.ids = propose(
        store,
        who(store),
        [
            {
                "type": "Milestone",
                "title": "Varnish is on",
                "test_of_done": "Two coats, dry to the touch.",
                "suggested_reason": "It ends the hull work.",
            }
        ],
    )


def candidate(store):
    keep_part(store, "morning-1")
    batch.ids = propose(
        store, who(store), [{"type": "Habit", "title": "A fixed Saturday slot", "suggested_reason": "It worked for the course."}],
        session="morning-1", question="3.1", scope="centre",
    )  # fmt: skip


def status_of(store, pid):
    return store.query("MATCH (p:Proposal {id:$id}) RETURN p.status AS s", {"id": pid})[0]["s"]


def count_of(p):
    """The count on the menu row `Proposals`; a missing row fails as a missing row."""
    p.open_menu()
    p.need('#main-menu [data-item="proposals"] .count')
    return p.menu_count("proposals")


def open_queue(p):
    p.choose("proposals")
    p.need(ONE)


def field(p):
    return p.page.locator(f"{ONE} >> role=textbox")


def key(p, name):
    return p.page.locator(ONE).get_by_role("button", name=name, exact=True)


def shown_title(p):
    return p.page.locator(ONE).first.inner_text()


def nodes_titled(store, title):
    return store.query("MATCH (n:Node {title:$t}) RETURN n.id AS id", {"t": title})


# ---------------------------------------------------------------- the queue shows them one at a time
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_menu_row_counts_the_waiting_proposals_and_opens_them_one_at_a_time_with_an_empty_reason_field(
    browser, viewport
):
    with service(seed=batch) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            assert count_of(p) == 3
            open_queue(p)
            region = p.page.locator(LIST)
            assert region.get_attribute("role") == "region"
            assert p.page.locator(ONE).count() == 1, "the queue shows one proposal at a time"
            text = " ".join(p.page.locator(ONE).first.inner_text().split())
            assert "Proposed" in text and TITLE_A in text and REASON_A in text, text
            assert field(p).count() == 1 and field(p).input_value() == "", "the reason field starts empty"
            for name in ("Use these words", "Confirm", "Edit", "Reject"):
                button = key(p, name)
                assert button.count() == 1 and tall_enough(button.bounding_box()), name
            assert TITLE_A not in p.page.locator(".board").inner_text(), "a proposal is on the grid"
            assert count_of(p) == 3, "opening the queue changed a count"
            p.settle()
            assert p.writes() == [] and p.errors == []
            if p.phone:
                assert p.no_sideways_scroll()
        finally:
            p.close()


def test_with_nothing_waiting_the_queue_says_so_and_a_decided_proposal_never_shows(browser):
    def seed(store):
        batch(store)
        store.query("MATCH (p:Proposal) SET p.status = 'rejected' RETURN count(p) AS n")

    with service(seed=seed) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            assert count_of(p) == 0
            p.choose("proposals")
            p.need(LIST)
            assert p.page.locator(ONE).count() == 0 and "No proposals are waiting." in p.visible_text(LIST)
        finally:
            p.close()


# ---------------------------------------------------------------- confirming
def test_confirm_with_an_empty_field_is_refused_in_words_and_changes_nothing_and_with_words_it_confirms(browser):
    with service(seed=batch) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            open_queue(p)
            nodes_before = svc.store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"]
            p.hit(key(p, "Confirm"))
            assert p.poll(lambda: REFUSAL in p.text()), p.text()
            assert (
                status_of(svc.store, batch.ids[0]) == "waiting"
                and svc.store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"] == nodes_before
            )
            field(p).fill(OWN)
            with p.page.expect_response(lambda r: r.url.endswith("/api/ops/decide_proposal"), timeout=5000) as info:
                p.hit(key(p, "Confirm"))
            assert info.value.json()["ok"] is True, info.value.json()
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_confirming_with_my_own_words_sends_one_write_creates_the_node_and_goes_on_to_the_next(browser, viewport):
    with service(seed=batch) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            open_queue(p)
            field(p).fill(OWN)
            answer = p.hit_and_wait_for(key(p, "Confirm"), "decide_proposal")
            assert answer["ok"] is True, answer
            p.settle()
            assert len(p.posts("decide_proposal")) == 1 and len(p.writes()) == 1
            sent = p.body_of(p.posts("decide_proposal")[0])
            assert (
                sent["proposal_id"] == batch.ids[0]
                and sent["decision"] == "confirm"
                and sent["reason"] == OWN
                and sent["idempotency_key"]
            ), sent
            assert "use_suggested_reason" not in sent, sent
            assert status_of(svc.store, batch.ids[0]) == "confirmed" and len(nodes_titled(svc.store, TITLE_A)) == 1, (
                "the node was not created"
            )
            assert p.poll(lambda: TITLE_B in shown_title(p)), "the next proposal does not show"
            assert count_of(p) == 2
            assert p.board_same() and p.errors == []
        finally:
            p.close()


def test_use_these_words_fills_the_field_and_confirm_sends_the_suggestion_and_no_reason(browser):
    with service(seed=only_step_and_link) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            open_queue(p)
            field(p).fill("It is only a step.")
            p.hit(key(p, "Confirm"))
            assert p.poll(lambda: status_of(svc.store, batch.ids[0]) == "confirmed")
            assert p.poll(lambda: REASON_LINK in p.visible_text(ONE)), "the link's proposal did not follow the node's"
            p.settle()  # the page may still repaint the card once more after the decision's own answer
            p.hit(key(p, "Use these words"))
            assert field(p).input_value() == REASON_LINK
            before = len(p.posts("decide_proposal"))
            answer = p.hit_and_wait_for(key(p, "Confirm"), "decide_proposal")
            assert answer["ok"] is True, answer
            sent = p.body_of(p.posts("decide_proposal")[before])
            assert sent["use_suggested_reason"] is True and "reason" not in sent, sent
            link = svc.store.query(
                "MATCH (:Node)-[r:SUPPORTS]->(:Node {id:$p}) WHERE r.reason = $r RETURN r.reason_source AS s",
                {"p": PARENT, "r": REASON_LINK},
            )
            assert len(link) == 1 and link[0]["s"].startswith("suggested:agent:"), link
        finally:
            p.close()


# ---------------------------------------------------------------- rejecting
def test_reject_sends_one_write_and_what_builds_on_it_says_so_and_can_only_be_rejected(browser):
    with service(seed=only_step_and_link) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            open_queue(p)
            answer = p.hit_and_wait_for(key(p, "Reject"), "decide_proposal")
            assert answer["ok"] is True, answer
            sent = p.body_of(p.posts("decide_proposal")[0])
            assert sent["decision"] == "reject" and sent["proposal_id"] == batch.ids[0], sent
            assert status_of(svc.store, batch.ids[0]) == "rejected" and nodes_titled(svc.store, TITLE_A) == []
            assert p.poll(lambda: "Depends on a rejected proposal" in p.visible_text(LIST)), p.text()
            assert key(p, "Reject").count() == 1 and key(p, "Confirm").count() == 0, (
                "a proposal built on a rejected one cannot be confirmed"
            )
            assert status_of(svc.store, batch.ids[1]) == "depends_on_rejected"
        finally:
            p.close()


# ---------------------------------------------------------------- editing
def test_edit_changes_the_title_sends_one_edit_and_keeps_the_proposal_waiting(browser):
    with service(seed=batch) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            open_queue(p)
            p.hit(key(p, "Edit"))
            title = p.page.locator(f'{ONE} input[data-field="title"], {ONE} [data-field="title"]').first
            p.need(f'{ONE} [data-field="title"]')
            title.fill("Order the varnish today")
            answer = p.hit_and_wait_for(
                p.page.locator(ONE).get_by_role("button", name=re.compile("^(Save|Done)$")), "decide_proposal"
            )
            assert answer["ok"] is True, answer
            sent = p.body_of(p.posts("decide_proposal")[0])
            assert (
                sent["decision"] == "edit"
                and sent["fields"] == {"title": "Order the varnish today"}
                and sent["proposal_id"] == batch.ids[0]
            ), sent
            assert status_of(svc.store, batch.ids[0]) == "waiting"
            assert p.poll(lambda: "Order the varnish today" in shown_title(p))
            assert nodes_titled(svc.store, "Order the varnish today") == []
        finally:
            p.close()


# ---------------------------------------------------------------- a field the block could not carry
def test_a_milestone_with_no_date_asks_for_it_and_confirm_sends_the_date(browser):
    with service(seed=milestone) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            open_queue(p)
            field(p).fill(OWN)
            p.hit(key(p, "Confirm"))
            assert p.poll(lambda: DATE_WORDS in p.text()), p.text()
            date_field = p.page.locator(f'{ONE} input[type="date"]')
            p.need(f'{ONE} input[type="date"]')
            assert nodes_titled(svc.store, "Varnish is on") == [] and status_of(svc.store, batch.ids[0]) == "waiting"
            date_field.fill("2027-03-31")
            answer = p.hit_and_wait_for(key(p, "Confirm"), "decide_proposal")
            assert answer["ok"] is True, answer
            sent = p.body_of(p.posts("decide_proposal")[-1])
            assert sent["fields"] == {"target_date": "2027-03-31"} and sent["reason"] == OWN, sent
            assert len(nodes_titled(svc.store, "Varnish is on")) == 1
        finally:
            p.close()


# ---------------------------------------------------------------- a candidate that waits for the related Goals
def test_a_candidate_that_waits_for_the_related_goals_offers_a_parent_and_confirm_sends_it(browser):
    with service(seed=candidate) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            open_queue(p)
            assert "related Goals" in p.visible_text(ONE), p.visible_text(ONE)
            chooser = p.page.locator(f"{ONE} select")
            p.need(f"{ONE} select")
            assert chooser.locator("option").count() >= 2
            chooser.select_option(PARENT)
            field(p).fill(OWN)
            answer = p.hit_and_wait_for(key(p, "Confirm"), "decide_proposal")
            assert answer["ok"] is True, answer
            sent = p.body_of(p.posts("decide_proposal")[0])
            assert sent["parent_id"] == PARENT and sent["reason"] == OWN, sent
            assert len(nodes_titled(svc.store, "A fixed Saturday slot")) == 1
        finally:
            p.close()


# ---------------------------------------------------------------- a square a waiting proposal touches has a row to it
def test_the_panel_of_a_square_a_proposal_touches_offers_a_row_to_that_proposal_and_another_square_does_not(browser):
    """Story 9.4: "a square that a waiting proposal touches, when its panel opens, then it offers a row to that proposal". The link proposal of the batch touches `g-pantry`
    (its parent); a square nothing touches has no such row. Derived hook: `button[data-action="open_proposal"]`, whose words name a proposal; it opens the queue on that proposal."""
    with service(seed=batch) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            # decision 0013: a Goal's panel opens from inside its 3x3 (a press on the Goal travels there)
            open_panel_of(p.page, f'[data-view="overview"] [data-node="{PARENT}"]', phone=True)
            dialog = p.need('[role="dialog"]')
            row = dialog.locator('button[data-action="open_proposal"]')
            p.need('[role="dialog"] button[data-action="open_proposal"]')
            assert row.count() == 1 and "proposal" in row.inner_text().lower() and tall_enough(row.bounding_box()), (
                row.inner_text()
            )
            p.settle()
            assert p.writes() == [], "opening a panel wrote something"
            p.hit(row)
            p.need(ONE)
            assert p.page.locator(LIST).count() == 1 and batch.ids[2] in p.page.eval_on_selector_all(
                "[data-proposal]", "els => els.map(e => e.dataset.proposal)"
            ), "the row did not open the proposal that touches the square"
            p.reload()  # leave the queue: a fresh overview, where a Step nothing touches opens its panel with a plain tap
            other = p.open_panel("s-clean-out")
            assert other.locator('button[data-action="open_proposal"]').count() == 0, (
                "a square no proposal touches got a row to one"
            )
        finally:
            p.close()
