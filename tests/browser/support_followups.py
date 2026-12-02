"""Shared pieces of the browser tests of the follow-ups page (`test_followups_page.py`). Written by the tester; the builder never edits tests/.
Not a test file. It builds on `support_panel_and_notice_pages` and `support_grid_pages` (the same grid, the same server, the same finger) and adds only:
the grid with a third waiting dinner, a recorder of the person's writes, the server's own reads, and the ways the details and the follow-up form are reached.

THE SERVER CONTRACT THE PAGE TALKS TO is `tests/service/test_followups_service.py` (it wins where the plan differs). Names used here:
  `add_successor {node_id, title, type?, fields?, reason}`      `change_successor {node_id, fields?, reason?, remove?}`   (both reversible: one `reverse_event`)
  `GET /api/node/<id>` also answers `chain`, `chain_parent`, `offers_add_successor`, `offers_change_successor` (no `version`).

THE DOM CONTRACT (the builder implements it; every hook is the plan's, the words are EXPERIENCE.md's or the plan's):
  * Panel: a Goal or Milestone for which the server answers `offers_add_successor` carries `button[data-action="add_successor"]` `What comes next`, the LAST key of
    `[role=dialog] .rows`. Nothing else (a Step, a Habit, the centre, an ongoing Goal) carries it.
  * The add form is a sheet `[role=dialog]`: heading `What comes next`; the sub-line `After <the title of the last node of the chain>`; `Title`; for a Milestone
    `Test of done` (textarea) and `Target date` (`input[type=date]`); for a Goal `Test of done` and no date; the reason, labelled `How does this help <chain_parent title>?`
    once the node's read has answered; `button[data-action="add_successor_save"]` `Add`; an alert line `[role=alert]`. A blank reason sends nothing and says
    `Say how this helps before you add it.`; a refusal shows the server's sentence there and every typed value stays. Saved: the sheet closes, the notice says
    `Recorded.` with its `Undo` (the record's reversal: one `reverse_event`), and the details of the node open with the new one listed.
  * Details (`[data-view="square"]`) of a Goal or Milestone: a section headed `Comes next` listing every node of the server's `chain`, in order; each item shows its
    title, for a Milestone `By <its date written out>`, its reason, and `button[data-action="open_chain_item"][data-node="<id>"]` `Open` (accessible name
    `Open <title>`) which opens that node's details. An empty chain says `Nothing yet.`. When `offers_add_successor` is true, `button[data-action="add_successor"]`
    `Add what comes next` follows the list and opens the same form.
  * Details of a waiting one (`offers_change_successor` true): a section headed `Comes after` with an `open_chain_item` key named for its predecessor;
    `button[data-action="change_successor"]` `Change`, which turns the details into a form (`Title`, `Test of done`, `Target date`) (a reason field labelled `How does this help <chain_parent title>?`) with `Save` (ONE `change_successor`
    holding only what changed, `fields` and or `reason`) and `Cancel` (writes nothing);
    `button[data-action="remove_successor"]` `Remove`, which first asks `Remove <title>? What comes after it moves up.` with `button[data-action="remove_successor_yes"]`
    `Remove` and `button[data-action="remove_successor_no"]` `Keep it`; yes sends ONE `change_successor {node_id, remove: true}`, shows `Recorded.` with `Undo`, and opens the
    predecessor's details. A placed square's details carry neither `change_successor` nor `remove_successor`.
"""

import json
import re
import socket
import threading
import urllib.error
import urllib.request
from contextlib import contextmanager

import pytest
from support_grid_pages import CLOCK, LOADED_AT, at_view, demo_grid, edit_grid, sel, tap, wait_until
from support_panel_and_notice_pages import open_panel_of, press_key, settle
from support_writes import persons_writes

from conftest import mod

FIRST, SECOND, THIRD = "m-dinner-party", "m-dinner-party-2", "m-dinner-party-3"
TITLE_FIRST, TITLE_SECOND, TITLE_THIRD = "First dinner for four", "Second dinner, for six", "Third dinner, for eight"
REASON_SECOND = "A second dinner shows the first one was not luck."
REASON_THIRD = "Each dinner a little bigger"
PARENT_TITLE = "A kitchen I cook in every day"
NEEDS_REASON = "Say how this helps before you add it."
STILL_WAITING = "Something waits to come after this. Remove it under Comes next first, or confirm this one."
NEEDS_DATE = "A milestone needs a target date."
ADD_FORM = '[role="dialog"]'


