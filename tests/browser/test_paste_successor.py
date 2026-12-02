"""Node `paste-successor` (step 14): a confirmed pasted Goal or Milestone that carries a successor opens the what-comes-next form with the successor's words, written through `add_successor`.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.
Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_paste_successor.py

What the server already gives (nothing to add there): a paste's `successor` text is kept in the waiting proposal's payload and `GET /api/proposals` returns it; `decide_proposal` answers the new node's id as
`result.result_id`; `add_successor {node_id, title, reason}` is the follow-up write (the form is `features/followups.js`, its key `button[data-action="add_successor_save"]`).
So this is PAGE ONLY: the Proposals queue (`features/proposals_queue.js`) must, once a node proposal that carried a `successor` is confirmed, open the follow-up form for the node it made, with the title field holding those words.

Derived hooks (the form is the one the panel's `What comes next` opens): a `[role="dialog"]` headed `What comes next` whose `Title` field holds the successor's words; the person still writes the reason (the form refuses a blank one);
`Save` is the form's own `Add` key, `button[data-action="add_successor_save"]`, and sends ONE `add_successor` holding `node_id` (the node just made), `title` (the words, as the field then holds them) and `reason`.
Beside every refusing case sits its allowed twin: a pasted Goal or Milestone with no successor opens no form; a rejected one that carried a successor opens none either.
"""

import json

import pytest
import support_page_steps
from support_page_steps import BROWSER, MONDAY, PHONE, Page, service
from test_proposals_queue_page import PARENT, field, keep_part, key, open_queue

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

browser = support_page_steps.browser  # the fixture, by name

SUCCESSOR = "Sail with a crew of four"
OWN = "Because a crew is what comes after sailing alone."
FORM = '[role="dialog"]'
DATE = "2027-03-01"
CASES = {
    "Goal": {"title": "Sail alone", "type": "Goal", "position": 5, "test_of_done": "A day out with nobody aboard."},
    "Milestone": {
        "title": "Sail alone for a day",
        "type": "Milestone",
        "position": 5,
        "test_of_done": "A day out with nobody aboard.",
    },
}


def paste(kind, *, successor=True):
    """A seed: the part is kept, and a one-proposal paste of `kind` waits in the queue (with a successor, or without)."""

    def seed(store):
        keep_part(store, f"block:{PARENT}")
        item = {**CASES[kind], "reason": "Alone is where the skill starts."}
        if successor:
            item["successor"] = SUCCESSOR
        out = mod("ops.paste").propose_pasted(
            store,
            {
                "session": "block",
                "scope": PARENT,
                "text": json.dumps({"proposals": [item]}),
                "idempotency_key": f"seed-{kind}",
            },
            actor="person",
            via="web",
            now=MONDAY,
        )
        assert out["ok"], out

    return seed


def decide(p, kind):
    """Open the queue and confirm the one proposal with the person's own words; a Milestone is first asked for its date."""
    open_queue(p)
    field(p).fill(OWN)
    p.hit(key(p, "Confirm"))
    if kind == "Milestone":
        date = p.need('[data-proposal] input[type="date"]')
        date.fill(DATE)
        p.hit(key(p, "Confirm"))


def adds(p):
    return [(op, body) for op, body in _writes(p) if op == "add_successor"]


def _writes(p):
    return [(r.url.rsplit("/", 1)[-1], p.body_of(r)) for r in p.requests if r.method == "POST" and "/api/ops/" in r.url]


def decisions(p):
    return [body for op, body in _writes(p) if op == "decide_proposal"]


@pytest.mark.parametrize("kind", ["Goal", "Milestone"])
def test_a_confirmed_pasted_node_with_a_successor_opens_the_form_with_its_words_and_save_sends_one_add_successor(
    browser, kind
):
    with service(seed=paste(kind)) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            decide(p, kind)
            assert p.poll(lambda: "No proposals are waiting." in p.text()), "the confirmation itself went through"
            assert svc.store.query("MATCH (n:Node {title:$t}) RETURN n.id AS id", {"t": CASES[kind]["title"]}), (
                "the node was made"
            )
            p.need(f"{FORM} h3")
            assert "What comes next" in p.visible_text(f"{FORM} h3")
            title = p.page.locator(f'{FORM} input[type="text"]').first
            assert title.input_value() == SUCCESSOR, "the form opens with the pasted successor's words in the title"
            made = [d for d in decisions(p) if d.get("decision") == "confirm"]
            assert len(made) >= 1
            assert adds(p) == [], "opening the form writes nothing"
            p.page.locator(f"{FORM} textarea").last.fill(OWN)
            p.hit(p.page.locator(f'{FORM} button[data-action="add_successor_save"]'))
            assert p.poll(lambda: len(adds(p)) == 1), adds(p)
            _, body = adds(p)[0]
            assert body["title"] == SUCCESSOR and body["reason"] == OWN, body
            node = body["node_id"]
            assert (
                svc.store.query("MATCH (n:Node {id:$id}) RETURN n.title AS t", {"id": node})[0]["t"]
                == CASES[kind]["title"]
            ), "the follow-up comes after the node the confirmation made"
            p.settle()
            assert len(adds(p)) == 1 and p.errors == []
        finally:
            p.close()


@pytest.mark.parametrize("kind", ["Goal", "Milestone"])
def test_a_confirmed_pasted_node_with_no_successor_opens_no_form(browser, kind):
    with service(seed=paste(kind, successor=False)) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            decide(p, kind)
            assert p.poll(lambda: any(d.get("decision") == "confirm" for d in decisions(p)))
            p.need('[data-list="proposals"]')
            assert p.poll(lambda: "No proposals are waiting." in p.text()), "the confirmation went through"
            p.settle()
            assert p.page.locator(FORM).count() == 0, "no form opens when nothing was said to come next"
            assert adds(p) == []
        finally:
            p.close()


def test_a_rejected_pasted_node_with_a_successor_opens_no_form(browser):
    with service(seed=paste("Goal")) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            open_queue(p)
            p.hit(key(p, "Reject"))
            assert p.poll(lambda: "No proposals are waiting." in p.text())
            p.settle()
            assert p.page.locator(FORM).count() == 0 and adds(p) == []
        finally:
            p.close()
