"""Slice 2i: the day header and the low-capacity day (9.3, 7.5 `worst_day` and the `*_shown_day` marks, 8.2 `set_low_capacity`,
8.4, A-21, A-27). Written by the tester; the builder never edits tests/.

Everything is pinned through the doors (GET /api/day, POST /api/ops/*; `read_day(actor=, via=)` for an AI or an agent reader).
No test calls `header_of`, `project` or any private function. The grid, the names and the choices are in `support_header.py`.
Each must-refuse sits beside a must-allow twin. A test that passes today (before the builder) is a guard and says so.
"""

import pytest
from support_header import (
    AGENT_X,
    AI_C_TEST,
    CLOCK_FRI,
    CLOCK_MON_14,
    CLOCK_SAT,
    CLOCK_SUN,
    HEADER_KEYS,
    I_WILL,
    NOTE,
    PLACE,
    SENTENCE,
    WHEN,
    add_proposal,
    at_of,
    cli_done,
    day_json,
    done_yesterday,
    header_of_door,
    ids_of,
    node_of,
    nodes_by_id,
    open_header,
    read_header_as,
    set_low,
    set_setting,
    without_seq,
)
from support_readiness_and_acknowledge import (
    AGENT,
    acknowledge,
    agent_done,
    ai_done,
    mark_seen,
    person_done,
    reverse_by_person,
)
from support_record_and_patch import CLOCK_MON, CLOCK_TUE, NOW_MON, ORIGIN, bad, counts, good, new_key

from script_v2_walk import approved_v2, part

CENTRE_LABEL = part(approved_v2(), "centre")["label"]
START_LABEL = part(approved_v2(), "start")["label"]


