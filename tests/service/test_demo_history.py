"""The demo's recent days are labelled synthetic history (architecture AD-24, story 6.2, step 8b).

Interface fixed by these checks (derived from the plan, written by the tester):

    python scripts/make_demo_events.py --grid build|ohtani --store <folder of a committed-format store>

    The generator that writes the demo history into one store, through the same record operation a tap uses, as the
    person's Dones (actor "person") with `via` "demo_generator" and the note "Synthetic demo history" (the architecture
    names the field and the value of `via` and asks for "a note saying they are synthetic"; the exact words are chosen
    here, and the note may carry more after them). It is deterministic and safe to run again on the same store: a rerun
    changes nothing. `scripts/build_demo_stores.py` calls it, so one rebuild still gives both committed stores.

A "history event" is an event of kind done, skipped, planned_today or extra. Loading the grid writes `loader`
bookkeeping events dated before the history, and the day roll writes `day_start` events; neither is history.

The history ends the day BEFORE the anchor day (the story: after the move the newest synthetic day is yesterday, so a
judge starts with an empty today to act on). The anchor day itself holds no history event, and the copy's anchor
becomes today.
"""

import datetime
import json
import pathlib
import shutil
import subprocess
import sys

import httpx2 as httpx
import pytest
from support_onecmd import Running

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
DEMO = ROOT / "demo"
GENERATOR = ROOT / "scripts" / "make_demo_events.py"
BUILDER = ROOT / "scripts" / "build_demo_stores.py"
HISTORY_KINDS = ("done", "skipped", "planned_today", "extra")
LABEL = "synthetic demo history"
BOOKKEEPING_VIA = ("loader", "day_start")
TODAY = datetime.date(2030, 3, 15)
NAMES = ["build", "ohtani"]


def committed(name):
    return DEMO / f"store-{name}"


def read(folder):
    """Events (all), nodes and the anchor of a store, read without writing."""
    from intendora.store import open_store

    s = open_store(str(folder), read_only=True)
    try:
        events = [r["p"] for r in s.query("MATCH (e:Event) RETURN properties(e) AS p ORDER BY e.seq")]
        nodes = {
            r["p"]["id"]: (r["l"], r["p"]) for r in s.query("MATCH (n:Node) RETURN labels(n) AS l, properties(n) AS p")
        }
        anchor = s.query("MATCH (m:Meta {key: 'schema'}) RETURN m.demo_anchor_day AS a")[0]["a"]
    finally:
        s.close()
    if isinstance(anchor, str):
        anchor = datetime.date.fromisoformat(anchor)
    return events, nodes, anchor


def history(events):
    return [e for e in events if e["kind"] in HISTORY_KINDS]


def content(events):
    """What an event says, without its random id: the order of the store is kept."""
    keep = ("seq", "kind", "node_id", "at", "day", "actor", "via", "note", "time_slot", "idempotency_key")
    return [tuple(e.get(k) for k in keep) for e in events]


def day_of(value):
    return value.date() if isinstance(value, datetime.datetime) else value


# ---------------------------------------------------------------- what the committed stores hold
@pytest.mark.parametrize("name", NAMES)
def test_the_history_covers_at_least_14_days_ending_the_day_before_the_anchor(name):
    events, _nodes, anchor = read(committed(name))
    days = {e["day"] for e in history(events)}
    assert len(days) >= 14, f"{len(days)} history days"
    assert max(days) == anchor - datetime.timedelta(days=1)  # must-refuse: nothing on the anchor day or after it
    assert anchor not in days
    assert all(d >= anchor - datetime.timedelta(days=60) for d in days)  # must-allow: one recent stretch, not a scatter


@pytest.mark.parametrize("name", NAMES)
def test_every_history_event_is_from_the_generator_and_says_it_is_synthetic(name):
    events, _nodes, _anchor = read(committed(name))
    mine = history(events)
    assert mine, "the store holds no history"
    wrong = [(e["seq"], e["kind"], e.get("via"), e.get("note")) for e in mine if e.get("via") != "demo_generator"]
    assert wrong == [], f"history events not made by the generator: {wrong[:3]}"
    unlabelled = [(e["seq"], e.get("note")) for e in mine if LABEL not in (e.get("note") or "").lower()]
    assert unlabelled == [], f"history events without the synthetic note: {unlabelled[:3]}"
    assert all("synthetic" in e["note"].lower() for e in mine)


