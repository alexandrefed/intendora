"""Slice 2j: the generator of the performance store. Written by the tester; the builder never edits tests/.

NAMING NOTE. The brief says `tests/perf/conftest.py`. A second file called `conftest.py` replaces the module named `conftest`
in `sys.modules` while pytest collects (`tests/browser`, `tests/perf`, `tests/service`, in that order), and every later test
that does `from conftest import mod` or `from conftest import day_grid` then fails to import. So the generator and its
fixtures live in this file, imported by `test_perf.py`, and `tests/perf/` has no conftest.

The store, invented data, the same on every build (everything is drawn from `random.Random(SEED)`; the clock is fixed):
  * the 2a schema, loaded through the real loader on 2025-01-01, from a grid of 73 squares: the centre, 8 related Goals
    (`g-01` to `g-08`) and 64 children, 8 under each Goal. The children are 26 count Habits, 20 time-slot Habits, 11 Steps,
    6 Milestones (3 Steps beneath each, 18 in all) and 1 Quest (`q-trip`, 10 Steps). 101 nodes in all.
  * today is Wednesday 2026-12-09 and the clock stands at 10:00 Europe/Paris. Today is the 2nd Wednesday of the month, so
    the weekly review Habit and the monthly revision Habit are both scheduled today.
  * EXACTLY 50,000 events (the loader's own events included, they come first), over the 700 days ending today, with
    `seq` 1 to 50,000, unique ids and unique keys, `Meta.seq` = 50,000 and `Meta.rolled_through` = today (the roll of
    today has run, so no read or write is the first of its day).
  * mostly Habit dones with time slots; about 5 % skipped; 2 % reversed (an `undone` event with a REVERSES link); 400 dones by
    `agent:x`, half of them acknowledged (an `acknowledged` event with an ACKNOWLEDGES link); 300 dones by the person via
    `ai:c-test`, 12 of them in the last three days and above the seen mark (`Settings.ai_seen_through_seq`).
  * for what slice 2i will compute: yesterday and the two days before have live targets and person dones; the Settings
    `worst_day` names 4 Habits; the centre holds two obstacle plans; 8 agent dones from the last two days wait for an acknowledgement.
Nothing here imports `intendora` or anything heavy at module level: the Mac collects this file and skips the tests.
"""

import json
import os
import random
import shutil
import statistics
import subprocess
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

SEED = 20261209
TZ = ZoneInfo("Europe/Paris")
TODAY = date(2026, 12, 9)  # a Wednesday, the 2nd of its month
NOW = datetime(2026, 12, 9, 10, 0, tzinfo=TZ)
LOADED_AT = datetime(2025, 1, 1, 9, 0, tzinfo=TZ)
DAYS = 700
TOTAL = 50_000
BATCH = 5_000
ENABLED = os.environ.get("INTENDORA_PERF") == "1"
SLOT_HOURS = {"Morning": (6, 9), "Noon": (11, 13), "Evening": (18, 21)}


def uptime():
    try:
        return subprocess.run(["uptime"], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError) as e:
        return f"uptime unavailable: {e}"


def median_ms(samples):
    return statistics.median(samples) * 1000.0


def time_calls(calls):
    """Run each zero-argument callable once, returning (list of seconds, list of results)."""
    seconds, results = [], []
    for call in calls:
        start = time.perf_counter()
        results.append(call())
        seconds.append(time.perf_counter() - start)
    return seconds, results


