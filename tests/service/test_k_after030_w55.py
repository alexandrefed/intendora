"""Walk w55 (Chloé, round 5), the three findings left open on 0.3.0.

1. After the main goal and the parts of it, the guide asks "any other goals?" (4.o1): `read_setup`'s next names it, the page reads the same question, and the choice "No other goals" ends it.
2. "It's part of <old main goal>" keeps the person's own earlier reason on the link; the canned line is only for a goal that had none. The AI is told what the person can really do with a reason: say it in the chat.
3. A Note whose words equal a reason already kept on a link of the same goal (current, ended, or `reason_was`) is not saved again.
"""

import random

import pytest
from support_g_world import Person, World, answer_next, refusal_of

ASKED = "4.o1"
OTHER_GOALS = "MATCH (:Note)-[:ANSWERS]->(:GuideQuestion {key: '4.o1'}) RETURN 1 AS n"
NONE_SAID = "No other goals"


@pytest.fixture
def world(tmp_path):
    w = World.open(tmp_path / "store")
    yield w
    w.close()


def until_other_goals_are_asked(world, door="ai"):
    rng, person = random.Random(7), Person(random.Random(7), "one_goal")
    for _ in range(60):
        nxt = world.needs(door)["next"]
        if nxt and nxt["save"].get("type") == "Note" and "other goals" in nxt["say"]:
            return nxt
        answer_next(world, rng, person, door)
    raise AssertionError("the guide never asked for other goals")


def test_other_goals_are_asked_after_the_parts_and_before_the_breakdown(world):
    nxt = until_other_goals_are_asked(world)
    assert nxt["save"]["type"] == "Note" and "answers" not in nxt["save"], (
        "the AI is never handed the question's number"
    )
    state = world.state()
    assert any(n["type"] == "Goal" and n.get("role") in ("ring", "basic") for n in state["nodes"]), "asked too early"
    assert not any(n["type"] in ("Milestone", "Step", "Habit") for n in state["nodes"]), "asked after a breakdown began"
    assert "other goals" in nxt["say"]


def test_the_page_reads_the_same_question(world):
    ai = until_other_goals_are_asked(world)
    page = world.needs("page")["next"]
    assert page["say"] == ai["say"] and page["save"] == ai["save"]
    assert [a["say"] for a in page["alternatives"]] == [NONE_SAID]


def test_no_other_goals_is_a_choice_that_ends_the_question(world):
    nxt = until_other_goals_are_asked(world)
    choice = next(a for a in nxt["alternatives"] if a["say"] == NONE_SAID)
    assert world.page(choice["save"])["ok"] is True
    after = world.needs("ai")["next"]
    assert "other goals" not in (after or {}).get("say", "")
    assert world.store.query(OTHER_GOALS), "the Note is linked to the question it answers"
    notes = [n for n in world.state()["nodes"] if n["type"] == "Note"]
    assert [n["title"] for n in notes] == [NONE_SAID]


def test_goals_named_in_answer_are_kept_word_for_word_and_end_the_question(world):
    until_other_goals_are_asked(world)
    said = "Running a half marathon; learning Portuguese"
    assert (
        world.ai(
            {
                "type": "Note",
                "fields": {"title": said},
            }
        )["ok"]
        is True
    )
    after = world.needs("ai")["next"]
    assert "other goals" not in (after or {}).get("say", "")
    assert world.store.query(OTHER_GOALS), "the Note is linked to the question it answers"
    assert said in [n["title"] for n in world.state()["nodes"] if n["type"] == "Note"]


# ---- findings 2 and 3: Chloé's three exam goals, their own reasons, and the Notes that repeat them
REASONS = {
    "Revising": "I cannot pass without knowing the core subjects thoroughly.",
    "Past papers": "The exam tests applying the law under time pressure.",
    "Registration": "Without the paperwork I cannot even sit the exam.",
}
PART = "It's part of I want to pass the bar exam"


