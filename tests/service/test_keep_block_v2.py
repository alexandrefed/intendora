"""Slice keep-v2: Keep of the `block` part, one goal broken down (run once per goal: `block:<goal id>`). Written by the tester; the builder never edits tests/.

Replaces the tests of Session 5's Keep (slice 13a). Pins N13 (the part's Keep runs the mappings of the questions it holds: 5.1, 5.1b, 5.2, 5.3, 5.4, 5.6, 5.9, 5.r,
and 4.4 asked first through `asks_also`), N8 (crossed-out items are parked), N14 (a block's Keep makes its goal live), N17 (an unfinished goal can be broken down
only when its 4.4 is answered: `an_unfinished_goal_is_not_broken_down`), N23 (no cap on live goals; one line the first time the threshold is passed).
The state the block starts from is seeded directly (`support_keepv2.seeded(path, "start")`: the hull chosen and live, the five others unfinished), so this file
does not wait for `ring` or `start`. Derived where a test says "derived".

The expected values are worked out by hand from the fixture's hull (`new:4.1.1`, the seeded `g-a`): the 5.6 Step at position 1, the nearest Milestone (5.3 item 3)
at position 2, then 5.9's two Steps at 3 and 4, in 5.9's order.

Removed as 1.5-only: `session_5_names_its_goal` and `keep_the_sessions_in_order` (now `this_part_needs_another_first`, N20), the Quest, the research Step and the
successor goal of 1.5's Session 5 (5.5, 5.7, 5.8a to 5.8c moved to `after-this-goal` and `next-step-unclear`, see `test_keep_later_parts_v2.py`), and the
nine-nodes-on-a-full-grid test (the block now holds at most four nodes of its own, so the eight-position rule is covered by the ring's tests).

UNCLEAR in the sources (the builder and the orchestrator must settle it): the script's 5.1 `keep_writes` says "node Step or Habit ... one per item not crossed out"
and 6.1's says "one typed `repeated` at 5.2 is already a node", but the fixture's 6.1 names those items as `draft:<goal>|5.1|<n>`, which only works if their drafts are
still there. These tests follow the fixture and 1.5: after the block the `repeated` items and the `once` items 5.9 did not pick are PARKED DRAFTS (with their 5.2 and
5.r drafts), and 5.9 makes the Steps. They are gathered in `test_the_repeated_items_..._are_parked...` so one place changes if the other reading wins.
"""

import pytest
from support_keep_session import inner, keep, node_events, settings, written_state
from support_keepv2 import (
    CENTRE,
    HULL,
    HULL_SCOPE,
    LEARN,
    LEARN_TEST,
    SAILS,
    SAND,
    SEED_IDS,
    TRAILER,
    block_items,
    children,
    drafts_by_status,
    entries,
    fx,
    goal,
    goal_by,
    link,
    live_goals,
    save,
    save_entries,
    say_once,
    seeded,
    state,
)
from support_record_and_patch import day_body, nodes_of
from support_setup_drafts_and_tools import ANSWERS, MARK, body, refuse

ITEM = block_items()  # "1" to "6"
M = {n: fx("5.3", str(n))["title"] for n in (1, 2, 3)}  # the three Milestones, item 3 the nearest
STEP_56 = fx("5.6", "0")["title"]
R_NEAREST, R_56 = fx("5.r", "new:5.3.3"), fx("5.r", "new:5.6.0")
R_SECOND = (
    "Fair planks are what the surveyor looks at first."  # the fixture gives item 2 no 5.r; the main test adds one
)
_NINE = [e for e in ANSWERS if e["id"] == "5.9" and e.get("scope") == HULL_SCOPE][-1][
    "value"
]  # the second save holds the whole list
DUE = {int(p["item"].rsplit(".", 1)[1]): p["due_date"] for p in _NINE}  # 5.1 item number -> its date


def hull_block(path, *, second_reason=True):
    """The hull's block drafts saved through the AI on a store where `start` is kept."""
    store, who = seeded(path, "start")
    ents = entries("block", scope="new:4.1.1")
    if (
        not second_reason
    ):  # the fixture now gives item 2 a 5.r too: leave it out so the Milestone has no reason of its own
        ents = [e for e in ents if not (e["id"] == "5.r" and e.get("draft_item") == "new:5.3.2")]
    save_entries(store, ents, SEED_IDS, who)
    if second_reason:
        save(store, body("5.r", R_SECOND, item="new:5.3.2", scope=HULL), who)
    return store, who


