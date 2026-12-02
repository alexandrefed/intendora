"""Slice keep-v2: Keep of the `routine` part, the daily actions of one goal (run once per goal: `routine:<goal id>`). Written by the tester; the builder never edits tests/.

Replaces the tests of Session 6's Keep (slice 13b) that belong to this part. 13b's Settings (6.7a, 6.7b, 6.8, 6.10) and 6.2, 6.6 moved to other parts (see
`test_keep_later_parts_v2.py`). Pins N13 (the part's Keep runs the mappings of 6.1, 6.3, 6.4, 6.5a, 6.5b, 6.9 and the branch 6.n1 to 6.n3), N7 (6.9 and the two review Habits
are made on the first run only), N14 (6.n3 `Make [Goal] live`), N20 (the part needs its goal's `block` kept), N23 (no cap on live goals).
The state it starts from is seeded directly (`support_keepv2.seeded(path, "block")`: the hull broken down, its two repeated items parked as drafts with their 5.2 and
5.r drafts), so this file does not wait for the earlier parts. Derived where a test says "derived".

Worked by hand from the fixture's hull routine (6.1 lists the two repeated items, `draft:g-a|5.1|3` and `draft:g-a|5.1|4`): two Habits under the hull at positions 1 and 2
(nothing else sits under the seeded hull), ranks 1 and 2, plus the two review Habits `Weekly review` (Sundays) and `Monthly revision` (the first Monday) under the centre.

Removed as 1.5-only: the test that Keep of Session 6 needs Session 5 (now `this_part_needs_another_first` on the same scope), 6.2's `month_result`, 6.6's act for others,
6.7a, 6.7b, 6.8 and 6.10 (other parts now), and the main-run count of five Habits (it counts the first goal only here).
"""

import pytest
from support_keep_session import inner, keep, node_events, settings, written_state
from support_keepv2 import (
    CENTRE,
    HULL,
    HULL_SCOPE,
    LEARN,
    LEARN_SCOPE,
    SAND,
    SEED_IDS,
    block_items,
    drafts_by_status,
    entries,
    fx,
    goal,
    goal_by,
    link,
    live_goals,
    save,
    say_once,
    seeded,
    state,
    subst,
)
from support_setup_drafts_and_tools import body, body_of, refuse

PROPOSED = "Keeps the plan true to what is happening"
WEEKLY_MINIMUM = "Look at one live goal and say keep, change or park."
MONTHLY_MINIMUM = "Reread the goal and its why."
ITEM = block_items()
SHED, METER = ITEM["3"], ITEM["4"]  # the two repeated items of the hull
SHED_KEY, METER_KEY = f"draft:{HULL}|5.1|3", f"draft:{HULL}|5.1|4"
SHED_REASON = fx("5.r", "new:5.1.3")
MIN_SHED, MIN_METER = fx("6.3", f"draft:{HULL_SCOPE}|5.1|3"), fx("6.3", f"draft:{HULL_SCOPE}|5.1|4")
KNOTS_TITLE = "Knot practice at bedtime"


def payloads(scope_handle="new:4.1.1", *, skip=(), override=None, extra=(), ids=SEED_IDS):
    """The routine's drafts as `save_draft` bodies; `skip` is a set of `(question, item)`, `override` maps `(question, item)` to a new value."""
    override = dict(override or {})
    out = []
    for e in entries("routine", scope=scope_handle):
        b = body_of(subst({k: v for k, v in e.items() if k not in ("suggestion", "use_suggestion")}, ids))
        pair = (b["question"], b["item"])
        if pair in skip:
            continue
        if pair in override:
            b = {**b, "value": override.pop(pair)}
        out.append(b)
    scope = ids[scope_handle]
    for (qid, item), value in override.items():
        out.append(body(qid, value, item=item, scope=scope))
    return [*out, *extra]