@pytest.fixture
def store(tmp_path):
    s = open_header(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def on(client, store, clock):
    return client(store, allowed_origins=[ORIGIN], clock=clock)


def fresh(tmp_path, **kw):
    return open_header(tmp_path / "other", **kw)


def header_diff_ok(before, body, after):
    """The patch's header is the exact difference: it holds only fields whose value changed, and applying it gives `after`."""
    patch = body["patch"]["header"]
    assert all(before[k] != after[k] for k in patch), {k: (before[k], after[k]) for k in patch}
    assert {**before, **patch} == after
    assert {k for k in after if before[k] != after[k]} == set(patch)  # and no changed field is left out


# ---------------------------------------------------------------- every field present
def test_every_header_field_is_present_on_every_day_read(mon):
    header = header_of_door(mon)
    assert set(header) == HEADER_KEYS
    assert set(header) == set(day_json(mon, "2026-12-08")["header"])  # a read of another day carries them too


def test_the_empty_values_when_nothing_applies(tmp_path, client):
    s = fresh(tmp_path, bare=True, worst=())
    c = on(client, s, CLOCK_TUE)  # Tuesday, a bare grid: no roles, no obstacles, no worst day, no sentences
    h = header_of_door(c)
    assert h["marked_through_ai"] == [] and h["review_due_today"] == [] and h["obstacle_plans"] == []
    assert h["low_capacity"] == {"active": False, "list_empty": True, "worst_day_note": None}
    assert h["low_capacity_suggested"] is False
    assert h["setup"] == {
        "complete": False,
        "next_session": "centre",
        "label": CENTRE_LABEL,
        "drafts_waiting": [],
        "parts": [{"id": "centre", "label": CENTRE_LABEL, "offered": True, "kept": False, "optional": False}],
    }  # slice 5c, ported to script 2.0; `parts` from slice 12b7
    assert (h["proposals_waiting"], h["agent_work_waiting"]) == (0, 0)
    assert h["nothing_scheduled"] is False  # the twin of the empty values: Habits are due
    s.close()


def test_low_capacity_names_the_list_and_the_note(mon):
    h = header_of_door(mon)
    assert h["low_capacity"] == {"active": False, "list_empty": False, "worst_day_note": NOTE}


# ---------------------------------------------------------------- nothing_scheduled
def test_nothing_scheduled_is_true_only_when_no_square_has_a_target(tmp_path, client):
    s = fresh(tmp_path, daily=False)
    assert header_of_door(on(client, s, CLOCK_MON))["nothing_scheduled"] is False  # Monday: every Habit is due
    assert header_of_door(on(client, s, CLOCK_TUE))["nothing_scheduled"] is True  # Tuesday: none is
    s.close()


# ---------------------------------------------------------------- the morning strip
def test_the_strip_lists_habits_that_had_a_target_yesterday_and_stayed_at_zero(mon):
    strip = header_of_door(mon)["morning_strip"]
    assert strip is not None
    assert set(strip) == {
        "yesterday_open",
        "morning_sentence",
        "grid_time_and_place",
        "first_today",
        "setup_theme",
    }  # 15a added the last
    assert sorted(ids_of(strip["yesterday_open"])) == ["h-o1", "h-o2", "h-w1", "h-w2"]  # Sunday's targets, none done
    assert {e["node_id"]: e["title"] for e in strip["yesterday_open"]} == {
        "h-w1": "Walk", "h-w2": "Stretch", "h-o1": "Read", "h-o2": "Write",
    }  # fmt: skip
    assert (strip["morning_sentence"], strip["grid_time_and_place"]) == (SENTENCE, PLACE)
    for listed in ("h-w1", "h-w2", "h-o1", "h-o2"):
        assert "done_yesterday" in node_of(mon, listed)["actions"], listed
    for not_listed in ("h-w3", "h-weekly", "h-monthly"):  # no target yesterday: not offered
        assert "done_yesterday" not in node_of(mon, not_listed)["actions"], not_listed


def test_a_day_with_no_target_yesterday_still_has_a_strip_with_an_empty_list(tmp_path, client):
    s = fresh(tmp_path, daily=False)
    c = on(client, s, CLOCK_MON)  # Sunday held no target
    strip = header_of_door(c)["morning_strip"]
    assert strip is not None and strip["yesterday_open"] == []
    assert all("done_yesterday" not in n["actions"] for n in day_json(c)["nodes"])
    s.close()


def test_a_done_yesterday_takes_the_habit_off_the_strip_and_its_action_away(mon):
    good(done_yesterday(mon, "h-w1"))
    h = header_of_door(mon)
    assert sorted(ids_of(h["morning_strip"]["yesterday_open"])) == ["h-o1", "h-o2", "h-w2"]
    assert "done_yesterday" not in node_of(mon, "h-w1")["actions"]
    assert "done_yesterday" in node_of(mon, "h-o1")["actions"]  # the twin: an untouched one keeps it


def test_a_habit_below_its_target_yesterday_stays_until_the_target_is_reached(mon):
    good(done_yesterday(mon, "h-w2"))  # target 2: one done is still below it
    assert "h-w2" in ids_of(header_of_door(mon)["morning_strip"]["yesterday_open"])
    assert "done_yesterday" in node_of(mon, "h-w2")["actions"]
    good(done_yesterday(mon, "h-w2"))
    assert "h-w2" not in ids_of(header_of_door(mon)["morning_strip"]["yesterday_open"])
    assert "done_yesterday" not in node_of(mon, "h-w2")["actions"]


def test_a_done_on_the_day_itself_also_takes_it_off_and_an_undone_one_puts_it_back(client, store, mon):
    sun = on(client, store, CLOCK_SUN)
    first = good(person_done(sun, "h-o1"))  # recorded on Sunday itself
    assert "h-o1" not in ids_of(header_of_door(mon)["morning_strip"]["yesterday_open"])
    good(reverse_by_person(sun, first["events"][0]["id"]))
    assert "h-o1" in ids_of(header_of_door(mon)["morning_strip"]["yesterday_open"])


def test_today_s_done_does_not_touch_yesterday_s_strip(mon):
    before = header_of_door(mon)["morning_strip"]
    good(person_done(mon, "h-o1"))
    assert header_of_door(mon)["morning_strip"] == before


@pytest.mark.parametrize("as_date", [True, False])
def test_the_strip_is_null_once_shown_today_and_the_action_stays(mon, store, as_date):
    from datetime import date

    set_setting(store, "morning_strip_shown_day", date(2026, 12, 7) if as_date else "2026-12-07")
    assert header_of_door(mon)["morning_strip"] is None
    assert "done_yesterday" in node_of(mon, "h-w1")["actions"]
    assert "done_yesterday" in node_of(mon, "h-o1")["actions"]


@pytest.mark.parametrize("as_date", [True, False])
def test_the_strip_shown_yesterday_is_still_offered_today(mon, store, as_date):
    from datetime import date

    set_setting(store, "morning_strip_shown_day", date(2026, 12, 6) if as_date else "2026-12-06")
    assert header_of_door(mon)["morning_strip"] is not None  # the twin: only today's mark hides it


# ---------------------------------------------------------------- marked through your AI
def test_only_the_unreversed_ai_done_above_the_mark_is_listed(client, store, mon):
    assert header_of_door(mon)["marked_through_ai"] == []  # guard: nothing yet
    a = ai_done(store, "h-o1", NOW_MON)["events"][0]
    b = ai_done(store, "h-o2", NOW_MON)["events"][0]
    good(reverse_by_person(mon, a["id"]))
    good(person_done(mon, "h-w1"))  # the person in the app: not through an AI
    good(cli_done(on(client, store, CLOCK_MON), "h-w2"))  # the person on the command line: not through an AI
    listed = header_of_door(mon)["marked_through_ai"]
    assert len(listed) == 1
    assert set(listed[0]) == {"event_id", "seq", "node_id", "connection_name", "at", "title"}
    assert (listed[0]["event_id"], listed[0]["node_id"], listed[0]["connection_name"]) == (b["id"], "h-o2", "c-test")
    assert listed[0]["seq"] == b["seq"]  # the page closes the list with the newest listed seq as the seen mark
    assert at_of(listed[0]) == NOW_MON


def test_the_connection_name_follows_the_connection_and_the_seen_mark_hides_what_it_reaches(store, mon):
    b = ai_done(store, "h-o2", NOW_MON)["events"][0]
    c = ai_done(store, "h-w1", NOW_MON, via="ai:c-other")["events"][0]
    assert b["seq"] < c["seq"]
    listed = {e["event_id"]: e["connection_name"] for e in header_of_door(mon)["marked_through_ai"]}
    assert listed == {b["id"]: "c-test", c["id"]: "c-other"}
    good(mark_seen(mon, b["seq"] - 1))  # the twin: a mark below both hides neither
    assert len(header_of_door(mon)["marked_through_ai"]) == 2
    good(mark_seen(mon, b["seq"]))  # at the first event: it no longer lists it
    assert [e["event_id"] for e in header_of_door(mon)["marked_through_ai"]] == [c["id"]]
    good(mark_seen(mon, c["seq"]))
    assert header_of_door(mon)["marked_through_ai"] == []


def test_an_agents_done_through_the_command_line_is_not_marked_through_an_ai(mon):
    good(agent_done(mon, "h-o1"))
    assert header_of_door(mon)["marked_through_ai"] == []


# ---------------------------------------------------------------- reviews due
def test_the_monthly_revision_comes_before_the_weekly_review(mon):
    due = header_of_door(mon)["review_due_today"]
    assert ids_of(due) == ["h-monthly", "h-weekly"]
    assert [e["title"] for e in due] == ["Monthly revision", "Weekly review"]


def test_a_review_leaves_the_list_once_done_and_returns_when_undone(mon):
    first = good(person_done(mon, "h-monthly"))
    assert ids_of(header_of_door(mon)["review_due_today"]) == ["h-weekly"]
    good(reverse_by_person(mon, first["events"][0]["id"]))
    assert ids_of(header_of_door(mon)["review_due_today"]) == ["h-monthly", "h-weekly"]
    good(person_done(mon, "h-monthly"))
    good(person_done(mon, "h-weekly"))
    assert header_of_door(mon)["review_due_today"] == []


def test_only_the_reviews_scheduled_today_are_due(client, store):
    assert header_of_door(on(client, store, CLOCK_TUE))["review_due_today"] == []  # Tuesday: neither
    assert ids_of(header_of_door(on(client, store, CLOCK_MON_14))["review_due_today"]) == [
        "h-weekly"
    ]  # not the first Monday
    assert ids_of(header_of_door(on(client, store, CLOCK_MON))["review_due_today"]) == ["h-monthly", "h-weekly"]


# ---------------------------------------------------------------- the low-capacity suggestion
def suggested(c):
    return header_of_door(c)["low_capacity_suggested"]


def test_two_quiet_days_with_a_worst_day_list_suggest_a_low_capacity_day(mon):
    assert suggested(mon) is True


def test_a_done_by_the_person_on_either_previous_day_ends_the_suggestion(client, store, mon):
    assert suggested(mon) is True  # the twin
    good(person_done(on(client, store, CLOCK_SAT), "h-o1"))
    assert suggested(mon) is False  # two days ago was not quiet


def test_a_done_on_the_day_before_also_ends_it(client, store, mon):
    assert suggested(mon) is True
    good(person_done(on(client, store, CLOCK_SUN), "h-o1"))
    assert suggested(mon) is False


def test_a_done_yesterday_recorded_this_morning_counts_for_yesterday(mon):
    assert suggested(mon) is True
    good(done_yesterday(mon, "h-o1"))
    assert suggested(mon) is False


def test_an_undone_done_does_not_count_and_an_unacknowledged_agent_done_does_not_count(client, store, mon):
    sun = on(client, store, CLOCK_SUN)
    first = good(person_done(sun, "h-o1"))
    assert suggested(mon) is False  # guard: the done counted while it stood
    good(reverse_by_person(sun, first["events"][0]["id"]))
    assert suggested(mon) is True
    good(agent_done(sun, "h-o2", headers=AGENT))
    assert suggested(mon) is True  # an agent's Done is not the person's


def test_a_done_today_or_three_days_ago_does_not_change_the_two_days_before(client, store, mon):
    good(person_done(on(client, store, CLOCK_FRI), "h-o1"))
    good(person_done(mon, "h-o2"))
    assert suggested(mon) is True


def test_planned_rest_never_counts_as_a_quiet_day(tmp_path, client):
    s = fresh(tmp_path, daily=False)  # Saturday and Sunday hold no target
    assert suggested(on(client, s, CLOCK_MON)) is False
    s.close()


def test_an_empty_worst_day_list_gives_no_suggestion(tmp_path, client):
    s = fresh(tmp_path, worst=())
    assert suggested(on(client, s, CLOCK_MON)) is False
    s.close()


@pytest.mark.parametrize("as_date", [True, False])
def test_a_suggestion_shown_today_is_not_made_again_but_one_shown_yesterday_is(mon, store, as_date):
    from datetime import date

    set_setting(store, "low_capacity_suggestion_shown_day", date(2026, 12, 6) if as_date else "2026-12-06")
    assert suggested(mon) is True  # the twin
    set_setting(store, "low_capacity_suggestion_shown_day", date(2026, 12, 7) if as_date else "2026-12-07")
    assert suggested(mon) is False


def test_no_suggestion_once_today_is_already_a_low_capacity_day(mon):
    assert suggested(mon) is True
    good(set_low(mon))
    assert suggested(mon) is False


# ---------------------------------------------------------------- a low-capacity day
def targets(c):
    return {n["node_id"]: (n["target"], n["state"]) for n in day_json(c)["nodes"]}


@pytest.fixture
def lowcap(tmp_path, client):
    s = fresh(tmp_path, step=True)
    yield s, on(client, s, CLOCK_MON)
    s.close()


def test_a_low_capacity_day_keeps_only_the_live_worst_day_habits_scheduled_today_at_one(lowcap):
    s, c = lowcap
    before = targets(c)
    assert before["h-w2"] == (2, "active") and before["h-o1"][0] == 1 and before["s-other"][0] == 1  # guard
    assert before["h-weekly"][0] == 1 and before["h-wpark"] == (0, "parked")
    body = good(set_low(c))
    assert [e["kind"] for e in body["events"]] == ["low_capacity"]
    after = targets(c)
    assert after["h-w1"] == (1, "active") and after["h-w2"] == (1, "active")  # a target of 1, even from 2
    assert after["h-w3"][0] == 0  # worst-day, but not scheduled today (Tuesday only)
    assert after["h-wpark"] == (0, "parked")  # worst-day, but its branch is parked: not live
    for rests in ("h-o1", "h-o2", "h-weekly", "h-monthly", "s-other"):
        assert after[rests] == (0, "resting"), rests
    low = header_of_door(c)["low_capacity"]
    assert low["active"] is True and low["list_empty"] is False and low["worst_day_note"] == NOTE
    assert node_of(c, "h-w2")["badge"] == "0/1"


def test_a_low_capacity_day_has_an_undo_that_restores_the_full_day(lowcap):
    s, c = lowcap
    nodes0, header0 = without_seq(nodes_by_id(day_json(c))), header_of_door(c)
    body = good(set_low(c))
    assert body["undo"] == {"operation": "reverse_event", "event_id": body["events"][0]["id"]}
    assert without_seq(nodes_by_id(day_json(c))) != nodes0  # guard: the day did change
    undone = good(reverse_by_person(c, body["undo"]["event_id"]))
    assert [e["kind"] for e in undone["events"]] == ["undone"]
    assert without_seq(nodes_by_id(day_json(c))) == nodes0
    assert header_of_door(c) == header0
    assert header_of_door(c)["low_capacity"]["active"] is False


def test_a_reversed_low_capacity_event_is_reversed_once_and_a_new_on_writes_again(lowcap):
    s, c = lowcap
    first = good(set_low(c))
    good(reverse_by_person(c, first["events"][0]["id"]))
    bad(reverse_by_person(c, first["events"][0]["id"]), 409, "this_is_already_undone")
    n0 = counts(s)
    again = good(set_low(c))  # the twin: on again after the reversal is a new day mark
    assert counts(s) == (n0[0] + 1, n0[1] + 1) and [e["kind"] for e in again["events"]] == ["low_capacity"]
    assert header_of_door(c)["low_capacity"]["active"] is True


def test_a_second_on_writes_nothing(lowcap):
    s, c = lowcap
    good(set_low(c))
    n0 = counts(s)
    again = good(set_low(c))
    assert again["events"] == [] and counts(s) == n0
    assert again["patch"]["nodes"] == [] and again["patch"]["cells"] == [] and again["patch"]["header"] == {}
    assert header_of_door(c)["low_capacity"]["active"] is True


def test_off_ends_the_day_and_off_while_off_writes_nothing(lowcap):
    s, c = lowcap
    nodes0 = without_seq(nodes_by_id(day_json(c)))
    n0 = counts(s)
    nothing = good(set_low(c, on=False))  # the must-refuse side: off while off writes nothing
    assert nothing["events"] == [] and counts(s) == n0
    good(set_low(c))
    assert header_of_door(c)["low_capacity"]["active"] is True
    good(set_low(c, on=False))
    assert header_of_door(c)["low_capacity"]["active"] is False
    assert without_seq(nodes_by_id(day_json(c))) == nodes0


def test_a_retry_with_the_same_key_replays_and_writes_nothing(lowcap):
    s, c = lowcap
    key = new_key()
    first = good(set_low(c, k=key))
    n0 = counts(s)
    again = good(set_low(c, k=key))
    assert again["result"]["replayed"] is True and again["events"] == first["events"] and counts(s) == n0


def test_the_day_is_still_marked_with_an_empty_worst_day_list(tmp_path, client):
    s = fresh(tmp_path, worst=())
    c = on(client, s, CLOCK_MON)
    assert header_of_door(c)["nothing_scheduled"] is False
    body = good(set_low(c))
    assert [e["kind"] for e in body["events"]] == ["low_capacity"]
    h = header_of_door(c)
    assert h["low_capacity"]["active"] is True and h["low_capacity"]["list_empty"] is True
    assert all(t[0] == 0 for t in targets(c).values())  # nothing is kept: the list is empty
    assert h["nothing_scheduled"] is True
    s.close()


@pytest.mark.parametrize("value", ["yes", 1, None])
def test_on_is_true_or_false(lowcap, value):
    s, c = lowcap
    n0 = counts(s)
    r = c.post(
        "/api/ops/set_low_capacity", json={"on": value, "idempotency_key": new_key()}, headers={"Origin": ORIGIN}
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid", r.text
    assert r.json()["error"]["nothing_written"] is True and counts(s) == n0


def test_the_caller_never_says_who_or_when(lowcap):
    s, c = lowcap
    n0 = counts(s)
    bad(set_low(c, via="ai:c-test"), 422, "the_caller_never_sets_who_or_when")
    assert counts(s) == n0
    good(set_low(c))  # the twin


# ---------------------------------------------------------------- obstacle plans
def test_obstacle_plans_come_from_the_centre_for_the_web(mon):
    plans = header_of_door(mon)["obstacle_plans"]
    assert len(plans) == 1
    text = str(plans[0])
    assert WHEN in text and I_WILL in text


@pytest.mark.parametrize("who", [AI_C_TEST, AGENT_X])
def test_obstacle_plans_never_reach_an_ai_or_an_agent(store, mon, who):
    assert len(header_of_door(mon)["obstacle_plans"]) == 1  # the twin: the web reader has them
    h = read_header_as(store, who)
    assert set(h) == HEADER_KEYS and h["obstacle_plans"] == []


# ---------------------------------------------------------------- counts
def test_agent_work_waiting_counts_the_agents_dones_that_wait(mon):
    assert header_of_door(mon)["agent_work_waiting"] == 0
    good(person_done(mon, "h-o1"))
    assert header_of_door(mon)["agent_work_waiting"] == 0  # the person's own Done does not wait
    first = good(agent_done(mon, "h-o2"))
    assert header_of_door(mon)["agent_work_waiting"] == 1
    good(agent_done(mon, "h-w1"))
    assert header_of_door(mon)["agent_work_waiting"] == 2
    good(acknowledge(mon, first["events"][0]["id"], "accept"))
    assert header_of_door(mon)["agent_work_waiting"] == 1


def test_proposals_waiting_counts_only_the_waiting_ones(store, mon):
    assert header_of_door(mon)["proposals_waiting"] == 0
    add_proposal(store, "p-1", "waiting")
    assert header_of_door(mon)["proposals_waiting"] == 1
    add_proposal(store, "p-2", "confirmed")  # the twin: a decided one does not wait
    add_proposal(store, "p-3", "rejected")
    assert header_of_door(mon)["proposals_waiting"] == 1
    add_proposal(store, "p-4", "waiting")
    assert header_of_door(mon)["proposals_waiting"] == 2
    assert len(day_json(mon)["nodes"]) == len(nodes_by_id(day_json(mon)))  # a Proposal is in no square


# ---------------------------------------------------------------- the setup line
def test_the_setup_line_names_the_next_part_and_its_label_from_the_file(store, mon):
    setup = header_of_door(mon)["setup"]
    assert setup == {
        "complete": False,
        "next_session": "centre",
        "label": CENTRE_LABEL,
        "drafts_waiting": [],
        "parts": [{"id": "centre", "label": CENTRE_LABEL, "offered": True, "kept": False, "optional": False}],
    }  # slice 5c, ported to script 2.0; `parts` from slice 12b7
    set_setting(store, "setup_kept", ["centre", "ring"])
    after = header_of_door(mon)["setup"]
    assert {k: v for k, v in after.items() if k != "parts"} == {
        "complete": False,
        "next_session": "start",
        "label": START_LABEL,
        "drafts_waiting": [],
    }
    shown = {
        p["id"]: p for p in after["parts"]
    }  # `centre` and `ring` kept, `start` (which needs the ring) offered; slice 12b7
    assert (
        shown["centre"]["kept"]
        and shown["ring"]["kept"]
        and shown["start"] == {"id": "start", "label": START_LABEL, "offered": True, "kept": False, "optional": False}
    )
    set_setting(store, "setup_kept", ["ring", "start"])
    assert header_of_door(mon)["setup"]["next_session"] == "centre"  # the first one not kept, in the file's order


def test_the_setup_line_follows_the_first_sittings_loop_through_another_goal(store, mon):
    set_setting(store, "setup_kept", ["centre", "ring", "start", "block:g-a"])
    assert header_of_door(mon)["setup"]["next_session"] == "routine"
    set_setting(store, "setup_kept", ["centre", "ring", "start", "block:g-a", "routine:g-a"])
    assert header_of_door(mon)["setup"]["next_session"] == "another-goal"  # offered after each kept routine
    store.query(
        "CREATE (d:Draft) SET d = $p RETURN d.key AS k",
        {"p": {"key": "centre|4.11|1", "scope": "centre", "session": "another-goal", "question": "4.11", "item": "1", "status": "open", "rev": 1,
               "value_json": '{"choice": "Go to my grid"}', "value_source": "person", "written_by": "person", "written_via": "web", "alts_json": "[]"}},
    )  # fmt: skip
    assert header_of_door(mon)["setup"]["next_session"] == "first-day"  # twin: the answer ends the loop


def test_the_setup_is_complete_once_its_day_is_set(store, mon):
    from datetime import date

    assert header_of_door(mon)["setup"]["complete"] is False  # the twin
    set_setting(store, "setup_complete_on", date(2026, 12, 1))
    assert header_of_door(mon)["setup"]["complete"] is True


# ---------------------------------------------------------------- the patch: the exact difference
def test_set_low_capacity_patch_header_is_the_exact_difference_and_so_is_its_reversal(lowcap):
    s, c = lowcap
    before = header_of_door(c)
    nodes0 = nodes_by_id(day_json(c))
    assert before["low_capacity_suggested"] is True and before["low_capacity"]["active"] is False
    on_body = good(set_low(c))
    after = header_of_door(c)
    header_diff_ok(before, on_body, after)
    assert set(on_body["patch"]["header"]) == {"low_capacity", "low_capacity_suggested"}
    assert on_body["patch"]["header"]["low_capacity"]["active"] is True
    assert on_body["patch"]["header"]["low_capacity_suggested"] is False
    after_nodes = nodes_by_id(day_json(c))
    moved = sorted(i for i, n in after_nodes.items() if n != nodes0[i])
    assert (
        moved and sorted(n["node_id"] for n in on_body["patch"]["nodes"]) == moved
    )  # the nodes of the patch are the exact difference
    undone = good(reverse_by_person(c, on_body["undo"]["event_id"]))
    header_diff_ok(after, undone, header_of_door(c))
    assert set(undone["patch"]["header"]) == {"low_capacity", "low_capacity_suggested"}
    assert header_of_door(c) == before


def test_set_low_capacity_with_an_empty_list_patches_the_banner_and_nothing_scheduled(tmp_path, client):
    s = fresh(tmp_path, worst=())
    c = on(client, s, CLOCK_MON)
    before = header_of_door(c)
    body = good(set_low(c))
    header_diff_ok(before, body, header_of_door(c))
    # An empty low-capacity day leaves nothing suggested, so the strip's first line (first_today) changes with it.
    assert set(body["patch"]["header"]) - {"morning_strip"} == {"low_capacity", "nothing_scheduled"}
    strip = body["patch"]["header"].get("morning_strip")
    assert strip is None or strip["first_today"] is None, strip
    s.close()


def test_a_done_yesterday_puts_the_morning_strip_into_the_patch(client, store, mon):
    good(
        person_done(on(client, store, CLOCK_SAT), "h-o2")
    )  # two days ago was not quiet: the suggestion is already false
    before = header_of_door(mon)
    assert before["low_capacity_suggested"] is False and "h-w1" in ids_of(before["morning_strip"]["yesterday_open"])
    body = good(done_yesterday(mon, "h-w1"))
    header_diff_ok(before, body, header_of_door(mon))
    assert set(body["patch"]["header"]) == {"morning_strip"}
    assert "h-w1" not in ids_of(body["patch"]["header"]["morning_strip"]["yesterday_open"])
    assert "h-w1" in {n["node_id"] for n in body["patch"]["nodes"]}  # its square lost the action


def test_a_done_yesterday_that_ends_the_quiet_run_also_patches_the_suggestion(mon):
    before = header_of_door(mon)
    assert before["low_capacity_suggested"] is True
    body = good(done_yesterday(mon, "h-w1"))
    header_diff_ok(before, body, header_of_door(mon))
    assert set(body["patch"]["header"]) == {"morning_strip", "low_capacity_suggested"}
    assert body["patch"]["header"]["low_capacity_suggested"] is False


def test_a_done_that_changes_only_what_mattered_has_exactly_that_field_in_its_header_patch(mon):
    before = header_of_door(mon)
    body = good(person_done(mon, "h-o1"))
    assert body["patch"]["nodes"], "the square moved, so this check could not have been empty by a no-op"
    assert body["patch"]["header"] == {
        "what_mattered_done": True
    }  # h-o1 matters: the day's first Done that matters is the one change (step 7e)
    assert header_of_door(mon) == {**before, "what_mattered_done": True}  # so the patch is the exact difference


def test_an_agents_done_patches_only_the_waiting_count(mon):
    before = header_of_door(mon)
    body = good(agent_done(mon, "h-o1"))
    header_diff_ok(before, body, header_of_door(mon))
    assert body["patch"]["header"] == {"agent_work_waiting": 1}


def test_marking_the_ai_list_seen_patches_only_that_list(store, mon):
    e = ai_done(store, "h-o2", NOW_MON)["events"][0]
    before = header_of_door(mon)
    assert [x["event_id"] for x in before["marked_through_ai"]] == [e["id"]]
    body = good(mark_seen(mon, e["seq"]))
    header_diff_ok(before, body, header_of_door(mon))
    assert body["patch"]["header"] == {"marked_through_ai": []}
