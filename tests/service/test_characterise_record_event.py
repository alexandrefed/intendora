"""Brief 6, tester first: `intendora.ops.record.record_event` (complexity 28 before the split), characterised at its entry point.

Each case builds a store of the day grid (`support_record_and_patch.open_loaded`, Monday 2026-12-07 10:00 in Paris), makes the calls that set the case up, and then calls
`record_event(store, body, actor=, via=, now=)` once; the answer (the returned write result, or the refusal's code, rule and path) and the number of events written are
compared with the answer RECORDED from the code before the split (`EXPECTED`, written by `characterise_record.py`, never typed). The refusals come first and each has a
success beside it, so a function that refuses everything, or allows everything, fails. The split may not change one answer.
"""

import pytest
from support_characterise import answer_of, normalise, rules_answered, rules_in, unreached
from support_record_and_patch import NOW_MON, NOW_TUE, counts, open_loaded

from conftest import mod

KEY = iter(range(1, 10_000))
WEB = {"actor": "person", "via": "web"}
CLI = {"actor": "person", "via": "cli"}
AGENT = {"actor": "agent:replay", "via": "cli"}
UNREACHED = {}  # rule -> why no case can reach it


def ask(store, body, who=WEB, now=NOW_MON, key=True, **more):
    """One call of the entry point; `key=True` adds a new idempotency key."""
    body = dict(body)
    centre = body.pop("centre", None)
    body = {**body, **({"idempotency_key": f"c-{next(KEY):05d}"} if key is True else {})}
    return mod("ops.record").record_event(store, body, now=now, centre=centre, **who, **more)


def done(store, node, who=WEB, now=NOW_MON, **more):
    return ask(store, {"kind": "done", "node_id": node, **more}, who, now)


def answer(store, call):
    """The answer of the last call and how many events it wrote."""
    before, _ = counts(store)
    got = answer_of(call)
    got["events_written"] = counts(store)[0] - before
    return got


def make(tmp_path):
    return open_loaded(tmp_path / "s")


CASES = {}


def case(fn):
    CASES[fn.__name__] = fn
    return fn


# ---------------------------------------------------------------- refusals of the shape, each followed by the success it is the shape of
@case
def refused_who_or_when_in_the_body(store):
    return answer(store, lambda: ask(store, {"kind": "done", "node_id": "h-daily", "actor": "agent:x"}))


@case
def refused_unknown_field(store):
    return answer(store, lambda: ask(store, {"kind": "done", "node_id": "h-daily", "colour": "red"}))


@case
def refused_no_key(store):
    return answer(store, lambda: ask(store, {"kind": "done", "node_id": "h-daily"}, key=False))


@case
def refused_blank_key(store):
    return answer(store, lambda: ask(store, {"kind": "done", "node_id": "h-daily", "idempotency_key": "  "}, key=False))


@case
def refused_done_yesterday_is_not_true_or_false(store):
    return answer(store, lambda: done(store, "h-daily", done_yesterday="yes"))


@case
def refused_kind_missing(store):
    return answer(store, lambda: ask(store, {"node_id": "h-daily"}))


@case
def refused_kind_unknown(store):
    return answer(store, lambda: ask(store, {"kind": "forgot", "node_id": "h-daily"}))


@case
def refused_node_id_missing(store):
    return answer(store, lambda: ask(store, {"kind": "done"}))


@case
def refused_note_is_not_text(store):
    return answer(store, lambda: done(store, "h-daily", note=5))


@case
def refused_evidence_is_not_text(store):
    return answer(store, lambda: done(store, "h-daily", evidence=["a"]))


@case
def refused_time_slot_is_not_text(store):
    return answer(store, lambda: done(store, "h-slots", time_slot=3))


@case
def refused_time_slot_with_planned_today(store):
    return answer(
        store,
        lambda: ask(store, {"kind": "planned_today", "node_id": "h-weekdays", "time_slot": "Morning"}, now=NOW_MON),
    )


@case
def refused_time_slot_with_extra(store):
    return answer(store, lambda: ask(store, {"kind": "extra", "node_id": "h-slots", "time_slot": "Morning"}))


@case
def refused_done_yesterday_for_a_skip(store):
    return answer(
        store, lambda: ask(store, {"kind": "skipped", "node_id": "h-daily", "time_slot": None, "done_yesterday": True})
    )


@case
def refused_done_yesterday_through_an_ai(store):
    return answer(
        store, lambda: done(store, "h-daily", who={"actor": "agent:replay", "via": "ai:replay"}, done_yesterday=True)
    )


