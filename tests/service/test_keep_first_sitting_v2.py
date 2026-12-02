"""Slice keep-v2: the whole first sitting kept for real, from an empty store, part by part (centre, ring, start, then block and routine for each goal). Written by the tester; the builder never edits tests/.

Replaces `test_setup_complete_13b.py` (slice 13b), whose run was Sessions 1 to 8 of script 1.5. Pins N2 and N22 (a goal picked at 4.11 gets its block and its routine; `Go to my grid` ends the
sitting with the goals not broken down still unfinished in their squares), N14 and N17 (exactly one live goal after `start`; an unfinished goal is never live and holds its square), N21 (no
answer is left behind, read from the script's `keep_writes` and the fixture, not from a typed list) and the completion rule (the setup is complete once `first-day` is opened and today's
tests hold).

Two runs, as the note's last section asks: `Go to my grid` at the first 4.11 offer (one live goal) and a second goal broken down first (two live goals).
Derived where a test says "derived".

Removed as 1.5-only (the file `test_setup_complete_13b.py` is deleted): the sittings of Sessions 1 to 8, `skip_session(7)` and `open_session(8)`, the seeded-run tests built on Session 4's seven goals, and the
`needs_all_sessions` skip.
"""

import pytest
from support_keep_session import everything_stored, settings
from support_keepv2 import NOT_MAPPED_YET, Sitting, drafts_by_status, entries, goal, live_goals, save, subst
from support_record_and_patch import NOW_MON, day_body
from support_setup_drafts_and_tools import MARK, body, open_
from support_setup_position import pos

from script_v2_walk import approved_v2, question_index

FIRST_SITTING = ("centre", "ring", "start", "block", "routine")


@pytest.fixture
def sitting(tmp_path):
    s = Sitting(tmp_path / "sitting")
    yield s
    s.close()


def related(store):
    return {
        r["id"]: r["p"]
        for r in store.query(
            "MATCH (g:Goal) WHERE coalesce(g.centre, false) = false RETURN g.id AS id, properties(g) AS p"
        )
    }


def kept_keys(store):
    return [str(k) for k in settings(store)["setup_kept"]]


# ================================================================ one goal, then `Go to my grid` (N22)
def test_go_to_my_grid_at_the_first_offer_ends_the_sitting_with_one_live_goal_and_five_unfinished_in_their_squares(
    sitting,
):
    done = sitting.through("routine:new:4.1.1")
    assert done == ["centre", "ring", "start", "block:new:4.1.1", "routine:new:4.1.1"]
    hull = sitting.ids["new:4.1.1"]
    assert kept_keys(sitting.store) == ["centre", "ring", "start", f"block:{hull}", f"routine:{hull}"]
    assert live_goals(sitting.store) == [hull]
    others = {g: p for g, p in related(sitting.store).items() if g != hull}
    assert len(others) == 5
    for gid, props in others.items():
        assert props["unfinished"] is True and props.get("live") in (None, False) and not props.get("test_of_done"), gid
    shown = {c["node_id"] for c in day_body(sitting.store)["cells"] if c["node_id"]}
    assert (
        set(related(sitting.store)) <= shown
    )  # every goal of the ring holds its square, the unfinished ones included (N17)


def test_the_position_after_the_first_routine_is_another_goal_and_after_go_to_my_grid_it_is_first_day(sitting):
    """N2's twin pins on a real run: after a `routine` Keep in the first sitting the position is `another-goal`; 4.11 answered `Go to my grid` makes it `first-day`."""
    sitting.through("routine:new:4.1.1")
    assert pos(sitting.store)["session"] == "another-goal"
    save(sitting.store, body("4.11", {"choice": "Go to my grid"}, item="1"))
    assert pos(sitting.store)["session"] == "first-day"


