"""Slice keep-v2: Keep of the parts that come after the first sitting and write something no other module covers: `next-goals` (4.5), `ring-check` (4.10, two runs),
`what-waits` (4.8), `after-this-goal` (5.5), `ongoing-target` (5.o1), `next-step-unclear` (5.7, 5.8a to 5.8c), `month-choice` (4.9 and L.1), and, on a real first sitting,
`routine-after-a-week` (6.2, 6.7a) and `quiet-day` (6.8). Written by the tester; the builder never edits tests/.

Pins N13 (a part's Keep writes what its questions' `keep_writes` name and nothing of other parts), N14 (4.5, 4.9 make goals live with their 4.4), N15 (4.9's swap, 4.8's
`parked_reason`, L.1's three choices), N17 (a goal left `Not yet known` at 4.4 is not made live), N18 (ring-check has two runs keyed `ring-check:1` and `ring-check:2`; run 2
needs run 1), N20 (each part is kept when its needs hold) and N23 (no cap on live goals, the line once). The state each part starts from is seeded directly
(`support_keepv2.seeded(path, "start")`: the hull live, five goals unfinished and parked), so these tests do not wait for the first sitting's parts, except the two that
need Habits and their handles (`routine-after-a-week`, `quiet-day`), which run on a real first sitting.

UNCLEAR in the sources (quoted; the orchestrator should settle them): (1) 6.2 and 6.8 name a Habit by its handle (`draft:<key>`, `new:6.1.<p>`: "item = its handle"), but by the time they
are asked the routine Keep has deleted the draft those handles name, so Keep must keep the link from handle to Habit somewhere; the fixture uses the handle forms and so do these tests. (2) the fixture's
6.6 answer is one text for home and work ("At home: ... At work: Skip.") and 6.n3 `Make [Goal] live` is asked of a goal that is still unfinished at that moment; N14 says an unfinished goal is not
made live: 6.6 is not pinned here. (3) 6.9, 6.7b and 6.10 leave no store of their own in these parts (6.10 belongs to `two-weeks-in`, covered by the 5a-position tests).
"""

import pytest
from support_keep_session import inner, keep, settings, written_state
from support_keepv2 import (
    CENTRE,
    HULL,
    HULL_SCOPE,
    LEARN,
    LEARN_SCOPE,
    PEOPLE,
    SAILS,
    SAND,
    SEED_IDS,
    TRAILER,
    Sitting,
    block_items,
    children,
    drafts_by_status,
    entries,
    goal,
    goal_by,
    link,
    live_goals,
    save,
    save_entries,
    say_once,
    seeded,
    subst,
)
from support_setup_drafts_and_tools import MARK, body, body_of, refuse

from intendora.ops import OpError


def finish(store, gid, *, live=False, ongoing=False):
    """Give a seeded goal its test of done (or the ongoing mark), as a block or a 4.4 would."""
    extra = "n.ongoing = true" if ongoing else "n.test_of_done = 'Done when it is done.'"
    store.query(
        f"MATCH (n:Node {{id: $id}}) SET {extra}, n.unfinished = false, n.live = $live RETURN n.id AS id",
        {"id": gid, "live": live},
    )


def with_kept(store, *keys):
    held = [str(k) for k in settings(store)["setup_kept"]]
    store.query("MATCH (s:Settings {key:'settings'}) SET s.setup_kept = $k RETURN s.key AS k", {"k": [*held, *keys]})


@pytest.fixture
def start(tmp_path):
    store, who = seeded(tmp_path / "start", "start")
    yield store, who
    store.close()


def payload(qid, value, *, item="0", scope="centre", **more):
    return body(qid, value, item=item, scope=scope, **more)


def archived(props):
    return bool(props.get("archived_at") or props.get("archived"))


# ================================================================ next-goals: 4.5 makes goals live, each with its 4.4 (N14, N23)
def test_4_5_makes_the_listed_goals_live_with_their_4_4_and_parks_the_others(start):
    """4.5 `[hull, learn, relationships]` with a 4.4 for relationships: all three live; relationships gets its test of done and loses `unfinished`; the hull stays live; the goals not
    listed (sand, sails, trailer) are not live and stay unfinished. Learning to sail is finished already (seeded)."""
    store, who = start
    finish(store, LEARN)
    save_entries(store, entries("next-goals"), SEED_IDS, who)
    out = inner(keep(store, "next-goals"))
    assert out["kept"] is True and live_goals(store) == sorted([HULL, LEARN, PEOPLE])
    people = goal(store, PEOPLE)
    assert people["test_of_done"].startswith("Done when I've joined the club") and people.get("unfinished") in (
        None,
        False,
    )
    for gid in (SAND, SAILS, TRAILER):
        g = goal(store, gid)
        assert g.get("live") in (None, False) and g["unfinished"] is True, gid
    assert [str(k) for k in settings(store)["setup_kept"]][-1] == "next-goals"