def routine_store(path, **kw):
    store, who = seeded(path, "block")
    for payload in payloads(**kw):
        save(store, payload, who)
    return store, who


def habit(store, title):
    return goal_by(store, title, "Habit")


def habit_link(store, title, parent=HULL):
    return link(store, habit(store, title)["id"], parent)


def habit_count(store):
    return store.query("MATCH (h:Habit) RETURN count(h) AS n")[0]["n"]


@pytest.fixture
def routine(tmp_path):
    store, who = routine_store(tmp_path / "routine")
    yield store, who
    store.close()


def kept(routine, **more):
    store, who = routine
    out = inner(keep(store, "routine", scope=HULL, **more))
    assert out["kept"] is True
    return store, who, out


# ================================================================ the Habits of one goal (N13)
def test_the_two_habits_and_the_two_reviews_are_the_four_habits_there_are(routine):
    """6.1 lists two repeated items; the first run adds the weekly review and the monthly revision: four Habits, no more."""
    store, _, out = kept(routine)
    titles = sorted(r["t"] for r in store.query("MATCH (h:Habit) RETURN h.title AS t"))
    assert titles == sorted([SHED, METER, "Weekly review", "Monthly revision"]) and habit_count(store) == 4
    assert len(out["written"]["nodes"]) == 4 and len(out["written"]["links"]) == 4


def test_the_habits_are_in_6_1s_order_rank_1_2_and_sit_under_the_goal_at_the_lowest_free_places(routine):
    store, _, _ = kept(routine)
    shed, meter = habit_link(store, SHED), habit_link(store, METER)
    assert (shed["rank"], shed["position"]) == (1, 1) and (meter["rank"], meter["position"]) == (2, 2)


def test_each_habit_stores_each_answer_in_the_field_its_question_names(routine):
    """6.3 minimum, 6.4 when_where, 6.5a daily_target / mode / time_slots, 6.5b flattened schedule; no `month_result` (6.2 is asked a week later)."""
    store, _, _ = kept(routine)
    shed, meter = habit(store, SHED), habit(store, METER)
    assert shed["minimum"] == MIN_SHED and meter["minimum"] == MIN_METER
    assert shed["when_where"] == fx("6.4", f"draft:{HULL_SCOPE}|5.1|3")
    assert (shed["daily_target"], shed["mode"], list(shed["time_slots"])) == (
        1,
        "time_slots",
        ["any time in the evening"],
    )
    assert (shed["schedule_kind"], list(shed["schedule_weekdays"])) == (
        "weekdays",
        ["monday", "tuesday", "wednesday", "thursday", "friday"],
    )
    assert (meter["schedule_kind"], list(meter["schedule_weekdays"])) == ("weekdays", ["sunday"])
    assert (meter["mode"], list(meter["time_slots"])) == ("time_slots", ["in the morning"])
    assert not shed.get("month_result") and not meter.get("month_result")


def test_the_reasons_are_the_parked_5_r_words_and_not_yet_known(routine):
    """The shed Habit takes its parked 5.r reason; the meter Habit's parked 5.r was `Not yet known` and is stored as such."""
    store, _, _ = kept(routine)
    shed, meter = habit_link(store, SHED), habit_link(store, METER)
    assert (shed["reason"], shed["reason_source"]) == (SHED_REASON, "person")
    assert (meter["reason"], meter["reason_source"]) == ("Not yet known", "not_yet_known")


def test_the_weekly_review_is_the_scripts_habit_on_the_weekday_6_9_names(routine):
    """From the script's `creates` and 6.9 `Sunday`: title, minimum, role, target 1, count mode, weekdays [sunday]; under the centre, no position, the setup's reason."""
    store, _, _ = kept(routine)
    weekly = habit(store, "Weekly review")
    assert (weekly["minimum"], weekly["role"], weekly["daily_target"], weekly["mode"]) == (
        WEEKLY_MINIMUM,
        "weekly_review",
        1,
        "count",
    )
    assert (weekly["schedule_kind"], list(weekly["schedule_weekdays"])) == ("weekdays", ["sunday"])
    found = habit_link(store, "Weekly review", CENTRE)
    assert "position" not in found or found["position"] is None
    assert (found["reason"], found["reason_source"]) == (PROPOSED, "suggested:system")


