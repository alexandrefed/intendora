"""Slice keep-v2: Keep of the `ring` part (the related goals around the centre) and of the `start` part (the goal to start with). Written by the tester; the builder never edits tests/.

Replaces the tests of Session 4's Keep (slice 12d), which were written for script 1.5. Pins, from the version-2 note: N13 (a part's Keep runs the mappings of the
questions that part holds), N14 (a goal is made live by choosing or breaking it down: `start` makes exactly one), N17 (a related goal with no test of done is an
unfinished goal in its square, never live), N20 (a part is kept when its `needs` hold), and the served script's `keep_writes` for 4.1, 4.2, 4.3, 4.6, 4.b1, 4.7 and 4.4.
Derived (the tester's reading, not a quoted sentence) where a test says "derived".

Every must-refuse case has a must-allow twin beside it. The expected values are worked out by hand from the invented person's answers
(`tests/fixtures/rehearsal-answers-v2-shapes.json`): six related goals (five 4.1 items and one title added in 4.2), ranks 4.2's list first then 4.1's order,
positions 4.6's own (hull 2, learning to sail 3, relationships 8) and then the lowest free place in rank order (sanding 1, sails 4, trailer 5).

Removed as 1.5-only (version 2 ends them): the held-back goal with no test of done (`..._held_back_...`; it is now an unfinished goal in its square), 4.5 and
`a_live_goal_is_needed` in Session 4 (4.5 moved to `next-goals`), B.1 and its three tests (cut by version 2), and the order rule `keep_the_sessions_in_order`
(replaced by N20).
"""

import pytest
from support_keep_session import inner, keep, node_events, settings, written_state
from support_keepv2 import (
    BECAUSE,
    CENTRE,
    HULL_TEST,
    POSITION,
    RANK,
    REASON,
    TITLES,
    cells_of,
    children,
    entries,
    goal,
    goal_by,
    link,
    live_goals,
    save,
    save_entries,
    seeded,
    state,
)
from support_record_and_patch import day_body  # noqa: F401  (the cells helper reads it)
from support_setup_drafts_and_tools import MARK, body, refuse

from intendora.ops import OpError

EIGHT_FIT = "Eight fit around the centre. Which of these belong inside another one?"
H = {handle: title for handle, title in TITLES.items()}  # handle -> title


def ring_store(path, *, variant=False, only=None):
    """The centre kept; the ring's drafts saved through the AI. `variant` adds the fixture's four titles in 4.2 (nine goals) and, unless `only` says otherwise, its 4.b1."""
    store, who = seeded(path, "centre")
    save_entries(store, entries("ring"), {}, who)
    if variant:
        save_entries(store, entries("ring", run="variant: more than eight", qids=only), {}, who)
    return store, who


def ids_of(store):
    return {handle: goal_by(store, title)["id"] for handle, title in H.items()}


@pytest.fixture
def ring(tmp_path):
    store, who = ring_store(tmp_path / "ring")
    yield store, who
    store.close()


def kept(ring):
    """The ring's Keep, done inside the test (so a missing build fails that test, not its set-up)."""
    store, who = ring
    out = inner(keep(store, "ring"))
    assert out["kept"] is True
    return store, who, out, ids_of(store)


# ================================================================ ring: six unfinished goals, none live (N17)
def test_ring_keep_writes_six_related_goals_each_unfinished_and_none_live(ring):
    """N14 and N17: the ring Keep writes every related Goal `unfinished: true`, `live: false`, with no test of done; nothing is live until `start` or a block makes it so."""
    store, _, out, ids = kept(ring)
    assert len(out["written"]["nodes"]) == 6 and set(out["written"]["nodes"]) == set(ids.values())
    for gid in ids.values():
        g = goal(store, gid)
        assert g["unfinished"] is True and g.get("live") in (None, False), gid
        assert not g.get("test_of_done") and not g.get("ongoing"), gid
    assert live_goals(store) == [] and len(children(store, CENTRE)) == 6


