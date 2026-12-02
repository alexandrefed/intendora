"""Two faults the walk of step 14 found in `ops/paste.py` (Story 7.10; architecture 8.2 `read_paste_prompt` and `propose_pasted`). Written by the tester; the builder never edits tests/.

1. The prompt (`read_paste_prompt`) must read like words a person could hand to a chat assistant:
    * every placeholder of a question's text is filled from the store: `[centre goal]` with the centre's title, `[related goal]` with the scope goal's title, `[test of done]` with that goal's test of done; when the value does not exist yet, the question that needs it
      is left out of the prompt (the sentence cannot be said), and no placeholder is ever left in;
    * "What I have written so far" lists each answer as the person's words under its question's own text (the filled text, from the whole script: a question the part asks also, such as 4.4, is named by its own words too), never a handle (`g-...`, `new:...`), a question id
      with an item key (`5.1 (item 2)`), JSON braces or the bookkeeping of a `That is all` (it says nothing the person wrote). A dict answer (a Milestone) reads as its words: title, test of done and date.
2. The same pasted text accepted twice must not stack proposals. DECISION (mine, say so): the second accept of identical proposals for the same session and scope, while the first ones are still waiting, is a NO-OP SUCCESS, not a refusal: it writes nothing (no Proposal, no event, no step of the
   sequence) and answers `already_waiting: true` with the first batch's id and a message saying they are already waiting. Why: the story lists no refusal for it, a person who taps Paste twice has done nothing wrong, and `idempotency_key` retries are already no-ops that answer with the first batch; the answer
   tells them where they stand. Once those proposals are no longer waiting (rejected here) the same text is accepted again, and a text with different proposals adds its own.
"""

import json
import re

import pytest
from support_record_and_patch import NOW_MON, counts, new_key
from support_setup_drafts_and_tools import SCRIPT, loaded_store, save
from support_setup_drafts_and_tools import body as draft_body

from conftest import mod

PARENT, SESSION = "g-b", "block"
CENTRE_TITLE, GOAL_TITLE, TEST = (
    "Sail the Wren across the Sound",
    "Learn to sail alone",
    "I sail her to Cawsand and back alone.",
)
GOOD = {
    "proposals": [
        {"title": "Book the survey", "type": "Step", "reason": "The sale cannot go ahead without it.", "position": 4},
        {"title": "Walk the hull", "type": "Step", "reason": "A small look finds a leak early.", "position": 5},
    ]
}
OTHER = {
    "proposals": [{"title": "Order the larch", "type": "Step", "reason": "Planks take weeks to arrive.", "position": 6}]
}
PLACEHOLDER = re.compile(r"\[[a-z][a-z ]+\]")
QUESTION = {q["id"]: q for part in SCRIPT["sessions"] for q in part["questions"]}


@pytest.fixture
def store(tmp_path):
    s = loaded_store(tmp_path / "s")
    s.query("MATCH (n:Node {id: 'g-centre'}) SET n.title = $t RETURN n.id AS id", {"t": CENTRE_TITLE})
    s.query(
        "MATCH (n:Node {id: $g}) SET n.title = $t, n.test_of_done = $d RETURN n.id AS id",
        {"g": PARENT, "t": GOAL_TITLE, "d": TEST},
    )
    yield s
    s.close()


def prompt_of(store, session=SESSION, scope=PARENT):
    out = mod("ops.paste").read_paste_prompt(
        store, {"session": session, "scope": scope}, actor="person", via="web", now=NOW_MON
    )
    return (out.get("result") or out)["prompt"]


def written_so_far(prompt):
    return prompt.split("What I have written so far:")[1].split("\n\nAnswer with ONE JSON")[0]


def filled(text):
    return (
        text.replace("[centre goal]", CENTRE_TITLE)
        .replace("[related goal]", GOAL_TITLE)
        .replace("[test of done]", TEST)
    )


# ---------------------------------------------------------------- 1. the placeholders
@pytest.mark.parametrize("session, scope", [("ring", "centre"), ("block", PARENT)])
def test_no_placeholder_is_left_and_the_titles_stand_where_they_were(store, session, scope):
    prompt = prompt_of(store, session, scope)
    assert not PLACEHOLDER.findall(prompt), PLACEHOLDER.findall(prompt)
    if session == "ring":
        assert f"How does this help {CENTRE_TITLE}?" in prompt  # 4.3, which named the centre goal
    else:
        assert f"write everything you could do for {GOAL_TITLE}" in prompt  # 5.1
        assert f"How does this help {GOAL_TITLE}?" in prompt  # 5.r
        assert f"just before {TEST}" in prompt  # 5.3, which named the test of done