def test_the_monthly_revision_is_monthly_on_the_first_monday(routine):
    store, _, _ = kept(routine)
    monthly = habit(store, "Monthly revision")
    assert (monthly["minimum"], monthly["role"], monthly["daily_target"], monthly["mode"]) == (
        MONTHLY_MINIMUM,
        "monthly_revision",
        1,
        "count",
    )
    assert (monthly["schedule_kind"], monthly["schedule_nth"], monthly["schedule_weekday"]) == ("monthly", 1, "monday")
    found = habit_link(store, "Monthly revision", CENTRE)
    assert (found["reason"], found["reason_source"]) == (PROPOSED, "suggested:system")


@pytest.mark.parametrize(("typed", "stored"), [("Monday", "monday"), ("Saturday", "saturday"), ("Sunday", "sunday")])
def test_the_weekly_review_is_on_the_weekday_6_9_names_in_lowercase(tmp_path, typed, stored):
    store, _ = routine_store(tmp_path / "day", override={("6.9", "0"): typed})
    try:
        inner(keep(store, "routine", scope=HULL))
        weekly, monthly = habit(store, "Weekly review"), habit(store, "Monthly revision")
        assert list(weekly["schedule_weekdays"]) == [stored]
        assert (monthly["schedule_nth"], monthly["schedule_weekday"]) == (
            1,
            "monday",
        )  # the twin: the monthly one does not move
    finally:
        store.close()


def test_without_6_9_the_first_run_is_refused_and_with_it_kept(tmp_path):
    """N7: the first run needs the review weekday: refused `the_review_weekday_is_needed` and nothing is written; with 6.9 `Sunday` it is kept."""
    store, who = routine_store(tmp_path / "no69", skip={("6.9", "0")})
    try:
        before = written_state(store)
        refuse(lambda: keep(store, "routine", scope=HULL), "the_review_weekday_is_needed")
        assert written_state(store) == before
        save(store, body("6.9", "Sunday", scope=HULL), who)
        assert inner(keep(store, "routine", scope=HULL))["kept"] is True
    finally:
        store.close()


def test_the_review_habits_are_made_once_and_a_second_run_for_another_goal_makes_none_and_needs_no_6_9(tmp_path):
    """N7 `first_run_only`: after the hull's routine, learning to sail's routine (6.9 not asked, `creates` not run) keeps without a second pair of reviews."""
    store, who, _ = kept(routine_store_pair(tmp_path))
    try:
        learn_ready(store, who)
        out = inner(keep(store, "routine", scope=LEARN))
        assert out["kept"] is True
        for title in ("Weekly review", "Monthly revision"):
            assert store.query("MATCH (h:Habit {title: $t}) RETURN count(h) AS n", {"t": title})[0]["n"] == 1
        assert (
            habit_count(store) == 4 + 3
        )  # the hull's four, then learning to sail's two repeated items and its new one
        assert [k for k in map(str, settings(store)["setup_kept"]) if k.startswith("routine:")] == [
            f"routine:{HULL}",
            f"routine:{LEARN}",
        ]
    finally:
        store.close()


def routine_store_pair(tmp_path):
    return routine_store(tmp_path / "pair")