def learn_block(path, *, drop=(), extra=()):
    store, who = seeded(path, "start")
    save_entries(store, [e for e in entries("block", scope="new:4.1.4") if e["id"] not in drop], SEED_IDS, who)
    for payload in extra:
        save(store, payload, who)
    return store, who


def kept_hull(path, **kw):
    store, who = hull_block(path, **kw)
    out = inner(keep(store, "block", scope=HULL))
    assert out["kept"] is True
    return store, who, out


def positions(store, parent=HULL):
    """`{position: title}` of the positioned children."""
    got = {}
    for cid, props in children(store, parent).items():
        if props.get("position") is not None:
            got[props["position"]] = goal(store, cid)["title"]
    return got


def one(store, title, typ):
    return goal_by(store, title, typ)


@pytest.fixture
def hull(tmp_path):
    store, who = hull_block(tmp_path / "hull")
    yield store, who
    store.close()


# ================================================================ which goal, and when (N20)
def test_a_block_names_a_related_goal_of_the_ring_and_nothing_else(hull):
    """`needs.scope_is: any_related_goal`: the centre, an unknown id and a Keep with no goal are refused; the hull (the twin) is kept."""
    store, _ = hull
    before = written_state(store)
    for scope in ("centre", CENTRE, "g-not-there"):
        refuse(lambda scope=scope: keep(store, "block", scope=scope), "this_part_needs_another_first")
        assert written_state(store) == before, scope
    out = inner(keep(store, "block", scope=HULL))
    assert out["kept"] is True and out["scope"] == HULL


def test_a_block_cannot_be_kept_before_the_ring_and_can_after(hull):
    store, _ = hull
    store.query("MATCH (s:Settings {key:'settings'}) SET s.setup_kept = ['centre'] RETURN s.key AS k")
    before = written_state(store)
    refuse(lambda: keep(store, "block", scope=HULL), "this_part_needs_another_first")
    assert written_state(store) == before
    store.query(
        "MATCH (s:Settings {key:'settings'}) SET s.setup_kept = ['centre', 'ring', 'start'] RETURN s.key AS k"
    )  # the twin
    assert inner(keep(store, "block", scope=HULL))["kept"] is True


def test_the_part_key_is_block_and_the_goal_and_a_second_keep_of_that_goal_is_refused(hull):
    store, _ = hull
    inner(keep(store, "block", scope=HULL))
    kept = [str(k) for k in settings(store)["setup_kept"]]
    assert kept == ["centre", "ring", "start", f"block:{HULL}"] and "block" not in kept
    before = state(store)
    refuse(lambda: keep(store, "block", scope=HULL), "this_session_is_already_kept")
    assert state(store) == before


def test_the_key_is_per_goal_so_another_goal_can_be_kept_after_the_first(tmp_path):
    """The twin of the test above: a block for learning to sail is a different key and is kept."""
    store, who, _ = kept_hull(tmp_path / "two")
    try:
        save_entries(store, entries("block", scope="new:4.1.4"), SEED_IDS, who)
        assert inner(keep(store, "block", scope=LEARN))["kept"] is True
        assert [str(k) for k in settings(store)["setup_kept"]][-2:] == [f"block:{HULL}", f"block:{LEARN}"]
    finally:
        store.close()


