"""Step 10e1: any change can be reversed by restoring what it replaced, and any earlier day can be rebuilt (Story 9.5; architecture 8.4 and 7.6). Written by the tester; the builder never edits tests/.

Spec lines this file reads (each reading is "derived" where the spec leaves a gap):
    8.4  "Every reversal is a new event with REVERSES to the reversed one, in one transaction, through the same validation as the original kind of write."
         `changed` (an edit of a property or a link): "a `changed` event restoring `before_json`, op `reverse_event`; refused if what it changed has changed again since: reverse the later change first.
         A `changed` that created something has no `before_json` and is undone by archiving, not by this". `done` ...: `undone`. `undone`: refused ("Record it again instead."). `reflection`: not reversed.
    9.5  "a `changed` event on a title ... reversed, the old title returns through the same rules as an edit; and if the title was changed again since, the reversal is refused with
         `This was changed again since. Reverse the later change first.`"; "a Goal's title, a Habit's target and a link's reason edited on day 3, when day 1 and day 3 are rebuilt from the events alone, then day 1
         has the old title, target and reason and day 3 the new ones"; "any number of reversals, when the event count is read, then it only ever grows; nothing is deleted".
    7.6  an event has `before_json` and `after_json`; the REVERSES link is the one `append_event` makes (`(new)-[:REVERSES]->(old)`).
So for every kind of change the log holds (a property edit, a link edit, a retired link, a moved position, a placed waiting node, an archived node, a goal made live, the settings, a done), reversing its event:
  * writes a new event with a REVERSES link to it (kind `changed` and op `reverse_event` for a change, `undone` for a done); no earlier event is edited or deleted (every earlier event is identical afterwards);
  * leaves the thing exactly as it was before the change (its stored properties equal a snapshot taken before the change);
  * a second reversal of the same event is refused and writes nothing.
Refused with their rule, nothing written: a change changed again since (HTTP 409, the sentence of 9.5), a change that created something (no `before_json`; the message says to archive), an `undone`, a reflection.
Names the builder implements: `reverse_event` accepts `changed` events; `ops.history.rebuild_day(store, day, *, now=None)` returns the body of `ops.day.read_day` for that day as the log says it stood at the end of that day.
The date answers of step 15d1 are checked when `answer_date_question` is in the app; before that they are skipped (the tests say so).
"""

import copy
import datetime
import json
from zoneinfo import ZoneInfo

import pytest
from support_edit_node_link import conflict, edit, edit_link, link_between, node_props, refused_somehow, version_of
from support_place_move_retire import do, link_by_id, live_link, open_placing
from support_record_and_patch import (
    CLOCK_MON,
    LOADED_AT,
    ORIGIN,
    bad,
    counts,
    day_body,
    good,
    new_key,
    nodes_of,
    open_loaded,
    post,
)

from conftest import mod

AGAIN = "This was changed again since. Reverse the later change first."
TZ = ZoneInfo("Europe/Paris")


def at(day, hour=10):
    return datetime.datetime(2026, 12, day, hour, 0, tzinfo=TZ)


class Clock:
    """The service clock the test moves."""

    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def day(tmp_path):
    s = open_loaded(tmp_path / "day")
    yield s
    s.close()


@pytest.fixture
def placing(tmp_path):
    s = open_placing(tmp_path / "placing")
    yield s
    s.close()


@pytest.fixture
def web(client, day):
    return client(day, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)


@pytest.fixture
def web_placing(client, placing):
    return client(placing, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)


# ---------------------------------------------------------------- what the log holds
def all_events(store):
    rows = store.query("MATCH (e:Event) RETURN properties(e) AS p ORDER BY e.seq")
    return {r["p"]["id"]: r["p"] for r in rows}


def reverses_of(store, new_id):
    return [
        r["o"] for r in store.query("MATCH (:Event {id: $n})-[:REVERSES]->(o:Event) RETURN o.id AS o", {"n": new_id})
    ]