def learn_ready(store, who):
    """Learning to sail broken down too (seeded): finished, live, its block kept, its repeated items parked, its routine drafts saved."""
    store.query(
        "MATCH (n:Node {id: $id}) SET n.test_of_done = 'Done.', n.unfinished = false, n.live = true RETURN n.id AS id",
        {"id": LEARN},
    )
    for e in entries("block", scope="new:4.1.4", qids={"5.1", "5.2", "5.r"}):
        if e["draft_item"] in ("3", "4", "new:5.1.3", "new:5.1.4"):
            save(store, body_of(subst(e, SEED_IDS)), who)
    store.query("MATCH (d:Draft {scope: $g}) SET d.status = 'parked' RETURN count(d) AS n", {"g": LEARN})
    for payload in payloads("new:4.1.4"):
        save(store, payload, who)
    kept_now = [str(k) for k in settings(store)["setup_kept"]]
    store.query(
        "MATCH (s:Settings {key:'settings'}) SET s.setup_kept = $k RETURN s.key AS k",
        {"k": [*kept_now, f"block:{LEARN}"]},
    )


def test_a_habit_named_here_is_made_under_the_goal_6_n1_names_with_6_n2s_reason(tmp_path):
    """Learning to sail's 6.1 lists a title (`Knot practice at bedtime`, handle `new:6.1.3`): its goal is 6.n1's, its reason 6.n2's, rank 3."""
    store, who, _ = kept(routine_store_pair(tmp_path))
    try:
        learn_ready(store, who)
        inner(keep(store, "routine", scope=LEARN))
        knots = habit(store, KNOTS_TITLE)
        found = habit_link(store, KNOTS_TITLE, LEARN)
        assert (
            knots["minimum"] == "One knot, once."
        )  # the fixture's second 6.3 for it (the first, `Not yet known`, is a refused case)
        assert (found["reason"], found["reason_source"], found["rank"]) == (
            fx("6.n2", "new:6.1.3", LEARN_SCOPE),
            "person",
            3,
        )
        assert (knots["schedule_kind"], list(knots["time_slots"])) == ("daily", ["at bedtime"])
        assert drafts_by_status(store, LEARN) == {}  # every draft of that goal was used or consumed
    finally:
        store.close()


# ================================================================ a Habit needs its minimum and its daily target
@pytest.mark.parametrize("with_minimum", [False, True])
def test_a_habit_without_6_3_is_held_back_and_named_and_with_it_it_is_written(tmp_path, with_minimum):
    """`This stays a draft until it has a minimum.`: the meter Habit's 6.3 is left out. One `held_back` entry names its drafts; it is no Habit and its parked item stays parked
    (three Habits: the shed one and the two reviews). Twin: with 6.3 it is written, its parked item is gone, nothing is held back."""
    store, _ = routine_store(
        tmp_path / ("with" if with_minimum else "without"), skip=set() if with_minimum else {("6.3", METER_KEY)}
    )
    try:
        out = inner(keep(store, "routine", scope=HULL))
        if with_minimum:
            assert out["held_back"] == [] and habit_count(store) == 4 and f"{HULL}|5.1|4" not in drafts_by_status(store)
        else:
            assert len(out["held_back"]) == 1 and out["held_back"][0]["missing"] == "a minimum"
            named = {out["held_back"][0]["key"], *out["held_back"][0].get("keys", [])}
            assert named & {f"{HULL}|{q}|{METER_KEY}" for q in ("6.4", "6.5a", "6.5b")}
            assert habit_count(store) == 3 and drafts_by_status(store)[f"{HULL}|5.1|4"] == "parked"
    finally:
        store.close()


@pytest.mark.parametrize("with_target", [False, True])
def test_a_habit_without_6_5a_is_held_back_and_named_and_with_it_it_is_written(tmp_path, with_target):
    store, _ = routine_store(
        tmp_path / ("with" if with_target else "without"), skip=set() if with_target else {("6.5a", METER_KEY)}
    )
    try:
        out = inner(keep(store, "routine", scope=HULL))
        if with_target:
            assert out["held_back"] == [] and habit_count(store) == 4
        else:
            assert [h["missing"] for h in out["held_back"]] == ["a daily target"] and habit_count(store) == 3
    finally:
        store.close()


