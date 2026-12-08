"""Shared pieces for the step 1 checks. Written by the tester; the builder never edits tests/.

Names the tests expect the builder to implement (all of them are listed again in the tester's report):
    intendora.gridfile.validate(data) -> list of problems, each a dict {"path", "rule", "message"}; [] when valid
    intendora.gridfile.GridFileInvalid        exception with .problems (the same list)
    intendora.store.open_store(path)          the one-thread wrapper kept from the old package: .query(cypher, params=None), .close()
    intendora.loader.load_grid(store, data)   validates the WHOLE parsed file, then writes; raises GridFileInvalid and writes nothing
    intendora.loader.load_file(store, path)   reads the JSON file, then load_grid
    console command `intendora`: `check <file>` exit 0 valid, 2 invalid (output names path and rule);
                                 `load <file> --store <dir>` exit 0, 2 invalid file, 5 store locked ("Stop ..." or "locked")
Imports happen inside the tests so a missing package fails each test on its own, not the whole collection.
"""

import copy
import importlib
import inspect
import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _folder in (
    "service",
    "browser",
):  # the support modules are plain modules of these folders; a plugin named below is imported before any test file puts its folder on the path
    if str(ROOT / "tests" / _folder) not in sys.path:
        sys.path.append(str(ROOT / "tests" / _folder))

# The fixtures every browser test takes by name live next to their helpers (`service` and `pages` in support_setup_app, `browser` in support_page_steps)
# and are registered here once, so no test file imports a fixture by name. A test file may still define a fixture of its own with the same name: it wins.
pytest_plugins = ["support_setup_app", "support_page_steps"]
FIXTURES = ROOT / "tests" / "fixtures"
DEMO = FIXTURES / "demo-grid.json"
BUILD = FIXTURES / "build-grid.json"
DOUG = (
    FIXTURES / "doug-grid.json"
)  # Doug's grid as the real 0.3.3 setup saved it: the demo grid, a copy of demo/doug-grid.json


def mod(name):
    return importlib.import_module(f"intendora.{name}")


@pytest.fixture
def demo():
    return json.loads(DEMO.read_text())


@pytest.fixture
def build():
    return json.loads(BUILD.read_text())


@pytest.fixture
def doug():
    return json.loads(DOUG.read_text())


def _goal(node_id, **kw):
    n = {"id": node_id, "type": "Goal", "title": node_id, "important": False, "urgent": False, "owner": "person",
         "live": True, "test_of_done": "Done when it is done.", "role": "later"}  # fmt: skip
    n.update(kw)
    if n.get("centre"):  # a goal with a test of done that is not the centre is one set aside: a pillar has none (GR32)
        n.pop("role")
    return n


def _inner_goal(node_id):
    """A Goal that is not a direct child of the centre: it carries no `live`, which means nothing there (slice 2a)."""
    n = _goal(node_id)
    del n["live"]
    return n


