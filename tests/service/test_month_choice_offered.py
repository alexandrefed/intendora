"""The service side of the month's re-choice of the live goals (4.9, part `month-choice`). Written by the tester; the builder never edits tests/.

The page draws 4.9 as tiles, like 4.7 and 4.11 (see tests/service/test_setup_goal_offers.py), from a list the SERVICE gives: which goals may be chosen lives once on the
server, in the rule `build_month_choice` checks at Keep, and never in the page. The served 4.9 carries no such list today (`pick_and_swap` has no screen).

The script's own words for 4.9 (read from sessions-v2.json, never retyped here): "Beside each live goal: its leverage line (4.7) if it has one; beside each waiting goal:
its `For now I will say no` line (4.8); and, once, the foundations the person's past successes leaned on (3.2)."

THE FIELDS (derived: the plan gives no names, so these are the tester's; the service owner may rename them and the helpers `offered_of` and `foundations_of` below are the one place to change):
    on the served question 4.9 of `read_session_script(session="month-choice")`:
        `offered`      a list, one entry per related goal of the centre that is not archived and whose link to the centre has not ended, live AND waiting (a waiting goal with no test
                       of done yet included: Keep holds that one back, it never refuses it), in the order of their rank, each
                       {"id": <the goal's id>, "title": <its own words>, "live": <bool>, "leverage": <the 4.7 line on its link, or None>, "say_no": <its `parked_reason` (4.8), or None>}
                       never the centre, never an archived goal, never a goal that does not support the centre
        `foundations`  the distinct areas the person named at 3.2 (`look_back.successes[].area` of the centre), as a list of the person's own words in the order first named, said ONCE on the
                       question and never repeated inside an `offered` entry; None (or absent) when no success was recorded
    no other question carries `offered` or `foundations`.
    The rule is the keep's: an id that appears in `offered` is accepted by Keep as `moved_most`, `make_live` or `park`; an id that does not appear is refused by it.

Must-allow beside must-refuse in every test: the list holds the right goals AND leaves the wrong ones out.
Run:  uv run pytest -q tests/service/test_month_choice_offered.py
"""

import json

import pytest
from support_keep_session import inner, keep
from support_keepv2 import CENTRE, HULL, LEARN, SAILS, SAND, SEED_IDS, TITLES, goal, link, save, seeded
from support_setup_drafts_and_tools import MARK, body, read

from intendora.ops import OpError

SEEDED_HANDLES = [h for h in SEED_IDS if h != "new:4.10.1"]
RELATED = [SEED_IDS[h] for h in SEEDED_HANDLES]
STRAY = "g-stray"
SUCCESSES = [
    {"what": "My library qualification at 40.", "area": "habits and environment"},
    {"what": "Learning to swim at 44.", "area": "mind"},
    {"what": "The allotment, three seasons.", "area": "habits and environment"},
]


def question(out, qid):
    return next(q for q in out["questions"] if q["id"] == qid)


def served(store, part="month-choice"):
    return read(store, session=part)


def offered_of(store):
    """The list the service gives for 4.9 (None when the question carries none)."""
    return question(served(store), "4.9").get("offered")


def foundations_of(store):
    return question(served(store), "4.9").get("foundations")


def listed(store):
    offered = offered_of(store)
    assert isinstance(offered, list), f"the service gives no `offered` list on 4.9: {offered!r}"
    assert all(set(o) >= {"id", "title", "live", "leverage", "say_no"} for o in offered), offered
    return offered


def finish(store, gid, *, live):
    store.query(
        "MATCH (n:Node {id: $id}) SET n.test_of_done = 'Done when it is done.', n.unfinished = false, n.live = $live RETURN n.id AS id",
        {"id": gid, "live": live},
    )


@pytest.fixture
def month(tmp_path):
    """The hull and learning to sail live, the other four waiting (unfinished), a stray goal that supports nothing, nothing archived."""
    store, who = seeded(tmp_path / "month", "start")
    finish(store, LEARN, live=True)
    store.query(
        "CREATE (g:Goal:Node {id: $id, title: 'A goal the centre does not lean on'}) RETURN g.id AS id", {"id": STRAY}
    )
    yield store, who
    store.close()


def accepted(store, who, goal_id):
    """True when Keep takes `goal_id` as the goal that moved the centre most; False when it refuses it (the rule `offered` must follow)."""
    save(store, body("4.9", {"moved_most": goal_id, "make_live": None, "park": None, "reason": None}), who)
    try:
        inner(keep(store, "month-choice"))
    except OpError:
        return False
    return True


# ---------------------------------------------------------------- who is offered
def test_every_related_goal_live_or_waiting_is_offered_in_its_own_words_in_rank_order_and_the_centre_never(month):
    store, _who = month
    offered = listed(store)
    rank = [
        r["id"]
        for r in store.query(
            "MATCH (g:Goal)-[r:SUPPORTS]->(c:Goal {centre: true}) WHERE r.ended_at IS NULL AND g.archived_at IS NULL RETURN g.id AS id ORDER BY r.rank, g.id"
        )
    ]
    assert [o["id"] for o in offered] == rank and sorted(rank) == sorted(RELATED), "all six, in the order of their rank"
    assert {o["id"]: o["title"] for o in offered} == {SEED_IDS[h]: TITLES[h] for h in SEEDED_HANDLES}
    assert all(not str(o["title"]).startswith("new:") for o in offered), "never a handle in the person's place"
    live = {o["id"] for o in offered if o["live"] is True}
    assert live == {HULL, LEARN}, "the two live goals are told apart from the four waiting ones"
    assert SAND in {o["id"] for o in offered} and goal(store, SAND).get("unfinished") is True, (
        "a waiting goal with no test of done is offered too"
    )
    assert CENTRE not in {o["id"] for o in offered}, "the centre is not one of the goals to choose"


