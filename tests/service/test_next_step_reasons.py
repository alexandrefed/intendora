"""The reason for what the part `next-step-unclear` creates: 5.r is asked for the Quest of 5.7 and for the research Step of 5.8a (the script's `asks_also`).
Written by the tester; the builder never edits tests/.

What the script says (quoted from the part): `asks_also: {questions: ['5.r'], for: 'the Quest of 5.7 and the research Step of 5.8a'}`; "Their links with reasons" (writes).
Story 7.7 as briefed: each of them gets the person's reason. The handles are `new:5.7.0` (the Quest) and `new:5.8a.0` (the research Step).

Found while reading before writing (so the pins say what is red and what is already green):
  GREEN today: `save_draft` of 5.r with either handle is accepted once 5.7 / 5.8a has been answered, and Keep then writes the link's reason with `reason_source: person`
  (`suggested:<actor>` when the suggestion is used); with no 5.r draft Keep writes `Not yet known` with source `not_yet_known`. A handle of a thing nobody has answered is refused.
  RED today: the READ never asks 5.r in this part. `_ordered` appends an `asks_also` question only when its `for_each` is `related_goal_made_live`, and the server's `_new_nodes`
  lists neither handle, so after 5.8c the position is empty and an AI or the page is never led to the reason (derived: the same way the position leads 5.2 and 5.r in `block`).
"""

import pytest
from support_keep_session import inner, keep, written_state
from support_keepv2 import (
    HULL,
    SEED_IDS,
    entries,
    goal_by,
    link,
    save,
    save_entries,
    seeded,
)
from support_setup_drafts_and_tools import MARK, body, read, refuse

QUEST = "Replace the two cracked planks on the port side"
RESEARCH = "I don't know if the transom's oak is rotten inside or just stained."
QUEST_REASON = "The cracked planks are the only thing that actually leaks."
STEP_REASON = "Until I know about the oak I cannot choose a repair."
SESSION = "next-step-unclear"


@pytest.fixture
def part(tmp_path):
    """The hull live and its 5.7, 5.8a, 5.8b and 5.8c answered through the real save, 5.r not yet."""
    store, who = seeded(tmp_path / "s", "start")
    for e in entries(SESSION, scope="new:4.1.1"):
        if e["id"] != "5.r":
            save_entries(store, [e], SEED_IDS, who)
    yield store, who
    store.close()


def reason(item, text=None, **what):
    return body("5.r", text, item=item, scope=HULL, session=SESSION, **what)


def at(store, who):
    p = read(store, session=SESSION, scope=HULL, who=who)["position"]
    return p["question_id"], p["item"]


# ---------------------------------------------------------------- the handles are accepted, the made-up ones are not
def test_a_reason_is_saved_for_the_quest_and_for_the_research_step(part):
    store, who = part
    for item, text in (("new:5.7.0", QUEST_REASON), ("new:5.8a.0", STEP_REASON)):
        out = save(store, reason(item, text), who)
        assert out["result"]["draft"]["key"] == f"{HULL}|5.r|{item}"


@pytest.mark.parametrize("item", ["new:5.7.1", "new:5.8a.1", "new:5.9.0"])
def test_a_reason_for_a_thing_this_part_does_not_make_is_refused(part, item):
    store, who = part
    save(store, reason("new:5.7.0", QUEST_REASON), who)  # the twin: the real handle is taken
    before = written_state(store)
    refuse(lambda: save(store, reason(item, "A reason."), who), "an_item_names_a_thing_of_this_question")
    assert written_state(store) == before


def test_a_reason_for_the_quest_is_refused_while_5_7_is_unanswered(tmp_path):
    store, who = seeded(tmp_path / "bare", "start")
    try:
        refuse(lambda: save(store, reason("new:5.7.0", QUEST_REASON), who), "an_item_names_a_thing_of_this_question")
        save_entries(store, [e for e in entries(SESSION, scope="new:4.1.1") if e["id"] == "5.7"], SEED_IDS, who)
        assert save(store, reason("new:5.7.0", QUEST_REASON), who)["result"]["draft"]["key"].endswith("|5.r|new:5.7.0")
    finally:
        store.close()


