# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""The person decides an AI's proposals on the setup question screen of the `/app` shell: confirm with their own reason, or reject. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_decide_proposals_app.py

Story 7.3 (the page half; the operation is `decide_proposal`, `POST /api/ops/decide_proposal` with `proposal_id`, `decision` confirm or reject, `reason`,
`use_suggested_reason`, `idempotency_key`). The proposals are made through the real operation `intendora.ops.proposals.propose`, as an approved AI does, and
the page selects them by the part and the question on screen. The look (low keys) belongs to the 12c3 file; this file pins what the page SENDS and what it
leaves in the store.

Derived hooks (the tester's, because the plan gives none), the same as the 12c3 file's: the proposal on screen is one `[data-proposal="<id>"]` inside `#setup`
holding the mark `Proposed`, its title, the suggested reason, one empty text field for the person's reason and the keys `Use these words`, `Confirm`, `Reject`.
Wording: the refusal of an empty `Confirm` is the operation's own sentence, `Say why, in your own words, or use the suggested ones.`, shown on the page
(derived from the operation's refusal `a_confirmation_needs_a_reason`; Story 7.3 says only "refused").
`Use these words` puts the suggestion in the field; the page then sends `use_suggested_reason: true` and NO `reason` (the operation refuses both together,
`one_reason_not_two`); if the person changes the words afterwards, the page sends their `reason` and no `use_suggested_reason` (derived).
Must-refuse beside must-allow: an empty `Confirm` writes nothing, a `Confirm` with words confirms; a proposal of another question, a decided one and a
proposal on the grid never show; a confirmed proposal is never a node and never on the grid.
"""

import json

import pytest
from support_polling import poll_until
from support_setup_app import (
    BROWSER,
    CONTINUE,
    KEEP_BUTTON,
    NOW_MON,
    all_drafts,
    centre_kept,
    clean,
    entries,
    pages,  # noqa: F401
    save_entries,
    service,  # noqa: F401
)

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

TITLE_A, TITLE_B = "Money: what the whole restoration will cost", "A club mentor who has done it"
TITLE_OTHER, TITLE_DECIDED = "Another question's proposal", "Already decided"
REASON_A = "Without a budget she never gets finished."
OWN = "Because I will not start without a number."
REFUSAL = "Say why, in your own words, or use the suggested ones."
PART, QUESTION, OTHER_QUESTION = "ring", "4.2", "4.1"
CSRF = "csrf-token-12c2"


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


def eventually(check, seconds=8.0):
    """True once `check()` is true, polled for up to `seconds` (a store read, never a page request)."""
    return poll_until(check, seconds, step=0.1)


def props(store, pid):
    return store.query("MATCH (p:Proposal {id: $id}) RETURN properties(p) AS p", {"id": pid})[0]["p"]


def status_of(store, pid):
    return props(store, pid)["status"]


def with_proposals(path):
    """The centre kept; the person's own 4.1 saved (an AI proposes for 4.2 after it); two proposals wait for 4.2, one for 4.1, one is decided."""
    store, sitting = centre_kept(path)
    save_entries(store, [e for e in entries(PART) if e["id"] == "4.1"], {}, sitting.who)
    proposal(store, sitting.who, TITLE_A)
    proposal(store, sitting.who, TITLE_B)
    proposal(store, sitting.who, TITLE_OTHER, question=OTHER_QUESTION)
    proposal(store, sitting.who, TITLE_DECIDED, status="confirmed")
    return store, sitting


def with_one_proposal(path):
    store, sitting = centre_kept(path)
    save_entries(store, [e for e in entries(PART) if e["id"] == "4.1"], {}, sitting.who)
    proposal(store, sitting.who, TITLE_A)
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


def decisions(p):
    p.page.evaluate("true")  # a Playwright call delivers the request events the list is read from
    return p.writes("decide_proposal")


# ---------------------------------------------------------------- what shows
def test_the_waiting_proposals_of_the_question_on_screen_show_one_at_a_time_marked_proposed(service, pages):
    url, _store, _ = service(with_proposals)
    p = pages(url)
    open_screen(p)
    p.expect(current(p)).to_have_count(1)
    first = current(p).first
    text = first.inner_text()
    assert "Proposed" in text
    assert TITLE_A in text or TITLE_B in text
    assert REASON_A in text, "the suggested reason is shown beside the reason field"
    assert TITLE_OTHER not in p.text() and TITLE_DECIDED not in p.text(), (
        "another question's and a decided proposal never show"
    )
    box = first
    p.expect(p.field(box)).to_have_count(1)
    assert p.field(box).input_value() == "", "the reason is the person's: it starts empty"
    for key in ("Use these words", "Confirm", "Reject"):
        p.expect(p.button(key, box)).to_have_count(1)
    assert p.page.locator('[role="grid"] [data-proposal], [role="gridcell"] [data-proposal]').count() == 0
    assert decisions(p) == [], "looking at a proposal decides nothing"
    clean(p)


def test_a_question_with_no_waiting_proposal_shows_none(service, pages):
    def none_waiting(path):
        store, sitting = centre_kept(path)
        save_entries(store, [e for e in entries(PART) if e["id"] == "4.1"], {}, sitting.who)
        proposal(store, sitting.who, "Decided long ago", status="rejected")
        proposal(store, sitting.who, TITLE_OTHER, question=OTHER_QUESTION)
        return store, sitting

    url, _store, _ = service(none_waiting)
    p = pages(url)
    open_screen(p)
    assert p.page.locator("#setup [data-proposal]").count() == 0
    assert "Proposed" not in p.text()
    clean(p)


# ---------------------------------------------------------------- Confirm
def test_confirm_with_an_empty_reason_is_refused_in_words_and_nothing_is_written(service, pages):
    url, store, _ = service(with_one_proposal)
    p = pages(url)
    open_screen(p)
    box = current(p).first
    pid = box.get_attribute("data-proposal")
    assert pid == id_of(store, TITLE_A)
    before = json.dumps(all_drafts(store), default=str, sort_keys=True)
    p.tap(p.button("Confirm", box))
    p.expect(p.page.get_by_text(REFUSAL)).to_be_visible()
    assert REFUSAL in p.text(), p.text()
    assert status_of(store, pid) == "waiting", "no reason, no decision"
    assert json.dumps(all_drafts(store), default=str, sort_keys=True) == before, "nothing written"
    assert [d for d in decisions(p) if d.get("decision") == "confirm" and (d.get("reason") or "").strip()] == []
    p.expect(box).to_be_visible()
    clean(p, allowed=1)


def test_confirm_with_the_persons_own_words_sends_them_and_confirms(service, pages):
    url, store, _ = service(with_one_proposal)
    p = pages(url)
    open_screen(p)
    box = current(p).first
    pid = box.get_attribute("data-proposal")
    p.field(box).fill(OWN)
    p.tap(p.button("Confirm", box))
    assert eventually(lambda: status_of(store, pid) == "confirmed"), status_of(store, pid)
    sent = decisions(p)
    assert len(sent) == 1, sent
    assert sent[0]["proposal_id"] == pid and sent[0]["decision"] == "confirm" and sent[0]["reason"] == OWN
    assert sent[0].get("idempotency_key"), "every write carries an idempotency key"
    assert not sent[0].get("use_suggested_reason"), "the person's own words are not the suggestion"
    key = f"centre|{QUESTION}|{pid}"
    drafts = all_drafts(store)
    assert key in drafts, (key, list(drafts))
    assert json.dumps(drafts[key], default=str).count(OWN) >= 1 or OWN in json.dumps(drafts, default=str)
    clean(p)


def test_use_these_words_then_confirm_sends_use_suggested_reason_true_and_no_reason(service, pages):
    url, store, _ = service(with_one_proposal)
    p = pages(url)
    open_screen(p)
    box = current(p).first
    pid = box.get_attribute("data-proposal")
    p.tap(p.button("Use these words", box))
    assert p.field(box).input_value() == REASON_A, "`Use these words` puts the suggestion in the field"
    assert decisions(p) == [], "`Use these words` decides nothing"
    p.tap(p.button("Confirm", box))
    assert eventually(lambda: status_of(store, pid) == "confirmed"), status_of(store, pid)
    sent = decisions(p)
    assert len(sent) == 1, sent
    assert sent[0]["use_suggested_reason"] is True
    assert not (sent[0].get("reason") or "").strip(), "the operation refuses the suggestion and typed words together"
    row = props(store, pid)
    assert row["reason_source"] == f"suggested:{row['proposed_by']}", row
    clean(p)


def test_use_these_words_then_a_change_sends_the_persons_words_not_the_suggestion(service, pages):
    url, store, _ = service(with_one_proposal)
    p = pages(url)
    open_screen(p)
    box = current(p).first
    pid = box.get_attribute("data-proposal")
    p.tap(p.button("Use these words", box))
    p.field(box).fill(REASON_A + " And I will check it myself.")
    p.tap(p.button("Confirm", box))
    assert eventually(lambda: status_of(store, pid) == "confirmed"), status_of(store, pid)
    sent = decisions(p)
    assert len(sent) == 1 and sent[0]["reason"].endswith("check it myself."), sent
    assert not sent[0].get("use_suggested_reason"), "changed words are the person's"
    assert props(store, pid)["reason_source"] == "person"
    clean(p)


def test_a_confirmed_proposal_is_a_draft_of_the_part_in_keep_and_never_on_the_grid(service, pages):
    url, store, built = service(with_one_proposal)
    sitting = built[1]
    p = pages(url)
    open_screen(p)
    box = current(p).first
    pid = box.get_attribute("data-proposal")
    p.field(box).fill(OWN)
    p.tap(p.button("Confirm", box))
    assert eventually(lambda: status_of(store, pid) == "confirmed")
    p.expect(p.page.locator(f'#setup [data-proposal="{pid}"]:visible')).to_have_count(0)
    assert store.query("MATCH (g:Goal) WHERE g.title = $t RETURN count(g) AS n", {"t": TITLE_A})[0]["n"] == 0, (
        "not a node until Keep"
    )
    assert p.page.locator('[role="grid"] [data-draft="true"]').count() == 0, "a draft is never a square of the grid"
    assert TITLE_A not in (
        p.page.locator('[role="grid"]').first.inner_text() if p.page.locator('[role="grid"]:visible').count() else ""
    )
    # the rest of the part is answered (through the AI, as the invented person), then the page offers Keep
    sitting.save(PART)
    p.load()
    p.tap(p.button(CONTINUE))
    p.expect(p.page.locator("#keep")).to_be_visible()
    p.expect(p.button(KEEP_BUTTON)).to_have_count(1)
    shown = p.page.locator("#keep [data-key]").evaluate_all("(els) => els.map(e => e.getAttribute('data-key'))")
    key = f"centre|{QUESTION}|{pid}"
    assert key in shown, (key, shown)
    assert TITLE_A in p.page.locator(f'#keep [data-key="{key}"]').inner_text()
    assert p.page.locator('[role="grid"] [data-draft="true"]').count() == 0
    clean(p)


# ---------------------------------------------------------------- Reject
def test_reject_sends_the_decision_marks_it_rejected_and_the_next_proposal_shows(service, pages):
    url, store, _ = service(with_proposals)
    p = pages(url)
    open_screen(p)
    a, b = id_of(store, TITLE_A), id_of(store, TITLE_B)
    first = current(p).first.get_attribute("data-proposal")
    p.tap(p.button("Reject", current(p).first))
    assert eventually(lambda: status_of(store, first) == "rejected"), status_of(store, first)
    sent = decisions(p)
    assert len(sent) == 1 and sent[0]["proposal_id"] == first and sent[0]["decision"] == "reject", sent
    assert sent[0].get("idempotency_key")
    other = b if first == a else a
    p.expect(current(p)).to_have_count(1)
    assert current(p).first.get_attribute("data-proposal") == other
    assert status_of(store, other) == "waiting"
    assert all_drafts(store).get(f"centre|{QUESTION}|{first}") is None, "a rejected proposal leaves no draft"
    p.tap(p.button("Reject", current(p).first))
    assert eventually(lambda: status_of(store, other) == "rejected")
    p.expect(current(p)).to_have_count(0)
    assert "Proposed" not in p.text()
    clean(p)


# ---------------------------------------------------------------- the shell's rules
def test_every_decision_carries_the_csrf_header_from_the_shells_meta(service, pages):
    url, store, _ = service(with_proposals)
    p = pages(url, csrf=CSRF)
    open_screen(p)
    first = current(p).first
    p.field(first).fill(OWN)
    p.tap(p.button("Confirm", first))
    assert eventually(lambda: len(decisions(p)) == 1)
    p.tap(p.button("Reject", current(p).first))
    assert eventually(lambda: len(decisions(p)) == 2)
    posts = [(path, h) for path, _b, h in p.write_requests() if path == "/api/ops/decide_proposal"]
    assert len(posts) == 2
    assert all(h.get("intendora-csrf") == CSRF for _path, h in posts), posts
    clean(p)


def test_a_page_at_rest_with_a_proposal_polls_nothing(service, pages):
    url, _store, _ = service(with_one_proposal)
    p = pages(url)
    open_screen(p)
    p.expect(current(p)).to_have_count(1)
    before = len(p.requests)
    # the window is the test's subject: nothing may happen in it (no polling while the page rests)
    poll_until(lambda: (p.page.evaluate("true"), len(p.requests) != before)[1], 3, 0.1)
    assert len(p.requests) == before, p.requests[before:]
    clean(p)