def last_event(store, op, node_id=None, kind="changed"):
    rows = store.query(
        "MATCH (e:Event) WHERE e.op = $op AND e.kind = $kind "
        "OPTIONAL MATCH (e)-[:ON]->(n) WITH e, n ORDER BY e.seq DESC "
        "RETURN e.id AS id, n.id AS node_id, n.key AS key",
        {"op": op, "kind": kind},
    )
    rows = [r for r in rows if node_id is None or r["node_id"] == node_id]
    assert rows, f"no `{kind}` event of op {op} on {node_id}"
    return rows[0]["id"]


def reverse(c, event_id, key=None):
    return post(c, "reverse_event", {"event_id": event_id, "idempotency_key": key or new_key()})


def settings_props(store):
    return store.query("MATCH (s:Settings {key: 'settings'}) RETURN properties(s) AS p")[0]["p"]


def check_reversed(c, store, event_id, snapshot, state):
    """Reverse `event_id`: a new event with REVERSES to it, nothing earlier touched, the state as the snapshot, and a second reversal refused."""
    before_log = all_events(store)
    done = good(reverse(c, event_id))
    new = [e for e in done["events"] if e["id"] not in before_log]
    assert new, done["events"]
    after_log = all_events(store)
    assert len(after_log) >= len(before_log) + 1, "a reversal writes an event"
    for old_id, props in before_log.items():
        assert after_log.get(old_id) == props, f"event {old_id} was edited or deleted"
    assert event_id in {o for e in new for o in reverses_of(store, e["id"])}, "no new event reverses the original"
    assert state(store) == snapshot, "the thing is not exactly as it was before the change"
    again_before = counts(store)
    refused_somehow(reverse(c, event_id))
    assert counts(store) == again_before, "a second reversal wrote something"
    return new


# ---------------------------------------------------------------- 1 each kind of change is reversed to the exact state before it
def test_a_property_edit_is_reversed_to_the_exact_node(web, day):
    snap = node_props(day, "g-a")
    good(edit(web, "g-a", version_of(day, "g-a"), {"title": "Hull, renamed"}))
    assert node_props(day, "g-a")["title"] == "Hull, renamed"
    event = last_event(day, "edit_node", "g-a")
    new = check_reversed(web, day, event, snap, lambda s: node_props(s, "g-a"))
    kinds = {e["kind"] for e in new}
    assert kinds == {"changed"}, f"a reversed change is a `changed` event (8.4), not {kinds}"
    row = day.query(
        "MATCH (e:Event {id: $id}) RETURN e.op AS op, e.actor AS actor, e.via AS via", {"id": new[0]["id"]}
    )[0]
    assert (row["op"], row["actor"], row["via"]) == ("reverse_event", "person", "web")


def test_one_edit_of_several_fields_is_reversed_whole(web, day):
    snap = node_props(day, "h-daily")
    good(
        edit(
            web,
            "h-daily",
            version_of(day, "h-daily"),
            {"daily_target": 3, "minimum": "Two minutes.", "important": False},
        )
    )
    assert len([e for e in all_events(day).values() if e.get("op") == "edit_node"]) == 1
    check_reversed(web, day, last_event(day, "edit_node", "h-daily"), snap, lambda s: node_props(s, "h-daily"))


def test_a_link_edit_is_reversed_to_the_exact_link(web, day):
    snap = link_between(day, "h-daily", "g-a")
    good(edit_link(web, snap["id"], "A new reason, in my own words."))
    assert link_between(day, "h-daily", "g-a")["reason"] == "A new reason, in my own words."
    check_reversed(web, day, last_event(day, "edit_link", "h-daily"), snap, lambda s: link_between(s, "h-daily", "g-a"))


