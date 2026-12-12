"""`intendora demo`: a working copy of a committed demo store, its dates moved to today, served on this machine only.

The committed store `demo/store-<grid>` is never written. Each run replaces `<var>/demo-store` with a fresh copy, then
moves every date by (today - the store's `demo_anchor_day`) days and records today as the copy's own anchor day.
"""

import contextlib
import datetime
import json
import os
import pathlib
import re
import shutil
import sys
import threading

from intendora import home as home_mod
from intendora import running

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
# The demo grids and committed stores: `demo/` in a checkout, `intendora/demo_data` in an installed wheel (same files).
_CHECKOUT = ROOT / "demo"
DEMO_DIR = (
    _CHECKOUT if (_CHECKOUT / "doug-grid.json").is_file() else pathlib.Path(__file__).resolve().parent / "demo_data"
)
GRIDS = ("build", "doug")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ISO_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")
KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def today_from(environ=None):
    """The machine's date, or INTENDORA_TODAY (YYYY-MM-DD). Raises ValueError naming the variable when it is malformed."""
    text = (environ if environ is not None else os.environ).get("INTENDORA_TODAY")
    if text is None or text == "":
        return datetime.date.today()
    try:
        if not ISO_DATE.match(text.strip()):
            raise ValueError(text)
        return datetime.date.fromisoformat(text.strip())
    except ValueError:
        raise ValueError(f"INTENDORA_TODAY is '{text}'. Write it as YYYY-MM-DD, such as 2030-03-15.") from None


DEMO_KEPT = "The demo copy stays in {path} until the next demo; `intendora remove` takes it, and anything else Intendora put on this computer, away."
PLAY_PREFIX = "intendora-play-"
PLAY_DELETED = "The copy is deleted; `intendora remove` takes away anything else Intendora put on this computer."
VIA = "demo_generator"  # how every synthetic event is marked (scripts/make_demo_events.py writes the history the same way)
NOTE = "Synthetic demo history"


def explicit_today(environ=None):
    """INTENDORA_TODAY as a date, or None when it is not set. Raises ValueError naming the variable when it is malformed."""
    text = (environ if environ is not None else os.environ).get("INTENDORA_TODAY")
    if text is None or text == "":
        return None
    return today_from(environ)


def grid_settings(grid):
    """The `settings` (time zone, day start) the demo grid carries."""
    data = json.loads((DEMO_DIR / f"{grid}-grid.json").read_text("utf-8"))
    return data["settings"]


def today_for(grid, environ=None):
    """The copy's own today: INTENDORA_TODAY when set, else the date it is now in the grid's own time zone (day start included)."""
    from intendora import day as day_mod

    named = explicit_today(environ)
    if named is not None:
        return named
    settings = grid_settings(grid)
    return day_mod.day_of(day_mod.now_in(settings["time_zone"]), settings)


def var_folder(environ=None):
    named = (environ if environ is not None else os.environ).get("INTENDORA_DEMO_VAR")
    if named:
        return pathlib.Path(named)
    if DEMO_DIR == _CHECKOUT:  # running from a checkout: its own var/ folder
        return ROOT / "var"
    from intendora import (
        home as home_mod,
    )  # an install: a `demo` folder in the person's data folder, never next to the package

    return pathlib.Path(home_mod.data_home()) / "demo"


def _shift(value, days):
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value + datetime.timedelta(days=days)
    return value


def _shift_json(text, days):
    """The dates written inside an event's before/after JSON move too, so the history stays consistent."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return text

    def walk(v):
        if isinstance(v, dict):
            return {k: walk(x) for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x) for x in v]
        if isinstance(v, str):
            try:
                if ISO_DATE.match(v):
                    return (datetime.date.fromisoformat(v) + datetime.timedelta(days=days)).isoformat()
                if ISO_TIME.match(v):
                    return (datetime.datetime.fromisoformat(v) + datetime.timedelta(days=days)).isoformat()
            except ValueError:
                return v
        return v

    return json.dumps(walk(data), sort_keys=True, ensure_ascii=False)


def _mark_home(var):
    """When `var` is the data folder or inside it, leave the marker that says the folder is Intendora's (what `intendora remove` checks first)."""
    data = pathlib.Path(home_mod.data_home()).resolve()
    here = pathlib.Path(var).resolve()
    if here == data or data in here.parents:
        home_mod.private_data_folder(data)