@case
def refused_no_such_node(store):
    return answer(store, lambda: done(store, "h-nowhere"))


@case
def refused_a_goal_takes_no_event(store):
    return answer(store, lambda: done(store, "g-a"))


@case
def refused_archived_node(store):
    store.query("MATCH (n:Node {id:'h-daily'}) SET n.archived_at = '2026-12-01T00:00:00+00:00'")
    return answer(store, lambda: done(store, "h-daily"))


@case
def refused_parked_node(store):
    return answer(store, lambda: done(store, "h-parked"))


@case
def refused_node_waiting_for_its_turn(store):
    store.query("MATCH (:Node {id:'s-wait-nopos'})-[r:SUPPORTS]->(:Node) SET r.waiting = true")
    return answer(store, lambda: done(store, "s-wait-nopos"))


@case
def refused_a_quest_takes_its_steps_in_order(store):
    return answer(store, lambda: done(store, "s-trip2"))


@case
def refused_a_habit_skip_names_no_slot(store):
    return answer(store, lambda: ask(store, {"kind": "skipped", "node_id": "h-daily"}))


@case
def refused_slot_not_scheduled_today(store):
    return answer(store, lambda: done(store, "h-slots", time_slot="Night"))


@case
def refused_done_yesterday_when_nothing_was_due(store):
    return answer(store, lambda: done(store, "h-weekdays", done_yesterday=True))


@case
def refused_already_planned_today(store):
    return answer(store, lambda: ask(store, {"kind": "planned_today", "node_id": "h-daily"}))


@case
def refused_resting_square_takes_no_done(store):
    return answer(store, lambda: done(store, "h-weekdays", now=NOW_TUE))


@case
def refused_a_resting_habits_slot_is_not_scheduled_today(store):
    return answer(
        store, lambda: ask(store, {"kind": "skipped", "node_id": "h-weekdays", "time_slot": "Morning"}, now=NOW_TUE)
    )


@case
def refused_a_step_is_done_once(store):
    done(store, "s-placed")
    return answer(store, lambda: done(store, "s-placed"))


@case
def refused_a_quest_with_every_step_resolved(store):
    for _ in range(3):
        done(store, "q-trip")
    return answer(store, lambda: done(store, "q-trip"))


@case
def refused_an_agents_done_waits_for_acknowledgement(store):
    done(store, "s-placed", who=AGENT)
    return answer(store, lambda: done(store, "s-placed", who=WEB))


@case
def refused_a_quests_agent_done_waits_for_acknowledgement(store):
    done(store, "q-trip", who=AGENT)
    return answer(store, lambda: done(store, "q-trip", who=WEB))


@case
def refused_the_same_key_for_another_command(store):
    ask(store, {"kind": "done", "node_id": "h-daily", "idempotency_key": "same"}, key=False)
    return answer(
        store, lambda: ask(store, {"kind": "done", "node_id": "h-weekdays", "idempotency_key": "same"}, key=False)
    )


@case
def refused_a_centre_that_does_not_exist(store):
    return answer(store, lambda: done(store, "h-daily", centre="g-nowhere"))


@case
def refused_a_centre_that_is_a_habit(store):
    return answer(store, lambda: done(store, "h-daily", centre="h-daily"))


# ---------------------------------------------------------------- successes, one per branch
@case
def done_a_habit_by_the_person_in_the_app(store):
    return answer(store, lambda: done(store, "h-daily"))


@case
def done_a_habit_by_the_person_on_the_command_line(store):
    return answer(store, lambda: done(store, "h-daily", who=CLI))


@case
def done_a_habit_by_an_agent(store):
    return answer(store, lambda: done(store, "h-daily", who=AGENT))


@case
def done_a_habit_with_a_note_and_evidence(store):
    return answer(store, lambda: done(store, "h-daily", note="Read twenty pages.", evidence="photo-1"))


@case
def done_a_time_slot(store):
    return answer(store, lambda: done(store, "h-slots", time_slot="Morning"))


@case
def skipped_a_time_slot(store):
    return answer(store, lambda: ask(store, {"kind": "skipped", "node_id": "h-slots", "time_slot": "Evening"}))


@case
def done_a_step_that_stands_alone(store):
    return answer(store, lambda: done(store, "s-placed"))


@case
def done_a_quest_lands_on_its_next_step(store):
    return answer(store, lambda: done(store, "q-trip"))