def test_ring_keep_leaves_the_centre_as_it_found_it(ring):
    store, _ = ring
    before = goal(store, CENTRE)
    inner(keep(store, "ring"))
    assert goal(store, CENTRE) == before


def test_each_goal_has_the_persons_title_and_reason_exactly_as_a_link_to_the_centre(ring):
    """4.1's words are the titles and 4.3's words the reasons on the SUPPORTS link, `reason_source: person`; the 4.2 title is a goal too."""
    store, _, _, ids = kept(ring)
    for handle, gid in ids.items():
        assert goal(store, gid)["title"] == TITLES[handle]
        found = link(store, gid)
        assert found["reason"] == REASON[handle] and found["reason_source"] == "person", handle


def test_ranks_follow_4_2_and_then_4_1(ring):
    """4.2's list gives the first rank (the title it adds), then 4.1's order for the goals 4.2 does not name."""
    store, _, _, ids = kept(ring)
    ranks = {gid: link(store, gid)["rank"] for gid in ids.values()}
    by_handle = {handle: ranks[gid] for handle, gid in ids.items()}
    assert by_handle == {"new:4.2.1": 1, "new:4.1.1": 2, "new:4.1.2": 3, "new:4.1.3": 4, "new:4.1.4": 5, "new:4.1.5": 6}
    assert sorted(RANK.values()) == [1, 2, 3, 4, 5, 6]  # the helper's table agrees


def test_positions_are_the_persons_own_and_then_the_lowest_free_in_rank_order(ring):
    """4.6 gives the hull 2, learning to sail 3 and relationships 8; the other three take 1, 4 and 5 in rank order."""
    store, _, _, ids = kept(ring)
    got = {handle: link(store, gid)["position"] for handle, gid in ids.items()}
    assert got == {"new:4.1.1": 2, "new:4.1.4": 3, "new:4.2.1": 8, "new:4.1.2": 1, "new:4.1.3": 4, "new:4.1.5": 5}
    assert sorted(got.values()) == sorted(POSITION.values())


def test_the_day_shows_each_unfinished_goal_in_its_square(ring):
    """N17's pin: after the ring Keep `/api/day` shows the goals around the centre; position 1 at cells 4-4 and 2-2, position 3 at 4-6 and 2-8 (B10)."""
    store, _, _, ids = kept(ring)
    assert sorted(cells_of(store, ids["new:4.1.2"])) == ["2-2", "4-4"]
    assert sorted(cells_of(store, ids["new:4.1.4"])) == ["2-8", "4-6"]
    shown = {c["node_id"] for c in day_body(store)["cells"] if c["node_id"]}
    assert set(ids.values()) <= shown


def test_a_reason_not_yet_known_is_kept_as_such_and_a_typed_one_as_the_persons(ring):
    store, who = ring
    save(store, body("4.3", MARK, item="new:4.1.2"), who)
    inner(keep(store, "ring"))
    sand = link(store, goal_by(store, H["new:4.1.2"])["id"])
    assert sand["reason_source"] == "not_yet_known" and sand["reason"] == "Not yet known"
    assert link(store, goal_by(store, H["new:4.1.1"])["id"])["reason_source"] == "person"  # the twin


def test_a_line_on_the_page_changes_a_reason_and_keeps_it_as_the_persons_words(ring):
    store, _ = ring
    inner(keep(store, "ring", [{"key": "centre|4.3|new:4.1.1", "value": "My own words, typed on the page."}]))
    found = link(store, goal_by(store, H["new:4.1.1"])["id"])
    assert found["reason"] == "My own words, typed on the page." and found["reason_source"] == "person"


def test_the_ring_drafts_are_consumed_and_the_captured_idea_stays_a_parked_draft(ring):
    """The ring's 4.1 to 4.6 drafts are gone after the Keep; L.0 is a capture (N10): its draft is never consumed here, it stays `parked`."""
    store, *_ = kept(ring)
    left = {r["k"]: r["s"] for r in store.query("MATCH (d:Draft) RETURN d.key AS k, d.status AS s")}
    assert not [k for k in left if k.split("|")[1] in ("4.1", "4.2", "4.3", "4.6", "4.b1")], sorted(left)
    assert left.get("centre|L.0|1") == "parked"