def followups_grid():
    """The 7b grid plus `m-dinner-party-3` waiting behind `m-dinner-party-2` (no link), and a test of done on g-pantry (it already has one)."""
    data = edit_grid(demo_grid())
    data["nodes"].append(
        {
            "id": THIRD,
            "type": "Milestone",
            "title": TITLE_THIRD,
            "important": False,
            "urgent": False,
            "owner": "person",
            "test_of_done": "Eight friends fed at one table",
            "target_date": "2027-04-30",
            "predecessor_id": SECOND,
            "placement_reason": REASON_THIRD,
            "placement_reason_source": "person",
        }  # fmt: skip
    )
    for n in data["nodes"]:
        if n["id"] == "g-pantry":
            n["test_of_done"] = n.get("test_of_done") or "Every jar in date"
    return data


@contextmanager
def serve_followups(tmp_path, *, clock=CLOCK):
    """The followups grid on a running service, built like `support_panel_and_notice_pages.serve_fix`. Yields the URL."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, followups_grid(), now=LOADED_AT)
    rows = store.query(
        "MATCH (:Node {id:'h-plan-week'})-[r:SUPPORTS]->(:Node {id:'g-kitchen'}) SET r.waiting = true RETURN count(r) AS n"
    )
    assert rows[0]["n"] == 1
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: clock)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    assert wait_until(lambda: server.started, 15), "the service did not start"
    try:
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


# ---------------------------------------------------------------------------------------------- what the server says
def read_node(url, node_id):
    """`GET /api/node/<id>` as the page reads it (the whole body: `node`, `chain`, `chain_parent`, `offers_*`)."""
    try:
        with urllib.request.urlopen(f"{url}/api/node/{node_id}") as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return json.load(e)


def chain_ids(url, node_id):
    return [c["id"] for c in read_node(url, node_id).get("chain", [])]


def archived(url, node_id):
    body = read_node(url, node_id)
    assert body.get("ok") is True and "node" in body, body
    return body["node"].get("archived_at") is not None


# ---------------------------------------------------------------------------------------------- what the page sends
class Sent:
    """The requests the page makes. `writes()` is the person's writes only (`note_shown` is never one), as (operation, body without its key)."""

    def __init__(self, page):
        self.requests = []
        page.on("request", self._on)

    def _on(self, request):
        self.requests.append(request)

    def writes(self):
        out = []
        for r in persons_writes(self.requests):
            body = r.post_data_json
            body = {k: v for k, v in (body or {}).items() if k != "idempotency_key"}
            out.append((r.url.split("/api/ops/")[1].split("?")[0], body))
        return out

    def of(self, operation):
        return [b for op, b in self.writes() if op == operation]


# ---------------------------------------------------------------------------------------------- reaching things
def overview(node_id):
    return f'[data-view="overview"] [data-node="{node_id}"]'


def panel_of(page, node_id, phone=True):
    return open_panel_of(page, overview(node_id), phone)


def square(page):
    return page.locator(sel("square"))


def square_node(page):
    return page.evaluate("document.querySelector('[data-view=\"square\"]')?.dataset.node || null")


def open_details(page, node_id, phone=True):
    panel_of(page, node_id, phone)
    press_key(page, "details", phone)
    at_view(page, "square")
    assert wait_until(lambda: square_node(page) == node_id), square_node(page)
    return square(page)


def section(page, heading):
    """The details' section headed `heading` (its `h3`), or an empty locator."""
    return (
        square(page)
        .locator("section")
        .filter(has=page.locator("h3", has_text=re.compile(rf"^\s*{re.escape(heading)}\s*$")))
    )