def test_a_habit_with_no_6_5b_is_daily_and_a_count_mode_stores_no_slots(tmp_path):
    store, _ = routine_store(
        tmp_path / "daily",
        skip={("6.5b", SHED_KEY)},
        override={("6.5a", METER_KEY): {"daily_target": 4, "mode": "count", "time_slots": []}},
    )
    try:
        inner(keep(store, "routine", scope=HULL))
        assert habit(store, SHED)["schedule_kind"] == "daily"
        meter = habit(store, METER)
        assert (meter["daily_target"], meter["mode"], list(meter["time_slots"])) == (4, "count", [])
        assert list(meter["schedule_weekdays"]) == ["sunday"]  # the twin: the one that kept its 6.5b
    finally:
        store.close()


def test_a_monthly_schedule_is_stored_flattened(tmp_path):
    store, _ = routine_store(
        tmp_path / "monthly", override={("6.5b", METER_KEY): {"kind": "monthly", "nth": -1, "weekday": "friday"}}
    )
    try:
        inner(keep(store, "routine", scope=HULL))
        meter = habit(store, METER)
        assert (meter["schedule_kind"], meter["schedule_nth"], meter["schedule_weekday"]) == ("monthly", -1, "friday")
    finally:
        store.close()


def test_a_repeated_item_not_picked_in_6_1_stays_a_parked_draft_and_makes_no_habit(tmp_path):
    """Only the shed item is in 6.1: the meter item stays parked with its drafts; one Habit and the two reviews."""
    store, _ = routine_store(tmp_path / "one", override={("6.1", "0"): [{"item": SHED_KEY}]})
    try:
        inner(keep(store, "routine", scope=HULL))
        assert (
            habit_count(store) == 3 and store.query("MATCH (h:Habit {title: $t}) RETURN h.id AS id", {"t": METER}) == []
        )
        assert drafts_by_status(store)[f"{HULL}|5.1|4"] == "parked"
    finally:
        store.close()


# ================================================================ the reasons of the two reviews (proposed, then his)
def test_the_dry_run_lists_the_two_proposed_reasons_and_so_does_the_keep(routine):
    store, _ = routine
    dry = inner(keep(store, "routine", scope=HULL, dry_run=True))
    real = inner(keep(store, "routine", scope=HULL))
    for found in (dry["proposed_reasons"], real["proposed_reasons"]):
        assert sorted((p["key"], p["source"]) for p in found) == [
            ("creates|monthly_revision", "suggested:system"),
            ("creates|weekly_review", "suggested:system"),
        ]
        assert {p["text"] for p in found} == {PROPOSED}


@pytest.mark.parametrize(
    ("role", "other"), [("weekly_review", "Monthly revision"), ("monthly_revision", "Weekly review")]
)
def test_a_line_rewrites_the_reason_of_one_review_and_leaves_the_other_as_proposed(routine, role, other):
    store, _ = routine
    edit = "I look up from the hull and see the whole boat."
    inner(keep(store, "routine", [{"key": f"creates|{role}", "value": edit}], scope=HULL))
    edited = habit_link(store, "Weekly review" if role == "weekly_review" else "Monthly revision", CENTRE)
    assert (edited["reason"], edited["reason_source"]) == (edit, "person")
    untouched = habit_link(store, other, CENTRE)
    assert (untouched["reason"], untouched["reason_source"]) == (PROPOSED, "suggested:system")


