"""Shared pieces of the browser tests of the panel, sheet, square and notice fixes (the files `test_panel_keys_and_words.py`,
`test_panel_reach_on_phone.py` and `test_selected_square_and_menu_rows.py`). Written by the tester; the builders never edit tests/.
Not a test file. It builds on `support_grid_pages` (the same grid, the same server, the same finger) and adds only what those
tests did not need: a clock that can move, a Done reported through an AI, two Steps that support a Milestone, the demo flag,
a recorder of the page's writes, and the way a Goal's panel is reached now.

The DOM contract these tests rely on (the names are derived from the existing contracts of slices 7a1 to 7d; the words on the
keys are EXPERIENCE.md's):
  * Every key of the panel is a `button[data-action="<the server's action name>"]` inside `[role="dialog"]` (the handle excluded).
    `undo` reads `Undo`, `do_it_anyway` reads `Do it anyway`.
  * Keys that do nothing yet are not shown: `why`, `history`, `mark_delivered`. Until their nodes build them (9d, 9a) the page also
    leaves out `confirm_achieved` and `acknowledge`.
  * The panel's status line is the one element `[role="dialog"] [data-status]` under the type; the line `Even just: <minimum>` is
    the one element `[role="dialog"] [data-even-just]`, above the `done` key.
  * A refusal's words show inside the dialog, in the one element `[role="dialog"] [data-panel-problem]`.
  * The selected square carries `aria-selected="true"` while its panel is open (and only that square).
  * The single square `[data-view="square"]` holds one `[data-field="<name>"]` element per fact it shows: `owner`, `important`,
    `urgent`, `count`, `pace`, `delivered`, `evidence`.
  * In a block `[data-view="block"]` a small key `[data-action="goal_panel"]` beside the arrows opens the block's own Goal's panel.
    On the overview, a press on a Goal travels to its block and opens no panel.
  * The grid page of a service that runs the demo carries the words `Demo data`.
"""

import copy
import json
import re
import socket
import threading
from contextlib import contextmanager
from datetime import datetime

import pytest
from support_grid_pages import (
    CLOCK,
    LOADED_AT,
    TZ,
    at_view,
    demo_grid,
    dialogs,
    edit_grid,
    has_a_3x3,
    open_panel,  # noqa: F401  (re-exported to the test files that import it from here)
    plain_open_panel,
    sel,
    tap,
    wait_until,
)
from support_polling import poll_settled, poll_until
from support_writes import is_persons_write

from conftest import mod

HIDDEN_KEYS = {"mark_delivered"}  # its screen does not exist yet (`why` has its key since 16a, `history` since 10e2)
LATER_KEYS = {
    "acknowledge"
}  # 9a adds the key and its sheet (9d built `confirm_achieved`: it is no longer a later key, so a panel lists it)
MAYBE_KEYS = {"done_yesterday"}  # comes with 15a: absent, or if shown then it writes
KEY_WORDS = {"undo": "Undo", "do_it_anyway": "Do it anyway", "plan_for_today": "Plan for today", "skip": "Skip",
             "skip_time_slot": "Skip time slot", "details": "Details", "open_goal_grid": "Open goal grid", "why": "Why"}  # fmt: skip
GOAL_KEY = '[data-view="block"] [data-action="goal_panel"]'
STEP_A = ("s-draft-list", "Draft the week's shopping list")
STEP_B = ("s-check-pantry", "Check the pantry against the list")
MILESTONE = ("m-dinner-party", "First dinner for four")


def with_milestone_steps(data):
    """Two Steps that support the Milestone `m-dinner-party` (they show in the overview, in the block of that Milestone)."""
    data = copy.deepcopy(data)
    base = {"important": False, "urgent": False, "owner": "person"}
    for (node_id, title), pos in ((STEP_A, 2), (STEP_B, 3)):
        data["nodes"].append({"id": node_id, "type": "Step", "title": title, **base})
        data["links"].append(
            {
                "type": "SUPPORTS",
                "from": node_id,
                "to": "m-dinner-party",
                "reason": f"It moves the Milestone ({pos}).",
                "position": pos,
                "rank": 20 + pos,
            }  # fmt: skip
        )
    return data