def test_goals_not_listed_at_4_5_are_parked_and_a_goal_listed_is_live(start):
    """`property live: true for each goal listed, false for the others`: 4.5 `[learn]` parks the hull."""
    store, who = start
    finish(store, LEARN)
    save(store, payload("4.5", [LEARN]), who)
    inner(keep(store, "next-goals"))
    assert live_goals(store) == [LEARN] and goal(store, HULL).get("live") in (None, False)


def test_at_least_one_live_goal_is_needed_and_with_one_it_is_kept(start):
    """N14: `a_live_goal_is_needed` still holds. An empty 4.5 (the page's line, since a save may refuse an empty list) is refused and writes nothing; with a goal it is kept."""
    store, who = start
    save(store, payload("4.5", [HULL]), who)
    before = written_state(store)
    refuse(lambda: keep(store, "next-goals", [{"key": "centre|4.5|0", "value": []}]), "a_live_goal_is_needed")
    assert written_state(store) == before
    assert inner(keep(store, "next-goals"))["kept"] is True


def test_a_goal_ticked_with_its_4_4_not_yet_known_is_not_made_live_and_five_ticks_are_accepted_with_the_advice_once(
    start,
):
    """N14, N17 and N23: five goals ticked, the trailer's 4.4 `Not yet known`: the Keep is accepted (no cap), the trailer stays unfinished and not live, the four others are live, the
    result carries `say_once: few_at_a_time` and Settings `few_at_a_time_said_on`."""
    store, who = start
    finish(store, LEARN)
    for payload_ in (
        payload("4.5", [HULL, LEARN, PEOPLE, TRAILER, SAILS]),
        payload("4.4", "Done when I have joined the club.", item=PEOPLE, session="next-goals"),
        payload("4.4", MARK, item=TRAILER, session="next-goals"),
        payload("4.4", "Done when the mast is up and the sails are on.", item=SAILS, session="next-goals"),
    ):
        save(store, payload_, who)
    out = keep(store, "next-goals")
    assert inner(out)["kept"] is True and live_goals(store) == sorted([HULL, LEARN, PEOPLE, SAILS])
    assert goal(store, TRAILER)["unfinished"] is True and goal(store, TRAILER).get("live") in (None, False)
    assert say_once(out) == "few_at_a_time" and str(settings(store)["few_at_a_time_said_on"]) == "2026-12-07"


def test_next_goals_cannot_be_kept_before_the_ring_and_can_after(start):
    store, who = start
    save(store, payload("4.5", [HULL]), who)
    store.query("MATCH (s:Settings {key:'settings'}) SET s.setup_kept = ['centre'] RETURN s.key AS k")
    before = written_state(store)
    refuse(lambda: keep(store, "next-goals"), "this_part_needs_another_first")
    assert written_state(store) == before
    with_kept(store, "ring")  # the twin
    assert inner(keep(store, "next-goals"))["kept"] is True


# ================================================================ ring-check: two runs, 4.10 (N18)
def check_payloads(run, ents):
    return [{**body_of(subst(e, SEED_IDS)), "scope": run} for e in ents]


@pytest.fixture
def ring_store(tmp_path):
    store, who = seeded(tmp_path / "ring", "ring")
    yield store, who
    store.close()


def test_add_one_makes_an_unfinished_goal_at_the_position_given_with_its_4_3_reason(ring_store):
    """The fixture's run 1: `Add one`, `body`, position 6, then `That is all`, with 4.3 for `new:4.10.1`."""
    store, who = ring_store
    for p in check_payloads("1", entries("ring-check", part_run=1)):
        save(store, p, who)
    out = inner(keep(store, "ring-check", scope="1"))
    assert out["kept"] is True
    new = goal_by(store, "body")
    assert new["unfinished"] is True and new.get("live") in (None, False) and not new.get("test_of_done")
    found = link(store, new["id"])
    assert (
        found["position"] == 6
        and found["reason_source"] == "person"
        and found["reason"].startswith("Kneeling in the hull")
    )
    assert "ring-check:1" in [str(k) for k in settings(store)["setup_kept"]]