# ---------------------------------------------------------------- the grid
def build_grid(rnd):
    """The grid file (a dict `intendora.gridfile.validate` accepts) and a description of each Habit for the event plan."""
    flags = lambda: {"important": rnd.random() < 0.4, "urgent": rnd.random() < 0.3, "owner": "person"}  # noqa: E731
    nodes, links, habits, plan = [], [], [], {"quest_steps": [], "milestone_steps": [], "steps": []}

    def sup(child, parent, position, rank):
        links.append({"type": "SUPPORTS", "from": child, "to": parent, "reason": f"{child} helps {parent}",
                      "position": position, "rank": rank})  # fmt: skip

    def habit(node_id, title, target, mode, slots, schedule, **extra):
        nodes.append({"id": node_id, "type": "Habit", "title": title, "minimum": "One minute.", "daily_target": target,
                      "mode": mode, "time_slots": list(slots), "schedule": schedule, **flags(), **extra})  # fmt: skip
        habits.append({"id": node_id, "mode": mode, "slots": list(slots), "target": target, "schedule": schedule,
                       "p": rnd.choice((0.62, 0.78, 0.86, 0.9, 0.94))})  # fmt: skip

    daily, weekdays = {"kind": "daily"}, {"kind": "weekdays", "weekdays": ["monday", "wednesday", "friday"]}
    first_monday = {"kind": "monthly", "nth": 1, "weekday": "monday"}
    specs = [("quest", 0)] + [("milestone", i) for i in range(6)] + [("step", i) for i in range(11)]
    specs += [("slot", i) for i in range(20)] + [("count", i) for i in range(26)]
    rnd.shuffle(specs)
    count_schedules = (
        [("review", {"kind": "weekdays", "weekdays": ["wednesday"]}, 1), ("revision", {"kind": "monthly", "nth": 2, "weekday": "wednesday"}, 1)]
        + [("plain", weekdays, 1)] * 6 + [("plain", first_monday, 1)] * 2
        + [("plain", daily, 1)] * 10 + [("plain", daily, 2)] * 4 + [("plain", daily, 3)] * 2
    )  # fmt: skip
    slot_sets = [["Morning", "Evening"]] * 12 + [["Morning", "Noon", "Evening"]] * 4 + [["Morning", "Evening"]] * 4
    slot_schedules = [daily] * 16 + [
        {"kind": "weekdays", "weekdays": ["monday", "tuesday", "wednesday", "thursday", "friday"]}
    ] * 4
    nodes.append({"id": "g-centre", "type": "Goal", "title": "Centre", "centre": True, "test_of_done": "Everything is true.",
                  "obstacles": [{"when": "I am tired in the evening", "i_will": "do the minimum"},
                                {"when": "I travel", "i_will": "take the short version"}], **flags()})  # fmt: skip
    for g in range(1, 9):
        nodes.append({"role": "later", "id": f"g-{g:02d}", "type": "Goal", "title": f"Goal {g}", "test_of_done": "It is done.",
                      "live": True, **flags()})  # fmt: skip
        sup(f"g-{g:02d}", "g-centre", g, g)
    counts = {"quest": 0, "milestone": 0, "step": 0, "slot": 0, "count": 0}
    for k, (kind, i) in enumerate(specs):
        goal, position = f"g-{k // 8 + 1:02d}", k % 8 + 1
        if kind == "quest":
            nodes.append(
                {"id": "q-trip", "type": "Quest", "title": "The trip", "result": "The trip is booked.", **flags()}
            )
            sup("q-trip", goal, position, position)
            for n in range(1, 11):
                nodes.append({"id": f"qs-{n:02d}", "type": "Step", "title": f"Trip step {n}", **flags()})
                links.append({"type": "STEP_OF", "step": f"qs-{n:02d}", "quest": "q-trip", "pos": n})
                plan["quest_steps"].append(f"qs-{n:02d}")
        elif kind == "milestone":
            mid = f"m-{i + 1:02d}"
            nodes.append({"id": mid, "type": "Milestone", "title": f"Milestone {i + 1}", "test_of_done": "All its steps are done.",
                          "target_date": "2027-06-30", **flags()})  # fmt: skip
            sup(mid, goal, position, position)
            for n in range(1, 4):
                sid = f"ms-{i + 1:02d}-{n}"
                nodes.append({"id": sid, "type": "Step", "title": f"Milestone {i + 1} step {n}", **flags()})
                sup(sid, mid, n, n)
                plan["milestone_steps"].append(sid)
        elif kind == "step":
            sid = f"s-{i + 1:02d}"
            nodes.append({"id": sid, "type": "Step", "title": f"Step {i + 1}", **flags()})
            sup(sid, goal, position, position)
            plan["steps"].append(sid)
        elif kind == "slot":
            habit(
                f"h-slot-{i + 1:02d}",
                f"Practice {i + 1}",
                len(slot_sets[i]),
                "time_slots",
                slot_sets[i],
                slot_schedules[i],
            )
            sup(f"h-slot-{i + 1:02d}", goal, position, position)
        else:
            role, schedule, target = count_schedules[i]
            extra = (
                {"role": "weekly_review"}
                if role == "review"
                else {"role": "monthly_revision"}
                if role == "revision"
                else {}
            )
            name = {"review": "h-weekly-review", "revision": "h-monthly-revision"}.get(role, f"h-count-{i + 1:02d}")
            habit(name, f"Habit {i + 1}", target, "count", [], schedule, **extra)
            sup(name, goal, position, position)
        counts[kind] += 1
    assert counts == {"quest": 1, "milestone": 6, "step": 11, "slot": 20, "count": 26}, counts
    worst = [h["id"] for h in habits if h["schedule"] == daily and h["id"].startswith("h-count")][:2]
    worst += [h["id"] for h in habits if h["schedule"] == daily and h["mode"] == "time_slots"][:2]
    settings = {"time_zone": "Europe/Paris", "day_start": "04:00", "worst_day": worst, "review_weekday": "wednesday"}
    plan["write_targets"] = [h["id"] for h in habits if h["schedule"] == daily and h["mode"] == "count"][:14]
    plan["habits"] = habits
    return {"format": "intendora-grid/1", "settings": settings, "nodes": nodes, "links": links}, plan