def chain_buttons(page, heading="Comes next"):
    """(node, accessible name) of every `open_chain_item` key of the section, in order."""
    rows = (
        section(page, heading)
        .locator('button[data-action="open_chain_item"]')
        .evaluate_all(
            "els => els.map(e => [e.dataset.node, e.getAttribute('aria-label') || e.textContent.replace(/\\s+/g, ' ').trim()])"
        )
    )
    return [tuple(r) for r in rows]


def open_chain_item(page, node_id, phone=True, heading="Comes next"):
    btn = section(page, heading).locator(f'button[data-action="open_chain_item"][data-node="{node_id}"]')
    assert btn.count() == 1, (node_id, chain_buttons(page, heading))
    tap(page, btn.first, phone)
    assert wait_until(lambda: square_node(page) == node_id), (node_id, square_node(page))
    return square(page)


def square_key(page, action):
    k = square(page).locator(f'button[data-action="{action}"]')
    return k  # noqa: RET504


def dialog_keys(page):
    return page.eval_on_selector_all(
        '[role="dialog"] button:not(.grab)',
        "els => els.map(e => [e.dataset.action || null, e.textContent.replace(/\\s+/g, ' ').trim(), e.getBoundingClientRect().height])",
    )


def last_row_action(page):
    """The data-action of the last key among the panel's rows."""
    return page.evaluate(
        "(() => { const ks = [...document.querySelectorAll('[role=\"dialog\"] .rows button')]; "
        "return ks.length ? ks[ks.length - 1].dataset.action || null : null; })()"
    )


def open_add_form(page, node_id, phone=True):
    """From the panel of `node_id`: the key `What comes next`, then the form's sheet at rest."""
    panel_of(page, node_id, phone)
    press_key(page, "add_successor", phone)
    form = form_of(page)
    return form  # noqa: RET504


def form_of(page):
    assert wait_until(lambda: page.locator(f'{ADD_FORM} [data-action="add_successor_save"]').count() == 1), (
        "the form did not open"
    )
    return settle(page)


def field(page, label):
    d = page.locator(ADD_FORM)
    if label == "Title":
        return d.get_by_label("Title", exact=True)
    if label == "Test of done":
        return d.get_by_label(re.compile(r"^Test of done", re.I))
    if label == "Target date":
        return d.get_by_label(re.compile(r"^Target date", re.I))
    return d.get_by_label(label)


def reason_field(page, parent_title=PARENT_TITLE):
    f = page.locator(ADD_FORM).get_by_label(f"How does this help {parent_title}?")
    assert wait_until(lambda: f.count() == 1), (
        f"no field named `How does this help {parent_title}?` (the read of the node has not answered, or the label is wrong)"
    )
    return f


def alert_text(page):
    return " ".join(t.strip() for t in page.locator(f'{ADD_FORM} [role="alert"]').all_inner_texts()).strip()


def save_add(page, phone=True):
    tap(page, page.locator(f'{ADD_FORM} button[data-action="add_successor_save"]').first, phone)


def fill_milestone(page, title, test, date, reason, parent_title=PARENT_TITLE):
    field(page, "Title").fill(title)
    field(page, "Test of done").fill(test)
    field(page, "Target date").fill(date)
    reason_field(page, parent_title).fill(reason)


def reach_key(page, word, phone=True):
    """Tap the panel key named exactly `word` the way a person does: pull the sheet up by its handle until the key is wholly in view, then scroll the sheet's own content to it."""
    from support_grid_pages import Finger
    from support_panel_and_notice_pages import handle_centre

    btn = page.locator('[role="dialog"] button:not(.grab)').filter(has_text=re.compile(rf"^\s*{re.escape(word)}\s*$"))
    assert btn.count() == 1, (word, dialog_keys(page))
    height = page.viewport_size["height"]

    def in_view():
        box = btn.first.bounding_box()
        return box is not None and box["y"] >= 0 and box["y"] + box["height"] <= height

    for _ in range(4):
        if in_view():
            break
        if phone:
            x, y = handle_centre(page)
            Finger(page.context, page).swipe(x, y, 0, -500, steps=12, gap=0.03)
            settle(page)
        btn.first.scroll_into_view_if_needed()
        settle(page)
    assert in_view(), f"`{word}` is still outside the screen after pulling the sheet up and scrolling it"
    tap(page, btn.first, phone)
