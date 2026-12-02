"""Reopening every kept part of the setup, one test per part (architecture 8.3 "A kept session can be reopened; its changes are then ordinary edits"). Written by the tester; the builder never edits tests/.

`test_reopen_part.py` pins the operation itself (refusals, the event, undo) on the centre and the ring. This file pins, for each part, what keeping it AGAIN does. Every part is kept for real first
(the `Sitting` of support_keepv2: the real `save_draft`, `keep_session`, no hand-written records, except the eight-square filler of the block test, seeded as the block tests seed theirs), then:
    1. reopen + keep with no change: the same nodes (ids), the same links, every property as it was (keys ending `_at` aside), the same kept list: nothing made, nothing lost;
    2. reopen, change one answer, keep: the same node carries the new value (an ordinary edit), the node and link counts do not move;
    3. reopen, give an answer the first Keep had no answer for, keep: the thing it makes is made (a new answer still creates).
A part that has nothing a person can add at step 3 says so in its test. Each test starts by proving the part's first Keep works today, so a red test is red at the reopen (`this_part_cannot_be_reopened_yet`
for the seven parts the builder refuses) or at the step that fails, never at the setup. The values each step reads are the ones the reopened drafts hold, so no test guesses the draft shape.
Derived: the page's person is the one reopening (as `test_reopen_part.py`); what a part writes is read from the script's `keep_writes` and the Keep builders in `ops/keep_sessions/`.
"""

import pytest
from support_keep_session import look_back, settings
from support_keepv2 import (
    Sitting,
    block_items,
    entries,
    fx,
    goal,
    goal_by,
    link,
    save,
    save_entries,
    subst,
)
from support_record_and_patch import CLOCK_MON, ORIGIN
from support_setup_drafts_and_tools import ANSWERS, body, body_of
from test_reopen_part import kept_keys, ok, reopen, values


@pytest.fixture
def s(tmp_path):
    sitting = Sitting(tmp_path / "sitting")
    yield sitting
    sitting.close()