def make_copy(grid, today, var):
    """Copy `demo/store-<grid>` to `<var>/demo-store`, replacing any earlier copy, and move its dates to `today`.

    The copy then records a few synthetic Dones on `today` so the grid shows colour at once.
    """
    from intendora import queries as q
    from intendora.store import open_store

    source = DEMO_DIR / f"store-{grid}"
    if not source.is_dir():
        raise FileNotFoundError(f"The demo store {source} is not here. Run this from a checkout of the repository.")
    target = var / "demo-store"
    _mark_home(var)
    var.mkdir(parents=True, exist_ok=True)
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target)
    store = open_store(str(target))
    try:
        anchor = store.query(q.DEMO_ANCHOR_DAY)[0]["a"]
        if isinstance(anchor, str):
            anchor = datetime.date.fromisoformat(anchor)
        days = (today - anchor).days
        if days:
            store.transaction(lambda tx: _move(tx, days))
        store.query(q.DEMO_SET_ANCHOR_DAY, {"d": today})
        _morning_dones(store, grid, today)
    finally:
        store.close()
    return target


MORNING_MOST = 5


def _morning_dones(store, grid, today):
    """A few synthetic Dones on `today`, each at a moment before the copy's own now, in the copy's own zone.

    Only Habits and Steps that are not the Suggested next square get one, and at least one Habit is left open, so the
    judge's first Done stays theirs and readiness stays honest. Marked like every other synthetic event.
    """
    from intendora import day as day_mod
    from intendora.ops import Invalid, Refused, record
    from intendora.ops import day as ops_day

    settings = grid_settings(grid)
    start = day_mod.day_start_at(today, settings)
    now = day_mod.now_in(settings["time_zone"])
    if day_mod.day_of(now, settings) != today:  # a named day that is not the clock's: a notional "now" on that day
        now = start + datetime.timedelta(hours=12)
    span = now - start
    if span <= datetime.timedelta(0):
        return
    body = ops_day.read_day(store, day=today, now=now)
    open_squares = [
        n
        for n in body["nodes"]
        if n["type"] in ("habit", "step") and n["state"] == "active" and n["target"] and n["done_today"] < n["target"]
    ]
    habits = [n for n in open_squares if n["type"] == "habit"]
    # A Step Done on a day that is already past is rolled off its square at the first read of the real clock's day, so a
    # past named day (INTENDORA_TODAY) gets Habit Dones only.
    past = today < day_mod.day_of(day_mod.now_in(settings["time_zone"]), settings)
    steps = [n["node_id"] for n in open_squares if n["type"] == "step" and not n["suggested_next"] and not past]
    # One Habit stays open, so readiness is not already complete. A Habit that wants two Dones stays open at one, so it
    # can take its morning Done and show the middle level (1 of 2); only a one-Done Habit is held back whole.
    single = [n for n in habits if n["target"] == 1]
    keep_open = single[-1]["node_id"] if single else None
    picks = [n["node_id"] for n in habits if not n["suggested_next"] and n["node_id"] != keep_open]
    # A Milestone with a daily target of Steps (Doug's) is counted through its Steps: one of its open Steps takes a Done, so it
    # shows a middle level (1 of 3). The Step the history already did is not offered again.
    through = []
    for m in (n for n in body["nodes"] if n["type"] == "milestone" and n["state"] == "milestone" and n["target"]):
        if m["done_today"] >= m["target"] or past:
            continue
        rows = store.query(
            "MATCH (s:Step)-[:SUPPORTS]->(:Milestone {id: $id}) WHERE s.archived_at IS NULL "
            "AND NOT EXISTS { MATCH (e:Event)-[:ON]->(s) WHERE e.via = $via } RETURN s.id AS id ORDER BY s.due_date, s.id",
            {"id": m["node_id"], "via": VIA},
        )
        through += [r["id"] for r in rows[:1]]
    chosen = (picks[:3] + steps + through)[:MORNING_MOST]
    for k, node_id in enumerate(chosen, start=1):
        moment = start + span * k / (len(chosen) + 1)
        body = {"kind": "done", "node_id": node_id, "idempotency_key": f"demo-morning-{today}-{node_id}", "note": NOTE}
        with contextlib.suppress(Refused, Invalid):  # resting today, or waiting for its turn: it simply gets no Done
            record.record_event(store, body, actor="person", via=VIA, now=moment)