# ---------------------------------------------------------------- the events
def _scheduled(h, day):
    from intendora import schedule

    flat = {"schedule_kind": h["schedule"]["kind"], "schedule_weekdays": h["schedule"].get("weekdays"),
            "schedule_nth": h["schedule"].get("nth"), "schedule_weekday": h["schedule"].get("weekday")}  # fmt: skip
    return schedule.scheduled_on(flat, day)


def _at(rnd, day, low, high):
    return datetime(
        day.year, day.month, day.day, rnd.randint(low, high), rnd.randint(0, 59), rnd.randint(0, 59), tzinfo=TZ
    )


def plan_events(plan, rnd, total, days, loaded_events):  # noqa: C901
    """Every event as a dict, before `seq` is known. Exactly `total - loaded_events` of them."""
    need = total - loaded_events
    n_rev, n_agent, n_ack, n_ai = round(total * 0.02), round(total * 0.008), round(total * 0.004), round(total * 0.006)
    first = TODAY - timedelta(days=days - 1)
    out = []

    def add(
        uid, at, node, kind, op, actor="person", via="web", slot=None, outcome=None, reverses=None, acknowledges=None
    ):
        out.append({"uid": uid, "at": at, "day": at.date(), "node": node, "kind": kind, "op": op, "actor": actor, "via": via,
                    "slot": slot, "outcome": outcome, "reverses": reverses, "acknowledges": acknowledges})  # fmt: skip

    # the Steps: the Quest's first six Steps on earlier days and the seventh today; milestone Steps, half done on earlier days;
    # some positioned Steps done today
    fixed, rolled = 0, []
    for n, sid in enumerate(plan["quest_steps"][:7]):
        day = TODAY if n == 6 else TODAY - timedelta(days=45 - n * 7)
        add(f"fx-q{n}", _at(rnd, day, 7, 9) if day == TODAY else _at(rnd, day, 8, 20), sid, "done", "record_event")
    for n, sid in enumerate(plan["milestone_steps"]):
        if n % 2 == 0:
            day = TODAY - timedelta(days=rnd.randint(2, 120))
            add(f"fx-m{n}", _at(rnd, day, 8, 20), sid, "done", "record_event")
            rolled.append((sid, day + timedelta(days=1)))
        elif n % 6 == 1:
            add(f"fx-m{n}", _at(rnd, TODAY, 7, 9), sid, "done", "record_event")
    for n, sid in enumerate(plan["steps"][:5]):
        add(f"fx-s{n}", _at(rnd, TODAY, 7, 9), sid, "done" if n < 4 else "skipped", "record_event")
    fixed = len(out)

    # Habit dones and skips, day by day. Today is half done: only Morning and count Habits, before ten o'clock.
    today_events, older = [], []
    for offset in range(days):
        day = first + timedelta(days=offset)
        bucket = today_events if day == TODAY else older
        for h in plan["habits"]:
            if not _scheduled(h, day):
                continue
            if h["mode"] == "time_slots":
                for slot in h["slots"]:
                    if day == TODAY and slot != "Morning":
                        continue
                    roll = rnd.random()
                    hours = (5, 9) if day == TODAY else SLOT_HOURS[slot]
                    if roll < h["p"]:
                        bucket.append((h["id"], "done", slot, _at(rnd, day, *hours)))
                    elif roll < h["p"] + 0.1:
                        bucket.append((h["id"], "skipped", slot, _at(rnd, day, *hours)))
            else:
                for _ in range(h["target"]):
                    if rnd.random() < h["p"] * (0.6 if day == TODAY else 1.0):
                        bucket.append(
                            (h["id"], "done", None, _at(rnd, day, 5, 9) if day == TODAY else _at(rnd, day, 6, 21))
                        )
    base_wanted = need - n_rev - n_agent - n_ack - n_ai - fixed - len(today_events)
    if len(older) > base_wanted:
        older = rnd.sample(older, base_wanted)
    daily_count = [h["id"] for h in plan["habits"] if h["mode"] == "count" and h["schedule"]["kind"] == "daily"]
    while len(older) < base_wanted:  # a top-up, only if the draw fell short: one more Done on a daily count Habit
        day = TODAY - timedelta(days=rnd.randint(1, days - 1))
        older.append((rnd.choice(daily_count), "done", None, _at(rnd, day, 6, 21)))
    for n, (node, kind, slot, at) in enumerate(today_events + older):
        add(f"b{n}", at, node, kind, "record_event", slot=slot)
    base_dones = [e for e in out if e["uid"].startswith("b") and e["kind"] == "done" and e["day"] < TODAY]

    for n, done in enumerate(rnd.sample(base_dones, n_rev)):  # reversed: the Done is undone a little later the same day
        add(f"u{n}", done["at"] + timedelta(minutes=rnd.randint(1, 30)), done["node"], "undone", "reverse_event",
            reverses=done["uid"])  # fmt: skip
    habit_ids = [h["id"] for h in plan["habits"]]
    for n in range(n_agent):
        recent = n < 8  # eight agent dones from yesterday and today wait for an acknowledgement
        day = TODAY - timedelta(days=n % 2) if recent else TODAY - timedelta(days=rnd.randint(3, days - 1))
        hours = (5, 9) if day == TODAY else (6, 18)
        add(f"a{n}", _at(rnd, day, *hours), rnd.choice(habit_ids), "done", "record_event", actor="agent:x", via="cli")
    agent_dones = [e for e in out if e["uid"].startswith("a")]
    for n, done in enumerate(rnd.sample(agent_dones[8:], n_ack)):
        add(f"k{n}", done["at"] + timedelta(hours=1), done["node"], "acknowledged", "acknowledge",
            outcome="accepted" if n % 6 else "reopened", acknowledges=done["uid"])  # fmt: skip
    for n in range(n_ai):
        recent = n < 12  # 12 in the last three days, above the seen mark; the others long before it
        day = TODAY - timedelta(days=n % 3) if recent else TODAY - timedelta(days=rnd.randint(4, days - 1))
        h = rnd.choice(plan["habits"])
        slot = rnd.choice(h["slots"]) if h["mode"] == "time_slots" else None
        add(f"i{n}", _at(rnd, day, 5, 9) if day == TODAY else _at(rnd, day, 6, 21), h["id"], "done", "record_event",
            via="ai:c-test", slot=slot)  # fmt: skip
    assert len(out) == need, (len(out), need)
    return out, rolled