def test_setup_kept_holds_ring_and_a_second_keep_is_refused_and_writes_nothing(ring):
    store, *_ = kept(ring)
    assert [str(k) for k in settings(store)["setup_kept"]] == ["centre", "ring"]
    before = state(store)
    refuse(lambda: keep(store, "ring"), "this_session_is_already_kept")
    assert state(store) == before


def test_the_dry_run_says_what_the_keep_would_write_and_writes_nothing(ring):
    store, _ = ring
    before = state(store)
    out = inner(keep(store, "ring", dry_run=True))
    assert out["kept"] is False and len(out["written"]["nodes"]) == 6 and len(out["written"]["links"]) == 6
    assert state(store) == before
    assert inner(keep(store, "ring"))["kept"] is True  # the twin: the real Keep after the dry run


def test_every_write_is_the_persons_through_the_web_and_names_the_ai_it_came_through(ring):
    store, *_ = kept(ring)
    events = node_events(store)
    assert len(events) >= 6, "the Keep wrote events"
    assert {(e["actor"], e["via"]) for e in events} == {("person", "web")}
    assert all("intendora-replay" in e["came_through"] for e in events)


def test_the_ring_writes_no_setting_of_its_own(ring):
    """Derived: the ring's questions store nothing in Settings; `setup_kept` is the only field the Keep changes."""
    store, _ = ring
    before = dict(settings(store))
    inner(keep(store, "ring"))
    after = dict(settings(store))
    assert {k for k in after if after.get(k) != before.get(k)} == {"setup_kept"}


# ================================================================ ring: its needs (N20)
def test_the_ring_cannot_be_kept_before_the_centre_and_can_after(tmp_path):
    store, who = ring_store(tmp_path / "early")
    try:
        store.query("MATCH (s:Settings {key:'settings'}) SET s.setup_kept = [] RETURN s.key AS k")
        before = written_state(store)
        refuse(lambda: keep(store, "ring"), "this_part_needs_another_first")
        assert written_state(store) == before
        store.query(
            "MATCH (s:Settings {key:'settings'}) SET s.setup_kept = ['centre'] RETURN s.key AS k"
        )  # the twin: the centre is kept
        assert inner(keep(store, "ring"))["kept"] is True
    finally:
        store.close()


# ================================================================ ring: positions, eight around the centre, 4.b1
def test_two_goals_at_the_same_position_are_refused_naming_the_second_and_distinct_positions_are_kept(ring):
    """The page's line (the save already refuses two goals at one place, so the Keep is reached with a line) puts two goals at position 2: refused, naming the second."""
    store, _ = ring
    clash = [{"key": "centre|4.6|0", "value": {"new:4.1.1": 2, "new:4.1.4": 2, "new:4.2.1": 8}}]
    before = written_state(store)
    err = refuse(lambda: keep(store, "ring", clash), "one_node_per_position_under_a_parent")
    assert "Position 2" in err.message
    assert written_state(store) == before
    assert inner(keep(store, "ring"))["kept"] is True  # the twin: the saved draft has distinct positions


def test_nine_goals_and_no_4_b1_are_refused_with_the_eight_fit_sentence_and_with_4_b1_they_are_kept(tmp_path):
    store, who = ring_store(tmp_path / "nine", variant=True, only={"4.2"})
    try:
        before = written_state(store)
        err = refuse(lambda: keep(store, "ring"), "a_parent_has_at_most_eight_positioned_children")
        assert EIGHT_FIT in err.message and written_state(store) == before
        save_entries(
            store, entries("ring", run="variant: more than eight", qids={"4.b1"}), {}, who
        )  # the twin: 4.b1 answered
        assert inner(keep(store, "ring"))["kept"] is True
    finally:
        store.close()


