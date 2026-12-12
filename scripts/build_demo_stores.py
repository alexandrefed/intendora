"""Write the two committed demo stores, `store-build` and `store-doug`, from the two demo grids.

    python scripts/build_demo_stores.py --out demo

Each store holds its grid and its synthetic history (16 days for build, 21 for doug) (written by make_demo_events.py) ending the day before its fixed anchor day: one Done on each Habit that
is due that day, and a few Steps done on the way. Nothing is random: the same grids always give the same content, so a
rebuilt store matches the committed one. `intendora demo` copies a store and moves its dates to today.
"""

import argparse
import datetime
import json
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import make_demo_events  # noqa: E402

from intendora import loader, schema  # noqa: E402
from intendora.store import open_store  # noqa: E402

ANCHORS = make_demo_events.ANCHORS
HISTORY_DAYS = make_demo_events.HISTORY_DAYS


def build_one(name, out):
    data = json.loads((ROOT / "demo" / f"{name}-grid.json").read_text("utf-8"))
    zone = data["settings"]["time_zone"]
    anchor = ANCHORS[name]
    first = anchor - datetime.timedelta(days=HISTORY_DAYS[name])  # the history ends the day before the anchor
    target = out / f"store-{name}"
    if target.exists():
        shutil.rmtree(target)
    out.mkdir(parents=True, exist_ok=True)
    store = open_store(str(target))
    try:
        schema.ensure(store)
        loader.load_grid(
            store, data, actor="person", now=make_demo_events.at(first - datetime.timedelta(days=1), zone, 0)
        )
    finally:
        store.close()
    make_demo_events.main(["--grid", name, "--store", str(target)])
    mark_the_setup_finished(target, anchor)


def mark_the_setup_finished(target, anchor):
    """A grid loaded from a grid file never went through the setup, so no record said it was finished and Setup questions opened the first
    question on a grid that already has its goal. A real finished setup records the day it finished (`setup_complete_on`): the demo does the same,
    two days before its anchor day (the morning strip is due, no later part of the setup is due yet)."""
    store = open_store(str(target))
    try:
        store.query(
            "MATCH (s:Settings {key: 'settings'}) SET s.setup_complete_on = $day RETURN s.key AS key",
            {"day": anchor - datetime.timedelta(days=2)},
        )
    finally:
        store.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, help="the folder that receives store-build and store-doug")
    args = ap.parse_args()
    out = pathlib.Path(args.out).resolve()
    for name in ANCHORS:
        build_one(name, out)
        print(f"wrote {out / f'store-{name}'}")


if __name__ == "__main__":
    main()
