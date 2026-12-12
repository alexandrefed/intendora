"""A judge runs `uv run intendora demo` and gets a working copy whose dates fit today (architecture AD-24, story 6.1).

Interface fixed by these checks (derived from the plan, written by the tester):

    intendora demo [--grid build|doug] [--port N] [--no-browser]

    Copies the committed store `demo/store-<grid>` (default grid: doug) to `<var>/demo-store`, replacing any earlier
    copy, then moves every date by (today - the store's `Meta.demo_anchor_day`) days and serves the copy on 127.0.0.1.
    The committed store is never written. `<var>` is the folder `var` at the repository root, or the folder named by
    INTENDORA_DEMO_VAR. "Today" is the machine's date, or the date in INTENDORA_TODAY (YYYY-MM-DD) when set.
    The copy's own `Meta.demo_anchor_day` becomes that today. `intendora start --demo` is a different command and
    keeps working.

What moves: every node property holding a date (such as `target_date`), and every event's `at` (same time of day) and
`day`. Where the committed stores come from: `python scripts/build_demo_stores.py --out <folder>` writes
`store-build` and `store-doug` there, deterministically, from `demo/build-grid.json` and `demo/doug-grid.json`.
"""

import datetime
import hashlib
import json
import pathlib
import socket
import subprocess
import sys

import httpx2 as httpx
import pytest
from support_onecmd import Running, free_port, run

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
DEMO = ROOT / "demo"
SCRIPT = ROOT / "scripts" / "build_demo_stores.py"
GRIDS = {"build": DEMO / "build-grid.json", "doug": DEMO / "doug-grid.json"}
TODAY = datetime.date(2030, 3, 15)
FORBIDDEN = ("mu" + "tora", "user" + "-one", "jim" + "my", "alexan" + "dre")


# ---------------------------------------------------------------- helpers
def committed(name):
    return DEMO / f"store-{name}"


def tree_hash(folder):
    h = hashlib.sha256()
    for p in sorted(pathlib.Path(folder).rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(folder)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def dump(folder):
    """What a store holds, read without writing: nodes, links, events, the anchor."""
    from intendora.store import open_store

    s = open_store(str(folder), read_only=True)
    try:
        nodes = {r["p"]["id"]: r["p"] for r in s.query("MATCH (n:Node) RETURN properties(n) AS p")}
        links = sorted(
            (r["a"], r["t"], r["b"])
            for r in s.query("MATCH (a:Node)-[r]->(b:Node) RETURN a.id AS a, type(r) AS t, b.id AS b")
        )
        events = sorted(
            (r["actor"] or "", r["at"], r["day"])
            for r in s.query("MATCH (e:Event) RETURN e.actor AS actor, e.at AS at, e.day AS day")
        )
        anchor = s.query("MATCH (m:Meta {key: 'schema'}) RETURN m.demo_anchor_day AS a")[0]["a"]
    finally:
        s.close()
    if isinstance(anchor, str):
        anchor = datetime.date.fromisoformat(anchor)
    return {"nodes": nodes, "links": links, "events": events, "anchor": anchor}


def shifted(value, days):
    if isinstance(value, datetime.datetime):
        return value + datetime.timedelta(days=days)
    if isinstance(value, datetime.date):
        return value + datetime.timedelta(days=days)
    return value


def demo(tmp_path, *args, today=TODAY, **env):
    env.setdefault("INTENDORA_DEMO_VAR", str(tmp_path / "var"))
    if today is not None:
        env["INTENDORA_TODAY"] = today.isoformat()
    return Running(tmp_path / "home", "demo", *args, **env)


@pytest.fixture
def started():
    runs = []

    def start(r):
        runs.append(r)
        return r

    yield start
    for r in runs:
        r.kill()


def serve_and_stop(started, tmp_path, *args, **kw):
    r = started(demo(tmp_path, "--no-browser", *args, **kw))
    port = r.wait_for_page()
    health = httpx.get(f"http://127.0.0.1:{port}/api/health").json()
    assert r.interrupt() == 0
    return port, health, r


# ---------------------------------------------------------------- the committed stores
@pytest.mark.parametrize("name", ["build", "doug"])
def test_each_committed_store_exists_opens_and_holds_its_grid_and_an_anchor_day(name):
    assert committed(name).is_dir(), f"{committed(name)} is not in the repository"
    d = dump(committed(name))
    grid_ids = {n["id"] for n in json.loads(GRIDS[name].read_text("utf-8"))["nodes"]}
    assert set(d["nodes"]) == grid_ids
    assert isinstance(d["anchor"], datetime.date)


def test_the_history_ends_the_day_before_the_anchor_with_at_least_14_days_and_the_doug_milestones_are_ahead():
    for name in ("build", "doug"):
        d = dump(committed(name))
        days = {e[2] for e in d["events"] if e[0] == "person"}
        assert max(days) == d["anchor"] - datetime.timedelta(days=1), name  # the newest synthetic day is yesterday
        assert len(days) >= 14, name
    o = dump(committed("doug"))
    milestone = datetime.date.fromisoformat(
        next(
            n["target_date"] for n in json.loads(GRIDS["doug"].read_text("utf-8"))["nodes"] if n["type"] == "Milestone"
        )
    )
    assert o["anchor"] <= milestone - datetime.timedelta(days=7)  # must-allow: the milestone is ahead


def test_the_stores_are_rebuilt_from_the_grids_by_the_script_to_the_same_content(tmp_path):
    assert SCRIPT.exists(), "scripts/build_demo_stores.py is missing"
    out = tmp_path / "rebuilt"
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "--out", str(out)], capture_output=True, text=True, cwd=ROOT, timeout=120
    )
    assert r.returncode == 0, r.stdout + r.stderr
    for name in ("build", "doug"):
        assert dump(out / f"store-{name}") == dump(committed(name)), name