def make_empty(var):
    """Replace `<var>/demo-store` with a fresh store holding no goals: the blank start."""
    from intendora import schema
    from intendora.store import open_store

    target = var / "demo-store"
    _mark_home(var)
    var.mkdir(parents=True, exist_ok=True)
    if target.exists():
        shutil.rmtree(target)
    store = open_store(str(target))
    try:
        schema.ensure(store)
    finally:
        store.close()
    return target


def _move(tx, days):
    """Move every date-typed property of nodes, events, links, the meta and settings records by `days`."""
    from intendora import queries as q

    for label, key in (("Node", "id"), ("Event", "id"), ("Meta", "key"), ("Settings", "key")):
        for row in tx.query(q.DEMO_RECORDS[label]):
            moved = _moved(row["p"], days, skip=(key,))
            if moved:
                tx.query(q.DEMO_MOVE_RECORD[label], {"k": row["k"], "moved": moved})
    for link in q.DEMO_LINKS:
        for row in tx.query(q.DEMO_LINKS[link]):
            moved = _moved(row["p"], days)
            if moved:
                tx.query(q.DEMO_MOVE_LINK[link], {"a": row["a"], "b": row["b"], "moved": moved})


def _moved(props, days, skip=()):
    """The properties whose value changes when shifted by `days`, with their new values."""
    out = {}
    for name, value in props.items():
        if name in skip or not KEY.match(name):
            continue
        if isinstance(value, (datetime.date, datetime.datetime)):
            moved = _shift(value, days)
        elif name in ("before_json", "after_json") and isinstance(value, str):
            moved = _shift_json(value, days)
        else:
            continue
        if moved != value:
            out[name] = moved
    return out


_SWAP = threading.Lock()


def swap(store, grid, var):
    """Replace the served copy with a fresh, date-moved copy of `grid`, in place: every holder of `store` sees the new one.

    `var` is the folder the copies are made in: the one the running demo was started with (the app keeps it as `state.demo_var`).
    """
    if var is None or grid not in (*GRIDS, "blank"):
        raise ValueError(grid)
    with _SWAP:
        store.close()
        path = make_empty(var) if grid == "blank" else make_copy(grid, today_for(grid), var)
        store.__init__(str(path))


def _play_lines(url, token):
    """What a judge sees once the copy is serving: the line that connects an AI, the page and the graph."""
    return (
        "",
        "Connect your own AI to this copy, in another terminal. For Claude Code, paste this line once:",
        f'  claude mcp add --transport http intendora-demo {url}mcp --header "Authorization: Bearer {token}"',
        f"For another AI app, add a connector at {url}mcp with that Authorization header.",
        'Then say, as Doug: "What is on my day today?", then "I shut the laptop at 7, mark it done", then "Add a step under Live and paid: call one tester, because hearing it from a user is the fastest way to learn."',
        f"The page: {url}   The graph, as it is now: {url}api/graph (reload it after each turn).",
        "This is Doug's demo on a copy that is deleted when you stop; nothing of yours is read or written.",
    )