# ---------------------------------------------------------------- Keep writes the reasons
def test_keep_writes_the_persons_reason_on_the_quests_and_the_research_steps_links(part):
    store, who = part
    save(store, reason("new:5.7.0", QUEST_REASON), who)
    save(store, reason("new:5.8a.0", STEP_REASON), who)
    assert inner(keep(store, SESSION, scope=HULL))["kept"] is True
    for title, kind, words in ((QUEST, "Quest", QUEST_REASON), (RESEARCH, "Step", STEP_REASON)):
        made = link(store, goal_by(store, title, kind)["id"], HULL)
        assert (made["reason"], made["reason_source"]) == (words, "person"), made


def test_keep_writes_the_suggestions_words_with_the_suggester_as_source_when_it_is_used(part):
    store, who = part
    save(store, reason("new:5.7.0", QUEST_REASON), who)  # the twin: the research Step's reason is the person's own
    save(store, reason("new:5.8a.0", suggestion=STEP_REASON), who)
    save(store, reason("new:5.8a.0", use_suggestion=True), who)
    line = {"key": f"{HULL}|5.r|new:5.8a.0", "use_suggestion": True}
    assert inner(keep(store, SESSION, [line], scope=HULL))["kept"] is True
    quest = link(store, goal_by(store, QUEST, "Quest")["id"], HULL)
    step = link(store, goal_by(store, RESEARCH, "Step")["id"], HULL)
    assert (quest["reason"], quest["reason_source"]) == (QUEST_REASON, "person")
    assert (step["reason"], step["reason_source"]) == (STEP_REASON, f"suggested:{who.kw['actor']}")


def test_with_no_reason_saved_the_link_says_not_yet_known_as_it_does_today(part):
    store, who = part
    assert inner(keep(store, SESSION, scope=HULL))["kept"] is True
    for title, kind in ((QUEST, "Quest"), (RESEARCH, "Step")):
        made = link(store, goal_by(store, title, kind)["id"], HULL)
        assert (made["reason"], made["reason_source"]) == ("Not yet known", "not_yet_known"), made


def test_a_reason_for_the_quest_alone_leaves_the_research_step_at_not_yet_known(part):
    store, who = part
    save(store, reason("new:5.7.0", QUEST_REASON), who)
    inner(keep(store, SESSION, scope=HULL))
    assert link(store, goal_by(store, QUEST, "Quest")["id"], HULL)["reason"] == QUEST_REASON
    assert link(store, goal_by(store, RESEARCH, "Step")["id"], HULL)["reason_source"] == "not_yet_known"


# ---------------------------------------------------------------- the read leads to the reasons
def test_after_5_8c_the_read_asks_5_r_for_the_quest_then_for_the_research_step(part):
    store, who = part
    assert at(store, who) == ("5.r", "new:5.7.0")
    save(store, reason("new:5.7.0", QUEST_REASON), who)
    assert at(store, who) == ("5.r", "new:5.8a.0")
    save(store, reason("new:5.8a.0", STEP_REASON), who)
    assert at(store, who) == (None, None)  # the twin: once both are answered nothing is asked


def test_with_no_research_step_the_read_asks_5_r_for_the_quest_only(tmp_path):
    store, who = seeded(tmp_path / "quest-only", "start")
    try:
        mine = {e["id"]: e for e in entries(SESSION, scope="new:4.1.1")}
        save_entries(store, [mine["5.7"]], SEED_IDS, who)
        for qid in ("5.8a", "5.8b", "5.8c"):
            save(
                store,
                body(
                    qid,
                    MARK,
                    item="0",
                    scope=HULL,
                    session=SESSION,
                ),
                who,
            )
        assert at(store, who) == ("5.r", "new:5.7.0")
        save(store, reason("new:5.7.0", QUEST_REASON), who)
        assert at(store, who) == (None, None)  # no research Step, so no reason is asked for one
    finally:
        store.close()