def test_no_committed_store_names_the_sibling_product_or_a_private_folder():
    found = []
    for name in ("build", "doug"):
        for p in committed(name).rglob("*"):
            if p.is_file():
                text = p.read_bytes().decode("utf-8", errors="ignore").lower()
                found += [(str(p), w) for w in FORBIDDEN if w in text]
    assert found == []
    assert committed("build").is_dir()  # must-allow: the scan had something to look at


def test_the_copy_folder_is_ignored_by_git_and_the_committed_stores_are_not():
    ignored = subprocess.run(["git", "check-ignore", "-q", "var/demo-store"], cwd=ROOT)
    assert ignored.returncode == 0
    for path in ("demo/store-build/x", "demo/store-doug/x"):
        kept = subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT)
        assert kept.returncode == 1, path


# ---------------------------------------------------------------- running it
def test_it_serves_dougs_copy_on_loopback_by_default_and_the_health_answers(started, tmp_path):
    r = started(demo(tmp_path, "--no-browser"))
    port = r.wait_for_page()
    assert httpx.get(f"http://127.0.0.1:{port}/api/health").json()["ok"] is True
    assert f"http://127.0.0.1:{port}/" in r.text
    host = socket.gethostbyname(socket.gethostname())
    if not host.startswith("127."):  # must-refuse: not reachable on the machine's outside address
        with pytest.raises(httpx.HTTPError):
            httpx.get(f"http://{host}:{port}/api/health", timeout=2)
    assert r.interrupt() == 0
    assert set(dump(tmp_path / "var" / "demo-store")["nodes"]) == set(dump(committed("doug"))["nodes"])


def test_port_and_grid_options_are_honoured_and_a_wrong_grid_is_refused(started, tmp_path):
    port = free_port()
    got, _health, _r = serve_and_stop(started, tmp_path, "--grid", "doug", "--port", str(port))
    assert got == port
    assert set(dump(tmp_path / "var" / "demo-store")["nodes"]) == set(dump(committed("doug"))["nodes"])
    bad = run(tmp_path / "home", "demo", "--grid", "nope", "--no-browser", INTENDORA_DEMO_VAR=str(tmp_path / "var2"))
    assert bad.returncode == 2
    assert not (tmp_path / "var2" / "demo-store").exists()


@pytest.mark.parametrize("name", ["build", "doug"])
def test_every_date_in_the_copy_moves_by_today_minus_the_anchor_and_the_committed_store_is_unchanged(
    started, tmp_path, name
):
    before = tree_hash(committed(name))
    base = dump(committed(name))
    serve_and_stop(started, tmp_path, "--grid", name)
    assert tree_hash(committed(name)) == before  # must-refuse: the committed store is never written
    days = (TODAY - base["anchor"]).days
    assert days != 0
    copy = dump(tmp_path / "var" / "demo-store")
    assert copy["anchor"] == TODAY
    dated = 0
    for nid, props in base["nodes"].items():
        for key, value in props.items():
            if isinstance(value, datetime.date):
                dated += 1
                assert copy["nodes"][nid][key] == shifted(value, days), (nid, key)
    assert dated >= 3  # three representative dates at least moved
    undated = {
        (nid, k): v for nid, p in base["nodes"].items() for k, v in p.items() if not isinstance(v, datetime.date)
    }
    for (nid, k), v in undated.items():
        assert copy["nodes"][nid].get(k) == v, (nid, k)  # must-allow: nothing else changes
    assert copy["links"] == base["links"]
    # CHANGED (step 8 fix): the copy also holds its own few synthetic Dones on its own day; the moved committed events are the rest
    assert [e for e in copy["events"] if e[2] != TODAY] == sorted(
        (a, shifted(at, days), shifted(day, days)) for a, at, day in base["events"]
    )
    assert [e for e in copy["events"] if e[2] == TODAY], "the copy's own morning Dones are missing"  # must-allow


def grid_today():
    """Today as the code defines it for the build grid: the date it is now in the grid's own zone, the day starting at the grid's day start."""
    from intendora import day as day_mod
    from intendora import demo

    settings = demo.grid_settings("build")
    return day_mod.day_of(day_mod.now_in(settings["time_zone"]), settings)


def test_without_the_override_the_copys_anchor_is_today_in_the_grids_own_zone_and_day_start(started, tmp_path):
    before = grid_today()
    serve_and_stop(started, tmp_path, today=None)
    after = grid_today()
    assert dump(tmp_path / "var" / "demo-store")["anchor"] in {
        before,
        after,
    }  # not the machine's date: that differs for hours every night