def test_a_retired_link_comes_back_with_its_position(web_placing, placing):
    snap = link_between(placing, "g-x1", "g-b")
    good(do(web_placing, "retire_link", {"link_id": snap["id"]}))
    assert link_by_id(placing, snap["id"]).get("ended_at") is not None
    event = last_event(placing, "retire_link", "g-x1")
    check_reversed(
        web_placing,
        placing,
        event,
        snap,
        lambda s: {k: v for k, v in link_by_id(s, snap["id"]).items() if not k.startswith("_")},
    )


def test_a_moved_position_is_moved_back(web_placing, placing):
    snap = link_between(placing, "g-x1", "g-b")
    good(do(web_placing, "move_position", {"node_id": "g-x1", "parent_id": "g-b", "position": 7}))
    assert link_between(placing, "g-x1", "g-b")["position"] == 7
    check_reversed(
        web_placing,
        placing,
        last_event(placing, "move_position", "g-x1"),
        snap,
        lambda s: link_between(s, "g-x1", "g-b"),
    )


def test_a_node_placed_from_waiting_goes_back_to_waiting(web_placing, placing):
    made = good(
        do(
            web_placing,
            "create_node",
            {"type": "Step", "title": "Waits", "parent_id": "g-b", "waiting": True, "reason": "It can wait."},
        )
    )
    node = made["result"]["node_id"]
    snap = link_between(placing, node, "g-b")
    assert snap.get("waiting") is True and snap.get("position") is None
    good(do(web_placing, "place_waiting", {"node_id": node, "parent_id": "g-b", "position": 7}))
    check_reversed(
        web_placing, placing, last_event(placing, "place_waiting", node), snap, lambda s: link_between(s, node, "g-b")
    )


def test_an_archived_node_is_unarchived_exactly(web_placing, placing):
    snap = node_props(placing, "g-x5")
    good(do(web_placing, "archive_node", {"node_id": "g-x5"}))
    assert node_props(placing, "g-x5").get("archived_at") is not None
    check_reversed(
        web_placing, placing, last_event(placing, "archive_node", "g-x5"), snap, lambda s: node_props(s, "g-x5")
    )


def test_a_goal_made_live_is_parked_again(web_placing, placing):
    snap = node_props(placing, "g-c4")
    good(do(web_placing, "set_live", {"node_id": "g-c4", "live": True}))
    assert node_props(placing, "g-c4")["live"] is True
    check_reversed(web_placing, placing, last_event(placing, "set_live", "g-c4"), snap, lambda s: node_props(s, "g-c4"))


def test_a_settings_change_is_reversed_to_the_exact_settings(web, day):
    snap = settings_props(day)
    good(post(web, "set_settings", {"day_start": "05:30", "idempotency_key": new_key()}))
    assert settings_props(day) != snap
    event = last_event(day, "set_settings")
    check_reversed(web, day, event, snap, settings_props)