# ================================================================ the Milestones (N13)
def test_the_nearest_milestone_sits_under_the_hull_with_its_reason_and_the_later_one_is_its_successor(tmp_path):
    """5.3 is named working backwards: item 3 is the nearest. It takes position 2 (5.6 holds 1) and a SUPPORTS link with its 5.r; item 2 has `predecessor_id` the nearest's
    id, its 5.r as `placement_reason` (source `person`) and no link of its own."""
    store, _, _ = kept_hull(tmp_path / "chain")
    try:
        nearest, second = one(store, M[3], "Milestone"), one(store, M[2], "Milestone")
        assert (
            nearest["test_of_done"] == fx("5.3", "3")["test_of_done"]
            and str(nearest["target_date"]) == fx("5.3", "3")["target_date"]
        )
        found = link(store, nearest["id"], HULL)
        assert found["reason"] == R_NEAREST and found["reason_source"] == "person" and found["position"] == 2
        assert not nearest.get("predecessor_id")
        assert second["predecessor_id"] == nearest["id"]
        assert second["placement_reason"] == R_SECOND and second["placement_reason_source"] == "person"
        assert store.query("MATCH (:Node {id: $c})-[r:SUPPORTS]->(:Node) RETURN r.id AS id", {"c": second["id"]}) == []
    finally:
        store.close()


def test_a_milestone_with_no_reason_of_its_own_says_not_yet_known(tmp_path):
    store, _, _ = kept_hull(tmp_path / "bare", second_reason=False)
    try:
        second = one(store, M[2], "Milestone")
        assert second["placement_reason"] == "Not yet known" and second["placement_reason_source"] == "not_yet_known"
        assert link(store, one(store, M[3], "Milestone")["id"], HULL)["reason"] == R_NEAREST
    finally:
        store.close()


def test_the_undated_later_milestone_is_held_back_named_and_its_drafts_stay_open(tmp_path):
    """The fixture leaves item 1's date `Not yet known` on purpose: it is a node nowhere, named in `held_back`, its draft still open."""
    store, _, out = kept_hull(tmp_path / "held")
    try:
        held = [h for h in out["held_back"] if h["key"] == f"{HULL}|5.3|1"]
        assert len(held) == 1 and "date" in held[0]["missing"].lower()
        assert store.query("MATCH (n:Milestone {title: $t}) RETURN n.id AS id", {"t": M[1]}) == []
        assert drafts_by_status(store)[f"{HULL}|5.3|1"] == "open"
        assert store.query("MATCH (n:Milestone) RETURN count(n) AS n")[0]["n"] == 2
    finally:
        store.close()


def test_with_every_milestone_dated_the_chain_has_three_and_nothing_is_held_back(tmp_path):
    store, who = hull_block(tmp_path / "dated")
    try:
        item1 = fx("5.3", "1")
        save(store, body("5.3", {**item1, "target_date": "2027-04-30"}, item="1", scope=HULL), who)
        out = inner(keep(store, "block", scope=HULL))
        assert not [h for h in out["held_back"] if "|5.3|" in h["key"]]
        nearest, second, third = (one(store, M[n], "Milestone") for n in (3, 2, 1))
        assert second["predecessor_id"] == nearest["id"] and third["predecessor_id"] == second["id"]
        assert f"{HULL}|5.3|1" not in drafts_by_status(store)
    finally:
        store.close()


def test_the_nearest_milestone_needs_a_test_of_done_and_a_date(tmp_path):
    """Ruling 5: the last item unknown in either field refuses the whole Keep and writes nothing; with both given it is kept."""
    store, who = hull_block(tmp_path / "near")
    try:
        near = fx("5.3", "3")
        before = written_state(store)
        for broken in ({**near, "target_date": MARK}, {**near, "test_of_done": MARK}):
            save(store, body("5.3", broken, item="3", scope=HULL), who)
            refuse(lambda: keep(store, "block", scope=HULL), "the_nearest_milestone_needs_a_test_of_done_and_a_date")
            assert written_state(store) == before
        save(store, body("5.3", near, item="3", scope=HULL), who)  # the twin
        assert inner(keep(store, "block", scope=HULL))["kept"] is True
    finally:
        store.close()


def test_a_milestone_with_an_unknown_field_is_held_back_with_the_ones_before_it_in_the_list(tmp_path):
    """Derived (13a's rule, kept): item 2's date unknown holds back items 2 and 1, though item 1 is dated; the nearest is kept."""
    store, who = hull_block(tmp_path / "unk")
    try:
        save(store, body("5.3", {**fx("5.3", "1"), "target_date": "2027-04-30"}, item="1", scope=HULL), who)
        save(store, body("5.3", {**fx("5.3", "2"), "target_date": MARK}, item="2", scope=HULL), who)
        out = inner(keep(store, "block", scope=HULL))
        assert {h["key"] for h in out["held_back"]} >= {f"{HULL}|5.3|1", f"{HULL}|5.3|2"}
        assert store.query("MATCH (n:Milestone) RETURN n.title AS t") == [{"t": M[3]}]
    finally:
        store.close()


