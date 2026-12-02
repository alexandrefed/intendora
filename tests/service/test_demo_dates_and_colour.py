"""The demo fix after the step 8 review: findings 1, 2, 3, 4 and 8, and Story 6.2 as changed on 28 Nov (step 8 fix piece).

Interface fixed by these checks (derived from the review and the changed story; written by the tester, the builder never edits tests/):

  * Every check that needs a clock runs the real command in a child process whose machine clock and service clock are faked
    (`support_demo_clock.Clocked`): the machine sits in America/Los_Angeles, the service clock is `intendora.day.now_in`.
    A fix that reads the time from somewhere else (not `now_in`, not the machine's date) cannot be seen by these checks.
  * Finding 1 / Story 6.2: after the copy is made on day T, the copy holds a few synthetic Dones on T. Each is a `done` event,
    actor "person", via `demo_generator`, a note saying `synthetic demo history`, day T, at before the copy's own now.
    None on the node the day read marks `suggested_next`. At least one square shows a colour level above 0, and not every
    Habit is complete. Only a copy made by the demo path gets them: a plain load of a grid, a person's store, a blank start
    and the committed stores never do.
  * Finding 2: with no INTENDORA_TODAY, T is the grid's own zone's today (day start included), not the machine's date.
    `/api/day` without a date answers T, and the newest synthetic history day is T minus one.
  * Finding 3: `intendora start --demo` serves the same Ohtani grid as `demo/ohtani-grid.json` (nodes, reasons with their
    `reason_source`), with the history, the date shift and the demo flag (`GET /demo` answers there, as in `intendora demo`).
  * Finding 4: the Ohtani grid file carries spread placeholder dates and a dated centre Goal.
  * Finding 8: `intendora demo` prints the entry screen's address first when no `--grid` is named.
"""

import datetime
import hashlib
import json
import pathlib
import re
import shutil

import httpx2 as httpx
import pytest
from support_demo_clock import Clocked
from support_onecmd import Running

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
DEMO = ROOT / "demo"
PACKED = ROOT / "src" / "intendora" / "demo" / "ohtani-grid.json"
LABEL = "synthetic demo history"
DAY1 = datetime.timedelta(days=1)
UTC = datetime.UTC

# (grid, a moment when the machine (Los Angeles) and the grid's zone agree on the date, that date)
SAME_DAY = [
    ("build", "2030-03-15T15:00:00+01:00", datetime.date(2030, 3, 15)),
    ("ohtani", "2030-03-15T20:00:00+09:00", datetime.date(2030, 3, 15)),
]
# a moment when the machine's date is one day behind the grid's zone: the grid's day is the 16th, the machine's the 15th
ZONE_AHEAD = [
    (
        "ohtani",
        "2030-03-15T20:00:00+00:00",
        datetime.date(2030, 3, 16),
    ),  # Tokyo 05:00 on the 16th, Los Angeles 13:00 on the 15th
    (
        "build",
        "2030-03-16T04:00:00+00:00",
        datetime.date(2030, 3, 16),
    ),  # Paris 05:00 on the 16th, Los Angeles 21:00 on the 15th
]


def committed(name):
    return DEMO / f"store-{name}"