# ================================================================ 6.n3 on a Habit whose goal is parked (N14, N23)
def parked_goal_store(tmp_path, choice):
    """The hull's routine plus a Habit named in 6.1 for a goal that is finished but parked (the sand goal, given a test of done here)."""
    store, who = routine_store(
        tmp_path / choice[:4],
        override={("6.1", "0"): [{"item": SHED_KEY}, {"title": "Sweep the shed floor"}]},
    )
    store.query(
        "MATCH (n:Node {id: $id}) SET n.test_of_done = 'Smooth.', n.unfinished = false, n.live = false RETURN n.id AS id",
        {"id": SAND},
    )
    for qid, value in (
        ("6.n1", SAND),
        ("6.n2", "A clean floor keeps the planks dry."),
        ("6.3", "One sweep."),
        ("6.4", "After the kettle, in the shed doorway."),
        ("6.5a", {"daily_target": 1, "mode": "count", "time_slots": []}),
        ("6.5b", {"kind": "daily"}),
        ("6.n3", choice),
    ):
        save(store, body(qid, value, item="new:6.1.2", scope=HULL), who)
    return store


@pytest.mark.parametrize(
    ("choice", "live_after"),
    [("Make [Goal] live", True), ("keep it under [Goal], quiet", False), ("place this under a live Goal", False)],
)
def test_6_n3_make_live_sets_the_goal_live_and_the_other_two_choices_leave_it_parked(tmp_path, choice, live_after):
    """`Make [Goal] live` sets that goal's `live: true` (no cap on live goals: two are live now, with or without it). `keep it quiet` keeps the Habit under the goal."""
    store = parked_goal_store(tmp_path, choice)
    try:
        assert live_goals(store) == [HULL]
        assert inner(keep(store, "routine", scope=HULL))["kept"] is True
        assert goal(store, SAND).get("live") is live_after or (not live_after and not goal(store, SAND).get("live"))
        if choice.startswith("keep"):
            assert habit_link(store, "Sweep the shed floor", SAND)["reason"] == "A clean floor keeps the planks dry."
    finally:
        store.close()


def test_6_n3_is_not_asked_of_a_live_goal_and_a_live_goal_is_left_as_it_is(tmp_path):
    """The twin: the new Habit serves the live hull and no 6.n3 draft exists: kept, the hull is live as before."""
    store, who = routine_store(
        tmp_path / "live", override={("6.1", "0"): [{"item": SHED_KEY}, {"title": "Sweep the shed floor"}]}
    )
    try:
        for qid, value in (
            ("6.n1", HULL), ("6.n2", "Clean."), ("6.3", "One sweep."), ("6.4", "After the kettle."),
            ("6.5a", {"daily_target": 1, "mode": "count", "time_slots": []}), ("6.5b", {"kind": "daily"}),
        ):  # fmt: skip
            save(store, body(qid, value, item="new:6.1.2", scope=HULL), who)
        assert inner(keep(store, "routine", scope=HULL))["kept"] is True and live_goals(store) == [HULL]
    finally:
        store.close()


def test_the_advice_comes_once_when_a_make_live_passes_the_threshold(tmp_path):
    """N23 on 6.n3: with three goals live, `Make [Goal] live` on a fourth is accepted and carries `say_once: few_at_a_time`."""
    store = parked_goal_store(tmp_path, "Make [Goal] live")
    try:
        for gid in ("g-c", "g-e"):
            store.query(
                "MATCH (n:Node {id: $id}) SET n.test_of_done = 'Done.', n.unfinished = false, n.live = true RETURN n.id AS id",
                {"id": gid},
            )
        out = keep(store, "routine", scope=HULL)
        assert len(live_goals(store)) == 4 and say_once(out) == "few_at_a_time"
    finally:
        store.close()


# ================================================================ the part's needs, its key, its drafts, its settings
def test_a_routine_needs_its_goals_block_kept_and_is_kept_after(tmp_path):
    """`needs.kept_same_scope: block` (N20): the routine of a goal whose block is not kept is refused and writes nothing; once `block:<goal>` is kept it is accepted."""
    store, _ = routine_store(tmp_path / "needs")
    try:
        store.query(
            "MATCH (s:Settings {key:'settings'}) SET s.setup_kept = ['centre', 'ring', 'start'] RETURN s.key AS k"
        )
        before = written_state(store)
        refuse(lambda: keep(store, "routine", scope=HULL), "this_part_needs_another_first")
        assert written_state(store) == before
        store.query(
            "MATCH (s:Settings {key:'settings'}) SET s.setup_kept = ['centre', 'ring', 'start', $b] RETURN s.key AS k",
            {"b": f"block:{HULL}"},
        )
        assert inner(keep(store, "routine", scope=HULL))["kept"] is True
    finally:
        store.close()


