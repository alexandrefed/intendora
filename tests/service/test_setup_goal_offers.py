"""The service side of the two goal pickers of the first sitting (4.7 and 4.11). Written by the tester; the builder never edits tests/.

The page draws the tiles of 4.7 ("which goal to start with") and of 4.11 ("break down another goal, or go to your grid") from a list the SERVICE gives: the rule of
which goals are kept, and which are not broken down yet, lives once on the server and never in the page. The served script today gives no such list: `titles` holds
every goal's words but also the `new:` handles, the drafts and goals already broken down, `choices` of 4.7 is null, and `choices` of 4.11 is only `Go to my grid`;
the day's `not_broken_down` flag exists only for LIVE goals, while a goal waiting in its square (the ones 4.11 offers) is not live.

THE FIELD (derived: the plan gives no name, so this is the tester's; the service owner may rename it and the tester's two helpers below are the one place to change):
    on the served question 4.7 and on the served question 4.11 of `read_session_script`: `offered`, a list of `{"id": <the goal's id>, "title": <the goal's own words>}`,
        4.7   every related goal kept by the ring (the centre is never in it), in the order the ring kept them
        4.11  the related goals that are not broken down yet (no Milestone and no Step), whether live or not, never a goal already broken down; in the same order
    on the served question 4.11 only: `say_once: "few_at_a_time"` while the line has not been said (`Settings.few_at_a_time_said_on` unset) AND picking one more goal would make more than
        three live (three or more are live now); absent otherwise. The line itself is `Few at a time works better; it is your choice.` (the page shows it once, beside the choice).
    no other question carries `offered`.

Must-allow beside must-refuse in every test: the list holds the right goals AND leaves the wrong ones out; the line shows when due AND is absent when not due and when already said.
Run:  uv run pytest -q tests/service/test_setup_goal_offers.py
"""

import pytest
import support_keepv2 as k
from support_keepv2 import TITLES, Sitting, entries, save, subst
from support_setup_drafts_and_tools import read, set_setting

HANDLES = [*(f"new:4.1.{n}" for n in range(1, 6)), "new:4.2.1"]
HULL, LEARN = "new:4.1.1", "new:4.1.4"
LINE = "few_at_a_time"


def question(out, qid):
    return next(q for q in out["questions"] if q["id"] == qid)


def offered_of(sitting, part, qid, scope=None):
    """The list the service gives for question `qid` of `part` (None when the question carries none)."""
    out = read(sitting.store, who=sitting.who, session=part, scope=scope)
    return question(out, qid).get("offered")


def say_once_of(sitting):
    out = read(sitting.store, who=sitting.who, session="another-goal")
    return question(out, "4.11").get("say_once")


@pytest.fixture
def ring(tmp_path):
    s = Sitting(tmp_path / "ring")
    s.centre()
    s.save("ring")
    s.keep("ring")
    yield s
    s.close()


@pytest.fixture
def hull_done(tmp_path):
    s = Sitting(tmp_path / "hull")
    s.through("routine:new:4.1.1")
    yield s
    s.close()


@pytest.fixture
def both_done(tmp_path):
    s = Sitting(tmp_path / "both")
    s.through("routine:new:4.1.4")
    yield s
    s.close()


def ids_and_titles(offered):
    assert isinstance(offered, list), f"the service gives no `offered` list: {offered!r}"
    assert all(set(o) >= {"id", "title"} for o in offered), offered
    return [o["id"] for o in offered], [o["title"] for o in offered]


# ---------------------------------------------------------------- 4.7: the kept related goals
def test_4_7_offers_every_goal_the_ring_kept_in_its_own_words_and_never_the_centre(ring):
    ids, titles = ids_and_titles(offered_of(ring, "start", "4.7"))
    assert sorted(ids) == sorted(ring.ids[h] for h in HANDLES)
    assert sorted(titles) == sorted(TITLES[h] for h in HANDLES)
    assert all(not str(t).startswith("new:") for t in titles), "never a handle in the person's place"
    centre = read(ring.store, who=ring.who, session="start")["placeholders"]["centre goal"]
    assert centre not in titles, "the centre goal is never one of the goals to start with"


def test_no_other_question_of_the_start_part_carries_an_offered_list(ring):
    out = read(ring.store, who=ring.who, session="start")
    assert question(out, "4.7").get("offered"), "the picker has its list"
    assert [q["id"] for q in out["questions"] if q.get("offered") is not None] == ["4.7"], (
        "no other question of the part carries one"
    )


# ---------------------------------------------------------------- 4.11: the goals not broken down yet
def test_4_11_offers_the_goals_not_broken_down_yet_and_never_the_one_just_broken_down(hull_done):
    ids, titles = ids_and_titles(offered_of(hull_done, "another-goal", "4.11"))
    others = [h for h in HANDLES if h != HULL]
    assert sorted(ids) == sorted(hull_done.ids[h] for h in others)
    assert sorted(titles) == sorted(TITLES[h] for h in others)
    assert TITLES[HULL] not in titles and hull_done.ids[HULL] not in ids


def test_4_11_still_offers_go_to_my_grid_and_the_offer_shrinks_after_a_second_goal(hull_done, both_done):
    out = read(both_done.store, who=both_done.who, session="another-goal")
    assert question(out, "4.11")["choices"] == ["Go to my grid"]
    ids, titles = ids_and_titles(question(out, "4.11").get("offered"))
    left = [h for h in HANDLES if h not in (HULL, LEARN)]
    assert sorted(ids) == sorted(both_done.ids[h] for h in left)
    assert TITLES[HULL] not in titles and TITLES[LEARN] not in titles
    # the twin: with only the hull broken down the second goal is still offered
    _ids, before = ids_and_titles(offered_of(hull_done, "another-goal", "4.11"))
    assert TITLES[LEARN] in before


# ---------------------------------------------------------------- the line said once
def make_live(sitting, handle):
    sitting.store.query("MATCH (n:Node {id: $i}) SET n.live = true RETURN n.id AS i", {"i": sitting.ids[handle]})


def test_the_advice_comes_with_the_offer_only_when_one_more_live_goal_would_pass_three(both_done):
    assert say_once_of(both_done) is None, "two goals live: a third is not past three"
    make_live(both_done, "new:4.1.2")
    assert say_once_of(both_done) == LINE, "three live: the next pick would be a fourth"


def test_the_advice_is_not_offered_again_once_it_was_said(both_done):
    make_live(both_done, "new:4.1.2")
    assert say_once_of(both_done) == LINE
    set_setting(both_done.store, "few_at_a_time_said_on", "2026-12-07")
    assert say_once_of(both_done) is None


# ---------------------------------------------------------------- guard (expected green today): the service never sends 4.4 between items
def test_the_served_position_never_jumps_to_4_4_between_the_items_of_5_2_or_5_r(tmp_path):
    """Finding 3 of the walk: the 4.4 screens between items come from the page, not from `position.question_id`. This pins the service's side."""
    s = Sitting(tmp_path / "walk")
    s.centre()
    s.save("ring")
    s.keep("ring")
    s.save("start")
    s.keep("start")
    hull = s.ids[HULL]
    seen = []
    for e in entries("block", scope=HULL):
        payload = k.body_of(subst({a: b for a, b in e.items() if a not in ("suggestion", "use_suggestion")}, s.ids))
        save(s.store, payload, s.who)
        seen.append(read(s.store, who=s.who, session="block", scope=hull)["position"]["question_id"])
    assert "4.4" not in seen, seen
    assert {"5.2", "5.r"} <= set(seen), "the walk did pass through both repeated questions"
