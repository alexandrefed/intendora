"""Write the demo's synthetic history into one committed-format store.

    python scripts/make_demo_events.py --grid build|ohtani --store <folder>

The history is 16 days of plain Dones ending the day before the store's fixed anchor day: one Done on each Habit that
is due, and a few Steps done on the way. Each one goes through the same record operation a tap uses, as the person's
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
from intendora.ops import Invalid, Refused, record  # noqa: E402
from intendora.store import open_store  # noqa: E402

ANCHORS = {"build": datetime.date(2026, 11, 20), "ohtani": datetime.date(2011, 9, 14)}
HISTORY_DAYS = 16


def at(day, zone, minutes):
    return datetime.datetime.combine(day, datetime.time(8, 0), tzinfo=ZoneInfo(zone)) + datetime.timedelta(
        minutes=minutes
    )


def write_history(store, name, data):
    zone = data["settings"]["time_zone"]
    last = ANCHORS[name] - datetime.timedelta(days=1)
    first = last - datetime.timedelta(days=HISTORY_DAYS - 1)
    habits = [n["id"] for n in data["nodes"] if n["type"] == "Habit"]
    steps = [n["id"] for n in data["nodes"] if n["type"] == "Step"]
    for i in range(HISTORY_DAYS):
        day = first + datetime.timedelta(days=i)
        minute = 0
        for h, habit in enumerate(habits):
            if (i + h) % 7 == 6:  # a plain gap now and then
                continue
            minute += 7
            _try(store, habit, f"demo-{day}-{habit}", at(day, zone, minute))
        for s, step in enumerate(steps):
            if i == 3 + 4 * s and i < HISTORY_DAYS - 1:
                minute += 7
                _try(store, step, f"demo-{day}-{step}", at(day, zone, minute))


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
        store.query(
            "MATCH (m:Meta {key: 'schema'}) SET m.demo_anchor_day = $d RETURN count(m) AS n", {"d": ANCHORS[args.grid]}
        )
    finally:
        store.close()


if __name__ == "__main__":
    main()