@contextmanager
def serve_fix(tmp_path, *, clock=CLOCK, via_ai=(), milestone_steps=False, demo=False, settled=False):
    """The 7b/7c/7d grid, with: `clock` (the service's own day), `via_ai` (node ids the person's AI marked done today,
    through `Claude Code`), `milestone_steps` (see above), `demo` (the service says it runs the demo). `settled`: the morning strip and the
    low-capacity offer are already marked shown for the day, as they are on every opening after the first, so the grid sits where it does
    then and a test does not depend on being the first page the service ever painted."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    data = edit_grid(demo_grid())
    if milestone_steps:
        data = with_milestone_steps(data)
    mod("loader").load_grid(store, data, now=LOADED_AT)
    rows = store.query(
        "MATCH (:Node {id:'h-plan-week'})-[r:SUPPORTS]->(:Node {id:'g-kitchen'}) SET r.waiting = true RETURN count(r) AS n"
    )
    assert rows[0]["n"] == 1
    record = mod("ops.record").record_event
    for n, node_id in enumerate(via_ai, 1):
        out = record(
            store, {"kind": "done", "node_id": node_id, "idempotency_key": f"ai-fix7-{n}"},
            actor="person", via="ai:Claude Code", now=datetime(2026, 12, 7, 9, 5, tzinfo=TZ),
        )  # fmt: skip
        assert out["ok"], out
    if settled:
        for n, what in enumerate(("morning_strip", "low_capacity_suggestion"), 1):
            out = mod("ops.shown").note_shown(
                store, {"what": what, "idempotency_key": f"settled-{n}"}, actor="person", via="web", now=clock
            )
            assert out["ok"], out
    app = mod("web.app").create_app(
        store, allowed_origins=[url], clock=lambda: clock, **({"demo": True} if demo else {})
    )
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    try:
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


def state_of(url, node_id, centre=None):
    from support_grid_pages import get_day

    return next(n for n in get_day(url, centre)["nodes"] if n["node_id"] == node_id)


def outside_write(url, operation, body, key):
    """A write from outside the page (the person's other device): the page does not hear of it."""
    import urllib.request

    req = urllib.request.Request(
        f"{url}/api/ops/{operation}", data=json.dumps({**body, "idempotency_key": key}).encode(),
        headers={"Content-Type": "application/json", "Origin": url},
    )  # fmt: skip
    out = json.load(urllib.request.urlopen(req))
    assert out.get("ok") is True, out
    return out


class Writes:
    """The person's writes the page sends: (operation, body). Read from a Python list, never through the page. A `note_shown` the page
    sends on its own when it paints something is not one (support_writes.is_persons_write, the one predicate)."""

    def __init__(self, page):
        self.items = []
        page.on("request", self._on)

    def _on(self, request):
        if is_persons_write(request.method, request.url):
            try:
                body = request.post_data_json
            except Exception:
                body = None
            self.items.append((request.url.split("/api/ops/")[1].split("?")[0], body))

    def of(self, operation):
        return [b for op, b in self.items if op == operation]


# ---------------------------------------------------------------------------------------------- reaching a panel


def is_goal(page, selector):
    return page.locator(selector).first.get_attribute("data-type") == "goal"


def open_goal_panel(page, node_id, phone=True):
    """A Goal's panel: press the Goal on the overview (it travels to its 3x3), then the small key beside the arrows."""
    if page.locator(sel("block")).count() == 0 or not page.locator(f"{sel('block')}:visible").count():
        sq = page.locator(f'[data-view="overview"] [data-node="{node_id}"]').first
        tap(page, sq, phone)
        at_view(page, "block")
    key = page.locator(f"{GOAL_KEY}:visible")
    assert key.count() == 1, f"no key for the block's own Goal's panel in the block of {node_id}"
    tap(page, key.first, phone)
    assert wait_until(lambda: dialogs(page) == 1), f"no panel opened for {node_id}"
    return settle(page)


def settle(page):
    poll_settled(  # the sheet has stopped moving
        lambda: page.evaluate(
            "(() => { const d = document.querySelector('[role=dialog]'); const t = getComputedStyle(d).transform;"
            " const r = d.getBoundingClientRect(); return (t && t !== 'none' ? new DOMMatrix(t).m42 : 0) + r.left; })()"
        ),
        hold=0.2, seconds=4, same=lambda a, b: abs(a - b) < 0.05,
    )  # fmt: skip
    return page.locator('[role="dialog"]')


def open_panel_of(page, selector, phone=True):
    """The panel of the square matching `selector`, whatever its type: a Goal's from inside its 3x3, any other from the square."""
    if is_goal(page, selector) and has_a_3x3(page, page.locator(selector).first.get_attribute("data-node")):
        node = page.locator(selector).first.get_attribute("data-node")
        if selector.startswith('[data-view="block"]'):  # the block's own Goal: pressing it would go back
            key = page.locator(f"{GOAL_KEY}:visible")
            assert key.count() == 1, "no key for the block's own Goal's panel"
            tap(page, key.first, phone)
            assert wait_until(lambda: dialogs(page) == 1), "no panel opened"
            return settle(page)
        return open_goal_panel(page, node, phone)
    return plain_open_panel(page, selector, phone)


def keys(page):
    """(action, text) of every key of the open panel, in the page's order."""
    return page.eval_on_selector_all(
        '[role="dialog"] button:not(.grab)',
        "els => els.map(e => [e.dataset.action || null, e.textContent.replace(/\\s+/g, ' ').trim()])",
    )


def key(page, action):
    k = page.locator(f'[role="dialog"] button[data-action="{action}"]')
    assert k.count() == 1, (action, keys(page))
    return k


def bring_into_view(page, action):
    """If the key is below the screen edge, one drag of the handle upward (what a person does)."""
    from support_grid_pages import Finger

    k = key(page, action)
    box = k.first.bounding_box()
    if box and box["y"] + box["height"] <= 844 and box["y"] >= 0:
        return
    ctx = page.context
    x, y = handle_centre(page)
    Finger(ctx, page).swipe(x, y, 0, -500, steps=12, gap=0.03)
    settle(page)


def press_key(page, action, phone=True):
    if phone:
        bring_into_view(page, action)
    tap(page, key(page, action).first, phone)


def notice_text(page):
    return re.sub(r"\s+", " ", page.locator("#notice").inner_text()).strip()


def wait_for_notice(page):
    assert wait_until(
        lambda: "Recorded" in notice_text(page) and page.locator('#notice [data-action="undo"]').count() == 1, 6.0
    ), "the notice's Undo was not offered after the write's answer"


def server_actions(url, node_id, centre=None):
    return state_of(url, node_id, centre)["actions"]


def handle_centre(page):
    return page.evaluate(
        "(() => { const r = document.querySelector('[role=\"dialog\"] .grab').getBoundingClientRect(); "
        "return [r.left + r.width / 2, r.top + r.height / 2]; })()"
    )