def mini_grid():
    """A small valid grid with one of everything, written for the step 1b checks on the operations layer, the
    retirement of missing things and the command line. It uses no 1b-only field, so it is valid before and after 1b.

    g-centre holds g-a (1), g-b (2), m-a (3), q-a (4); places 5 to 8 under it are free.
    g-a holds h-a (1), h-b (2), g-lone (3). g-b holds g-x1 to g-x5 (1 to 5). m-a holds m-spare (1) and has the waiting
    successor m-next. q-a holds the Steps s-one, s-two, s-three in places 1 to 3.
    Also: REQUIRES m-a to g-a, BLOCKS m-spare to q-a. Settings: Europe/Lisbon.
    """
    base = {"important": False, "urgent": False, "owner": "person"}
    nodes = [
        _goal("g-centre", centre=True, test_of_done="Everything above is true."),
        _goal("g-a"),
        _goal("g-b"),
        _inner_goal("g-lone"),
        *[_inner_goal(f"g-x{i}") for i in range(1, 6)],
        {"id": "m-a", "type": "Milestone", "title": "m-a", "test_of_done": "x", "target_date": "2027-01-31", **base},
        {"id": "m-spare", "type": "Milestone", "title": "m-spare", "test_of_done": "x", "target_date": "2027-01-15", **base},
        {"id": "m-next", "type": "Milestone", "title": "m-next", "test_of_done": "x", "target_date": "2027-02-28",
         "predecessor_id": "m-a", **base},
        {"id": "q-a", "type": "Quest", "title": "q-a", "result": "A thing delivered.", **base},
        *[{"id": s, "type": "Step", "title": s, **base} for s in ("s-one", "s-two", "s-three")],
        *[
            {"id": h, "type": "Habit", "title": h, "minimum": "One minute.", "daily_target": 1, "mode": "count",
             "time_slots": [], "schedule": {"kind": "daily"}, **base}
            for h in ("h-a", "h-b")
        ],
    ]  # fmt: skip

    def sup(frm, to, pos, rank=1):
        return {"type": "SUPPORTS", "from": frm, "to": to, "reason": f"{frm} helps {to}", "position": pos, "rank": rank}

    links = [
        sup("g-a", "g-centre", 1), sup("g-b", "g-centre", 2), sup("m-a", "g-centre", 3), sup("q-a", "g-centre", 4),
        sup("h-a", "g-a", 1), sup("h-b", "g-a", 2), sup("g-lone", "g-a", 3),
        *[sup(f"g-x{i}", "g-b", i) for i in range(1, 6)],
        sup("m-spare", "m-a", 1),
        {"type": "REQUIRES", "from": "m-a", "to": "g-a", "reason": "m-a needs g-a first."},
        {"type": "BLOCKS", "from": "m-spare", "to": "q-a", "reason": "m-spare stands in the way of q-a."},
        *[{"type": "STEP_OF", "step": s, "quest": "q-a", "pos": i} for i, s in enumerate(("s-one", "s-two", "s-three"), 1)],
    ]  # fmt: skip
    settings = {"time_zone": "Europe/Lisbon", "day_start": "04:00", "worst_day": ["h-a"]}
    return {"format": "intendora-grid/1", "settings": settings, "nodes": nodes, "links": links}