@case
def done_the_second_quest_step_after_the_first(store):
    done(store, "s-trip1")
    return answer(store, lambda: done(store, "s-trip2"))


@case
def done_the_first_step_of_a_quest_by_name(store):
    return answer(store, lambda: done(store, "s-trip1"))


@case
def skipped_a_quest_lands_on_its_next_step(store):
    return answer(store, lambda: ask(store, {"kind": "skipped", "node_id": "q-trip"}))


@case
def planned_today_a_resting_habit(store):
    return answer(store, lambda: ask(store, {"kind": "planned_today", "node_id": "h-weekdays"}, now=NOW_TUE))


@case
def refused_planned_today_for_a_quest_step_already_due(store):
    return answer(store, lambda: ask(store, {"kind": "planned_today", "node_id": "s-trip1"}))


@case
def extra_on_a_resting_habit(store):
    return answer(store, lambda: ask(store, {"kind": "extra", "node_id": "h-weekdays"}, now=NOW_TUE))


@case
def extra_on_a_habit_due_today(store):
    return answer(store, lambda: ask(store, {"kind": "extra", "node_id": "h-daily"}))


@case
def extra_on_a_quest_step_by_name(store):
    return answer(store, lambda: ask(store, {"kind": "extra", "node_id": "s-trip2"}))


@case
def done_yesterday_by_the_person_in_the_app(store):
    return answer(store, lambda: done(store, "h-daily", done_yesterday=True))


@case
def done_yesterday_on_the_command_line(store):
    return answer(store, lambda: done(store, "h-daily", who=CLI, done_yesterday=True))


@case
def done_yesterday_on_a_quest(store):
    return answer(store, lambda: done(store, "q-trip", done_yesterday=True))


@case
def done_in_a_named_centre(store):
    return answer(store, lambda: done(store, "h-daily", centre="g-a"))


@case
def done_again_with_the_same_key_replays(store):
    ask(store, {"kind": "done", "node_id": "h-daily", "idempotency_key": "again"}, key=False)
    return answer(
        store, lambda: ask(store, {"kind": "done", "node_id": "h-daily", "idempotency_key": "again"}, key=False)
    )


@case
def done_a_habit_twice_with_two_keys(store):
    done(store, "h-count2", who=CLI)
    return answer(
        store, lambda: done(store, "h-count2", who=CLI)
    )  # on the command line: the reward line the app picks is not fixed


def run(name, tmp_path):
    store = make(tmp_path)
    try:
        return normalise(CASES[name](store))
    finally:
        store.close()


def record_all():
    import pathlib
    import tempfile

    out = {}
    for name in CASES:
        with tempfile.TemporaryDirectory() as d:
            out[name] = run(name, pathlib.Path(d))
    return out


def rules_of_the_function():
    return rules_in(mod("ops.record").record_event)