def archive(store, gid):
    store.query("MATCH (g:Node {id: $id}) SET g.archived_at = datetime() RETURN g.id AS id", {"id": gid})


def end_link(store, gid):
    store.query(
        "MATCH (g:Node {id: $id})-[r:SUPPORTS]->(:Node {id: $c}) SET r.ended_at = datetime() RETURN count(r) AS n",
        {"id": gid, "c": CENTRE},
    )


def nothing(store, gid):  # noqa: ARG001
    return None


# (what is done to the store, the goal named at Keep, whether the keep accepts it): the refused cases first, the allowed ones beside them
RULE = [
    pytest.param(archive, SAILS, False, id="refused-archived-goal"),
    pytest.param(end_link, SAND, False, id="refused-goal-whose-link-ended"),
    pytest.param(nothing, STRAY, False, id="refused-goal-that-supports-nothing"),
    pytest.param(nothing, CENTRE, False, id="refused-the-centre"),
    pytest.param(nothing, HULL, True, id="allowed-live-goal"),
    pytest.param(nothing, SAND, True, id="allowed-waiting-goal"),
    pytest.param(nothing, "g-f", True, id="allowed-waiting-goal-with-no-test-of-done-yet"),
]


@pytest.mark.parametrize(("change", "named", "kept"), RULE)
def test_a_goal_the_keep_would_refuse_is_never_offered_and_a_goal_it_accepts_is(month, change, named, kept):
    """The one rule, from both sides: the goal named at Keep is accepted exactly when the service offers it (a fresh store each, since a part is kept once)."""
    store, who = month
    change(store, named)
    assert accepted(store, who, named) is kept, f"Keep {'accepts' if kept else 'refuses'} {named}"
    assert (named in {o["id"] for o in listed(store)}) is kept, f"{named} is {'offered' if kept else 'not offered'}"


def test_a_goal_that_leaves_the_ring_between_two_reads_leaves_the_list(month):
    store, _who = month
    assert SAILS in {o["id"] for o in listed(store)}
    store.query("MATCH (g:Node {id: $id}) SET g.archived_at = datetime() RETURN g.id AS id", {"id": SAILS})
    now = {o["id"] for o in listed(store)}
    assert SAILS not in now and {HULL, LEARN, SAND} <= now


# ---------------------------------------------------------------- the lines beside each goal
def test_a_live_goal_carries_its_leverage_line_a_waiting_goal_its_say_no_line_and_a_goal_with_none_says_none(month):
    store, _who = month
    said = "Not this year, so that the boat gets my winter."
    store.query("MATCH (g:Node {id: $id}) SET g.parked_reason = $r RETURN g.id AS id", {"id": SAND, "r": said})
    by = {o["id"]: o for o in listed(store)}
    leverage = link(store, HULL, CENTRE).get("leverage")
    assert leverage and by[HULL]["leverage"] == leverage, "the live hull shows the line it was chosen with at 4.7"
    assert by[SAND]["say_no"] == said, "the waiting goal shows its 4.8 line"
    assert by[SAND]["leverage"] is None and by[HULL]["say_no"] is None, (
        "a line is beside the kind of goal that has it, nothing is made up"
    )
    assert by[LEARN]["leverage"] is None and by[SAILS]["say_no"] is None, "no line stored, none shown"


def test_the_marker_not_yet_known_is_not_shown_as_a_line(month):
    store, _who = month
    store.query(
        "MATCH (:Node {id: $id})-[r:SUPPORTS]->(:Node {id: $c}) WHERE r.ended_at IS NULL SET r.leverage = 'Not yet known' RETURN count(r) AS n",
        {"id": HULL, "c": CENTRE},
    )
    assert {o["id"]: o for o in listed(store)}[HULL]["leverage"] is None


# ---------------------------------------------------------------- the foundations, once
def test_the_foundations_the_successes_leaned_on_are_said_once_on_the_question_and_none_when_none_were_named(month):
    store, _who = month
    assert not foundations_of(store), "no success recorded: no foundations line"
    store.query(
        "MATCH (c:Goal {centre: true}) SET c.look_back_json = $j RETURN c.id AS id",
        {"j": json.dumps({"successes": SUCCESSES})},
    )
    assert foundations_of(store) == ["habits and environment", "mind"], "each area once, in the order first named"
    assert all("foundations" not in o and "area" not in o for o in listed(store)), (
        "said once on the question, not beside every goal"
    )


# ---------------------------------------------------------------- no other question carries them
def test_no_other_question_of_the_part_or_of_another_part_carries_the_list_or_the_foundations(month):
    store, _who = month
    out = served(store)
    assert question(out, "4.9").get("offered"), "the picker has its list"
    for q in out["questions"]:
        if q["id"] != "4.9":
            assert q.get("offered") is None and q.get("foundations") is None, q["id"]
    other = read(store, session="what-waits")
    assert all(q.get("offered") is None and q.get("foundations") is None for q in other["questions"])


def test_not_yet_known_at_4_9_still_keeps_and_changes_no_goal(month):
    """Guard (green today): the list changes how 4.9 is drawn, never what an empty answer does."""
    store, who = month
    before = {g: dict(goal(store, g)) for g in (HULL, LEARN, SAND)}
    save(store, body("4.9", MARK), who)
    inner(keep(store, "month-choice"))
    assert {g: dict(goal(store, g)) for g in before} == before