# ---------------------------------------------------------------- the store
INSERT_EVENTS = (
    "UNWIND $rows AS r MATCH (t:Node {id: r.target}) CREATE (e:Event) SET e = r.props CREATE (e)-[:ON]->(t) "
    "RETURN count(e) AS n"
)
LINK_EVENTS = {
    "REVERSES": "UNWIND $rows AS r MATCH (a:Event {id: r.a}), (b:Event {id: r.b}) CREATE (a)-[:REVERSES]->(b) RETURN count(*) AS n",
    "ACKNOWLEDGES": "UNWIND $rows AS r MATCH (a:Event {id: r.a}), (b:Event {id: r.b}) CREATE (a)-[:ACKNOWLEDGES]->(b) RETURN count(*) AS n",
}


def build_store(path, total=TOTAL, days=DAYS):
    """Build the store at `path` and return a dict of what it holds. Prints its own build time."""
    from intendora import loader
    from intendora.store import open_store

    started = time.perf_counter()
    rnd = random.Random(SEED)
    data, plan = build_grid(rnd)
    store = open_store(str(path))
    loader.load_grid(store, data, now=LOADED_AT)
    loaded = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    assert store.query("MATCH (m:Meta {key: 'schema'}) RETURN m.seq AS seq")[0]["seq"] == loaded
    events, rolled = plan_events(plan, rnd, total, days, loaded)
    events.sort(key=lambda e: (e["at"], e["uid"]))
    ids = {}
    for seq, e in enumerate(events, start=loaded + 1):
        e["seq"], ids[e["uid"]] = seq, f"e-perf-{seq:06d}"
    rows = []
    for e in events:
        props = {"id": ids[e["uid"]], "seq": e["seq"], "kind": e["kind"], "op": e["op"], "at": e["at"], "day": e["day"],
                 "actor": e["actor"], "via": e["via"], "idempotency_key": f"perf-{e['seq']:06d}", "node_id": e["node"],
                 "after_json": json.dumps({"command": {"node_id": e["node"], "kind": e["kind"], "time_slot": e["slot"]}})}  # fmt: skip
        if e["slot"] is not None:
            props["time_slot"] = e["slot"]
        if e["outcome"] is not None:
            props["outcome"] = e["outcome"]
        rows.append({"target": e["node"], "props": props})
    for start in range(0, len(rows), BATCH):
        batch = rows[start : start + BATCH]
        store.transaction(lambda tx, b=batch: tx.query(INSERT_EVENTS, {"rows": b}))
    for link, field in (("REVERSES", "reverses"), ("ACKNOWLEDGES", "acknowledges")):
        pairs = [{"a": ids[e["uid"]], "b": ids[e[field]]} for e in events if e[field]]
        for start in range(0, len(pairs), BATCH):
            batch = pairs[start : start + BATCH]
            store.transaction(lambda tx, b=batch, q=LINK_EVENTS[link]: tx.query(q, {"rows": b}))
    recent_ai = sorted(e["seq"] for e in events if e["via"] == "ai:c-test" and e["day"] >= TODAY - timedelta(days=2))
    seen = max(e["seq"] for e in events if e["seq"] < recent_ai[0])
    store.query(
        "MATCH (m:Meta {key: 'schema'}) SET m.seq = $seq, m.rolled_through = $day", {"seq": total, "day": TODAY}
    )
    store.query("MATCH (s:Settings {key: 'settings'}) SET s.ai_seen_through_seq = $seen", {"seen": seen})
    moved = [
        {"id": sid, "day": day} for sid, day in rolled
    ]  # a Step done on an earlier day has left its square (AD-17)
    store.query(
        "UNWIND $rows AS r MATCH (s:Node {id: r.id})-[l:SUPPORTS]->(:Node) WHERE l.position IS NOT NULL "
        "SET l.position_was = l.position, l.left_grid_on = r.day REMOVE l.position RETURN count(l) AS n",
        {"rows": moved},
    )
    held = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    store.close()
    build_seconds = time.perf_counter() - started
    assert held == total, (held, total)
    size = sum(os.path.getsize(os.path.join(root, f)) for root, _d, files in os.walk(path) for f in files)
    kinds = {}
    for e in events:
        key = (
            e["actor"] if e["actor"] != "person" else "person",
            e["via"] if e["via"].startswith("ai:") else "",
            e["kind"],
        )
        kinds[key] = kinds.get(key, 0) + 1
    return {"path": str(path), "build_seconds": build_seconds, "size_bytes": size, "events": held, "loaded_events": loaded,
            "write_targets": plan["write_targets"], "seen_mark": seen, "kinds": kinds, "rolled_steps": len(rolled)}  # fmt: skip


def describe(info):
    lines = [f"perf store: built in {info['build_seconds']:.1f} s, {info['size_bytes'] / 1e6:.1f} MB on disk, "
             f"{info['events']} events ({info['loaded_events']} from the loader), seen mark {info['seen_mark']}"]  # fmt: skip
    for (actor, via, kind), n in sorted(info["kinds"].items()):
        lines.append(f"  {actor:9} {via:9} {kind:13} {n:6}")
    return "\n".join(lines)


def copy_store(src, dst):
    """A private copy of the closed template store, so each test starts from the same 50,000 events."""
    if os.path.isdir(src):
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)