# BEGIN RECORDED
EXPECTED = {
    "refused_who_or_when_in_the_body": {
        "refused": {"code": "invalid", "rule": "the_caller_never_sets_who_or_when", "path": "actor"},
        "events_written": 0,
    },
    "refused_unknown_field": {
        "refused": {"code": "invalid", "rule": "an_unknown_field_is_refused", "path": "colour"},
        "events_written": 0,
    },
    "refused_no_key": {
        "refused": {"code": "invalid", "rule": "a_command_needs_an_idempotency_key", "path": "idempotency_key"},
        "events_written": 0,
    },
    "refused_blank_key": {
        "refused": {"code": "invalid", "rule": "a_command_needs_an_idempotency_key", "path": "idempotency_key"},
        "events_written": 0,
    },
    "refused_done_yesterday_is_not_true_or_false": {
        "refused": {"code": "invalid", "rule": "done_yesterday_is_true_or_false", "path": "done_yesterday"},
        "events_written": 0,
    },
    "refused_kind_missing": {
        "refused": {"code": "invalid", "rule": "a_kind_is_done_skipped_planned_today_or_extra", "path": "kind"},
        "events_written": 0,
    },
    "refused_kind_unknown": {
        "refused": {"code": "invalid", "rule": "a_kind_is_done_skipped_planned_today_or_extra", "path": "kind"},
        "events_written": 0,
    },
    "refused_node_id_missing": {
        "refused": {"code": "invalid", "rule": "node_id_is_needed", "path": "node_id"},
        "events_written": 0,
    },
    "refused_note_is_not_text": {
        "refused": {"code": "invalid", "rule": "note_is_text", "path": "note"},
        "events_written": 0,
    },
    "refused_evidence_is_not_text": {
        "refused": {"code": "invalid", "rule": "evidence_is_text", "path": "evidence"},
        "events_written": 0,
    },
    "refused_time_slot_is_not_text": {
        "refused": {"code": "invalid", "rule": "time_slot_is_text", "path": "time_slot"},
        "events_written": 0,
    },
    "refused_time_slot_with_planned_today": {
        "refused": {"code": "invalid", "rule": "a_time_slot_goes_with_done_or_skipped", "path": "time_slot"},
        "events_written": 0,
    },
    "refused_time_slot_with_extra": {
        "refused": {"code": "invalid", "rule": "a_time_slot_goes_with_done_or_skipped", "path": "time_slot"},
        "events_written": 0,
    },
    "refused_done_yesterday_for_a_skip": {
        "refused": {"code": "invalid", "rule": "done_yesterday_is_only_for_done", "path": "kind"},
        "events_written": 0,
    },
    "refused_done_yesterday_through_an_ai": {
        "refused": {
            "code": "refused",
            "rule": "nothing_is_recorded_for_an_earlier_day_through_an_ai",
            "path": "done_yesterday",
        },
        "events_written": 0,
    },
    "refused_no_such_node": {
        "refused": {"code": "not_found", "rule": "no_such_node", "path": "node_id"},
        "events_written": 0,
    },
    "refused_a_goal_takes_no_event": {
        "refused": {"code": "invalid", "rule": "events_are_for_quests_steps_and_habits", "path": "node_id"},
        "events_written": 0,
    },
    "refused_archived_node": {
        "refused": {"code": "refused", "rule": "a_parked_or_archived_node_takes_no_events", "path": "node_id"},
        "events_written": 0,
    },
    "refused_parked_node": {
        "refused": {"code": "refused", "rule": "a_parked_or_archived_node_takes_no_events", "path": "node_id"},
        "events_written": 0,
    },
    "refused_node_waiting_for_its_turn": {
        "refused": {"code": "refused", "rule": "a_node_waiting_for_its_turn_takes_no_events", "path": "node_id"},
        "events_written": 0,
    },
    "refused_a_quest_takes_its_steps_in_order": {
        "refused": {"code": "refused", "rule": "a_quest_takes_its_steps_in_order", "path": "node_id"},
        "events_written": 0,
    },
    "refused_a_habit_skip_names_no_slot": {
        "refused": {"code": "invalid", "rule": "a_habit_skips_a_time_slot", "path": "time_slot"},
        "events_written": 0,
    },
    "refused_slot_not_scheduled_today": {
        "refused": {"code": "refused", "rule": "that_time_slot_is_not_scheduled_today", "path": "time_slot"},
        "events_written": 0,
    },
    "refused_done_yesterday_when_nothing_was_due": {
        "refused": {"code": "refused", "rule": "done_yesterday_needs_a_target_yesterday", "path": "node_id"},
        "events_written": 0,
    },
    "refused_already_planned_today": {
        "refused": {"code": "refused", "rule": "it_is_already_planned_today", "path": "kind"},
        "events_written": 0,
    },
    "refused_resting_square_takes_no_done": {
        "refused": {"code": "refused", "rule": "a_resting_square_needs_plan_for_today_or_do_it_anyway", "path": "kind"},
        "events_written": 0,
    },
    "refused_a_resting_habits_slot_is_not_scheduled_today": {
        "refused": {"code": "refused", "rule": "that_time_slot_is_not_scheduled_today", "path": "time_slot"},
        "events_written": 0,
    },
    "refused_a_step_is_done_once": {
        "refused": {"code": "refused", "rule": "a_step_is_done_once", "path": "node_id"},
        "events_written": 0,
    },
    "refused_a_quest_with_every_step_resolved": {
        "refused": {"code": "refused", "rule": "a_quest_has_no_step_left", "path": "node_id"},
        "events_written": 0,
    },
    "refused_an_agents_done_waits_for_acknowledgement": {
        "refused": {
            "code": "refused",
            "rule": "this_step_already_has_work_waiting_for_acknowledgement",
            "path": "node_id",
        },
        "events_written": 0,
    },
    "refused_a_quests_agent_done_waits_for_acknowledgement": {
        "refused": {
            "code": "refused",
            "rule": "this_step_already_has_work_waiting_for_acknowledgement",
            "path": "node_id",
        },
        "events_written": 0,
    },
    "refused_the_same_key_for_another_command": {
        "refused": {"code": "refused", "rule": "this_key_was_used_for_another_command", "path": "idempotency_key"},
        "events_written": 0,
    },
    "refused_a_centre_that_does_not_exist": {
        "refused": {"code": "not_found", "rule": "no_such_node", "path": "centre"},
        "events_written": 0,
    },
    "refused_a_centre_that_is_a_habit": {
        "refused": {"code": "invalid", "rule": "a_grid_is_centred_on_a_goal_or_milestone", "path": "centre"},
        "events_written": 0,
    },
    "done_a_habit_by_the_person_in_the_app": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "event_id": "<id1>",
                "node_id": "h-daily",
                "reward": {
                    "line": "The first one. Everything on this grid started as a sentence you wrote.",
                    "line_id": "spec_first_done",
                    "milestone": None,
                    "day_line": None,
                },
            },
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-daily",
                        "type": "habit",
                        "state": "active",
                        "title": "h-daily",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "i",
                        "target": 1,
                        "done_today": 1,
                        "level": 1.0,
                        "badge": "1/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "undo", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": "<id1>",
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "h-daily, Habit, 1 of 1 today",
                        "day_order": 3,
                    }
                ],
                "cells": [],
                "header": {"what_mattered_done": True},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "done_a_habit_by_the_person_on_the_command_line": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "h-daily"},
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-daily",
                        "type": "habit",
                        "state": "active",
                        "title": "h-daily",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "i",
                        "target": 1,
                        "done_today": 1,
                        "level": 1.0,
                        "badge": "1/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "undo", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": "<id1>",
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "h-daily, Habit, 1 of 1 today",
                        "day_order": 3,
                    }
                ],
                "cells": [],
                "header": {},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "done_a_habit_by_an_agent": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "h-daily"},
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-daily",
                        "type": "habit",
                        "state": "active",
                        "title": "h-daily",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "i",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": True,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["acknowledge", "done", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": "<id1>",
                        "seq": 49,
                        "label": "h-daily, Habit, 0 of 1 today",
                        "day_order": 3,
                    }
                ],
                "cells": [],
                "header": {"agent_work_waiting": 1},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "done_a_habit_with_a_note_and_evidence": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "event_id": "<id1>",
                "node_id": "h-daily",
                "reward": {
                    "line": "The first one. Everything on this grid started as a sentence you wrote.",
                    "line_id": "spec_first_done",
                    "milestone": None,
                    "day_line": None,
                },
            },
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-daily",
                        "type": "habit",
                        "state": "active",
                        "title": "h-daily",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "i",
                        "target": 1,
                        "done_today": 1,
                        "level": 1.0,
                        "badge": "1/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "undo", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": "<id1>",
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "h-daily, Habit, 1 of 1 today",
                        "day_order": 3,
                    }
                ],
                "cells": [],
                "header": {"what_mattered_done": True},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "done_a_time_slot": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "event_id": "<id1>",
                "node_id": "h-slots",
                "reward": {
                    "line": "The first one. Everything on this grid started as a sentence you wrote.",
                    "line_id": "spec_first_done",
                    "milestone": None,
                    "day_line": "That was what mattered today. The rest is extra.",
                },
            },
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-slots",
                        "type": "habit",
                        "state": "active",
                        "title": "Read",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "iu",
                        "target": 2,
                        "done_today": 1,
                        "level": 0.5,
                        "badge": "1/2",
                        "time_slots": [{"name": "Morning", "status": "done"}, {"name": "Evening", "status": "pending"}],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": "One minute.",
                        "suggested_next": True,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "undo", "skip_time_slot", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": "<id1>",
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "Read, Habit, 1 of 2 today, Morning done, Evening pending",
                        "day_order": 1,
                    }
                ],
                "cells": [],
                "header": {"what_mattered_done": True},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "skipped_a_time_slot": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "h-slots"},
            "events": [{"id": "<id1>", "seq": 49, "kind": "skipped"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-slots",
                        "type": "habit",
                        "state": "active",
                        "title": "Read",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "iu",
                        "target": 2,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/2",
                        "time_slots": [
                            {"name": "Morning", "status": "pending"},
                            {"name": "Evening", "status": "skipped"},
                        ],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": "One minute.",
                        "suggested_next": True,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "skip_time_slot", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "Read, Habit, 0 of 2 today, Morning pending, Evening skipped",
                        "day_order": 1,
                    }
                ],
                "cells": [],
                "header": {},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "done_a_step_that_stands_alone": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "event_id": "<id1>",
                "node_id": "s-placed",
                "reward": {
                    "line": "The first one. Everything on this grid started as a sentence you wrote.",
                    "line_id": "spec_first_done",
                    "milestone": None,
                    "day_line": None,
                },
            },
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "s-placed",
                        "type": "step",
                        "state": "active",
                        "title": "s-placed",
                        "owner": "person",
                        "icon": "check",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 1,
                        "level": 1.0,
                        "badge": "1/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["undo", "details", "why", "history"],
                        "undo_event_id": "<id1>",
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "s-placed, Step, 1 of 1 today",
                        "day_order": 9,
                    }
                ],
                "cells": [],
                "header": {"what_mattered_done": True},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "done_a_quest_lands_on_its_next_step": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "event_id": "<id1>",
                "node_id": "s-trip1",
                "reward": {
                    "line": "The first one. Everything on this grid started as a sentence you wrote.",
                    "line_id": "spec_first_done",
                    "milestone": None,
                    "day_line": None,
                },
            },
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "q-trip",
                        "type": "quest",
                        "state": "active",
                        "title": "q-trip",
                        "owner": "person",
                        "icon": "list-numbers",
                        "image": None,
                        "priority": "u",
                        "target": 1,
                        "done_today": 1,
                        "level": 1.0,
                        "badge": "1/1",
                        "time_slots": [],
                        "next_step": {"node_id": "s-trip2", "title": "Trip step 2"},
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "undo", "mark_delivered", "details", "why", "history"],
                        "undo_event_id": "<id1>",
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "q-trip, Quest, 1 of 1 today",
                        "day_order": 4,
                    }
                ],
                "cells": [],
                "header": {"what_mattered_done": True},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "done_the_second_quest_step_after_the_first": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "s-trip2"},
            "events": [{"id": "<id1>", "seq": 50, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 49,
                "nodes": [
                    {
                        "node_id": "q-trip",
                        "type": "quest",
                        "state": "active",
                        "title": "q-trip",
                        "owner": "person",
                        "icon": "list-numbers",
                        "image": None,
                        "priority": "u",
                        "target": 1,
                        "done_today": 2,
                        "level": 1.0,
                        "badge": "1+",
                        "time_slots": [],
                        "next_step": {"node_id": "s-trip3", "title": "Trip step 3"},
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "undo", "mark_delivered", "details", "why", "history"],
                        "undo_event_id": "<id1>",
                        "ack_event_id": None,
                        "seq": 50,
                        "label": "q-trip, Quest, 1 of 1 today",
                        "day_order": 4,
                    }
                ],
                "cells": [],
                "header": {},
            },
            "seq": 50,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "done_the_first_step_of_a_quest_by_name": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "event_id": "<id1>",
                "node_id": "s-trip1",
                "reward": {
                    "line": "The first one. Everything on this grid started as a sentence you wrote.",
                    "line_id": "spec_first_done",
                    "milestone": None,
                    "day_line": None,
                },
            },
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "q-trip",
                        "type": "quest",
                        "state": "active",
                        "title": "q-trip",
                        "owner": "person",
                        "icon": "list-numbers",
                        "image": None,
                        "priority": "u",
                        "target": 1,
                        "done_today": 1,
                        "level": 1.0,
                        "badge": "1/1",
                        "time_slots": [],
                        "next_step": {"node_id": "s-trip2", "title": "Trip step 2"},
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "undo", "mark_delivered", "details", "why", "history"],
                        "undo_event_id": "<id1>",
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "q-trip, Quest, 1 of 1 today",
                        "day_order": 4,
                    }
                ],
                "cells": [],
                "header": {"what_mattered_done": True},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "skipped_a_quest_lands_on_its_next_step": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "s-trip1"},
            "events": [{"id": "<id1>", "seq": 49, "kind": "skipped"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "q-trip",
                        "type": "quest",
                        "state": "active",
                        "title": "q-trip",
                        "owner": "person",
                        "icon": "list-numbers",
                        "image": None,
                        "priority": "u",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": {"node_id": "s-trip2", "title": "Trip step 2"},
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "mark_delivered", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "q-trip, Quest, 0 of 1 today",
                        "day_order": 4,
                    }
                ],
                "cells": [],
                "header": {},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "planned_today_a_resting_habit": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "h-weekdays"},
            "events": [{"id": "<id1>", "seq": 49, "kind": "planned_today"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-b-only",
                        "type": "habit",
                        "state": "active",
                        "title": "h-b-only",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 0,
                        "label": "h-b-only, Habit, 0 of 1 today",
                        "day_order": 7,
                    },
                    {
                        "node_id": "h-weekdays",
                        "type": "habit",
                        "state": "active",
                        "title": "h-weekdays",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "h-weekdays, Habit, 0 of 1 today",
                        "day_order": 6,
                    },
                    {
                        "node_id": "s-placed",
                        "type": "step",
                        "state": "active",
                        "title": "s-placed",
                        "owner": "person",
                        "icon": "check",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "skip", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 0,
                        "label": "s-placed, Step, 0 of 1 today",
                        "day_order": 8,
                    },
                ],
                "cells": [],
                "header": {},
            },
            "seq": 49,
            "day": "2026-12-08",
        },
        "events_written": 1,
    },
    "refused_planned_today_for_a_quest_step_already_due": {
        "refused": {"code": "refused", "rule": "it_is_already_planned_today", "path": "kind"},
        "events_written": 0,
    },
    "extra_on_a_resting_habit": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "h-weekdays"},
            "events": [{"id": "<id1>", "seq": 49, "kind": "extra"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-weekdays",
                        "type": "habit",
                        "state": "resting",
                        "title": "h-weekdays",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done_yesterday", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "h-weekdays, Habit",
                        "rest_days": "Monday, Wednesday and Friday",
                    }
                ],
                "cells": [],
                "header": {},
            },
            "seq": 49,
            "day": "2026-12-08",
        },
        "events_written": 1,
    },
    "extra_on_a_habit_due_today": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "h-daily"},
            "events": [{"id": "<id1>", "seq": 49, "kind": "extra"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-daily",
                        "type": "habit",
                        "state": "active",
                        "title": "h-daily",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "i",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "h-daily, Habit, 0 of 1 today",
                        "day_order": 3,
                    }
                ],
                "cells": [],
                "header": {},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "extra_on_a_quest_step_by_name": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "q-trip"},
            "events": [{"id": "<id1>", "seq": 49, "kind": "extra"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "q-trip",
                        "type": "quest",
                        "state": "active",
                        "title": "q-trip",
                        "owner": "person",
                        "icon": "list-numbers",
                        "image": None,
                        "priority": "u",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": {"node_id": "s-trip1", "title": "Trip step 1"},
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "mark_delivered", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "q-trip, Quest, 0 of 1 today",
                        "day_order": 4,
                    }
                ],
                "cells": [],
                "header": {},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "done_yesterday_by_the_person_in_the_app": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "h-daily"},
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-daily",
                        "type": "habit",
                        "state": "active",
                        "title": "h-daily",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "i",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 0,
                        "label": "h-daily, Habit, 0 of 1 today",
                        "day_order": 3,
                    }
                ],
                "cells": [],
                "header": {
                    "morning_strip": {
                        "yesterday_open": [
                            {"node_id": "h-b-only", "title": "h-b-only"},
                            {"node_id": "h-both", "title": "h-both"},
                            {"node_id": "h-count2", "title": "h-count2"},
                            {"node_id": "h-slots", "title": "Read"},
                        ],
                        "morning_sentence": None,
                        "grid_time_and_place": None,
                        "first_today": {"node_id": "h-slots", "title": "Read", "minimum": "One minute."},
                    }
                },
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "done_yesterday_on_the_command_line": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "h-daily"},
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-daily",
                        "type": "habit",
                        "state": "active",
                        "title": "h-daily",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "i",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 0,
                        "label": "h-daily, Habit, 0 of 1 today",
                        "day_order": 3,
                    }
                ],
                "cells": [],
                "header": {
                    "morning_strip": {
                        "yesterday_open": [
                            {"node_id": "h-b-only", "title": "h-b-only"},
                            {"node_id": "h-both", "title": "h-both"},
                            {"node_id": "h-count2", "title": "h-count2"},
                            {"node_id": "h-slots", "title": "Read"},
                        ],
                        "morning_sentence": None,
                        "grid_time_and_place": None,
                        "first_today": {"node_id": "h-slots", "title": "Read", "minimum": "One minute."},
                    }
                },
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "done_yesterday_on_a_quest": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "s-trip1"},
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "q-trip",
                        "type": "quest",
                        "state": "active",
                        "title": "q-trip",
                        "owner": "person",
                        "icon": "list-numbers",
                        "image": None,
                        "priority": "u",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": {"node_id": "s-trip2", "title": "Trip step 2"},
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "mark_delivered", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 0,
                        "label": "q-trip, Quest, 0 of 1 today",
                        "day_order": 4,
                    }
                ],
                "cells": [],
                "header": {},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "done_in_a_named_centre": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "event_id": "<id1>",
                "node_id": "h-daily",
                "reward": {
                    "line": "The first one. Everything on this grid started as a sentence you wrote.",
                    "line_id": "spec_first_done",
                    "milestone": None,
                    "day_line": None,
                },
            },
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-daily",
                        "type": "habit",
                        "state": "active",
                        "title": "h-daily",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "i",
                        "target": 1,
                        "done_today": 1,
                        "level": 1.0,
                        "badge": "1/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "undo", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": "<id1>",
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "h-daily, Habit, 1 of 1 today",
                        "day_order": 3,
                    }
                ],
                "cells": [],
                "header": {"what_mattered_done": True},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
    "done_again_with_the_same_key_replays": {
        "returned": {
            "ok": True,
            "result": {"replayed": True},
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {"base_seq": 49, "nodes": [], "cells": [], "header": {}},
            "seq": 49,
            "day": "2026-12-07",
        },
        "events_written": 0,
    },
    "done_a_habit_twice_with_two_keys": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "h-count2"},
            "events": [{"id": "<id1>", "seq": 50, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 49,
                "nodes": [
                    {
                        "node_id": "h-count2",
                        "type": "habit",
                        "state": "active",
                        "title": "h-count2",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "i",
                        "target": 2,
                        "done_today": 2,
                        "level": 1.0,
                        "badge": "2/2",
                        "time_slots": [
                            {"name": "Morning", "status": "pending"},
                            {"name": "Evening", "status": "pending"},
                        ],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "undo", "skip_time_slot", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": "<id1>",
                        "ack_event_id": None,
                        "seq": 50,
                        "label": "h-count2, Habit, 2 of 2 today, Morning pending, Evening pending",
                        "day_order": 2,
                    }
                ],
                "cells": [],
                "header": {},
            },
            "seq": 50,
            "day": "2026-12-07",
        },
        "events_written": 1,
    },
}

