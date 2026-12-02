# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""An AI's proposals for the open question show on the setup question screen in the `/app` shell as low keys: one at a time, marked `Proposed`,
with an empty reason field, the suggested reason beside it and `Use these words`; none on the grid. BROWSER TEST MACHINE ONLY. Written by the tester;
the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_proposals_app.py

Story 7.3. The proposals are made through the real operation, `intendora.ops.proposals.propose`, as an approved AI does: each call gets its own opaque batch
id, and the part and the question travel in the separate fields `session`, `scope` and `question`. So the page must select the proposals to show by
`session` and `question` (the part and the question on screen), never by batch id: a fixture whose batch id equals a part id cannot occur.

Derived hooks: the proposal on screen is one `[data-proposal="<id>"]` inside the question screen holding the mark `Proposed`, its title, the
suggested reason, one empty text field for the person's reason, and the keys `Use these words`, `Confirm`, `Edit` and `Reject`. A decision is read from the
store (the proposal's `status`), not from a request body. Low keys: no key of a proposal is the green primary key; the screen's
one primary key stays `Next`.
Must-refuse beside must-allow: `Confirm` with an empty reason changes nothing, with a reason it confirms; a proposal of another question of the same part, a decided
one, and a proposal on the grid never show.
"""

import json

import pytest
from support_polling import watch_for
from support_setup_app import (
    BROWSER,
    CONTINUE,
    NOW_MON,
    all_drafts,
    centre_kept,
    clean,
    entries,
    eventually,
    pages,  # noqa: F401
    save_entries,
    service,  # noqa: F401
)

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

TITLE_A, TITLE_B = "Money: what the whole restoration will cost", "A club mentor who has done it"
TITLE_OTHER, TITLE_DECIDED = "Another question's proposal", "Already decided"
REASON_A = "Without a budget she never gets finished."
PART, QUESTION, OTHER_QUESTION = "ring", "4.2", "4.1"  # the person has answered 4.1 only: 4.2 is the question on screen


def proposal(store, who, title, *, question=QUESTION, status="waiting", reason=REASON_A):
    """One waiting proposal made through the real operation; returns its id. A decided one is made waiting first, then its status is set."""
    body = {
        "session": PART,
        "question": question,
        "scope": "centre",
        "nodes": [{"type": "Goal", "title": title, "suggested_reason": reason}],
    }
    out = mod("ops.proposals").propose(store, body, now=NOW_MON, **who.kw)
    pid = out["result"]["proposals"][0]["id"]
    if status != "waiting":
        store.query("MATCH (p:Proposal {id: $id}) SET p.status = $s RETURN p.id AS id", {"id": pid, "s": status})
    return pid


def status_of(store, pid):
    rows = store.query("MATCH (p:Proposal {id: $id}) RETURN p.status AS s", {"id": pid})
    return rows[0]["s"] if rows else None


def with_proposals(path):
    """The centre kept; the person's own 4.1 saved (an AI proposes for 4.2 after it); two proposals wait for 4.2, one for 4.1 of the same part, one is decided."""
    store, sitting = centre_kept(path)
    save_entries(store, [e for e in entries(PART) if e["id"] == "4.1"], {}, sitting.who)
    proposal(store, sitting.who, TITLE_A)
    proposal(store, sitting.who, TITLE_B)
    proposal(store, sitting.who, TITLE_OTHER, question=OTHER_QUESTION)
    proposal(store, sitting.who, TITLE_DECIDED, status="confirmed")
    return store, sitting


def id_of(store, title):
    rows = store.query("MATCH (p:Proposal) WHERE p.payload_json CONTAINS $t RETURN p.id AS id", {"t": title})
    assert len(rows) == 1, (title, rows)
    return rows[0]["id"]


def open_screen(p):
    p.tap(p.button(CONTINUE))
    p.expect(p.shown.first).to_be_visible()


def current(p):
    return p.page.locator("#setup [data-proposal]:visible")


def test_proposals_for_the_open_part_show_one_at_a_time_marked_proposed(service, pages):
    url, _store, _ = service(with_proposals)
    p = pages(url)
    open_screen(p)
    p.expect(current(p)).to_have_count(1)
    first = current(p).first
    assert "Proposed" in first.inner_text()
    assert TITLE_A in first.inner_text() or TITLE_B in first.inner_text()
    assert TITLE_OTHER not in p.text() and TITLE_DECIDED not in p.text(), (
        "a proposal for another question and a decided one never show"
    )
    clean(p)


def test_a_proposal_is_never_on_the_grid_or_in_a_count(service, pages):
    url, _store, _ = service(with_proposals)
    p = pages(url)
    open_screen(p)
    assert (
        p.page.locator('[role="grid"]:visible').count() == 0
        or TITLE_A not in p.page.locator('[role="grid"]').inner_text()
    )
    assert p.page.locator('[role="grid"] [data-proposal], [role="gridcell"] [data-proposal]').count() == 0
    assert p.page.locator('[role="gridcell"][data-node]').count() <= 1, "only the centre is on the grid"
    clean(p)


def test_the_reason_field_starts_empty_with_the_suggestion_beside_it_and_use_these_words(service, pages):
    url, _store, _ = service(with_proposals)
    p = pages(url)
    open_screen(p)
    box = current(p).first
    reason = p.field(box)
    p.expect(reason).to_have_count(1)
    assert reason.input_value() == "", "the reason is the person's: it starts empty"
    assert REASON_A in box.inner_text(), "the suggested reason is shown beside the empty field"
    p.tap(p.button("Use these words", box))
    assert reason.input_value() == REASON_A, "`Use these words` puts the suggestion in the field"
    clean(p)


def test_confirm_with_an_empty_reason_is_refused_and_with_a_reason_it_confirms(service, pages):
    url, store, _ = service(with_proposals)
    p = pages(url)
    open_screen(p)
    box = current(p).first
    pid = box.get_attribute("data-proposal")
    a, b = id_of(store, TITLE_A), id_of(store, TITLE_B)
    assert pid in (a, b)
    p.tap(p.button("Confirm", box))
    # the window is the test's subject: nothing may happen in it (no reason, no decision)
    watch_for(p.page, lambda: status_of(store, pid) != "waiting", 0.8)
    assert status_of(store, pid) == "waiting", "no reason, no decision"
    p.expect(box).to_be_visible()
    p.field(box).fill("Because I will not start without a number.")
    p.tap(p.button("Confirm", box))
    assert eventually(lambda: status_of(store, pid) == "confirmed"), status_of(store, pid)
    drafts = json.dumps(all_drafts(store), default=str)
    assert "Because I will not start without a number." in drafts, (
        "a confirmed proposal becomes a draft of the part, with the person's reason"
    )
    assert (TITLE_A if pid == a else TITLE_B) in drafts
    assert (
        store.query("MATCH (g:Goal) WHERE g.title IN [$a, $b] RETURN count(g) AS n", {"a": TITLE_A, "b": TITLE_B})[0][
            "n"
        ]
        == 0
    ), "not a node until Keep"
    clean(p, allowed=1)


def test_reject_marks_it_rejected_and_the_next_proposal_shows(service, pages):
    url, store, _ = service(with_proposals)
    p = pages(url)
    open_screen(p)
    a, b = id_of(store, TITLE_A), id_of(store, TITLE_B)
    first = current(p).first.get_attribute("data-proposal")
    p.tap(p.button("Reject", current(p).first))
    assert eventually(lambda: status_of(store, first) == "rejected"), status_of(store, first)
    other = b if first == a else a
    p.expect(current(p)).to_have_count(1)
    assert current(p).first.get_attribute("data-proposal") == other
    assert status_of(store, other) == "waiting"
    clean(p)


def test_the_page_selects_by_part_and_question_never_by_batch(service, pages):
    """The batch id is opaque and never the part: what the page shows is chosen by `session` and `question`."""
    url, store, _ = service(with_proposals)
    rows = store.query(
        "MATCH (p:Proposal) RETURN p.batch_id AS b, p.session AS s, p.question AS q, p.payload_json AS j"
    )
    assert rows and all(r["b"] != r["s"] and r["b"] != PART for r in rows), rows
    assert {(r["s"], r["q"]) for r in rows} == {(PART, QUESTION), (PART, OTHER_QUESTION)}
    p = pages(url)
    open_screen(p)
    shown = current(p).first.inner_text()
    assert TITLE_A in shown or TITLE_B in shown
    assert TITLE_OTHER not in p.text(), "same part, another question: not on this screen"
    clean(p)


def test_a_part_with_no_waiting_proposal_shows_none(service, pages):
    def none_waiting(path):
        store, sitting = centre_kept(path)
        save_entries(store, [e for e in entries(PART) if e["id"] == "4.1"], {}, sitting.who)
        proposal(store, sitting.who, "Decided long ago", status="rejected")
        proposal(store, sitting.who, TITLE_OTHER, question=OTHER_QUESTION)
        return store, sitting

    url, _store, _ = service(none_waiting)
    p = pages(url)
    open_screen(p)
    assert p.page.locator("[data-proposal]").count() == 0
    assert "Proposed" not in p.text()
    clean(p)


def test_proposal_keys_are_low_keys_and_the_screen_keeps_one_primary_key(service, pages):
    url, _store, _ = service(with_proposals)
    p = pages(url)
    open_screen(p)
    green = p.page.evaluate(
        "() => { const e = document.createElement('i'); e.style.background = 'var(--ember-end)'; document.body.append(e); const c = getComputedStyle(e).backgroundColor; e.remove(); return c; }"
    )
    box = current(p).first
    # The proposals arrive by their own read after the screen opens: wait for their keys before measuring them.
    p.expect(box.get_by_role("button", name="Confirm")).to_be_visible()
    keys = box.locator("button:visible").evaluate_all(
        "(els) => els.map(e => ({name: e.innerText.trim(), h: e.getBoundingClientRect().height, bg: getComputedStyle(e).backgroundColor}))"
    )
    assert {"Use these words", "Confirm", "Reject"} <= {k["name"] for k in keys}, keys
    assert all(k["h"] >= 44 for k in keys), keys
    assert all(k["bg"] != green for k in keys), ("a proposal's keys are low keys, not the primary key", keys)
    everything = p.page.locator("#setup button:visible").evaluate_all(
        "(els) => els.map(e => getComputedStyle(e).backgroundColor)"
    )
    assert everything.count(green) <= 1
    assert p.page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    clean(p)


def test_writing_a_proposal_through_the_ai_never_moves_the_persons_own_answers(service, pages):
    url, store, _ = service(with_proposals)
    before = json.dumps(all_drafts(store), default=str, sort_keys=True)
    p = pages(url)
    open_screen(p)
    # the window is the test's subject: nothing may happen in it (looking at a proposal writes no draft)
    watch_for(p.page, lambda: json.dumps(all_drafts(store), default=str, sort_keys=True) != before, 0.5)
    assert json.dumps(all_drafts(store), default=str, sort_keys=True) == before, "looking at a proposal writes no draft"
    clean(p)