def test_a_sentence_that_needs_a_value_the_store_does_not_have_yet_is_left_out(store):
    store.query("MATCH (n:Node {id: $g}) REMOVE n.test_of_done RETURN n.id AS id", {"g": PARENT})
    prompt = prompt_of(store)
    assert not PLACEHOLDER.findall(prompt), PLACEHOLDER.findall(prompt)
    assert "What has to be true just before" not in prompt, "5.3 needs the test of done, which this goal has not got"
    assert f"write everything you could do for {GOAL_TITLE}" in prompt  # the twin: the sentences that can be said stay


# ---------------------------------------------------------------- 1. what is written so far
def test_what_i_have_written_so_far_is_the_persons_words_under_each_questions_own_text(store):
    for n, words in (("1", "Book the survey"), ("2", "Walk the hull once a week")):
        save(store, draft_body("5.1", words, item=n, scope=PARENT))
    save(store, draft_body("5.1", that_is_all=True, item="end", scope=PARENT))
    milestone = {"title": "Hull sound", "test_of_done": "No water after a night afloat.", "target_date": "2027-03-01"}
    save(store, draft_body("5.3", milestone, item="1", scope=PARENT))
    save(
        store,
        draft_body("4.4", "Done when the hull holds water overnight.", item=PARENT, scope=PARENT, session="block"),
    )
    section = written_so_far(prompt_of(store))
    for words in (
        "Book the survey",
        "Walk the hull once a week",
        "Hull sound",
        "No water after a night afloat.",
        "Done when the hull holds water overnight.",
    ):
        assert words in section, (words, section)
    for qid, words in (
        ("5.1", "Book the survey"),
        ("5.3", "Hull sound"),
        ("4.4", "Done when the hull holds water overnight."),
    ):
        own = filled(QUESTION[qid]["text"])
        assert own in section and section.index(own) < section.index(words), (qid, section)
    for internal in (
        r"\(item",
        r"\bg-[a-z0-9]+",
        r"new:",
        r"\b[0-9]\.[0-9]+[a-z]?\s*\(",
        r"[{}]",
        "that_is_all",
        "None",
        "null",
        r"\[\]",
    ):
        assert not re.search(internal, section), (internal, section)
    assert "nothing yet" not in section  # the twin: with answers the empty line is not there


def test_with_no_answers_it_still_says_nothing_yet(store):
    assert "- nothing yet" in written_so_far(prompt_of(store))


# ---------------------------------------------------------------- 2. the same paste twice
def paste(store, data, key=None):
    return mod("ops.paste").propose_pasted(
        store,
        {"session": SESSION, "scope": PARENT, "text": json.dumps(data), "idempotency_key": key or new_key()},
        actor="person",
        via="web",
        now=NOW_MON,
    )


def waiting(store):
    return store.query("MATCH (p:Proposal) WHERE p.status = 'waiting' RETURN p.id AS id")


def test_pasting_the_same_text_twice_adds_nothing_and_says_the_proposals_are_already_waiting(store):
    first = paste(store, GOOD)
    assert len(waiting(store)) == 2
    batch = (first.get("result") or first)["batch_id"]
    before = counts(store)
    second = paste(store, GOOD)  # a new key: the person pasted it again
    result = second.get("result") or second
    assert second["ok"] is True and result.get("already_waiting") is True, result
    assert result.get("batch_id") == batch and "already waiting" in json.dumps(result).lower(), result
    assert len(waiting(store)) == 2 and counts(store) == before, "a second accept wrote something"


def test_a_different_text_adds_its_own_and_the_same_text_is_accepted_again_once_it_is_no_longer_waiting(store):
    paste(store, GOOD)
    paste(store, OTHER)
    assert len(waiting(store)) == 3  # the twin: different proposals are added beside the waiting ones
    store.query("MATCH (p:Proposal) SET p.status = 'rejected' RETURN count(p) AS n")
    assert len(waiting(store)) == 0
    again = paste(store, GOOD)
    assert (again.get("result") or again).get("already_waiting") in (None, False)
    assert len(waiting(store)) == 2