@pytest.fixture
def page(client, s):
    return client(s.store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


# ---------------------------------------------------------------- reading the store
def _clean(props):
    return {k: v for k, v in props.items() if not str(k).endswith("_at")}


def snap(store):
    """Every node with its properties and every link between nodes with its properties, plus the kept list; `*_at` keys left out."""
    nodes = {r["id"]: _clean(r["p"]) for r in store.query("MATCH (n:Node) RETURN n.id AS id, properties(n) AS p")}
    links = {}
    for r in store.query(
        "MATCH (a:Node)-[r]->(b:Node) RETURN a.id AS f, type(r) AS t, b.id AS to, properties(r) AS p ORDER BY a.id, type(r), b.id, r.id"
    ):
        links.setdefault((r["f"], r["t"], r["to"]), []).append(_clean(r["p"]))
    return {"nodes": nodes, "links": links, "kept": sorted(kept_keys(store))}


def same(before, after):
    assert after["nodes"].keys() == before["nodes"].keys(), (
        sorted(set(after["nodes"]) ^ set(before["nodes"])),
        "a node was made or lost",
    )
    for nid, props in before["nodes"].items():
        assert after["nodes"][nid] == props, (nid, props, after["nodes"][nid])
    assert after["links"] == before["links"], "a link was made, lost or changed"
    assert after["kept"] == before["kept"]


def counts(store):
    return (
        store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"],
        store.query("MATCH (:Node)-[r]->(:Node) RETURN count(r) AS n")[0]["n"],
    )


def again(page, s, part, scope=None, *saves):
    """The person reopens `part`, saves what they change (bodies), and keeps it again. Returns the reopened drafts as they stood before the saves."""
    more = {"scope": scope} if scope else {}
    ok(reopen(page, part, **more))
    held = values(s.store)
    for payload in saves:
        save(s.store, payload)
    s.keep(part, scope=scope or "centre")
    return held


def payload(qid, value, *, item="0", scope="centre", **more):
    return body(qid, value, item=item, scope=scope, **more)


# ---------------------------------------------------------------- the real first sitting and what the later parts need
def first_sitting(s):
    s.through("routine:new:4.1.4")


def add_the_body_goal(s):
    """ring-check, run 1, kept for real: the goal `body` is added to the ring (an unfinished goal, so one that waits)."""
    for e in entries("ring-check", part_run=1):
        save(s.store, {**body_of(subst(e, s.ids)), "scope": "1"}, s.who)
    s.keep("ring-check", scope="1")
    s.learn_ids()
    assert "new:4.10.1" in s.ids


# ================================================================ the three the builder could not exercise
def test_what_waits_reopens_and_keeps_again_as_an_edit(page, s):
    """4.8 writes `parked_reason` on each goal that waits. First kept with three of the four reasons; the fourth (the body goal) is a new answer."""
    first_sitting(s)
    add_the_body_goal(s)
    three = [e for e in entries("what-waits") if e["draft_item"] != "<id:new:4.10.1>"]
    save_entries(s.store, three, s.ids, s.who)
    s.keep("what-waits")
    sand, sails, trailer, body_goal = (s.ids[h] for h in ("new:4.1.2", "new:4.1.3", "new:4.1.5", "new:4.10.1"))
    assert goal(s.store, sand)["parked_reason"] and not goal(s.store, body_goal).get("parked_reason")

    before = snap(s.store)
    again(page, s, "what-waits")
    same(before, snap(s.store))  # 1. nothing changed

    new_words = "the planks come first and I will not start the sanding before they hold."
    again(page, s, "what-waits", None, payload("4.8", new_words, item=sand))
    assert goal(s.store, sand)["parked_reason"] == new_words  # 2. an ordinary edit
    assert goal(s.store, sails)["parked_reason"] == before["nodes"][sails]["parked_reason"]
    assert goal(s.store, trailer)["parked_reason"] == before["nodes"][trailer]["parked_reason"]
    assert counts(s.store) == (len(before["nodes"]), sum(len(v) for v in before["links"].values()))

    reason = "my back needs the winter off before it is asked to haul anything."
    again(page, s, "what-waits", None, payload("4.8", reason, item=body_goal))
    assert goal(s.store, body_goal)["parked_reason"] == reason  # 3. a new answer is written
    assert goal(s.store, sand)["parked_reason"] == new_words
    assert "what-waits" in kept_keys(s.store)


def test_month_choice_reopens_and_keeps_again_as_an_edit(page, s):
    """4.9 (the swap of two live marks, with the reason on the goal parked) and L.1. First kept as the fixture's monthly swap; the new answer is an idea set aside, kept for later."""
    first_sitting(s)
    add_the_body_goal(s)
    save_entries(s.store, entries("month-choice", run="variant: monthly swap"), s.ids, s.who)
    s.keep("month-choice")
    learn, hull = s.ids["new:4.1.4"], s.ids["new:4.1.1"]
    assert goal(s.store, learn).get("live") in (None, False) and goal(s.store, learn)["parked_reason"]

    before = snap(s.store)
    again(page, s, "month-choice")
    same(before, snap(s.store))  # 1. nothing changed (the live marks do not flip back and forth)

    ok(reopen(page, "month-choice"))
    swap = dict(values(s.store)["centre|4.9|0"])
    s.keep("month-choice")
    assert swap["make_live"] == s.ids["new:4.10.1"] and swap["park"] == learn

    words = "Winter is for the planks. The club boats come out again in April."
    again(page, s, "month-choice", None, payload("4.9", {**swap, "reason": words}))
    assert goal(s.store, learn)["parked_reason"] == words  # 2. an ordinary edit on the same goal
    assert goal(s.store, learn).get("live") in (None, False) and goal(s.store, hull)["live"] is True
    assert counts(s.store) == (len(before["nodes"]), sum(len(v) for v in before["links"].values()))

    save(
        s.store, payload("L.0", "Ask the leisure centre.", item="1"), s.who
    )  # an idea set aside, answered at L.1 after the reopen
    again(page, s, "month-choice", None, payload("L.1", "Keep it for later", item="1"))
    assert drafts_status(s.store)["centre|L.0|1"] == "parked"  # 3. a new answer is kept as it was given


def drafts_status(store):
    return {r["k"]: r["s"] for r in store.query("MATCH (d:Draft) RETURN d.key AS k, d.status AS s")}


def test_after_this_goal_reopens_and_keeps_again_as_an_edit(page, s):
    """5.5 names the goal that takes this one's place and stays a parked draft with its reason; no Goal is made. First kept with the successor only; its reason (5.r) is the new answer."""
    first_sitting(s)
    learn = s.ids["new:4.1.4"]
    only = [e for e in entries("after-this-goal", scope="new:4.1.4") if e["id"] == "5.5"]
    save_entries(s.store, only, s.ids, s.who)
    s.keep("after-this-goal", scope=learn)
    key = f"after-this-goal:{learn}"
    assert key in kept_keys(s.store) and drafts_status(s.store)[f"{learn}|5.5|0"] == "parked"

    before = snap(s.store)
    again(page, s, "after-this-goal", learn)
    same(before, snap(s.store))  # 1. nothing changed, and no Goal appeared
    assert drafts_status(s.store)[f"{learn}|5.5|0"] == "parked"

    words = "Getting to know the Sound: the tides, the ferry lanes and the landing at Cawsand, by October."
    again(page, s, "after-this-goal", learn, payload("5.5", words, scope=learn))
    assert values(s.store)[f"{learn}|5.5|0"] == words and drafts_status(s.store)[f"{learn}|5.5|0"] == "parked"  # 2.
    same(before, snap(s.store))  # no Goal was made by the edit

    reason = "Sailing round the moorings is not crossing the Sound."
    again(
        page,
        s,
        "after-this-goal",
        learn,
        payload("5.r", reason, item="new:5.5.0", scope=learn, session="after-this-goal"),
    )
    assert values(s.store)[f"{learn}|5.r|new:5.5.0"] == reason  # 3. the new answer is held with it
    assert drafts_status(s.store)[f"{learn}|5.r|new:5.5.0"] == "parked" and key in kept_keys(s.store)


# ================================================================ the seven that are refused today
def test_help_reopens_and_keeps_again_as_an_edit(page, s):
    """7.1 on the centre's look back, 7.2 as a Step the person owns, 7.3 in the settings. First kept with 7.1 and 7.3; the Step (7.2) is the new answer."""
    s.through("centre")
    mine = [e for e in entries("help", run="variant: help answered") if e["id"] in ("7.1", "7.3")]
    save_entries(s.store, mine, s.ids, s.who)
    s.keep("help")
    assert look_back(s.store)["help_needed"] and settings(s.store)["agent_company"]

    before = snap(s.store)
    again(page, s, "help")
    same(before, snap(s.store))  # 1.

    centre = next(i for i, p in before["nodes"].items() if p.get("centre"))
    words = "Advice on steaming planks, and someone to check in once a month."
    again(page, s, "help", None, payload("7.1", words, session="help"))
    assert look_back(s.store)["help_needed"] == words  # 2.
    assert goal(s.store, centre)["title"] == before["nodes"][centre]["title"]
    assert counts(s.store) == (len(before["nodes"]), sum(len(v) for v in before["links"].values()))

    step_words = "Ask Tom to look at my plank list on the first Sunday in January."
    again(page, s, "help", None, payload("7.2", step_words, session="help"))
    step = goal_by(s.store, step_words, "Step")  # 3.
    assert step["owner"] == "person" and "help" in kept_keys(s.store)


def test_ring_check_reopens_and_keeps_again_as_an_edit(page, s):
    """4.10, run 1: one goal added. Reopened: its title is an edit of the same goal; a second `Add one` still makes a goal."""
    first_sitting(s)
    add_the_body_goal(s)
    body_goal = s.ids["new:4.10.1"]
    assert "ring-check:1" in kept_keys(s.store)

    before = snap(s.store)
    again(page, s, "ring-check", "1")
    same(before, snap(s.store))  # 1.

    ok(reopen(page, "ring-check", scope="1"))
    shown = dict(values(s.store)["1|4.10|1"])
    s.keep("ring-check", scope="1")
    assert shown["choice"] == "Add one"

    again(page, s, "ring-check", "1", payload("4.10", {**shown, "title": "body and back"}, item="1", scope="1"))
    assert goal(s.store, body_goal)["title"] == "body and back"  # 2. the same goal, renamed
    assert counts(s.store) == (len(before["nodes"]), sum(len(v) for v in before["links"].values()))

    ok(reopen(page, "ring-check", scope="1"))
    shown = dict(values(s.store)["1|4.10|1"])
    save(s.store, payload("4.10", {"choice": "Add one", "title": "the weather", "position": None}, item="2", scope="1"))
    s.keep("ring-check", scope="1")
    assert goal_by(s.store, "the weather")["id"] != body_goal  # 3. a second goal, made
    assert goal(s.store, body_goal)["title"] == "body and back"
    assert counts(s.store)[0] == len(before["nodes"]) + 1


def _fill_the_block(store, hull):
    """Six squares of the goal's eight taken (3 to 8), as the block tests take them, so the Steps 5.9 picks wait for a square."""
    for n in range(3, 9):
        store.query(
            "CREATE (s:Node:Step {id: $id, title: $t, owner: 'person', important: false, urgent: false}) RETURN s.id AS id",
            {"id": f"s-fill-{n}", "t": f"Already here {n}"},
        )
        store.query(
            "MATCH (s:Node {id: $id}), (g:Node {id: $g}) CREATE (s)-[:SUPPORTS {id: $l, reason: 'Already here.', position: $p, rank: $p}]->(g) RETURN s.id AS id",
            {"id": f"s-fill-{n}", "g": hull, "l": f"l-fill-{n}", "p": n},
        )


def test_block_reopens_and_keeps_again_as_an_edit(page, s):
    """5.1 to 5.9 and 5.r: the Milestones (the nearest with the goal's link, the later ones chained by `predecessor_id`), the first Step, the picked Steps. The squares are full, so the picked Steps' links WAIT."""
    s.through("start")
    hull = s.ids["new:4.1.1"]
    _fill_the_block(s.store, hull)
    s.save("block", scope="new:4.1.1")
    s.keep("block", scope=hull)
    waiting = s.store.query(
        "MATCH (:Node)-[r:SUPPORTS]->(:Node {id: $g}) WHERE r.waiting = true RETURN count(r) AS n", {"g": hull}
    )[0]["n"]
    chain = s.store.query("MATCH (m:Milestone) WHERE m.predecessor_id IS NOT NULL RETURN count(m) AS n")[0]["n"]
    assert waiting == 2 and chain == 1, (waiting, chain)  # the setup holds what this test is about

    before = snap(s.store)
    again(page, s, "block", hull)
    same(before, snap(s.store))  # 1. waiting links, the predecessor chain, positions and ranks as they were

    items = block_items()
    nearest = goal_by(s.store, fx("5.3", "3")["title"], "Milestone")
    words = "Both planks riveted in and the hull holds water overnight, checked by someone else."
    value = {**fx("5.3", "3"), "test_of_done": words}
    again(page, s, "block", hull, payload("5.3", value, item="3", scope=hull))
    assert goal(s.store, nearest["id"])["test_of_done"] == words  # 2. the same Milestone, edited
    assert goal_by(s.store, items["1"], "Step")["id"] == next(
        i for i, p in before["nodes"].items() if p.get("title") == items["1"]
    )
    assert counts(s.store) == (len(before["nodes"]), sum(len(v) for v in before["links"].values()))

    ok(reopen(page, "block", scope=hull))
    picks = list(values(s.store)[f"{hull}|5.9|0"])
    s.keep("block", scope=hull)
    picks = [*picks, {"item": "new:5.1.2", "due_date": "2026-12-20"}]
    again(page, s, "block", hull, payload("5.9", picks, scope=hull))
    made = goal_by(s.store, items["2"], "Step")  # 3. a Step the first Keep did not make
    assert made["id"] not in before["nodes"]
    assert counts(s.store)[0] == len(before["nodes"]) + 1


def test_ongoing_target_reopens_and_keeps_again_as_an_edit(page, s):
    """5.o1 makes the one nearest Milestone of an ongoing goal. First kept with no answer (a no); then a yes is the new answer, then edited."""
    first_sitting(s)
    add_the_body_goal(s)
    save_entries(s.store, entries("month-choice", run="variant: monthly swap"), s.ids, s.who)
    s.keep("month-choice")  # the body goal is made live and ongoing, as the fixture does
    body_goal = s.ids["new:4.10.1"]
    s.keep("ongoing-target", scope=body_goal)
    assert f"ongoing-target:{body_goal}" in kept_keys(s.store)
    nodes = snap(s.store)

    again(page, s, "ongoing-target", body_goal)
    same(nodes, snap(s.store))  # 1. a part kept with no answer comes back and goes again as it was

    # the fixture's only 5.o1 answer belongs to the variant run `monthly swap`, which `fx` skips: read it from the answers directly
    answer = next(
        e
        for e in ANSWERS
        if e["id"] == "5.o1" and e.get("part") == "ongoing-target" and e.get("scope") == "<id:new:4.10.1>"
    )
    value = dict(subst(answer["value"], s.ids))
    again(page, s, "ongoing-target", body_goal, payload("5.o1", value, scope=body_goal))
    milestone = goal_by(s.store, value["title"], "Milestone")  # 3. a yes makes the Milestone
    assert link(s.store, milestone["id"], body_goal)["position"] == 1
    made = snap(s.store)
    assert counts(s.store)[0] == len(nodes["nodes"]) + 1

    again(page, s, "ongoing-target", body_goal)
    same(made, snap(s.store))  # 1. again, now with the Milestone

    value2 = {**value, "test_of_done": "Carry the oars and the bag up the slip three times without stopping."}
    again(page, s, "ongoing-target", body_goal, payload("5.o1", value2, scope=body_goal))
    assert goal(s.store, milestone["id"])["test_of_done"] == value2["test_of_done"]  # 2. the same Milestone, edited
    assert counts(s.store) == (len(made["nodes"]), sum(len(v) for v in made["links"].values()))


def test_next_step_unclear_reopens_and_keeps_again_as_an_edit(page, s):
    """5.7 a Quest with its Steps (joined by STEP_OF, the Quest's own link and reason) and 5.8a to 5.8c the research Step. First kept with the Quest only; the research Step is the new answer."""
    first_sitting(s)
    hull = s.ids["new:4.1.1"]
    quest_only = [
        e
        for e in entries("next-step-unclear", scope="new:4.1.1")
        if e["id"] in ("5.7", "5.r") and e["draft_item"] != "new:5.8a.0"
    ]
    save_entries(s.store, quest_only, s.ids, s.who)
    s.keep("next-step-unclear", scope=hull)
    quest = s.store.query("MATCH (q:Quest) RETURN q.id AS id, q.title AS t, q.result AS r")
    assert len(quest) == 1 and s.store.query("MATCH (:Step)-[r:STEP_OF]->(:Quest) RETURN count(r) AS n")[0]["n"] >= 2

    before = snap(s.store)
    again(page, s, "next-step-unclear", hull)
    same(before, snap(s.store))  # 1. the Quest, its Steps and their order as they were

    ok(reopen(page, "next-step-unclear", scope=hull))
    held = dict(values(s.store)[f"{hull}|5.7|0"])
    s.keep("next-step-unclear", scope=hull)
    result = "two new larch planks riveted in on the port side and the seams sealed."
    again(page, s, "next-step-unclear", hull, payload("5.7", {**held, "result": result}, scope=hull))
    assert goal(s.store, quest[0]["id"])["result"] == result  # 2. the same Quest, edited
    assert counts(s.store) == (len(before["nodes"]), sum(len(v) for v in before["links"].values()))

    research = [e for e in entries("next-step-unclear", scope="new:4.1.1") if e["id"] in ("5.8a", "5.8b", "5.8c")]
    ok(reopen(page, "next-step-unclear", scope=hull))
    for e in research:
        save(s.store, body_of(subst(e, s.ids)))
    s.keep("next-step-unclear", scope=hull)
    made = goal_by(s.store, fx("5.8a", "0", scope="<id:new:4.1.1>", part="next-step-unclear"), "Step")  # 3.
    assert made["id"] not in before["nodes"] and goal(s.store, quest[0]["id"])["result"] == result


def test_routine_reopens_and_keeps_again_as_an_edit(page, s):
    """6.1 to 6.9: the Habits (their minimum, cue, daily target, schedule, rank) and, on the first run, the two review Habits under the centre. Reopening the first run must not make the review Habits again."""
    first_sitting(s)
    hull = s.ids["new:4.1.1"]
    reviews = s.store.query("MATCH (h:Habit)-[:SUPPORTS]->(c:Node {centre: true}) RETURN count(h) AS n")[0]["n"]
    assert reviews == 2, reviews  # the weekly review and the monthly revision, made once

    before = snap(s.store)
    again(page, s, "routine", hull)
    same(before, snap(s.store))  # 1. including the two review Habits, still two
    assert s.store.query("MATCH (h:Habit)-[:SUPPORTS]->(c:Node {centre: true}) RETURN count(h) AS n")[0]["n"] == 2

    habit = goal_by(s.store, block_items()["3"], "Habit")
    words = "Ten minutes, even on the worst day."
    again(page, s, "routine", hull, payload("6.3", words, item=f"draft:{hull}|5.1|3", scope=hull))
    assert goal(s.store, habit["id"])["minimum"] == words  # 2. the same Habit, edited
    assert counts(s.store) == (len(before["nodes"]), sum(len(v) for v in before["links"].values()))

    ok(reopen(page, "routine", scope=hull))
    listed = list(values(s.store)[f"{hull}|6.1|0"])
    s.keep("routine", scope=hull)
    place = len(listed) + 1  # the new Habit's handle is `new:6.1.<place>`
    handle = f"new:6.1.{place}"
    title = "Check the weather before a launch"
    again(
        page,
        s,
        "routine",
        hull,
        payload("6.1", [*listed, {"title": title}], scope=hull),
        payload("6.n1", hull, item=handle, scope=hull),  # the goal the Habit serves: the goal's id
        payload("6.n2", "A launch day is decided by the wind.", item=handle, scope=hull),
        payload("6.3", "Look at the forecast once.", item=handle, scope=hull),
        payload(
            "6.5a",
            {"daily_target": 1, "mode": "time_slots", "time_slots": ["before breakfast"]},
            item=handle,
            scope=hull,
        ),
    )
    made = goal_by(s.store, title, "Habit")  # 3. a Habit named here for the first time (it has a minimum and a target)
    assert made["id"] not in before["nodes"] and made["minimum"] == "Look at the forecast once."
    assert review_count(s.store) == 2

    weekly = s.store.query("MATCH (h:Habit {role: 'weekly_review'}) RETURN h.id AS id, h.schedule_weekdays AS days")
    assert len(weekly) == 1 and list(weekly[0]["days"]) == ["sunday"]
    again(page, s, "routine", hull, payload("6.9", "Wednesday", scope=hull))
    moved = s.store.query("MATCH (h:Habit {role: 'weekly_review'}) RETURN h.id AS id, h.schedule_weekdays AS days")
    assert [m["id"] for m in moved] == [weekly[0]["id"]], "the weekly review is the same Habit, not a second one"  # 4.
    assert list(moved[0]["days"]) == ["wednesday"]
    assert review_count(s.store) == 2


def review_count(store):
    return store.query("MATCH (h:Habit)-[:SUPPORTS]->(c:Node {centre: true}) RETURN count(h) AS n")[0]["n"]


def test_routine_after_a_week_reopens_and_keeps_again_as_an_edit(page, s):
    """6.2 `month_result` on each Habit and 6.7a the daily time in the settings. First kept with 6.2 for the shed Habit only; a second Habit's result is the new answer."""
    first_sitting(s)
    shed = goal_by(s.store, "Fifteen minutes in the shed after work", "Habit")
    other = goal_by(s.store, block_items()["4"], "Habit")
    save(
        s.store, payload("6.2", "Port side stripped and the bad planks marked by mid-January.", item=shed["id"]), s.who
    )
    save(s.store, payload("6.7a", "About forty minutes on a weekday, more at weekends."), s.who)
    s.keep("routine-after-a-week")
    assert goal(s.store, shed["id"])["month_result"] and not goal(s.store, other["id"]).get("month_result")

    before = snap(s.store)
    again(page, s, "routine-after-a-week")
    same(before, snap(s.store))  # 1.
    assert settings(s.store)["daily_time"] == "About forty minutes on a weekday, more at weekends."

    words = "Port side stripped, the planks marked and ordered by mid-January."
    again(page, s, "routine-after-a-week", None, payload("6.2", words, item=shed["id"]))
    assert goal(s.store, shed["id"])["month_result"] == words  # 2.
    assert counts(s.store) == (len(before["nodes"]), sum(len(v) for v in before["links"].values()))

    result = "The second plank cut and test-fitted by the end of January."
    again(page, s, "routine-after-a-week", None, payload("6.2", result, item=other["id"]))
    assert goal(s.store, other["id"])["month_result"] == result  # 3.
    assert goal(s.store, shed["id"])["month_result"] == words