def day_grid():
    """Slice 2c: a grid written for the day read (invented data). Valid under `intendora.gridfile.validate`.

    Settings: Europe/Paris, day start 04:00. The centre `g-centre` holds eight related Goals at positions 1 to 8:
    g-a (1), g-b (2, written WITHOUT a `live` field, which counts as live), g-c to g-g (3 to 7), g-park (8, `live: false`).
    Every Goal below has a test of done. Priorities: iu = important and urgent, i, u, n = neither.

    Under g-a (rank 1 unless stated), positions 1 to 7:
        1 h-daily    Habit count, daily_target 1, daily            i   rank 2
        2 h-weekdays Habit count, 1, weekdays monday/wednesday/friday   n
        3 q-trip     Quest, no daily_target; Steps s-trip1, s-trip2, s-trip3 at pos 1 to 3 (STEP_OF)   u
        4 h-slots    Habit time_slots Morning+Evening, daily_target 2, daily, titled "Read"   iu
        5 h-count2   Habit count, daily_target 2, daily, time_slots Morning+Evening   i
        6 s-placed   Step   n
        7 h-monthly  Habit count, 1, monthly nth 1 monday   u
      positionless (position null, no square): h-nopos (iu, rank 0, daily) and s-wait-nopos (iu, rank 0)
    Under g-b: 1 h-both (n, daily; it also supports g-park at 2), s-waits (Step, iu, rank 0, positionless; made `waiting: true` below), 3 h-b-only (n, daily).
    Under g-park: 1 h-parked (n, daily), 2 h-both.
    The tests make s-waits's and s-wait-nopos's link `waiting: true` with raw Cypher after loading (the file cannot say so).
    2026-12-07 is a Monday and the first Monday of its month; 2026-12-08 is the day after.
    """
    base = {"owner": "person"}

    def node(node_id, typ, important=False, urgent=False, **kw):
        return {"id": node_id, "type": typ, "title": kw.pop("title", node_id), "important": important, "urgent": urgent,
                **base, **kw}  # fmt: skip

    def habit(node_id, important=False, urgent=False, target=1, mode="count", slots=(), schedule=None, **kw):
        return node(node_id, "Habit", important, urgent, minimum="One minute.", daily_target=target, mode=mode,
                    time_slots=list(slots), schedule=schedule or {"kind": "daily"}, **kw)  # fmt: skip

    def goal(node_id, **kw):
        return {
            **node(node_id, "Goal", test_of_done="Done when it is done.", live=True, role="later"),
            **kw,
        }  # a goal with a test of done is not a pillar (GR32)

    def sup(frm, to, position, rank=1):
        return {"type": "SUPPORTS", "from": frm, "to": to, "reason": f"{frm} helps {to}", "position": position,
                "rank": rank}  # fmt: skip

    b_goal = goal("g-b")
    del b_goal["live"]  # no `live` field: a related Goal that counts as live (slice 2c, choice 5)
    nodes = [
        {**goal("g-centre"), "centre": True, "role": "centre", "test_of_done": "Everything above is true."},
        goal("g-a"), b_goal, goal("g-c"), goal("g-d"), goal("g-e"), goal("g-f"), goal("g-g"),
        {**goal("g-park"), "live": False},
        habit("h-daily", important=True),
        habit("h-weekdays", schedule={"kind": "weekdays", "weekdays": ["monday", "wednesday", "friday"]}),
        node("q-trip", "Quest", urgent=True, result="The trip is booked."),
        *[node(s, "Step", title=f"Trip step {i}") for i, s in enumerate(("s-trip1", "s-trip2", "s-trip3"), 1)],
        habit("h-slots", important=True, urgent=True, target=2, mode="time_slots", slots=("Morning", "Evening"),
              title="Read"),
        habit("h-count2", important=True, target=2, slots=("Morning", "Evening")),
        node("s-placed", "Step"),
        habit("h-monthly", urgent=True, schedule={"kind": "monthly", "nth": 1, "weekday": "monday"}),
        habit("h-nopos", important=True, urgent=True),
        node("s-wait-nopos", "Step", important=True, urgent=True),
        habit("h-both"),
        node("s-waits", "Step", important=True, urgent=True),
        habit("h-b-only"),
        habit("h-parked"),
    ]  # fmt: skip
    ring = ("g-a", "g-b", "g-c", "g-d", "g-e", "g-f", "g-g", "g-park")
    links = [
        *[sup(g, "g-centre", i, rank=i) for i, g in enumerate(ring, 1)],
        sup("h-daily", "g-a", 1, rank=2), sup("h-weekdays", "g-a", 2), sup("q-trip", "g-a", 3),
        sup("h-slots", "g-a", 4), sup("h-count2", "g-a", 5), sup("s-placed", "g-a", 6), sup("h-monthly", "g-a", 7),
        sup("h-nopos", "g-a", None, rank=0), sup("s-wait-nopos", "g-a", None, rank=0),
        sup("h-both", "g-b", 1), sup("s-waits", "g-b", None, rank=0), sup("h-b-only", "g-b", 3),
        sup("h-parked", "g-park", 1), sup("h-both", "g-park", 2),
        *[{"type": "STEP_OF", "step": s, "quest": "q-trip", "pos": i}
          for i, s in enumerate(("s-trip1", "s-trip2", "s-trip3"), 1)],
    ]  # fmt: skip
    settings = {"time_zone": "Europe/Paris", "day_start": "04:00"}
    return {"format": "intendora-grid/1", "settings": settings, "nodes": nodes, "links": links}