def test_the_dry_run_of_a_block_shows_what_would_be_written_and_changes_nothing(hull):
    store, _ = hull
    before = state(store)
    out = inner(keep(store, "block", scope=HULL, dry_run=True))
    assert out["kept"] is False and out["written"]["nodes"] and state(store) == before
    assert inner(keep(store, "block", scope=HULL))["kept"] is True  # the twin


# ================================================================ the first Step, the picked Steps (N13)
def test_the_nodes_take_positions_in_the_order_the_plan_names(tmp_path):
    """5.6's Step keeps the position he gave (1); then the nearest Milestone (2); then 5.9's Steps in its order (3, 4). Nothing waits off the grid."""
    store, _, _ = kept_hull(tmp_path / "pos")
    try:
        assert positions(store) == {1: STEP_56, 2: M[3], 3: ITEM["1"], 4: ITEM["5"]}
        waiting = store.query(
            "MATCH (:Node)-[r:SUPPORTS]->(:Node {id: $p}) WHERE r.waiting = true RETURN count(r) AS n", {"p": HULL}
        )
        assert waiting[0]["n"] == 0
    finally:
        store.close()


def test_the_first_step_is_active_with_a_target_today_and_has_its_reason(tmp_path):
    store, _, _ = kept_hull(tmp_path / "first")
    try:
        step = one(store, STEP_56, "Step")
        found = link(store, step["id"], HULL)
        assert found["position"] == 1 and found["reason"] == R_56 and found["reason_source"] == "person"
        shown = nodes_of(day_body(store))[step["id"]]
        assert shown["state"] == "active" and shown["target"] == 1
    finally:
        store.close()


def test_the_steps_he_picked_have_their_dates_and_their_order_and_no_others_are_made(tmp_path):
    """5.9 picked item 1 and item 5: two Steps with `due_date` and `rank` 1 and 2; the `once` items it left out (2 and 6) are not Steps."""
    store, _, _ = kept_hull(tmp_path / "picked")
    try:
        for rank, item in ((1, "1"), (2, "5")):
            step = one(store, ITEM[item], "Step")
            assert str(step["due_date"]) == DUE[int(item)] and link(store, step["id"], HULL)["rank"] == rank
        for item in ("2", "6"):
            assert store.query("MATCH (n:Step {title: $t}) RETURN n.id AS id", {"t": ITEM[item]}) == []
        assert store.query("MATCH (n:Step) RETURN count(n) AS n")[0]["n"] == 3  # the first Step and the two picked
    finally:
        store.close()


def test_a_position_already_used_refuses_the_first_step_and_a_free_one_keeps_it(tmp_path):
    """The loader's rule holds for a Keep: 5.6 asks for position 1, which a Step already holds (seeded here); 5.6 at position 5 is kept."""
    store, who = hull_block(tmp_path / "used")
    try:
        store.query(
            "CREATE (s:Node:Step {id: 's-seed-1', title: 'Already here', owner: 'person', important: false, urgent: false}) RETURN s.id AS id"
        )
        store.query(
            "MATCH (s:Node {id: 's-seed-1'}), (g:Node {id: $g}) CREATE (s)-[:SUPPORTS {id: 'l-seed-1', reason: 'Already here.', position: 1, rank: 9}]->(g) RETURN s.id AS id",
            {"g": HULL},
        )
        before = written_state(store)
        refuse(lambda: keep(store, "block", scope=HULL), "one_node_per_position_under_a_parent")
        assert written_state(store) == before
        save(store, body("5.6", {"title": STEP_56, "position": 5}, scope=HULL), who)  # the twin
        assert inner(keep(store, "block", scope=HULL))["kept"] is True
    finally:
        store.close()