def test_a_done_is_reversed_by_an_undone_event_that_reverses_it(
    web, day
):  # the allowed twin: the kind that already worked
    before = nodes_of(day_body(day))["h-daily"]["done_today"]
    done = good(post(web, "record_event", {"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()}))
    event = done["events"][0]["id"]
    new = check_reversed(web, day, event, before, lambda s: nodes_of(day_body(s))["h-daily"]["done_today"])
    assert {e["kind"] for e in new} == {"undone"}


# ---------------------------------------------------------------- 2 what is refused, with its rule, beside what is allowed
def test_a_change_changed_again_since_is_refused_with_the_sentence_until_the_later_one_is_reversed_first(web, day):
    snap = node_props(day, "g-a")
    good(edit(web, "g-a", version_of(day, "g-a"), {"title": "First"}))
    first = last_event(day, "edit_node", "g-a")
    good(edit(web, "g-a", version_of(day, "g-a"), {"title": "Second"}))
    second = last_event(day, "edit_node", "g-a")
    before = counts(day)
    err = refused_somehow(reverse(web, first), codes=("refused", "conflict", "invalid"))
    assert err["message"] == AGAIN, err
    assert counts(day) == before and node_props(day, "g-a")["title"] == "Second"
    good(reverse(web, second))  # the later change first
    assert node_props(day, "g-a")["title"] == "First"
    good(reverse(web, first))
    assert node_props(day, "g-a") == snap


def test_a_change_that_created_something_is_not_reversed_here_and_archiving_is_the_way(web_placing, placing):
    made = good(
        do(
            web_placing,
            "create_node",
            {"type": "Step", "title": "Made", "parent_id": "g-b", "position": 8, "reason": "Needed."},
        )
    )
    node = made["result"]["node_id"]
    created = [
        r["id"]
        for r in placing.query(
            "MATCH (e:Event)-[:ON]->(:Node {id: $n}) WHERE e.kind = 'changed' RETURN e.id AS id ORDER BY e.seq",
            {"n": node},
        )
    ]
    assert created, "the creation left no `changed` event"
    before = counts(placing)
    err = refused_somehow(reverse(web_placing, created[0]), codes=("refused", "invalid", "conflict"))
    assert "archiv" in err["message"].lower(), f"the refusal does not say to archive: {err['message']!r}"
    assert counts(placing) == before
    good(do(web_placing, "archive_node", {"node_id": node}))  # the allowed way
    assert node_props(placing, node).get("archived_at") is not None


def test_an_undo_cannot_be_undone_and_says_so_beside_a_done_that_can(web, day):
    done = good(post(web, "record_event", {"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()}))
    undone = good(reverse(web, done["events"][0]["id"]))["events"][0]["id"]
    before = counts(day)
    err = refused_somehow(reverse(web, undone))
    assert err["rule"] == "an_undo_cannot_be_undone" and "Record it again instead." in err["message"], err
    assert counts(day) == before


def test_a_morning_line_is_not_reversed_the_person_edits_the_lines(web, day):
    saved = good(post(web, "save_reflection", {"sleep": "ok", "idempotency_key": new_key()}))
    before = counts(day)
    refused_somehow(reverse(web, saved["events"][0]["id"]))
    assert counts(day) == before
    good(post(web, "save_reflection", {"sleep": "better", "idempotency_key": new_key()}))  # editing is the way


def test_an_agent_reverses_only_what_it_recorded_not_the_persons_change(web, day):
    good(edit(web, "g-a", version_of(day, "g-a"), {"title": "The person's title"}))
    event = last_event(day, "edit_node", "g-a")
    before = counts(day)
    r = web.post(
        "/api/ops/reverse_event",
        json={"event_id": event, "idempotency_key": new_key()},
        headers={"Intendora-Agent": "helper"},
    )
    assert refused_somehow(r)["rule"] == "an_agent_reverses_only_its_own_events"
    assert counts(day) == before and node_props(day, "g-a")["title"] == "The person's title"
    good(reverse(web, event))  # the person can


def test_the_event_count_only_grows_over_a_run_of_changes_and_reversals(web, day):
    seen = [counts(day)[0]]
    for title in ("One", "Two", "Three"):
        good(edit(web, "g-a", version_of(day, "g-a"), {"title": title}))
        seen.append(counts(day)[0])
        good(reverse(web, last_event(day, "edit_node", "g-a")))
        seen.append(counts(day)[0])
    assert seen == sorted(seen) and len(set(seen)) == len(seen), seen


# ---------------------------------------------------------------- 3 the date answers of 15d1
def _operation_exists(client, name):
    r = post(client, name, {"idempotency_key": new_key()})
    return not (r.status_code == 404 and r.json()["error"]["rule"] in ("no_such_operation", "no_such_route"))


def test_a_redated_milestone_is_reversed_to_its_old_date_and_question_mark(client, tmp_path):
    store = open_placing(tmp_path / "dates")
    try:
        c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)
        if not _operation_exists(c, "answer_date_question"):
            pytest.skip("answer_date_question is step 15d1; it is not in the app yet")
        snap = node_props(store, "m-a")
        good(
            post(
                c,
                "answer_date_question",
                {
                    "node_id": "m-a",
                    "answer": "redate",
                    "reason": "The surveyor is late.",
                    "date": "2027-06-01",
                    "idempotency_key": new_key(),
                },
            )
        )
        assert node_props(store, "m-a")["target_date"] != snap["target_date"]
        check_reversed(c, store, last_event(store, "answer_date_question", "m-a"), snap, lambda s: node_props(s, "m-a"))
    finally:
        store.close()


# ---------------------------------------------------------------- 4 an earlier day rebuilt from the log
VOLATILE_TOP = ("generated_at", "next_day_start_at", "seq")


def served(store, day_number):
    """The day as the service serves it right now (the snapshot), without the fields that only say when it was served."""
    from support_record_and_patch import MON

    body = mod("ops.day").read_day(store, day=MON + datetime.timedelta(days=day_number - 7), now=at(day_number))
    return normal(body)


def normal(body):
    body = json.loads(json.dumps(body, default=str))
    for key in VOLATILE_TOP:
        body.pop(key, None)
    body["nodes"] = [{k: v for k, v in n.items() if k != "seq"} for n in body["nodes"]]
    body["header"] = {k: v for k, v in body["header"].items() if k not in ("seq", "generated_at")}
    return body


@pytest.mark.parametrize("reversed_on_day_3", [False, True], ids=["edits only", "with a reversal"])
def test_an_earlier_day_rebuilt_from_the_log_equals_the_day_as_it_was_served_then(client, day, reversed_on_day_3):
    clock = Clock(at(7))
    c = client(day, label="Test chart", allowed_origins=[ORIGIN], clock=clock)
    from support_record_and_patch import MON

    def version(node_id):
        return nodes_of(mod("ops.day").read_day(day, day=clock.now.date(), now=clock.now))[node_id]["seq"]

    good(post(c, "record_event", {"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()}))
    s1 = served(day, 7)
    clock.now = at(8)  # day 2: a Goal's title, a Habit's target and a link's reason are edited
    good(edit(c, "g-a", version("g-a"), {"title": "Hull, renamed"}))
    good(edit(c, "h-daily", version("h-daily"), {"daily_target": 2}))
    good(edit_link(c, link_between(day, "h-daily", "g-a")["id"], "A reason written on day two."))
    good(post(c, "record_event", {"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()}))
    s2 = served(day, 8)
    clock.now = at(9)  # day 3: another edit, reversed the same day
    good(edit(c, "g-a", version("g-a"), {"title": "Hull, third name"}))
    if reversed_on_day_3:
        good(reverse(c, last_event(day, "edit_node", "g-a")))
    good(post(c, "record_event", {"kind": "done", "node_id": "h-weekdays", "idempotency_key": new_key()}))
    s3 = served(day, 9)
    clock.now = at(10)  # day 4: later, nothing new on the earlier days
    titles = lambda body: next(n["title"] for n in body["nodes"] if n["node_id"] == "g-a")  # noqa: E731
    assert titles(s1) != titles(s2) == "Hull, renamed", (titles(s1), titles(s2))
    assert titles(s3) == ("Hull, renamed" if reversed_on_day_3 else "Hull, third name")
    assert s1 != s2 != s3, "the three snapshots are the same: the test would prove nothing"
    rebuild = mod("ops.history").rebuild_day
    for number, snapshot in ((7, s1), (8, s2), (9, s3)):
        assert normal(rebuild(day, MON + datetime.timedelta(days=number - 7), now=at(10))) == snapshot, (
            f"day {number - 6} rebuilt is not the day as it was served"
        )
    before_log = all_events(day)
    rebuild(day, MON, now=at(10))
    assert all_events(day) == before_log, "rebuilding a day wrote something"
    _ = (bad, conflict, copy, LOADED_AT, live_link)