def _play(args, grid):
    """`demo --play`: a copy of Doug's grid in a temporary folder, served with the AI connector, one line to connect an AI; the folder is deleted at the end."""
    import tempfile
    import threading

    from intendora import cli, client
    from intendora.ops import Invalid
    from intendora.web import app

    notes = (
        var_folder()
    )  # where `intendora remove` looks for a running demo: read before INTENDORA_HOME is pointed at the copy
    _mark_home(notes)
    home = pathlib.Path(tempfile.mkdtemp(prefix=PLAY_PREFIX))
    os.environ["INTENDORA_HOME"] = str(home)  # the copy, its connections and its port note live here and nowhere else
    try:
        store_path = make_copy(grid, today_for(grid), home)
        port, held, skipped = cli._hold_free_port(args.port)
        if port is None:
            print(f"no_free_port: no port from {args.port} up is free. Name another with --port.", file=sys.stderr)
            return cli.EXIT_REFUSED
        url = f"http://127.0.0.1:{port}/"
        (home / "service-port").write_text(str(port))
        print(f"Intendora starts to play {grid}: a fresh copy in {store_path}", flush=True)
        print("Press Control-C to stop (the Control key, also on a Mac). The copy is deleted then.", flush=True)

        def say_the_line():
            for _ in range(40):
                try:
                    _status, out = client.request(
                        url[:-1], "POST", "/api/ops/connect_ai", {"name": "Your AI (demo)", "read_only": False}
                    )
                except client.NotAnswering:
                    threading.Event().wait(0.5)
                    continue
                if out.get("ok"):
                    for line in _play_lines(url, out["result"]["token"]):
                        print(line, flush=True)
                else:
                    print(f"No token could be made: {out}", file=sys.stderr)
                return

        threading.Thread(target=say_the_line, daemon=True).start()
        if not args.no_browser:
            threading.Timer(1.5, lambda: __import__("webbrowser").open(url)).start()
        try:
            with running.note(
                notes, "play", port, folder=str(home)
            ):  # the folder is named so it can go if the process is stopped from outside
                app.serve(
                    str(store_path),
                    "127.0.0.1",
                    port,
                    "Intendora",
                    [],
                    [],
                    None,
                    announce=False,
                    page_socket=held,
                    demo=grid,
                    demo_var=home,
                )
        except KeyboardInterrupt:
            pass
        except Invalid as e:
            print(f"{e.rule}: {e.message}", file=sys.stderr)
            return cli.EXIT_REFUSED
        finally:
            held.close()
        print(PLAY_DELETED, flush=True)
        return 0
    finally:
        shutil.rmtree(home, ignore_errors=True)


def demo_command(args):
    """Prepare the copy, then serve it on 127.0.0.1 until Control-C."""
    if getattr(args, "play", False):
        return _play(args, args.grid or "doug")
    import threading
    import webbrowser

    from intendora import cli
    from intendora.ops import Invalid
    from intendora.web import app

    grid = args.grid or "doug"
    try:
        today = today_for(grid)
    except ValueError as e:
        print(f"bad_today: {e}", file=sys.stderr)
        return cli.EXIT_REFUSED
    try:
        store_path = make_copy(grid, today, var_folder())
    except FileNotFoundError as e:
        print(f"no_demo_store: {e}", file=sys.stderr)
        return cli.EXIT_REFUSED
    port, held, skipped = cli._hold_free_port(args.port)
    if port is None:
        print(f"no_free_port: no port from {args.port} up is free. Name another with --port.", file=sys.stderr)
        return cli.EXIT_REFUSED
    for busy in skipped:
        print(f"Port {busy} is busy, so Intendora uses port {port}.", flush=True)
    url = f"http://127.0.0.1:{port}/"
    print(f"Intendora starts the demo '{grid}' as of {today.isoformat()}, a fresh copy in {store_path}", flush=True)
    print(f"Page: {url}", flush=True)
    print("This is an example on a copy that is not kept. For a grid of your own, run: intendora", flush=True)
    print("Press Control-C to stop (the Control key, also on a Mac).", flush=True)
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        with running.note(var_folder(), "demo", port):  # what `intendora remove` finds it by
            app.serve(
                str(store_path),
                "127.0.0.1",
                port,
                "Intendora",
                [],
                [],
                None,
                announce=False,
                page_socket=held,
                demo=grid,
                demo_var=var_folder(),
            )
    except KeyboardInterrupt:
        pass
    except Invalid as e:
        print(f"{e.rule}: {e.message}", file=sys.stderr)
        return cli.EXIT_REFUSED
    finally:
        held.close()
    print(DEMO_KEPT.format(path=store_path), flush=True)
    return 0