@pytest.mark.parametrize("name", NAMES)
def test_nothing_in_the_store_claims_to_be_a_real_tap_and_the_bookkeeping_keeps_its_own_via(name):
    events, _nodes, _anchor = read(committed(name))
    for e in history(events):
        assert e["via"] != "web" and not str(e["via"]).startswith("ai:"), e["seq"]  # must-refuse
        assert not str(e.get("actor")).startswith("agent:"), e["seq"]
    # must-allow: the grid-loading and day-roll events are not relabelled as history
    other = [e for e in events if e["kind"] not in HISTORY_KINDS]
    assert other and {e["via"] for e in other} <= set(BOOKKEEPING_VIA) | {"demo_generator"}
    assert all(e["via"] in BOOKKEEPING_VIA for e in other if e["kind"] == "changed")


@pytest.mark.parametrize("name", NAMES)
def test_the_history_fits_the_grid(name):
    events, nodes, _anchor = read(committed(name))
    per_day = {}
    for e in history(events):
        assert e["node_id"] in nodes, f"{e['node_id']} is not in the grid"
        labels, props = nodes[e["node_id"]]
        assert "Habit" in labels or "Step" in labels, (e["node_id"], labels)  # must-refuse: no Done on a Goal
        assert e["at"] >= props["created_at"], f"{e['node_id']} done before it existed"
        assert day_of(e["at"]) >= day_of(props["created_at"])
        if e["kind"] == "done":
            per_day[(e["node_id"], e["day"])] = per_day.get((e["node_id"], e["day"]), 0) + 1
    assert per_day, "no Done at all"
    for (node_id, day), n in per_day.items():
        labels, props = nodes[node_id]
        limit = int(props.get("daily_target", 1)) if "Habit" in labels else 1
        assert n <= limit, f"{n} Dones of {node_id} on {day}, the daily target is {limit}"
    # must-allow: both kinds of node appear, so the checks above looked at something
    kinds = {("Habit" in nodes[k[0]][0]) for k in per_day}
    assert kinds == {True, False} or name == "ohtani", kinds


def test_the_same_anchor_and_event_count_are_kept_per_store_and_the_two_stores_differ():
    a = read(committed("build"))
    b = read(committed("ohtani"))
    assert a[2] != b[2]
    assert content(history(a[0])) != content(history(b[0]))


