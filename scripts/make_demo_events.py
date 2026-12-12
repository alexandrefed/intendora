"""Write the demo's synthetic history into one committed-format store.

    python scripts/make_demo_events.py --grid build|doug --store <folder>

The history is plain Dones ending the day before the store's fixed anchor day (16 days for build, 21 for doug): one Done
on each Habit that is due, with a plain gap now and then, and some Steps done on the way (the first Step only, for doug). Each one goes through the same record operation a tap uses, as the person's
Done, with `via` "demo_generator" and a note saying it is synthetic. Nothing is random, and a rerun on the same store
changes nothing (every event has a fixed idempotency key).
"""

import argparse
import datetime
import json
import pathlib
import sys
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from intendora.demo import NOTE, VIA  # noqa: E402
from intendora.ops import Invalid, Refused, record, reflect  # noqa: E402
from intendora.store import open_store  # noqa: E402

ANCHORS = {"build": datetime.date(2026, 11, 20), "doug": datetime.date(2026, 12, 7)}
# The weekday slot of the plain gaps: Doug's last day is never one (he did it yesterday), the build plan's keeps its old pattern.
GAP_DAY = {"build": 6, "doug": 5}
HISTORY_DAYS = {"build": 16, "doug": 21}
# Four mornings of the week before the anchor, each with one invented line, written the way the morning strip writes it: `days back from the anchor: line`.
MORNING_LINES = {
    2: ("went_well", "Cooked on time and sat down to eat."),
    3: ("sleep", "Slept badly, but supper still happened."),
    5: ("differently", "Start the shopping list the evening before."),
    6: ("went_well", "A quiet walk after the market."),
}
# Doug's history has one Step done, the first, well into it; the build plan's has a Step every fourth day.
STEP_DAYS = {"build": lambda s: 3 + 4 * s, "doug": lambda s: 14 if s == 0 else -1}


def at(day, zone, minutes):
    return datetime.datetime.combine(day, datetime.time(8, 0), tzinfo=ZoneInfo(zone)) + datetime.timedelta(
        minutes=minutes
    )


def write_history(store, name, data):
    zone = data["settings"]["time_zone"]
    last = ANCHORS[name] - datetime.timedelta(days=1)
    days = HISTORY_DAYS[name]
    first = last - datetime.timedelta(days=days - 1)
    habits = [n["id"] for n in data["nodes"] if n["type"] == "Habit"]
    steps = [n["id"] for n in data["nodes"] if n["type"] == "Step"]
    for i in range(days):
        day = first + datetime.timedelta(days=i)
        minute = 0
        for h, habit in enumerate(habits):
            if (i + h) % 7 == GAP_DAY[name]:  # a plain gap now and then
                continue
            minute += 7
            _try(store, habit, f"demo-{day}-{habit}", at(day, zone, minute))
        for s, step in enumerate(steps):
            if i == STEP_DAYS[name](s) and i < days - 1:
                minute += 7
                _try(store, step, f"demo-{day}-{step}", at(day, zone, minute))


def write_mornings(store, name, data):
    """The review's first screen needs a week to show: one `save_reflection` per line, made on the morning after its day."""
    zone = data["settings"]["time_zone"]
    for back, (line, words) in MORNING_LINES.items():
        about = ANCHORS[name] - datetime.timedelta(days=back)
        body = {line: words, "idempotency_key": f"demo-morning-{about}"}
        reflect.save_reflection(
            store, body, actor="person", via=VIA, now=at(about + datetime.timedelta(days=1), zone, 30)
        )


def _try(store, node_id, key, moment):
    body = {"kind": "done", "node_id": node_id, "idempotency_key": key, "note": NOTE}
    try:  # noqa: SIM105
        record.record_event(store, body, actor="person", via=VIA, now=moment)
    except (Refused, Invalid):  # resting that day, or waiting for its turn: the history simply has no Done there
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--grid", required=True, choices=sorted(ANCHORS), help="which demo grid the store was built from")
    ap.add_argument("--store", required=True, help="the folder of an existing store")
    args = ap.parse_args(argv)
    folder = pathlib.Path(args.store)
    if not folder.exists():
        sys.exit(f"there is no store at {folder}")
    data = json.loads((ROOT / "demo" / f"{args.grid}-grid.json").read_text("utf-8"))
    store = open_store(str(folder))
    try:
        write_history(store, args.grid, data)
        write_mornings(store, args.grid, data)
        store.query(
            "MATCH (m:Meta {key: 'schema'}) SET m.demo_anchor_day = $d RETURN count(m) AS n", {"d": ANCHORS[args.grid]}
        )
    finally:
        store.close()


if __name__ == "__main__":
    main()