# ================================================================ what is parked (N8; and the one place the sources disagree)
def test_the_repeated_items_and_the_unpicked_once_items_are_parked_with_their_drafts_and_made_into_nothing(tmp_path):
    """UNCLEAR in the sources (see the module docstring); these follow the fixture and 1.5. Items 3 and 4 (typed `repeated`) and 2 and 6 (typed `once`, not picked by
    5.9) stay as `parked` drafts with their 5.2 and 5.r drafts, and no Habit is made here (the routine makes the Habits)."""
    store, _, _ = kept_hull(tmp_path / "parked")
    try:
        states = drafts_by_status(store, HULL)
        for item in ("2", "3", "4", "6"):
            assert states[f"{HULL}|5.1|{item}"] == "parked", item
        for item in (3, 4):
            assert states[f"{HULL}|5.2|new:5.1.{item}"] == "parked"
        assert states[f"{HULL}|5.r|new:5.1.3"] == "parked" and states[f"{HULL}|5.r|new:5.1.4"] == "parked"
        assert store.query("MATCH (n:Habit) RETURN count(n) AS n")[0]["n"] == 0
        assert not [k for k, st in states.items() if st == "open" and k != f"{HULL}|5.3|1"], (
            states
        )  # only the held-back Milestone is still open
    finally:
        store.close()


def test_a_crossed_out_item_is_parked_and_never_made_a_node(tmp_path):
    """N8: learning to sail's 5.1b crosses out item 5 (`Buy a buoyancy aid that fits`): it is parked, and is not a Step; its twin, item 1, is picked by 5.9 and is a Step."""
    store, _ = learn_block(tmp_path / "crossed")
    try:
        inner(keep(store, "block", scope=LEARN))
        states = drafts_by_status(store, LEARN)
        assert states[f"{LEARN}|5.1|5"] == "parked"
        assert store.query("MATCH (n:Node {title: 'Buy a buoyancy aid that fits'}) RETURN n.id AS id") == []
        assert one(store, "Sign up for the club's winter theory evenings", "Step")["id"]
    finally:
        store.close()


# ================================================================ an unfinished goal holds its square until its 4.4 is answered (N17)
def test_a_block_on_an_unfinished_goal_without_its_4_4_is_refused_and_with_it_the_goal_is_finished_and_live(tmp_path):
    """N17's twin: the same Keep, 4.4 missing, then `Not yet known`, is refused `an_unfinished_goal_is_not_broken_down` and writes nothing; with 4.4 answered it writes the
    test of done, clears `unfinished`, writes the breakdown and sets `live: true` (N14)."""
    store, who = learn_block(tmp_path / "unfinished", drop=("4.4",))
    try:
        assert goal(store, LEARN)["unfinished"] is True
        before = written_state(store)
        refuse(lambda: keep(store, "block", scope=LEARN), "an_unfinished_goal_is_not_broken_down")  # 4.4 absent
        assert written_state(store) == before
        save(store, body("4.4", MARK, item=LEARN, scope=LEARN, session="block"), who)
        before = written_state(store)  # taken after the 4.4 draft is saved: a refused Keep changes nothing from here
        refuse(lambda: keep(store, "block", scope=LEARN), "an_unfinished_goal_is_not_broken_down")  # 4.4 not yet known
        assert written_state(store) == before
        assert goal(store, LEARN)["unfinished"] is True and live_goals(store) == [HULL]
        save(store, body("4.4", LEARN_TEST, item=LEARN, scope=LEARN, session="block"), who)  # the twin
        assert inner(keep(store, "block", scope=LEARN))["kept"] is True
        learn = goal(store, LEARN)
        assert (
            learn["test_of_done"] == LEARN_TEST and learn.get("unfinished") in (None, False) and learn["live"] is True
        )
        assert store.query("MATCH (m:Milestone) RETURN count(m) AS n")[0]["n"] >= 1
        assert f"{LEARN}|4.4|{LEARN}" not in drafts_by_status(store)  # its 4.4 draft is consumed
    finally:
        store.close()