def test_with_4_b1_eight_goals_stay_around_the_centre_and_the_ninth_sits_inside_another_with_no_position(tmp_path):
    """4.b1 `{item: sanding, inside: hull}`: nine goals, eight around the centre, the sanding goal under the hull by a positionless link."""
    store, who = ring_store(tmp_path / "inside", variant=True)
    try:
        inner(keep(store, "ring"))
        sand = goal_by(store, H["new:4.1.2"])["id"]
        hull = goal_by(store, H["new:4.1.1"])["id"]
        around = children(store, CENTRE)
        assert len(around) == 8 and sand not in around
        assert sorted(p["position"] for p in around.values()) == list(range(1, 9))
        inside = link(store, sand, hull)
        assert inside.get("position") is None and inside["reason_source"] == "not_yet_known"
    finally:
        store.close()


@pytest.mark.parametrize(
    "placing",
    [
        [{"item": "new:4.1.2", "inside": "new:4.1.2"}],  # inside itself
        [
            {"item": "new:4.1.2", "inside": "new:4.1.1"},
            {"item": "new:4.1.1", "inside": "new:4.1.3"},
        ],  # the parent is itself placed inside another
    ],
)
def test_a_goal_can_only_sit_inside_a_related_goal_that_stays_around_the_centre(tmp_path, placing):
    """Reached through the page's line, since a save may already refuse some placings."""
    store, who = ring_store(tmp_path / "bad", variant=True, only={"4.2"})
    try:
        before = written_state(store)
        refuse(
            lambda: keep(store, "ring", [{"key": "centre|4.b1|0", "value": placing}]),
            "an_inside_goal_names_a_related_goal",
        )
        assert written_state(store) == before
        good = [{"key": "centre|4.b1|0", "value": [{"item": "new:4.1.2", "inside": "new:4.1.1"}]}]  # the twin
        assert inner(keep(store, "ring", good))["kept"] is True
    finally:
        store.close()


# ================================================================ start: one goal made live with its test of done (N9, N14)
@pytest.fixture
def start(tmp_path):
    store, who = seeded(tmp_path / "start", "ring")
    save_entries(store, entries("start"), {"new:4.1.1": "g-a"}, who)
    yield store, who
    store.close()


def attempt(call):
    try:
        return call()
    except OpError:
        return None


def test_start_makes_exactly_one_goal_live_with_its_test_of_done_and_the_leverage_mark(start):
    """N14 and N17: the hull is the person's 4.7 pick; its 4.4 becomes its test of done, `unfinished` is cleared, `live` is true; the five others stay unfinished and not live."""
    store, _ = start
    out = inner(keep(store, "start"))
    assert out["kept"] is True
    hull = goal(store, "g-a")
    assert hull["test_of_done"] == HULL_TEST and hull.get("unfinished") in (None, False) and hull["live"] is True
    assert live_goals(store) == ["g-a"]
    for other in ("g-b", "g-c", "g-d", "g-e", "g-f"):
        g = goal(store, other)
        assert g["unfinished"] is True and g.get("live") in (None, False) and not g.get("test_of_done"), other
    # the leverage mark sits on the hull's SUPPORTS link and on no other
    assert link(store, "g-a").get("leverage")
    assert not [o for o in ("g-b", "g-c", "g-d", "g-e", "g-f") if link(store, o).get("leverage")]


def test_the_persons_because_is_kept_with_the_leverage_mark(start):
    """Derived: 4.7's `because` is stored with the mark (on the link or the goal), the words exactly."""
    store, _ = start
    inner(keep(store, "start"))
    stored = set()
    for found in (link(store, "g-a"), goal(store, "g-a")):
        stored |= {v for v in found.values() if isinstance(v, str)}
    assert BECAUSE in stored


def test_a_because_not_yet_known_still_marks_the_goal_and_makes_it_live(start):
    store, who = start
    save(store, body("4.7", {"item": "g-a", "because": MARK}), who)
    inner(keep(store, "start"))
    assert link(store, "g-a").get("leverage") and goal(store, "g-a")["live"] is True