def roll_grid():
    """Slice 2g: `day_grid()` with a Milestone that holds the Steps the day roll moves (invented data).

    Same settings (Europe/Paris, day start 04:00). `g-g` (centre position 7) is replaced by the Milestone `m-roll`, a ring
    node at the same position, so its children have squares. Under `m-roll`:
        positions 1 to 5, ranks 1 to 5:  s-r1 .. s-r5   Steps
        s-r1-next   Step, waits behind s-r1 (predecessor_id), placement_reason "Starts right after the first step.", source person
        s-r4-next   Step, waits behind s-r4, no placement reason
        positionless: s-wait-a (rank 5), s-wait-b (rank 2), s-no-wait (rank 0)
    The tests make the links of s-wait-a, s-wait-b (under m-roll), s-waits (under g-b) and s-wait-nopos (under g-a)
    `waiting: true` with raw Cypher after loading (the file cannot say so); s-no-wait stays positionless and NOT waiting.
    Each link's reason is "<child> helps <parent>".
    """
    data = copy.deepcopy(day_grid())
    data["nodes"] = [n for n in data["nodes"] if n["id"] != "g-g"]
    data["links"] = [x for x in data["links"] if x.get("from") != "g-g"]
    base = {"important": False, "urgent": False, "owner": "person"}

    def step(node_id, **kw):
        return {"id": node_id, "type": "Step", "title": node_id, **base, **kw}

    def sup(frm, position, rank):
        return {"type": "SUPPORTS", "from": frm, "to": "m-roll", "reason": f"{frm} helps m-roll", "position": position,
                "rank": rank}  # fmt: skip

    data["nodes"] += [
        {"id": "m-roll", "type": "Milestone", "title": "m-roll", "test_of_done": "The steps are all done.",
         "target_date": "2027-03-31", **base},
        *[step(f"s-r{i}") for i in range(1, 6)],
        step("s-r1-next", predecessor_id="s-r1", placement_reason="Starts right after the first step.",
             placement_reason_source="person"),
        step("s-r4-next", predecessor_id="s-r4"),
        step("s-wait-a"), step("s-wait-b"), step("s-no-wait"),
    ]  # fmt: skip
    data["links"] += [
        {"type": "SUPPORTS", "from": "m-roll", "to": "g-centre", "reason": "m-roll helps g-centre", "position": 7,
         "rank": 7},
        *[sup(f"s-r{i}", i, i) for i in range(1, 6)],
        sup("s-wait-a", None, 5), sup("s-wait-b", None, 2), sup("s-no-wait", None, 0),
    ]  # fmt: skip
    return data


@pytest.fixture(autouse=True)
def _not_a_claude_session(monkeypatch):
    """Slice 3a: a command-line test run from a Claude session would otherwise act under the new rule (a Claude session
    must name its agent). A test that wants the rule sets CLAUDECODE itself."""
    monkeypatch.delenv("CLAUDECODE", raising=False)


@pytest.fixture
def world(tmp_path):
    """A blank setup store with one approved AI connection: the world the setup tests act in (a test file may define its own `world`, which wins)."""
    from support_g_world import World

    made = World.open(tmp_path / "store")
    yield made
    made.close()


@pytest.fixture
def mini():
    return mini_grid()


@pytest.fixture
def clone():
    return copy.deepcopy


@pytest.fixture
def cli():
    """Run the installed console command `intendora` (the entry point, not `python -m`)."""

    def run(*args, timeout=60):
        exe = pathlib.Path(sys.executable).parent / "intendora"
        if not exe.exists():
            pytest.fail(f"console command not installed: {exe} (add [project.scripts] intendora)")
        return subprocess.run([str(exe), *map(str, args)], capture_output=True, text=True, timeout=timeout)

    return run


@pytest.fixture
def client():
    """Slice 2b: a factory. `client(store, **kw)` returns a Starlette TestClient (no socket) over
    `intendora.web.app.create_app(store, **kw)` (with `allowed_hosts=["testserver"]` unless the test says otherwise), e.g. `client(store, label="My chart")`. Every client made is closed at
    the end of the test. The imports are inside, so a missing package fails the test that asks for it, not the collection.
    """
    from starlette.testclient import TestClient

    made = []

    def make(store, **kw):
        create_app = mod("web.app").create_app
        # Slice 2f-fix: the service serves only the hosts it is told. The TestClient's own host is `testserver`, which is
        # served in tests ONLY because the test passes it here (a test may pass its own `allowed_hosts` to say otherwise).
        # The signature check keeps the suite running on a program that does not take the argument yet.
        if "allowed_hosts" in inspect.signature(create_app).parameters:
            kw.setdefault("allowed_hosts", ["testserver"])
        c = TestClient(create_app(store, **kw))
        made.append(c)
        return c

    yield make
    for c in made:
        c.close()


def pytest_configure(config):
    """Slice 2e: the two markers of the plan. `browser` is the Playwright check (the browser test machine only, skipped unless
    INTENDORA_BROWSER=1); `perf` is the performance check of slice 2j (skipped unless INTENDORA_PERF=1)."""
    config.addinivalue_line(
        "markers", "browser: drives a real browser; runs only when INTENDORA_BROWSER=1 (the browser test machine)"
    )
    config.addinivalue_line("markers", "perf: timing check; runs only when INTENDORA_PERF=1 (the browser test machine)")