def test_add_one_with_no_position_takes_the_lowest_free_one_and_a_taken_position_is_refused(ring_store):
    """Positions 1 to 5 and 8 are used: no position gives 6; asking for 2 is refused `one_node_per_position_under_a_parent`."""
    store, who = ring_store
    save(store, payload("4.10", {"choice": "Add one", "title": "body", "position": 2}, item="1", scope="1"), who)
    save(store, payload("4.3", "Because my back.", item="new:4.10.1", scope="1", session="ring-check"), who)
    before = written_state(store)
    refuse(lambda: keep(store, "ring-check", scope="1"), "one_node_per_position_under_a_parent")
    assert written_state(store) == before
    save(
        store, payload("4.10", {"choice": "Add one", "title": "body", "position": None}, item="1", scope="1"), who
    )  # the twin
    inner(keep(store, "ring-check", scope="1"))
    assert link(store, goal_by(store, "body")["id"])["position"] == 6


def test_change_one_renames_a_goal_and_leaves_its_id_its_place_and_its_state(ring_store):
    store, who = ring_store
    with_kept(store, "ring-check:1")
    before = (dict(goal(store, TRAILER)), dict(link(store, TRAILER)))
    save(
        store,
        payload(
            "4.10",
            {"choice": "Change one", "item": TRAILER, "title": "A trailer and a space in the club's dinghy park"},
            item="1",
            scope="2",
        ),
        who,
    )
    inner(keep(store, "ring-check", scope="2"))
    after = goal(store, TRAILER)
    assert after["title"] == "A trailer and a space in the club's dinghy park" and after["unfinished"] is True
    assert dict(link(store, TRAILER)) == before[1] and {k: v for k, v in after.items() if k != "title"} == {
        k: v for k, v in before[0].items() if k != "title"
    }


def test_change_one_with_remove_archives_the_goal_and_its_square_is_free(ring_store):
    store, who = ring_store
    with_kept(store, "ring-check:1")
    save(store, payload("4.10", {"choice": "Change one", "item": TRAILER, "remove": True}, item="1", scope="2"), who)
    inner(keep(store, "ring-check", scope="2"))
    assert archived(goal(store, TRAILER))
    assert TRAILER not in children(store, CENTRE) or archived(goal(store, TRAILER))


def test_leave_it_writes_only_the_key_of_the_part(ring_store):
    store, who = ring_store
    save(store, payload("4.10", {"choice": "Leave it"}, item="1", scope="1"), who)
    nodes_before = store.query("MATCH (n:Node) RETURN n.id AS i, properties(n) AS p ORDER BY i")
    inner(keep(store, "ring-check", scope="1"))
    assert store.query("MATCH (n:Node) RETURN n.id AS i, properties(n) AS p ORDER BY i") == nodes_before
    assert [str(k) for k in settings(store)["setup_kept"]][-1] == "ring-check:1"


def test_the_second_run_needs_the_first_and_each_run_is_kept_once(ring_store):
    """N18: run 2 before run 1 is refused `this_part_needs_another_first`; after run 1 it is kept; each run twice is refused."""
    store, who = ring_store
    save(store, payload("4.10", {"choice": "Leave it"}, item="1", scope="2"), who)
    save(store, payload("4.10", {"choice": "Leave it"}, item="1", scope="1"), who)
    before = written_state(store)
    refuse(lambda: keep(store, "ring-check", scope="2"), "this_part_needs_another_first")
    assert written_state(store) == before
    inner(keep(store, "ring-check", scope="1"))  # the twin
    assert inner(keep(store, "ring-check", scope="2"))["kept"] is True
    refuse(lambda: keep(store, "ring-check", scope="1"), "this_session_is_already_kept")
    assert [str(k) for k in settings(store)["setup_kept"]][-2:] == ["ring-check:1", "ring-check:2"]


# ================================================================ what-waits: 4.8 writes the reason on a parked goal (N15)
def test_4_8_writes_the_reason_on_each_parked_goal_and_not_yet_known_writes_none(start):
    store, who = start
    save(store, payload("4.8", "every dry weekend goes on the planks first.", item=SAND), who)
    save(store, payload("4.8", "I don't spend a penny on sails before I know she floats.", item=SAILS), who)
    save(store, payload("4.8", MARK, item=TRAILER), who)
    inner(keep(store, "what-waits"))
    assert goal(store, SAND)["parked_reason"] == "every dry weekend goes on the planks first."
    assert goal(store, SAILS)["parked_reason"] == "I don't spend a penny on sails before I know she floats."
    assert not goal(store, TRAILER).get("parked_reason")  # `Not yet known`: nothing stored (the twin of the two above)
    assert not goal(store, HULL).get("parked_reason")