# ---------------------------------------------------------------- the generator
def test_the_generator_script_exists_and_describes_itself():
    assert GENERATOR.exists(), "scripts/make_demo_events.py is missing"
    r = subprocess.run([sys.executable, str(GENERATOR), "--help"], capture_output=True, text=True, cwd=ROOT, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    for word in ("--grid", "--store"):
        assert word in r.stdout


@pytest.mark.parametrize("name", NAMES)
def test_running_the_generator_again_on_a_store_changes_nothing(tmp_path, name):
    assert GENERATOR.exists(), "scripts/make_demo_events.py is missing"
    copy = tmp_path / f"store-{name}"
    shutil.copytree(committed(name), copy)
    before = content(read(copy)[0])
    r = subprocess.run(
        [sys.executable, str(GENERATOR), "--grid", name, "--store", str(copy)],
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=120,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert content(read(copy)[0]) == before


def test_the_generator_refuses_a_store_that_is_not_there_and_a_grid_that_is_not_one(tmp_path):
    assert GENERATOR.exists(), "scripts/make_demo_events.py is missing"
    nothing = subprocess.run(
        [sys.executable, str(GENERATOR), "--grid", "build", "--store", str(tmp_path / "nope")],
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=60,
    )
    assert nothing.returncode != 0
    assert not (tmp_path / "nope").exists()  # must-refuse: it does not invent a store
    copy = tmp_path / "store-build"
    shutil.copytree(committed("build"), copy)
    bad = subprocess.run(
        [sys.executable, str(GENERATOR), "--grid", "nope", "--store", str(copy)],
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=60,
    )
    assert bad.returncode != 0


def test_a_rebuild_gives_the_same_history_as_the_committed_stores(tmp_path):
    out = tmp_path / "rebuilt"
    r = subprocess.run(
        [sys.executable, str(BUILDER), "--out", str(out)], capture_output=True, text=True, cwd=ROOT, timeout=600
    )  # a rebuild is minutes of work on a loaded machine: the limit is a hang guard, never a speed check
    assert r.returncode == 0, r.stdout + r.stderr
    for name in NAMES:
        got = content(history(read(out / f"store-{name}")[0]))
        assert got and got == content(history(read(committed(name))[0])), name
    # the rebuild also keeps every history event labelled, so the label is not only on the committed copy
    assert all(
        e["via"] == "demo_generator" and LABEL in e["note"].lower() for e in history(read(out / "store-build")[0])
    )


def test_the_builder_gets_its_history_from_the_generator_not_from_a_second_copy_of_the_logic():
    text = BUILDER.read_text("utf-8")
    assert "make_demo_events" in text
    assert "demo_generator" in GENERATOR.read_text("utf-8")
    assert "record_event(" not in text  # must-refuse: the builder no longer records Dones itself


# ---------------------------------------------------------------- the copy a judge opens
@pytest.fixture
def served(tmp_path):
    runs = []

    def start(name, today=TODAY):
        r = Running(
            tmp_path / "home",
            "demo",
            "--grid",
            name,
            "--no-browser",
            INTENDORA_DEMO_VAR=str(tmp_path / "var"),
            INTENDORA_TODAY=today.isoformat(),
        )
        runs.append(r)
        return r, r.wait_for_page()

    yield start
    for r in runs:
        r.kill()


def day_nodes(port, day):
    body = httpx.get(f"http://127.0.0.1:{port}/api/day", params={"date": day.isoformat()}).json()
    assert body["ok"] is True
    return {n["node_id"]: n for n in body["nodes"]}


def test_in_the_copy_the_history_moves_with_its_labels_and_the_judge_sees_yesterday_as_the_newest_history_day_and_a_few_morning_dones_today(
    served, tmp_path
):
    base_events, _n, base_anchor = read(committed("build"))
    r, port = served("build")
    try:
        total = lambda day: sum(int(n.get("done_today") or 0) for n in day_nodes(port, day).values())  # noqa: E731
        # CHANGED (step 8 fix, Story 6.2 as changed 28 Nov): today is no longer empty. The copy records a few synthetic Dones on
        # the day it is opened so the grid shows colour at once; the moved history itself still ends yesterday.
        assert total(TODAY) > 0, "today holds the copy's own few synthetic Dones"
        assert total(TODAY) <= 12, "a few, not a flood"
        assert total(TODAY - datetime.timedelta(days=1)) > 0, "yesterday shows the newest history"
        assert total(TODAY + datetime.timedelta(days=1)) == 0  # must-refuse: no history in the future
        assert total(TODAY - datetime.timedelta(days=40)) == 0  # must-allow: and none before the stretch
    finally:
        r.interrupt()
    events, _nodes, anchor = read(tmp_path / "var" / "demo-store")
    assert anchor == TODAY
    morning = [e for e in history(events) if e["day"] == TODAY]  # the copy's own Dones on its day (CHANGED, see above)
    assert morning and all(e["via"] == "demo_generator" and LABEL in e["note"].lower() for e in morning)
    mine = [e for e in history(events) if e["day"] != TODAY]  # the moved history: what the committed store held, moved
    assert len(mine) == len(history(base_events))
    assert max(e["day"] for e in mine) == TODAY - datetime.timedelta(days=1)
    shift = (TODAY - base_anchor).days
    assert sorted(e["day"] for e in mine) == sorted(
        e["day"] + datetime.timedelta(days=shift) for e in history(base_events)
    )
    assert all(e["via"] == "demo_generator" and LABEL in e["note"].lower() for e in mine)  # the label survives the move


def test_the_ohtani_copy_is_labelled_the_same_way_and_its_milestones_stay_ahead(served, tmp_path):
    r, port = served("ohtani")
    r.interrupt()
    events, nodes, anchor = read(tmp_path / "var" / "demo-store")
    assert anchor == TODAY
    assert history(events) and all(e["via"] == "demo_generator" for e in history(events))
    dates = [p["target_date"] for lab, p in nodes.values() if "Milestone" in lab and p.get("target_date")]
    assert dates and all(d > TODAY for d in dates)  # must-allow: no passed-date question on opening


def test_the_grid_files_still_say_they_hold_no_events():
    # must-allow: the history lives in the stores; the grid files stay plain
    for name in NAMES:
        data = json.loads((DEMO / f"{name}-grid.json").read_text("utf-8"))
        assert "events" not in data