RULES = [
    "a_command_needs_an_idempotency_key",
    "a_habit_skips_a_time_slot",
    "a_kind_is_done_skipped_planned_today_or_extra",
    "a_node_waiting_for_its_turn_takes_no_events",
    "a_parked_or_archived_node_takes_no_events",
    "a_quest_has_no_step_left",
    "a_quest_takes_its_steps_in_order",
    "a_resting_square_needs_plan_for_today_or_do_it_anyway",
    "a_step_is_done_once",
    "a_time_slot_goes_with_done_or_skipped",
    "an_unknown_field_is_refused",
    "done_yesterday_is_only_for_done",
    "done_yesterday_is_true_or_false",
    "done_yesterday_needs_a_target_yesterday",
    "events_are_for_quests_steps_and_habits",
    "it_is_already_planned_today",
    "no_such_node",
    "nothing_is_recorded_for_an_earlier_day_through_an_ai",
    "that_time_slot_is_not_scheduled_today",
    "the_caller_never_sets_who_or_when",
    "this_step_already_has_work_waiting_for_acknowledgement",
    "{name}_is_needed",
    "{name}_is_text",
]
# END RECORDED


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_answer_is_the_one_recorded(name, tmp_path):
    assert name in EXPECTED, "record the answers: uv run python tests/service/characterise_record.py record_event"
    assert run(name, tmp_path) == EXPECTED[name]


def test_every_case_is_recorded_and_no_other():
    assert set(EXPECTED) == set(CASES)


def test_the_cases_hold_both_refusals_and_successes():
    refused = [n for n, a in EXPECTED.items() if "refused" in a]
    returned = [n for n, a in EXPECTED.items() if "returned" in a]
    assert len(refused) >= 25 and len(returned) >= 15
    assert all(EXPECTED[n]["events_written"] == 0 for n in refused), "a refusal writes nothing"
    assert all(EXPECTED[n]["events_written"] >= 1 for n in returned if not n.endswith("replays"))


def test_every_refusal_the_function_can_name_is_reached_by_a_case():
    assert RULES, "record the answers first"
    assert unreached(RULES, rules_answered(EXPECTED), UNREACHED) == set()