@pytest.fixture
def chloe(tmp_path):
    w = World.open(tmp_path / "chloe")
    ids = {}

    def made(name, title, reason=None, role="ring"):
        body = {"type": "Goal", "fields": {"title": title, "role": role}, **({"reason": reason} if reason else {})}
        out = w.ai(body)
        assert out["ok"] is True, out
        ids[name] = out["result"]["node"]["id"]

    made("bar", "I want to pass the bar exam", role="centre")
    made("climate", "Working in climate law", "Without the bar I cannot practise climate law.")
    for name, reason in REASONS.items():
        made(name, name, reason)
    w.ids = ids
    w.page({"id": ids["climate"], "fields": {"role": "centre"}})
    yield w
    w.close()


def live_reason(world, goal_id):
    kept = [
        k for k in world.state()["links"] if k["kind"] == "SUPPORTS" and k["from"] == goal_id and not k.get("ended_at")
    ]
    assert len(kept) == 1, kept
    return kept[0]["reason"]


def ask_each_goal_and_say_part(world, who="page"):
    send = world.page if who == "page" else world.ai
    for _ in range(4):
        asked = world.needs(who)["next"]
        if asked["save"]["id"] == world.ids["bar"]:
            assert send({"id": world.ids["bar"], "reason": "The bar is the way in to climate law."})["ok"] is True
            continue
        third = next(a for a in asked["alternatives"] if a["say"] == PART)
        assert send(third["save"])["ok"] is True


@pytest.mark.parametrize("who", ["ai", "page"])
def test_part_of_the_old_main_goal_keeps_the_persons_own_earlier_reason(chloe, who):
    ask_each_goal_and_say_part(chloe, who)
    for name, reason in REASONS.items():
        assert live_reason(chloe, chloe.ids[name]) == reason, name
        assert chloe.node(chloe.ids[name])["reason_was"] == reason


def test_a_refusal_about_a_kept_reason_tells_what_the_person_can_do_and_names_no_field_on_a_card(chloe):
    refused = refusal_of(chloe.ai, {"id": chloe.ids["Revising"], "reason": REASONS["Revising"]})
    assert refused.rule == "an_old_reason_is_not_a_new_answer"
    text = f"{refused.message} {refused.fix}".lower()
    assert "chat" in text and "rewrite" not in text and "no reason field" in text


@pytest.mark.parametrize("name", list(REASONS))
def test_a_note_that_repeats_a_reason_kept_on_a_goal_is_not_saved_again(chloe, name):
    before = [n for n in chloe.state()["nodes"] if n["type"] == "Note"]
    refused = refusal_of(chloe.ai, {"type": "Note", "fields": {"title": REASONS[name]}})
    assert refused.rule == "a_note_repeats_a_kept_reason"
    assert "already kept" in refused.message
    assert [n for n in chloe.state()["nodes"] if n["type"] == "Note"] == before


def test_a_note_that_repeats_a_current_link_reason_is_not_saved_again(chloe):
    ask_each_goal_and_say_part(chloe)
    refused = refusal_of(chloe.ai, {"type": "Note", "fields": {"title": REASONS["Registration"]}})
    assert refused.rule == "a_note_repeats_a_kept_reason"


def test_a_note_of_other_words_is_saved(chloe):
    assert chloe.ai({"type": "Note", "fields": {"title": "Running a half marathon someday."}})["ok"] is True


def test_check_18_a_finished_setup_with_a_ring_goal_and_no_other_goals_asked_fails():
    from support_g_checks import ALL, Snap, Violation

    ring = {"type": "Goal", "role": "ring", "id": "r"}
    snap = Snap(nodes=[ring], links=[])
    ALL[18](True, snap, True)
    ALL[18](False, snap, False)  # not finished: nothing is claimed
    ALL[18](False, Snap(nodes=[], links=[]), True)  # no goal around the centre: nothing to ask
    with pytest.raises(Violation):
        ALL[18](False, snap, True)