# ================================================================ a second goal first (N22)
def test_a_second_goal_picked_at_4_11_is_broken_down_and_the_sitting_ends_with_two_live_goals(sitting):
    """4.11 `{item: learning to sail}`: its block asks 4.4 first (the goal is unfinished), then its routine; both goals are live, four stay unfinished, and the review Habits are made once."""
    sitting.through("routine:new:4.1.1")
    hull = sitting.ids["new:4.1.1"]
    learn = sitting.ids["new:4.1.4"]
    save(sitting.store, body("4.11", {"item": learn}, item="1"))
    assert pos(sitting.store)["session"] == "block" and pos(sitting.store)["scope"] == learn
    sitting.through("routine:new:4.1.4")
    assert live_goals(sitting.store) == sorted([hull, learn])
    assert kept_keys(sitting.store)[-4:] == [f"block:{hull}", f"routine:{hull}", f"block:{learn}", f"routine:{learn}"]
    assert sum(1 for p in related(sitting.store).values() if p.get("unfinished")) == 4
    for title in ("Weekly review", "Monthly revision"):
        assert sitting.store.query("MATCH (h:Habit {title: $t}) RETURN count(h) AS n", {"t": title})[0]["n"] == 1
    assert (
        sitting.store.query("MATCH (h:Habit) RETURN count(h) AS n")[0]["n"] == 2 + 3 + 2
    )  # the hull's two, learning to sail's three, the two reviews
    assert goal(sitting.store, learn)["test_of_done"].startswith("Done when I have the club's solo-sailing certificate")


# ================================================================ no answer is left behind (N21)
def test_no_answer_of_the_first_sitting_is_left_behind(sitting):
    """N21, read from the script and the fixture: every question of every part of the sitting has `keep_writes`; and for every answered draft of the main run, after its part is kept,
    the store holds what its question stores (its words found on a node, a link or the Settings), or the draft is still there (held back or parked), or all the question's
    entries are `acts_at_once` or `chooses_next_part`, or it is `draft_only`."""
    script = approved_v2()
    index = question_index(script)
    missing = sorted(q for q, obj in index.items() if not obj.get("keep_writes"))
    assert missing == [], f"questions with no keep_writes: {missing}"
    sitting.through("routine:new:4.1.4")
    store = sitting.store
    stored = everything_stored(store)
    node_ids = {r["i"] for r in store.query("MATCH (n:Node) RETURN n.id AS i")}
    left = drafts_by_status(store)
    checked = 0
    for part in FIRST_SITTING:
        final = {}
        for e in entries(part):
            final[body_key(e, sitting.ids)] = e  # a draft saved twice holds only its last words
        for e in final.values():
            qid = e["id"]
            if e.get("that_is_all") or e["draft_item"] == "end" or qid in NOT_MAPPED_YET or e.get("value") == MARK:
                continue
            writes = {w["writes"] for w in index[qid]["keep_writes"]}
            if writes <= {"acts_at_once", "chooses_next_part"} or index[qid].get("stores") in (None, "draft_only"):
                continue
            payload = body_key(e, sitting.ids)
            if payload in left:
                continue
            table = index[qid].get("value_map")
            raw = e["value"]
            if table and isinstance(raw, str):
                raw = table[raw]
            elif table and isinstance(raw, list):  # 1.9: a list of ticked choices, each stored through the table
                raw = [table[x] for x in raw]
            value = subst(raw, sitting.ids)
            words = {
                w for w in leaf_words(value) if w not in node_ids and not w.startswith(("new:", "draft:", "centre|"))
            }
            if qid in ("5.2",):  # the type is the node's label (Step or Habit), not a word on it
                continue
            assert words <= stored, (part, qid, e["draft_item"], sorted(words - stored))
            checked += 1
    assert checked > 45, (
        checked
    )  # worked: at most 80 answered drafts of the five parts are checked; those left as drafts and the marker answers are not counted


def leaf_words(value):
    if isinstance(value, str):
        return {value}
    if isinstance(value, dict):
        return set().union(*[leaf_words(v) for v in value.values()]) if value else set()
    if isinstance(value, list):
        return set().union(*[leaf_words(v) for v in value]) if value else set()
    return set()


def body_key(e, ids):
    scope = subst(e.get("scope") or "centre", ids)
    return f"{scope}|{e['id']}|{subst(e['draft_item'], ids)}"


# ================================================================ the setup is complete once `first-day` is opened (N2)
@pytest.mark.parametrize("opened", [False, True])
def test_the_setup_is_complete_only_once_first_day_is_opened(sitting, opened):
    """Worked: after one goal broken down and `Go to my grid`, the setup is not complete until `first-day` is opened (Monday 7 December 2026: the hull's Habits run Monday to Friday, so today has
    a target); opened, `setup_complete_on` is that day and the day's header says complete."""
    sitting.through("routine:new:4.1.1")
    save(sitting.store, body("4.11", {"choice": "Go to my grid"}, item="1"))
    if opened:
        open_(sitting.store, "first-day", who=sitting.who)
    header = day_body(sitting.store)["header"]["setup"]
    assert header["complete"] is opened
    stored = settings(sitting.store).get("setup_complete_on")
    assert (str(stored) == NOW_MON.date().isoformat()) is opened and (stored is None) is (not opened)