def test_a_block_on_a_goal_already_finished_asks_no_4_4_and_makes_it_live(tmp_path):
    """The hull has its test of done from `start`: its block needs no 4.4. A finished goal that is not live yet (here the sand goal given a test of done) is made live by its block (N14)."""
    store, who = hull_block(tmp_path / "finished")
    try:
        store.query(
            "MATCH (n:Node {id: $id}) SET n.test_of_done = 'Smooth to the hand.', n.unfinished = false, n.live = false RETURN n.id AS id",
            {"id": SAND},
        )
        assert live_goals(store) == [HULL]
        ongoing_only = [
            body("5.1", "Sand the port side", item="1", scope=SAND),
            body("5.1", that_is_all=True, item="end", scope=SAND),
        ]
        for payload in ongoing_only:
            save(store, payload, who)
        save(store, body("5.1b", [], scope=SAND), who)
        save(store, body("5.2", "once", item="new:5.1.1", scope=SAND), who)
        save(
            store,
            body(
                "5.3", {"title": "Smooth", "test_of_done": "Smooth.", "target_date": "2027-03-01"}, item="1", scope=SAND
            ),
            who,
        )
        save(store, body("5.r", "First.", item="new:5.3.1", scope=SAND), who)
        inner(keep(store, "block", scope=SAND))
        assert goal(store, SAND)["live"] is True and goal(store, HULL)["live"] is True
    finally:
        store.close()


def test_an_ongoing_goal_is_broken_down_without_milestones(tmp_path):
    """The `5.ongoing` branch skips 5.3 and 5.4: 4.4 `ongoing` is kept as the ongoing mark, the goal is finished and live, and no Milestone is needed."""
    store, who = learn_block(tmp_path / "ongoing", drop=("4.4", "5.3", "5.4", "5.r"))
    try:
        save(store, body("4.4", "ongoing", item=LEARN, scope=LEARN, session="block"), who)
        assert inner(keep(store, "block", scope=LEARN))["kept"] is True
        learn = goal(store, LEARN)
        assert learn["ongoing"] is True and not learn.get("test_of_done") and learn["live"] is True
        assert store.query("MATCH (m:Milestone) RETURN count(m) AS n")[0]["n"] == 0
    finally:
        store.close()


def test_a_block_changes_no_other_goal(tmp_path):
    store, who = hull_block(tmp_path / "others")
    try:
        others = {g: dict(goal(store, g)) for g in (SAND, SAILS, LEARN, TRAILER, "g-f", CENTRE)}
        inner(keep(store, "block", scope=HULL))
        assert {g: dict(goal(store, g)) for g in others} == others
    finally:
        store.close()


# ================================================================ no cap on live goals; the line comes once (N23)
def test_no_call_is_refused_for_the_number_of_live_goals_and_the_advice_comes_once(tmp_path):
    """N23: with three goals live, a block that makes a fourth live is accepted and carries `say_once: few_at_a_time` and Settings get `few_at_a_time_said_on`; the next call
    past the threshold (a fifth) carries nothing and changes that date no further."""
    store, who = seeded(tmp_path / "cap", "start")
    try:
        for gid in (SAND, SAILS):
            store.query(
                "MATCH (n:Node {id: $id}) SET n.test_of_done = 'Done.', n.unfinished = false, n.live = true RETURN n.id AS id",
                {"id": gid},
            )
        assert live_goals(store) == [HULL, SAND, SAILS]
        save(store, body("4.4", "ongoing", item=LEARN, scope=LEARN, session="block"), who)
        first = keep(store, "block", scope=LEARN)
        assert inner(first)["kept"] is True and len(live_goals(store)) == 4
        assert say_once(first) == "few_at_a_time"
        said = settings(store)["few_at_a_time_said_on"]
        assert str(said) == "2026-12-07"
        save(store, body("4.4", "ongoing", item=TRAILER, scope=TRAILER, session="block"), who)
        second = keep(store, "block", scope=TRAILER)
        assert inner(second)["kept"] is True and len(live_goals(store)) == 5
        assert say_once(second) is None and settings(store)["few_at_a_time_said_on"] == said
    finally:
        store.close()


# ================================================================ who wrote it
def test_every_event_is_the_persons_through_the_web_and_names_the_ai_the_words_came_through(tmp_path):
    store, _, _ = kept_hull(tmp_path / "events")
    try:
        events = node_events(store)
        assert events and {(e["actor"], e["via"]) for e in events} == {("person", "web")}
        assert all("intendora-replay" in e["came_through"] for e in events)
    finally:
        store.close()
