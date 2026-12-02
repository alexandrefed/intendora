"""Shared pieces of the look checks (marks and states, palette and cleanups, goal icons). Written by the tester; the builder never edits tests/.

`look_grid()` is the demo grid with extra squares in the block of the related Goal `g-health`, so that every mark and state exists once:

  h-count    Habit, important and urgent, 1 of 3 done            notch, ticks and the count "1/3"
  h-target   Habit, important, 1 of 1 done                       the check
  h-over     Habit, urgent, 2 of 1 done                          "1+"
  h-plain    Habit, neither, 0 of 2 done                         the count "0/2" and no other mark
  h-rest     Habit, important, scheduled on Tuesdays             resting on the Monday of the clock
  h-wait     Habit, neither, done by an agent, not acknowledged  the hourglass
  m-ready    Milestone, neither, its one Step done               the ready diamond
  m-plain    Milestone, important and urgent, its Step open      the inset frame and no diamond
  g-guests   (from the demo) a parked related Goal               flush, its type icon at low contrast

The demo's own squares add empty positions, Goals, one Milestone and the Quest. The day is Monday 2026-12-07.
"""

import contextlib
import copy
import json
import os
import socket
import threading
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

from support_polling import poll_until

from conftest import mod

TZ = ZoneInfo("Europe/Lisbon")
CLOCK = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
VIEWPORTS = {"phone": (390, 844), "desktop": (1280, 800)}
SCHEMES = ("light", "dark")
COMBOS = [(v, s) for v in VIEWPORTS for s in SCHEMES]
DEMO = os.path.join(os.path.dirname(__file__), "..", "fixtures", "demo-grid.json")

MARKS = ("notch", "ticks", "count", "check", "over", "diamond", "hourglass", "underline")


def _habit(node_id, title, important, urgent, target=1, schedule=None):
    return {
        "id": node_id,
        "type": "Habit",
        "title": title,
        "important": important,
        "urgent": urgent,
        "owner": "person",
        "minimum": "One minute.",
        "daily_target": target,
        "mode": "count",
        "time_slots": [],
        "schedule": schedule or {"kind": "daily"},
    }


def _milestone(node_id, title, important, urgent):
    return {
        "id": node_id,
        "type": "Milestone",
        "title": title,
        "important": important,
        "urgent": urgent,
        "owner": "person",
        "test_of_done": "All of it is done.",
        "target_date": "2027-03-31",
    }


def _step(node_id, title):
    return {"id": node_id, "type": "Step", "title": title, "important": False, "urgent": False, "owner": "person"}


def _supports(frm, to, position):
    return {
        "type": "SUPPORTS",
        "from": frm,
        "to": to,
        "reason": f"{frm} helps {to}",
        "position": position,
        "rank": position,
    }


def look_grid(goal_icons=None):
    """The demo grid plus the squares above. `goal_icons` maps a Goal id to the icon name written on it."""
    with open(DEMO) as f:
        data = json.load(f)
    data = copy.deepcopy(data)
    data["nodes"] += [
        _habit("h-count", "Stretch", True, True, target=3),
        _habit("h-target", "Journal", True, False),
        _habit("h-over", "Water", False, True),
        _habit("h-plain", "Tidy", False, False, target=2),
        _habit("h-rest", "Long walk", True, False, schedule={"kind": "weekdays", "weekdays": ["tuesday"]}),
        _habit("h-wait", "Backup", False, False),
        _milestone("m-ready", "Ten pages", False, False),
        _milestone("m-plain", "First draft", True, True),
        _step("s-ready", "Write ten pages"),
        _step("s-open", "Write the outline"),
    ]
    slots = ("h-count", "h-target", "h-over", "h-plain", "h-rest", "h-wait", "m-ready", "m-plain")
    data["links"] += [_supports(n, "g-health", i + 1) for i, n in enumerate(slots)]
    data["links"] += [_supports("s-ready", "m-ready", 1), _supports("s-open", "m-plain", 1)]
    for node in data["nodes"]:
        if node["id"] in (goal_icons or {}):
            node["icon"] = goal_icons[node["id"]]
    return data


def _free_socket():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    return sock, f"http://127.0.0.1:{sock.getsockname()[1]}"


def _post(url, body, headers):
    request = urllib.request.Request(
        url + "/api/ops/record_event",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", **headers},
    )
    return json.load(urllib.request.urlopen(request))


def person_done(url, node_id, key):
    answer = _post(url, {"kind": "done", "node_id": node_id, "idempotency_key": key}, {"Origin": url})
    assert answer["ok"] is True, answer


def agent_done(url, node_id, key):
    answer = _post(url, {"kind": "done", "node_id": node_id, "idempotency_key": key}, {"Intendora-Agent": "helper"})
    assert answer["ok"] is True, answer


@contextlib.contextmanager
def serve(tmp_path, grid, clock=CLOCK, record=None):
    """Load `grid` into a fresh store, serve it on a free port, call `record(url)` to make today's events, yield the url."""
    uvicorn = __import__("pytest").importorskip("uvicorn")
    sock, url = _free_socket()
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, grid, now=LOADED_AT)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: clock)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    try:
        if record:
            record(url)
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


def record_look_day(url):
    person_done(url, "h-count", "look-1")
    person_done(url, "h-target", "look-2")
    person_done(url, "h-over", "look-3")
    person_done(url, "h-over", "look-4")
    person_done(url, "s-ready", "look-5")
    agent_done(url, "h-wait", "look-6")


def day_of(url):
    with urllib.request.urlopen(url + "/api/day") as r:
        return json.load(r)


def open_page(browser, url, viewport, scheme, locale=None):
    """A new browser context and page on `/app`, waited until 81 gridcells exist. Returns (context, page)."""
    w, h = VIEWPORTS[viewport]
    options = {"viewport": {"width": w, "height": h}, "color_scheme": scheme, "has_touch": viewport == "phone"}
    if locale:
        options["locale"] = locale
    context = browser.new_context(**options)
    page = context.new_page()
    page.goto(url + "/app", wait_until="load", timeout=15000)
    poll_until(lambda: page.locator('[role="gridcell"]').count() >= 81, 15)  # the first render on a loaded box
    return context, page


def projection(page):
    return json.loads(page.eval_on_selector('script[type="application/json"]#day', "e => e.textContent"))


def rgb_of(text):
    nums = [
        float(x)
        for x in text[text.index("(") + 1 : text.index(")")].replace("/", ",").replace(" ", ",").split(",")
        if x
    ]
    return tuple(round(n) for n in nums[:3])


def hex_rgb(hexstr):
    return tuple(int(hexstr[i : i + 2], 16) for i in (1, 3, 5))