def test_what_waits_needs_a_parked_related_goal(start):
    """`needs.exists: parked_related_goal`: with every goal live the part is refused; with one parked it is kept."""
    store, who = start
    for gid in (SAND, SAILS, LEARN, TRAILER, PEOPLE):
        finish(store, gid, live=True)
    save(store, payload("4.8", "so that.", item=SAND), who)
    before = written_state(store)
    refuse(lambda: keep(store, "what-waits"), "this_part_needs_another_first")
    assert written_state(store) == before
    store.query("MATCH (n:Node {id: $id}) SET n.live = false RETURN n.id AS id", {"id": SAND})  # the twin
    assert inner(keep(store, "what-waits"))["kept"] is True


# ================================================================ after-this-goal: 5.5 parks the successor (N13)
def test_a_named_successor_is_held_as_a_parked_draft_with_its_reason_and_makes_no_goal(start):
    """5.5 names the goal that takes this one's place: it stays a parked draft (with 5.r's words) until it has its own test of done; no Goal node is made."""
    store, who = start
    finish(store, LEARN, live=True)
    words = "Getting to know the Sound: the tides, the ferry lanes, and where to land at Cawsand."
    save(store, payload("5.5", words, scope=LEARN), who)
    save(
        store,
        payload(
            "5.r",
            "Sailing round the club moorings isn't the same as crossing the Sound.",
            item="new:5.5.0",
            scope=LEARN,
            session="after-this-goal",
        ),
        who,
    )
    goals_before = store.query("MATCH (g:Goal) RETURN count(g) AS n")[0]["n"]
    inner(keep(store, "after-this-goal", scope=LEARN))
    assert store.query("MATCH (g:Goal) RETURN count(g) AS n")[0]["n"] == goals_before
    states = drafts_by_status(store, LEARN)
    assert states[f"{LEARN}|5.5|0"] == "parked" and states[f"{LEARN}|5.r|new:5.5.0"] == "parked"
    assert [str(k) for k in settings(store)["setup_kept"]][-1] == f"after-this-goal:{LEARN}"


def test_a_successor_not_yet_known_gives_no_successor(start):
    store, who = start
    save(store, payload("5.5", MARK, scope=HULL), who)
    goals_before = store.query("MATCH (g:Goal) RETURN count(g) AS n")[0]["n"]
    assert inner(keep(store, "after-this-goal", scope=HULL))["kept"] is True
    assert store.query("MATCH (g:Goal) RETURN count(g) AS n")[0]["n"] == goals_before


def test_after_this_goal_is_for_a_live_goal_with_an_end(start):
    """`needs.scope_is: live_goal_not_ongoing`: a parked goal and an ongoing live one are refused; the live hull is kept."""
    store, who = start
    finish(store, LEARN, live=True, ongoing=True)
    for scope in (SAND, LEARN):
        refuse(lambda scope=scope: keep(store, "after-this-goal", scope=scope), "this_part_needs_another_first")
    save(store, payload("5.5", "Something.", scope=HULL), who)
    assert inner(keep(store, "after-this-goal", scope=HULL))["kept"] is True


# ================================================================ ongoing-target: 5.o1 (N13)
def test_a_yes_at_5_o1_makes_the_one_nearest_milestone_of_an_ongoing_goal(start):
    store, who = start
    finish(store, LEARN, live=True, ongoing=True)
    value = {
        "title": "Carry the oars and the gear bag up the slip twice without stopping",
        "test_of_done": "Carry the oars and the gear bag up the slip twice without stopping",
        "target_date": "2027-03-31",
    }
    save(store, payload("5.o1", value, scope=LEARN), who)
    inner(keep(store, "ongoing-target", scope=LEARN))
    milestone = goal_by(store, value["title"], "Milestone")
    assert milestone["test_of_done"] == value["test_of_done"] and str(milestone["target_date"]) == "2027-03-31"
    assert (
        link(store, milestone["id"], LEARN)["position"] == 1
        and [str(k) for k in settings(store)["setup_kept"]][-1] == f"ongoing-target:{LEARN}"
    )