def tree_hash(folder):
    h = hashlib.sha256()
    for p in sorted(pathlib.Path(folder).rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(folder)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def read(folder):
    """Events (in order) and nodes of a store, read without writing."""
    from intendora.store import open_store

    s = open_store(str(folder), read_only=True)
    try:
        events = [r["p"] for r in s.query("MATCH (e:Event) RETURN properties(e) AS p ORDER BY e.seq")]
        nodes = {
            r["p"]["id"]: (r["l"], r["p"]) for r in s.query("MATCH (n:Node) RETURN labels(n) AS l, properties(n) AS p")
        }
        links = [
            r for r in s.query("MATCH (a:Node)-[r:SUPPORTS]->(b:Node) RETURN a.id AS a, b.id AS b, properties(r) AS p")
        ]
    finally:
        s.close()
    return events, nodes, links


def day_of(value):
    return value.date() if isinstance(value, datetime.datetime) else value


def morning_dones(events, today):
    return [e for e in events if e["kind"] == "done" and day_of(e["day"]) == today and e.get("via") == "demo_generator"]


@pytest.fixture
def runs():
    made = []
    yield made
    for r in made:
        r.kill()


def clocked_demo(runs, tmp_path, fake_now, *args):
    r = Clocked(tmp_path / "home", fake_now, "demo", "--no-browser", *args, INTENDORA_DEMO_VAR=str(tmp_path / "var"))
    runs.append(r)
    return r, r.wait_for_page()


def api_day(port):
    body = httpx.get(f"http://127.0.0.1:{port}/api/day").json()
    assert body["ok"] is True
    return body


# ---------------------------------------------------------------- (1) the copy's own synthetic Dones on T
@pytest.mark.parametrize("grid,fake_now,today", SAME_DAY)
def test_the_copy_holds_a_few_synthetic_dones_on_the_day_it_is_opened_all_before_its_own_now(
    runs, tmp_path, grid, fake_now, today
):
    r, port = clocked_demo(runs, tmp_path, fake_now, "--grid", grid)
    assert api_day(port)["day"] == today.isoformat()  # must-allow: the day the machine and the grid agree on
    now_at_read = r.now()
    assert r.interrupt() == 0
    events, nodes, _links = read(tmp_path / "var" / "demo-store")
    mine = morning_dones(events, today)
    assert 2 <= len(mine) <= 12, f"{len(mine)} synthetic Dones on {today}: a few, not none and not a flood"
    for e in mine:
        assert e["actor"] == "person" and LABEL in (e.get("note") or "").lower(), e
        assert e["at"].astimezone(UTC) < now_at_read.astimezone(UTC), f"{e['at']} is not before the copy's own now"
        labels, _props = nodes[e["node_id"]]
        assert "Habit" in labels or "Step" in labels, (e["node_id"], labels)  # a Done lands on a Habit or a Step
    # must-refuse: nothing on any day after T, and nothing but the demo generator wrote a Done on T
    assert all(day_of(e["day"]) <= today for e in events if e["kind"] == "done")
    others = [
        e for e in events if e["kind"] == "done" and day_of(e["day"]) == today and e.get("via") != "demo_generator"
    ]
    assert others == []


@pytest.mark.parametrize("grid,fake_now,today", SAME_DAY)
def test_the_day_read_shows_colour_not_on_the_suggested_next_square_and_not_every_habit_done(
    runs,
    tmp_path,
    grid,
    fake_now,
    today,  # noqa: ARG001
):
    _r, port = clocked_demo(runs, tmp_path, fake_now, "--grid", grid)
    nodes = api_day(port)["nodes"]
    assert any(n["level"] > 0 for n in nodes), "no square has a colour level above 0"
    suggested = [n for n in nodes if n["suggested_next"]]
    assert suggested, "the day read names no Suggested next square, so the check below proves nothing"
    assert all(n["done_today"] == 0 and n["level"] == 0 for n in suggested), "the judge's first Done must stay theirs"
    habits = [n for n in nodes if n["type"] == "habit" and n["target"]]
    assert habits and any(n["done_today"] < n["target"] for n in habits), "every Habit is done: readiness would lie"
    assert any(
        n["done_today"] == 0 for n in nodes if n["type"] != "goal"
    )  # must-allow: and some squares are still open


@pytest.mark.parametrize("grid,fake_now,today", SAME_DAY)
def test_the_committed_store_is_unchanged_and_the_moved_history_is_exactly_the_old_one_plus_the_new_dones(
    runs, tmp_path, grid, fake_now, today
):
    before = tree_hash(committed(grid))
    base_events, _n, _l = read(committed(grid))
    _r, _port = clocked_demo(runs, tmp_path, fake_now, "--grid", grid)
    runs[-1].interrupt()
    assert tree_hash(committed(grid)) == before  # must-refuse: the committed store is never written
    events, _nodes, _links = read(tmp_path / "var" / "demo-store")
    mine = morning_dones(events, today)
    assert mine
    rest = [e for e in events if e not in mine]
    assert len(rest) == len(base_events), "the copy's other events are not the committed ones moved"
    assert all(day_of(e["day"]) < today for e in rest if e["kind"] in ("done", "skipped", "planned_today", "extra"))
    assert len(events) == len(base_events) + len(mine)  # must-allow: nothing else was added or taken away


def test_choosing_a_grid_on_the_entry_screen_gives_the_same_morning_dones(runs, tmp_path):
    fake = "2030-03-15T20:00:00+09:00"
    r, port = clocked_demo(runs, tmp_path, fake, "--grid", "build")
    base = f"http://127.0.0.1:{port}"
    res = httpx.post(f"{base}/demo/choose", data={"grid": "ohtani"}, headers={"Origin": base}, follow_redirects=False)
    assert res.status_code == 303
    assert any(n["level"] > 0 for n in api_day(port)["nodes"])
    r.interrupt()
    events, nodes, _l = read(tmp_path / "var" / "demo-store")
    assert "g-first-pick" in nodes  # the Ohtani copy is the one served
    assert morning_dones(events, datetime.date(2030, 3, 15))


def test_a_blank_start_a_plain_load_and_a_persons_store_never_get_them(runs, tmp_path):
    from intendora import loader, schema
    from intendora.store import open_store

    # must-refuse: a plain load of the grid writes only its own bookkeeping, no Done by the generator
    store = open_store(str(tmp_path / "plain"))
    try:
        schema.ensure(store)
        loader.load_grid(store, json.loads((DEMO / "build-grid.json").read_text("utf-8")), actor="person")
    finally:
        store.close()
    events, _n, _l = read(tmp_path / "plain")
    assert [e for e in events if e.get("via") == "demo_generator"] == []
    assert [e for e in events if e["kind"] == "done"] == []
    # must-refuse: a blank start through the entry screen holds no event at all
    r, port = clocked_demo(runs, tmp_path, "2030-03-15T15:00:00+01:00", "--grid", "build")
    base = f"http://127.0.0.1:{port}"
    res = httpx.post(f"{base}/demo/choose", data={"grid": "blank"}, headers={"Origin": base}, follow_redirects=False)
    assert res.status_code == 303
    r.interrupt()
    blank, nodes, _l = read(tmp_path / "var" / "demo-store")
    assert nodes == {} and [e for e in blank if e["kind"] == "done"] == []
    # must-refuse: a person's own `intendora start` store gets no synthetic Done (a fresh one has no event of that kind)
    home = tmp_path / "persons"
    p = Running(home, "start", "--no-browser")
    runs.append(p)
    p.wait_for_page()
    p.interrupt()
    stores = [d for d in home.rglob("*") if d.is_dir() and d.name == "store"]
    assert stores, "the person's store was not found"
    person_events, _n, _l = read(stores[0])
    assert [e for e in person_events if e.get("via") == "demo_generator"] == []


# ---------------------------------------------------------------- (2) T in the copy's own zone
@pytest.mark.parametrize("grid,fake_now,today", ZONE_AHEAD)
def test_the_header_day_is_the_grids_own_today_when_the_machine_date_differs_and_yesterday_holds_history(
    runs, tmp_path, grid, fake_now, today
):
    r, port = clocked_demo(runs, tmp_path, fake_now, "--grid", grid)
    day = api_day(port)
    assert day["day"] == today.isoformat()
    assert datetime.date.fromisoformat(re.search(r"as of (\d{4}-\d{2}-\d{2})", r.text).group(1)) == today
    yesterday = httpx.get(f"http://127.0.0.1:{port}/api/day", params={"date": (today - DAY1).isoformat()}).json()
    assert sum(int(n.get("done_today") or 0) for n in yesterday["nodes"]) > 0, "the grid's yesterday holds no history"
    now_at_read = r.now()
    r.interrupt()
    events, _nodes, _links = read(tmp_path / "var" / "demo-store")
    history = [e for e in events if e["kind"] in ("done", "skipped", "planned_today", "extra")]
    assert max(day_of(e["day"]) for e in history if e.get("via") == "demo_generator") == today
    older = [day_of(e["day"]) for e in history if day_of(e["day"]) < today]
    assert max(older) == today - DAY1  # the newest synthetic history day before T is the grid's yesterday
    assert all(e["at"].astimezone(UTC) < now_at_read.astimezone(UTC) for e in morning_dones(events, today))


@pytest.mark.parametrize("grid,fake_now,today", SAME_DAY)
def test_when_the_machine_and_the_grid_agree_the_day_is_that_day_and_an_explicit_today_still_wins(
    runs, tmp_path, grid, fake_now, today
):
    # must-allow twin of the check above: nothing is shifted when both clocks say the same date
    _r, port = clocked_demo(runs, tmp_path, fake_now, "--grid", grid)
    assert api_day(port)["day"] == today.isoformat()
    runs[-1].interrupt()
    other = tmp_path / "second"
    r2 = Clocked(
        other / "home",
        fake_now,
        "demo",
        "--no-browser",
        "--grid",
        grid,
        INTENDORA_DEMO_VAR=str(other / "var"),
        INTENDORA_TODAY="2031-01-02",
    )
    runs.append(r2)
    r2.wait_for_page()
    assert "as of 2031-01-02" in r2.text  # the variable names the day when it is set
    r2.interrupt()


# ---------------------------------------------------------------- (3) `start --demo` is the same demo
def test_start_demo_serves_the_same_ohtani_grid_as_the_demo_file_with_history_moved_dates_and_the_demo_flag(
    runs, tmp_path
):
    fake = "2030-03-15T20:00:00+09:00"
    grid = json.loads((DEMO / "ohtani-grid.json").read_text("utf-8"))
    r = Clocked(tmp_path / "home", fake, "start", "--demo", "--no-browser")
    runs.append(r)
    port = r.wait_for_page()
    assert httpx.get(f"http://127.0.0.1:{port}/demo").status_code == 200  # the demo flag (the entry exists only then)
    r.interrupt()
    store_path = re.search(r"in (\S+demo-store)", r.text).group(1)
    events, nodes, links = read(store_path)
    assert set(nodes) == {n["id"] for n in grid["nodes"]}
    served = {(row["a"], row["b"]): row["p"] for row in links}
    wanted = [link for link in grid["links"] if link["type"] == "SUPPORTS"]
    assert wanted
    for link in wanted:
        got = served[(link["from"], link["to"])]
        assert got.get("reason") == link["reason"], link
        assert got.get("reason_source") == link["reason_source"] == "suggested:system", link
    history = [e for e in events if e.get("via") == "demo_generator"]
    assert len({day_of(e["day"]) for e in history}) >= 14
    assert all(LABEL in (e.get("note") or "").lower() for e in history)
    today = datetime.date(2030, 3, 15)
    dates = [p["target_date"] for lab, p in nodes.values() if "Milestone" in lab and p.get("target_date")]
    assert dates and all(d > today for d in dates), "the passed-date question would meet the judge"
    assert max(day_of(e["day"]) for e in history if e["kind"] == "done") == today  # the morning Dones are there too


def test_a_plain_start_never_serves_the_demo_screens(runs, tmp_path):
    # must-refuse twin of the demo flag check above: the normal service has no demo entry
    r = Running(tmp_path / "home", "start", "--no-browser")
    runs.append(r)
    port = r.wait_for_page()
    assert httpx.get(f"http://127.0.0.1:{port}/demo").status_code == 404
    r.interrupt()


def test_where_a_packaged_ohtani_grid_still_exists_it_is_the_very_same_content_as_the_demo_file():
    # (it may be removed once `start --demo` goes through the copy path; then this check has nothing to compare and passes)
    if PACKED.exists():
        assert json.loads(PACKED.read_text("utf-8")) == json.loads((DEMO / "ohtani-grid.json").read_text("utf-8"))


# ---------------------------------------------------------------- (4) the Ohtani dates are spread
def test_the_ohtani_milestones_carry_distinct_dates_a_week_apart_after_the_anchor_and_the_centre_is_dated():
    grid = json.loads((DEMO / "ohtani-grid.json").read_text("utf-8"))
    nodes = {n["id"]: n for n in grid["nodes"]}
    dated = sorted(
        (n["target_date"], n["id"]) for n in grid["nodes"] if n["type"] == "Milestone" and n.get("target_date")
    )
    assert len(dated) >= 7
    days = [datetime.date.fromisoformat(d) for d, _ in dated]
    successor = days[-1]  # the waiting successor stays the latest Milestone
    placeholders = days[:-1]
    assert len(set(placeholders)) == len(placeholders) >= 6, "the placeholders still share dates"
    assert all((b - a).days >= 7 for a, b in zip(placeholders, placeholders[1:], strict=False)), (
        "placeholders closer than a week"
    )
    centre = nodes["g-first-pick"]
    assert centre.get("target_date"), "the centre Goal has no date"
    centre_day = datetime.date.fromisoformat(centre["target_date"])
    assert centre_day > placeholders[-1] and successor > centre_day
    # must-allow: it is still data only, the grid file holds no events
    assert "events" not in grid


def test_the_committed_ohtani_store_carries_the_same_dates_as_the_grid_file_and_all_are_after_its_anchor():
    from intendora.store import open_store

    grid = json.loads((DEMO / "ohtani-grid.json").read_text("utf-8"))
    s = open_store(str(committed("ohtani")), read_only=True)
    try:
        anchor = s.query("MATCH (m:Meta {key: 'schema'}) RETURN m.demo_anchor_day AS a")[0]["a"]
    finally:
        s.close()
    if isinstance(anchor, str):
        anchor = datetime.date.fromisoformat(anchor)
    _e, nodes, _l = read(committed("ohtani"))
    for n in grid["nodes"]:
        if n.get("target_date"):
            got = nodes[n["id"]][1].get("target_date")
            assert str(got) == n["target_date"], (n["id"], got, n["target_date"])  # the store was rebuilt from the file
            assert datetime.date.fromisoformat(n["target_date"]) > anchor, n[
                "id"
            ]  # ahead of the judge's today after the move
    assert any(n.get("target_date") for n in grid["nodes"] if n["id"] == "g-first-pick")


# ---------------------------------------------------------------- (8) the entry screen's address first
def test_the_command_prints_the_entry_address_first_when_no_grid_is_named_and_the_page_when_one_is(runs, tmp_path):
    url = re.compile(r"http://127\.0\.0\.1:\d+/\S*")
    a = Running(tmp_path / "home", "demo", "--no-browser", INTENDORA_DEMO_VAR=str(tmp_path / "var"))
    runs.append(a)
    a.wait_for_page()
    first = url.search(a.text).group(0)
    assert first.endswith("/demo"), f"the first address printed is {first}"
    assert re.search(r"http://127\.0\.0\.1:\d+/(?=\s|$)", a.text)  # must-allow: the page address is still printed
    a.interrupt()
    b = Running(
        tmp_path / "home2", "demo", "--no-browser", "--grid", "ohtani", INTENDORA_DEMO_VAR=str(tmp_path / "var2")
    )
    runs.append(b)
    b.wait_for_page()
    first_b = url.search(b.text).group(0)
    assert not first_b.endswith("/demo"), f"with --grid the choice is made, the first address is the page: {first_b}"
    b.interrupt()
    shutil.rmtree(tmp_path / "var2", ignore_errors=True)