# The grid's own today at three pinned moments (Europe/Paris, the day starting at 04:00 for the build grid; UTC for doug). The machine's zone is
# set far from the grid's (Pacific/Kiritimati, UTC+14) so the machine's own date is a different day from the grid's in the cases that matter.
MOMENTS = {
    "before the day start in the grid's zone": datetime.datetime(2026, 11, 29, 2, 30, tzinfo=datetime.UTC),
    "after the day start in the grid's zone": datetime.datetime(2026, 11, 29, 3, 30, tzinfo=datetime.UTC),
    "the machine's zone far from the grid's": datetime.datetime(2026, 11, 28, 22, 0, tzinfo=datetime.UTC),
}


@pytest.mark.parametrize("grid", ["build", "doug"])
@pytest.mark.parametrize("moment", list(MOMENTS))
def test_the_copys_today_is_the_grids_own_day_at_each_pinned_moment(monkeypatch, grid, moment):
    import time
    from zoneinfo import ZoneInfo

    from intendora import day as day_mod
    from intendora import demo

    instant = MOMENTS[moment]
    monkeypatch.setattr(day_mod, "now_in", lambda zone: instant.astimezone(ZoneInfo(zone)))
    monkeypatch.setenv("TZ", "Pacific/Kiritimati")
    time.tzset()
    try:
        monkeypatch.delenv("INTENDORA_TODAY", raising=False)
        settings = demo.grid_settings(grid)
        want = day_mod.day_of(instant.astimezone(ZoneInfo(settings["time_zone"])), settings)
        assert demo.today_for(grid) == want, (grid, moment)
        if (
            grid == "build"
        ):  # spelt out: Paris, the day starting at 04:00; the machine's date (UTC+14) is the 29th at all three moments
            assert (
                want
                == {
                    "before the day start in the grid's zone": datetime.date(2026, 11, 28),
                    "after the day start in the grid's zone": datetime.date(2026, 11, 29),
                    "the machine's zone far from the grid's": datetime.date(2026, 11, 28),
                }[moment]
            )
    finally:
        monkeypatch.undo()
        time.tzset()


def test_when_today_is_the_anchor_nothing_moves(started, tmp_path):
    base = dump(committed("build"))
    serve_and_stop(started, tmp_path, "--grid", "build", today=base["anchor"])
    copy = dump(tmp_path / "var" / "demo-store")
    assert copy["nodes"] == base["nodes"]
    # CHANGED (step 8 fix): the copy may add its own morning Dones on its day; nothing else differs from the committed store
    anchor = base["anchor"]
    assert [e for e in copy["events"] if e[2] != anchor] == [e for e in base["events"] if e[2] != anchor]


def test_a_second_run_starts_from_a_fresh_copy_not_from_the_first_moved_one(started, tmp_path):
    from intendora.store import open_store

    base = dump(committed("build"))
    serve_and_stop(started, tmp_path, "--grid", "build")
    s = open_store(str(tmp_path / "var" / "demo-store"))
    try:
        s.query("CREATE (:Node {id: 'left-over-from-run-one', title: 'left over from run one'})")
    finally:
        s.close()
    later = TODAY + datetime.timedelta(days=9)
    serve_and_stop(started, tmp_path, "--grid", "build", today=later)
    copy = dump(tmp_path / "var" / "demo-store")
    assert "left-over-from-run-one" not in copy["nodes"]
    days = (later - base["anchor"]).days  # from the committed anchor, not added to the first move
    nid, key = next((n, k) for n, p in base["nodes"].items() for k, v in p.items() if isinstance(v, datetime.date))
    assert copy["nodes"][nid][key] == shifted(base["nodes"][nid][key], days)


def test_a_bad_today_is_refused_before_anything_is_served_and_nothing_is_copied(tmp_path):
    bad = run(
        tmp_path / "home", "demo", "--no-browser", INTENDORA_DEMO_VAR=str(tmp_path / "var"), INTENDORA_TODAY="soon"
    )
    assert bad.returncode != 0
    assert not (tmp_path / "var" / "demo-store").exists()
    assert "INTENDORA_TODAY" in bad.stdout + bad.stderr


def test_the_demo_does_not_touch_the_persons_own_home(started, tmp_path):
    serve_and_stop(started, tmp_path)
    assert not (tmp_path / "home" / "store").exists() and not (tmp_path / "home" / "demo-store").exists()


def test_the_command_describes_itself_with_its_three_options(tmp_path):
    out = run(tmp_path, "demo", "--help")
    assert out.returncode == 0, out.stderr
    for word in ("--grid", "build", "doug", "--port", "--no-browser"):
        assert word in out.stdout


def test_start_demo_is_still_there_and_keeps_its_own_store(started, tmp_path):
    # must-allow twin: the older command is a different path and stays green
    r = started(Running(tmp_path, "start", "--demo", "--no-browser"))
    port = r.wait_for_page()
    assert httpx.get(f"http://127.0.0.1:{port}/api/health").json()["store"] == "demo-store"
    assert r.interrupt() == 0