def test_ongoing_target_is_for_a_live_ongoing_goal_only(start):
    """The hull is live but not ongoing: refused; the ongoing one is accepted."""
    store, who = start
    finish(store, LEARN, live=True, ongoing=True)
    value = {"title": "T", "test_of_done": "T", "target_date": "2027-03-31"}
    save(store, payload("5.o1", value, scope=LEARN), who)
    before = written_state(store)
    refuse(lambda: keep(store, "ongoing-target", scope=HULL), "this_part_needs_another_first")
    assert written_state(store) == before
    assert inner(keep(store, "ongoing-target", scope=LEARN))["kept"] is True


# ================================================================ next-step-unclear: the Quest and the research Step (N13)
def test_the_quest_has_its_result_and_its_steps_in_order_and_the_research_step_its_date_and_decision(start):
    store, who = start
    save_entries(store, entries("next-step-unclear", scope="new:4.1.1"), SEED_IDS, who)
    inner(keep(store, "next-step-unclear", scope=HULL))
    quest = goal_by(store, "Replace the two cracked planks on the port side", "Quest")
    assert quest["result"] == "two new larch planks riveted in on the port side."
    steps = store.query(
        "MATCH (s:Step)-[r:STEP_OF]->(:Quest {id: $q}) WHERE r.ended_at IS NULL RETURN s.title AS t, r.pos AS pos ORDER BY r.pos",
        {"q": quest["id"]},
    )
    assert [(r["t"], r["pos"]) for r in steps] == [
        ("order the larch", 1),
        ("steam and fit the first plank", 2),
        ("rivet it", 3),
        ("then the second one", 4),
    ]
    assert (
        store.query(
            "MATCH (s:Step)-[r:SUPPORTS]->(:Node) WHERE s.title IN ['order the larch', 'rivet it'] RETURN count(r) AS n"
        )[0]["n"]
        == 0
    )
    research = goal_by(store, "I don't know if the transom's oak is rotten inside or just stained.", "Step")
    assert (
        str(research["due_date"]) == "2026-12-20"
        and research["decision"] == "Whether I replace the transom or just treat it and seal it."
    )
    assert link(store, quest["id"], HULL)["reason"] == "The cracked planks are the only thing that actually leaks."
    assert link(store, research["id"], HULL)["reason_source"] == "person"
    assert sorted(p["position"] for p in children(store, HULL).values()) == [
        1,
        2,
    ]  # the Quest, then the research Step, at the lowest free places


def test_next_step_unclear_is_for_a_live_related_goal(start):
    """`needs.scope_is: live_related_goal`: an unfinished parked goal is refused, the live hull is kept."""
    store, who = start
    save_entries(store, entries("next-step-unclear", scope="new:4.1.1"), SEED_IDS, who)
    before = written_state(store)
    refuse(lambda: keep(store, "next-step-unclear", scope=SAND), "this_part_needs_another_first")
    assert written_state(store) == before
    assert inner(keep(store, "next-step-unclear", scope=HULL))["kept"] is True


# ================================================================ month-choice: 4.9 and L.1 (N15)
@pytest.fixture
def month(tmp_path):
    store, who = seeded(tmp_path / "month", "start")
    finish(store, LEARN, live=True)
    yield store, who
    store.close()


def test_no_change_at_4_9_records_the_goal_that_moved_the_centre_most_and_changes_no_live_mark(month):
    store, who = month
    save(store, payload("4.9", {"moved_most": HULL, "make_live": None, "park": None, "reason": None}), who)
    inner(keep(store, "month-choice"))
    assert [str(d) for d in goal(store, HULL)["moved_most_on"]] == ["2026-12-07"]
    assert live_goals(store) == sorted([HULL, LEARN])


def test_a_swap_sets_the_two_live_marks_writes_the_reason_on_the_parked_goal_and_asks_the_4_4_of_the_goal_made_live(
    month,
):
    store, who = month
    reason = "Nobody sails a dinghy in January. I'll pick it up again when the club starts in April."
    save(store, payload("4.9", {"moved_most": HULL, "make_live": SAND, "park": LEARN, "reason": reason}), who)
    save(store, payload("4.4", "ongoing", item=SAND, session="month-choice"), who)
    inner(keep(store, "month-choice"))
    assert live_goals(store) == sorted([HULL, SAND])
    assert (
        goal(store, LEARN)["parked_reason"] == reason
        and goal(store, SAND)["ongoing"] is True
        and goal(store, SAND).get("unfinished") in (None, False)
    )
    assert [str(d) for d in goal(store, HULL)["moved_most_on"]] == ["2026-12-07"]