def test_start_keeps_the_part_key_and_a_second_keep_is_refused(start):
    store, _ = start
    inner(keep(store, "start"))
    assert [str(k) for k in settings(store)["setup_kept"]] == ["centre", "ring", "start"]
    before = state(store)
    refuse(lambda: keep(store, "start"), "this_session_is_already_kept")
    assert state(store) == before


def test_the_dry_run_of_start_writes_nothing(start):
    store, _ = start
    before = state(store)
    out = inner(keep(store, "start", dry_run=True))
    assert out["kept"] is False and state(store) == before
    assert inner(keep(store, "start"))["kept"] is True and live_goals(store) == ["g-a"]


def test_start_cannot_be_kept_before_the_ring_and_can_after(start):
    store, _ = start
    store.query("MATCH (s:Settings {key:'settings'}) SET s.setup_kept = ['centre'] RETURN s.key AS k")
    before = state(store)
    refuse(lambda: keep(store, "start"), "this_part_needs_another_first")
    assert state(store) == before
    store.query(
        "MATCH (s:Settings {key:'settings'}) SET s.setup_kept = ['centre', 'ring'] RETURN s.key AS k"
    )  # the twin
    assert inner(keep(store, "start"))["kept"] is True


@pytest.mark.parametrize("item", [CENTRE, "g-not-there"])
def test_a_goal_that_is_not_a_related_goal_cannot_be_picked_at_4_7_and_a_related_one_can(start, item):
    """Derived: 4.7 names one of the ring's goals; the centre or an unknown id is refused and nothing is written; the hull (the twin) is kept."""
    store, who = start
    save(store, body("4.7", {"item": item, "because": "Because."}), who)
    before = state(store)
    with pytest.raises(OpError):
        keep(store, "start")
    assert state(store) == before and live_goals(store) == []
    save(store, body("4.7", {"item": "g-a", "because": "Because."}), who)
    assert inner(keep(store, "start"))["kept"] is True


@pytest.mark.parametrize("fourfour", ["not_yet_known", "absent"])
def test_a_goal_whose_4_4_is_not_yet_known_or_missing_is_not_made_live_and_stays_unfinished(start, fourfour):
    """N14: a goal whose 4.4 is left not yet known is not made live and stays unfinished (the Keep may refuse or hold it back; what is true after it is the same)."""
    store, who = start
    if fourfour == "not_yet_known":
        save(store, body("4.4", MARK, item="g-a"), who)
    else:
        store.query("MATCH (d:Draft {key: 'centre|4.4|g-a'}) DELETE d RETURN count(d) AS n")
    attempt(lambda: keep(store, "start"))
    hull = goal(store, "g-a")
    assert hull.get("live") in (None, False) and hull["unfinished"] is True and not hull.get("test_of_done")
    assert live_goals(store) == []
    save(store, body("4.4", HULL_TEST, item="g-a"), who)  # the twin: with its 4.4 the same Keep makes it live
    assert inner(keep(store, "start"))["kept"] is True and goal(store, "g-a")["live"] is True


def test_ongoing_at_4_4_writes_the_ongoing_mark_instead_of_a_test_of_done(start):
    store, who = start
    save(store, body("4.4", "ongoing", item="g-a"), who)
    inner(keep(store, "start"))
    hull = goal(store, "g-a")
    assert (
        hull["ongoing"] is True
        and not hull.get("test_of_done")
        and hull.get("unfinished") in (None, False)
        and hull["live"] is True
    )


def test_start_asks_4_4_for_the_picked_goal_only(start):
    """The part's 4.4 is `for that goal only` (the script): a 4.4 draft left on another goal does not make that goal live or finished."""
    store, who = start
    save(store, body("4.4", "Done when the sails are on.", item="g-c"), who)
    inner(keep(store, "start"))
    assert live_goals(store) == ["g-a"]
    assert goal(store, "g-c")["unfinished"] is True and not goal(store, "g-c").get("test_of_done")