def test_the_key_is_routine_and_the_goal_and_a_second_keep_is_refused_and_writes_nothing(routine):
    store, _, _ = kept(routine)
    assert [str(k) for k in settings(store)["setup_kept"]][-1] == f"routine:{HULL}"
    before = state(store)
    refuse(lambda: keep(store, "routine", scope=HULL), "this_session_is_already_kept")
    assert state(store) == before


def test_the_dry_run_says_what_the_keep_writes_and_writes_nothing(routine):
    store, _ = routine
    before = state(store)
    out = inner(keep(store, "routine", scope=HULL, dry_run=True))
    assert out["kept"] is False and len(out["written"]["nodes"]) == 4 and state(store) == before


def test_the_used_parked_block_drafts_are_deleted_and_no_routine_draft_is_left(routine):
    """The two repeated items with their 5.2 and 5.r drafts (6 parked drafts) are used and gone; every draft of the routine is consumed."""
    store, _, _ = kept(routine)
    assert drafts_by_status(store) == {}


def test_the_routine_writes_no_setting_of_its_own(routine):
    """Derived (N13): the daily time, the worst day and the morning sentence belong to later parts; the routine changes `setup_kept` only."""
    store, _ = routine
    before = dict(settings(store))
    inner(keep(store, "routine", scope=HULL))
    after = settings(store)
    assert {k for k in after if after[k] != before.get(k)} == {"setup_kept"}


def test_the_routine_changes_no_goal_and_no_node_of_the_earlier_parts(routine):
    store, _ = routine
    goals = {g: dict(goal(store, g)) for g in (CENTRE, HULL, SAND, LEARN)}
    inner(keep(store, "routine", scope=HULL))
    assert {g: dict(goal(store, g)) for g in goals} == goals


def test_every_event_is_the_persons_through_the_web_and_names_the_ai_the_words_came_through(routine):
    store, _, _ = kept(routine)
    events = node_events(store)
    assert len(events) >= 8 and {(e["actor"], e["via"]) for e in events} == {("person", "web")}
    assert all("intendora-replay" in e["came_through"] for e in events)


@pytest.mark.parametrize("line", [None, "use", "own"])
def test_an_adopted_minimum_waits_for_a_line_and_is_kept_with_one(tmp_path, line):
    """Check 39 and ruling 7: a 6.3 draft adopted in the chat has `value_source: suggested_adopted`; without a line the Keep is refused `a_suggested_answer_waits_for_you`
    and writes nothing; `use_suggestion` keeps the AI's words; a `value` line keeps his own."""
    store, who = routine_store(tmp_path / f"adopt-{line}", skip={("6.3", SHED_KEY)})
    try:
        words = "Open the shed and do five minutes."
        save(store, body("6.3", suggestion=words, item=SHED_KEY, scope=HULL), who)
        save(store, body("6.3", use_suggestion=True, item=SHED_KEY, scope=HULL), who)
        if line is None:
            before = written_state(store)
            refuse(lambda: keep(store, "routine", scope=HULL), "a_suggested_answer_waits_for_you")
            assert written_state(store) == before
            return
        key = f"{HULL}|6.3|{SHED_KEY}"
        chosen = (
            {"key": key, "use_suggestion": True}
            if line == "use"
            else {"key": key, "value": "Put my hand on the shed door."}
        )
        inner(keep(store, "routine", [chosen], scope=HULL))
        assert habit(store, SHED)["minimum"] == (words if line == "use" else "Put my hand on the shed door.")
    finally:
        store.close()