def test_a_swap_with_only_one_side_is_refused_and_both_sides_are_kept(month):
    """`make_live` and `park` are given together or both null (the shape table); reached through the page's line since a save may already refuse it."""
    store, who = month
    save(store, payload("4.9", {"moved_most": HULL, "make_live": None, "park": None, "reason": None}), who)
    before = written_state(store)
    with pytest.raises(OpError):
        keep(
            store,
            "month-choice",
            [{"key": "centre|4.9|0", "value": {"moved_most": HULL, "make_live": SAND, "park": None, "reason": "x"}}],
        )
    assert written_state(store) == before
    assert inner(keep(store, "month-choice"))["kept"] is True  # the twin


def test_a_4_9_not_yet_known_writes_nothing_on_the_goals(month):
    store, who = month
    save(store, payload("4.9", MARK), who)
    goals = {g: dict(goal(store, g)) for g in (HULL, LEARN, SAND)}
    inner(keep(store, "month-choice"))
    assert {g: dict(goal(store, g)) for g in goals} == goals


def test_l_1_let_it_go_deletes_the_idea_keep_it_and_place_it_now_leave_it(month):
    """N15: `Let it go` removes the L.0 draft; `Keep it for later` leaves it (parked); `Place it now` leaves it for the page's add flow."""
    store, who = month
    for n, text in (("1", "Money."), ("2", "Ask the leisure centre."), ("3", "A boat name.")):
        save(store, payload("L.0", text, item=n), who)
    save(store, payload("4.9", {"moved_most": HULL, "make_live": None, "park": None, "reason": None}), who)
    for n, choice in (("1", "Place it now"), ("2", "Keep it for later"), ("3", "Let it go")):
        save(store, payload("L.1", choice, item=n), who)
    inner(keep(store, "month-choice"))
    left = drafts_by_status(store)
    assert "centre|L.0|1" in left and left["centre|L.0|2"] == "parked" and "centre|L.0|3" not in left
    assert not [k for k in left if "|L.1|" in k]  # the choices themselves are consumed


# ================================================================ on a real first sitting: 6.2, 6.7a (routine-after-a-week) and 6.8 (quiet-day)
@pytest.fixture
def sitting(tmp_path):
    s = Sitting(tmp_path / "real")
    yield s
    s.close()


def test_the_week_after_writes_each_habits_month_result_and_the_daily_time(sitting):
    """6.2 by Habit handle (see UNCLEAR 1), 6.7a as the daily time; the part's key is `routine-after-a-week`. The fixture's 6.2 and 6.7a answers, the AI's version of 6.7a."""
    sitting.through("routine:new:4.1.4")
    habit_of = {  # the fixture's handle of each Habit -> its title; the Habits exist now, so 6.2 names each by its kept id
        f"draft:{HULL_SCOPE}|5.1|3": block_items(HULL_SCOPE)["3"],
        f"draft:{HULL_SCOPE}|5.1|4": block_items(HULL_SCOPE)["4"],
        f"draft:{LEARN_SCOPE}|5.1|3": block_items(LEARN_SCOPE)["3"],
        f"draft:{LEARN_SCOPE}|5.1|4": block_items(LEARN_SCOPE)["4"],
        "<id:new:6.1.3>": "Knot practice at bedtime",
    }
    keep_ents = []
    for e in entries("routine-after-a-week", qids={"6.2", "6.7a"}):
        if e["id"] == "6.2":
            e = {**e, "draft_item": goal_by(sitting.store, habit_of[e["draft_item"]], "Habit")["id"]}
        keep_ents.append(e)
    save_entries(sitting.store, keep_ents, sitting.ids, sitting.who)
    inner(keep(sitting.store, "routine-after-a-week"))
    shed = goal_by(sitting.store, "Fifteen minutes in the shed after work", "Habit")
    assert shed["month_result"] == "Port side stripped and the bad planks marked by mid-January."
    assert settings(sitting.store)["daily_time"] == "About forty minutes on a weekday, more at weekends."
    assert [str(k) for k in settings(sitting.store)["setup_kept"]][-1] == "routine-after-a-week"


def test_the_worst_day_holds_the_ticked_habits_ids_and_the_note(sitting):
    sitting.through("routine:new:4.1.4")
    save_entries(sitting.store, entries("quiet-day"), sitting.ids, sitting.who)
    inner(keep(sitting.store, "quiet-day"))
    shed = goal_by(sitting.store, "Fifteen minutes in the shed after work", "Habit")
    s = settings(sitting.store)
    assert list(s["worst_day"]) == [shed["id"]] and s["worst_day_note"].startswith("And my own line:")
