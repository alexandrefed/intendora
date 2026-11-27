"""Slice 2l: a Step under a Milestone is done from the page, agent work is listed under the grid and acknowledged from there, a Quest
never looks finished after one Step, and every button is 44 px. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never
edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1, so the Mac never runs it (the Playwright import is inside
the fixture, behind importorskip).

Run on the box:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_below_the_grid_browser.py

DOM contract (plan 2026-11-25-step2-slice-2l, tester brief; the tests rely on exactly these names):
  * `<section id="agent-work">` in the shell. It carries `hidden` when the list is empty.
  * One row per waiting agent Done: `[data-event="<event id>"]`, holding the row text `<title>: Done by <agent>. Awaiting your
    acknowledgement.`, a `.evidence` element when the item has evidence, `button[data-action="acknowledge"]` (text `Acknowledge`) and
    `button[data-action="reopen"]` (text `Reopen`). The row text is measured here with the buttons and `.evidence` taken out of the row.
  * A square whose state has `waiting_ack` holds `.waiting` with the text `Awaiting your acknowledgement`, and no Done button.
  * A `[data-node]` element of a Quest never carries `is-done`; a Step's carries it when done (the 2k contract).
  * `#notice` reads exactly `Recorded. Undo` after a Done or an Acknowledge, and its button is at least 44 by 44 CSS px at 390 px wide.
  * AD-10: a Done changes only the tapped node's `[data-node]` elements, `#notice` and `#agent-work`; `#grid` is never replaced.

The service: `create_app` over a store loaded with `ready_grid()` (invented data), under uvicorn in a thread on port 0 of 127.0.0.1, its own
origin allowed. THE REAL CLOCK is used (no `clock=`), so a Done written now shows as done today after a reload. The nodes used have a
target every day: the Steps `s-shared`, `s-og`, `s-gp` and the Quest `q-open`. An agent's Done is posted from the test with the header
`Intendora-Agent: helper` and no Origin, which is the command line's way in (`agent:helper`).

The screenshot for the lead is written to <tempdir>/intendora-2l/agent-work.png (the path is printed).
"""

import json
import os
import pathlib
import re
import socket
import sys
import tempfile
import threading
import time
import urllib.request

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "service"))  # the fixtures live with the service tests

from conftest import mod  # noqa: E402

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: browser test machine only (INTENDORA_BROWSER=1)"
    ),
]

IS_DONE = re.compile(r"(^|\s)is-done(\s|$)")
WAITING_TEXT = "Awaiting your acknowledgement"
AGENT_WORK = "#agent-work"
NOTICE = "#notice"


def sel(square, action):
    return f'{square} button[data-action="{action}"]'


def square(node_id):
    return f'[data-node="{node_id}"]'


def observe_script(selector):
    return (
        """
() => {
  const inside = n => {
    const e = n.nodeType === 1 ? n : n.parentElement;
    return !!(e && e.closest('%s'));
  };
  window.__mutations = [];
  window.__observer = new MutationObserver(records => {
    for (const r of records) {
      window.__mutations.push({type: r.type, inside: inside(r.target),
                               target: (r.target.id || r.target.nodeName) + '.' + (r.target.className || '')});
    }
  });
  window.__observer.observe(document.body, {subtree: true, childList: true, attributes: true, characterData: true});
}
"""
        % selector
    )


@pytest.fixture
def base_url(tmp_path):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from support_2h import ready_grid

    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, ready_grid(), now=datetime(2026, 11, 30, 9, 0, tzinfo=ZoneInfo("Europe/Paris")))
    app = mod("web.app").create_app(store, allowed_origins=[url])  # the real clock, see the docstring
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started, "the service did not start"
    yield url
    server.should_exit = True
    thread.join(timeout=10)
    store.close()


@pytest.fixture
def phone(base_url):
    """A 390 px wide page with touch, loaded at the top block."""
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
        page = context.new_page()
        page.goto(base_url + "/")
        page.set_default_timeout(10000)  # a missing control fails in 10 seconds, not 30
        page.expect = sync_api.expect
        page.base_url = base_url
        page.posts = []  # every POST the page sends: (path, parsed body)
        page.on(
            "request",
            lambda r: page.posts.append((r.url.split("/api", 1)[-1], json.loads(r.post_data or "{}")))
            if r.method == "POST"
            else None,
        )
        yield page
        browser.close()


def open_block(page, block_id, expected_square):
    page.locator(square(block_id)).tap()
    page.expect(page.locator(expected_square)).to_be_visible()


def open_hold_m_p1(page):
    open_block(page, "g-hold", square("m-p1"))
    open_block(page, "m-p1", square("s-shared"))


def open_hold_ongoing(page):
    open_block(page, "g-hold", square("g-ongoing"))
    open_block(page, "g-ongoing", square("s-og"))


def open_a_plain(page):
    open_block(page, "g-a", square("g-plain"))
    open_block(page, "g-plain", square("s-gp"))


def agent_done(page, node_id):
    """An agent's Done, posted from outside the page: no Origin, `Intendora-Agent: helper`. Returns the event id."""
    request = urllib.request.Request(
        page.base_url + "/api/ops/record_event",
        data=json.dumps({"kind": "done", "node_id": node_id, "idempotency_key": f"browser-{node_id}-{time.time_ns()}"}).encode(),
        headers={"Content-Type": "application/json", "Intendora-Agent": "helper"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as r:  # noqa: S310
        body = json.loads(r.read())
    assert body["ok"] is True, body
    return body["events"][0]["id"]


def tap_and_wait(page, locator, operation):
    with page.expect_response(lambda r: r.url.split("?")[0].endswith("/api/ops/" + operation)) as info:
        locator.tap()
    return info.value.json()


def box(page, selector):
    b = page.locator(selector).bounding_box()
    assert b is not None, f"{selector} has no box"
    return b


def row_text(page, event_id=None):
    """The text of the one row, with its buttons and its `.evidence` taken out, whitespace folded."""
    return page.evaluate(
        """(eventId) => {
          const rows = [...document.querySelectorAll('#agent-work [data-event]')];
          const row = eventId ? rows.find(r => r.dataset.event === eventId) : rows[0];
          if (!row) return null;
          const copy = row.cloneNode(true);
          copy.querySelectorAll('button, .evidence').forEach(n => n.remove());
          return copy.textContent.replace(/\\s+/g, ' ').trim();
        }""",
        event_id,
    )


# ---------------------------------------------------------------- Done one hop deeper
def test_a_step_under_a_milestone_is_done_from_its_own_square_and_only_that_changes(phone):
    page, expect = phone, phone.expect
    open_hold_m_p1(page)
    expect(page.locator(square("s-shared") + " .badge")).to_have_text("0/1")
    expect(page.locator(sel(square("s-shared"), "done"))).to_be_visible()
    expect(page.locator(square("s-shared"))).not_to_have_class(IS_DONE)  # the twin of what follows
    page.evaluate("document.getElementById('grid').__marker = 'the-same-element'")
    page.evaluate(observe_script(f'{square("s-shared")}, #notice, #agent-work'))
    tap_and_wait(page, page.locator(sel(square("s-shared"), "done")), "record_event")
    expect(page.locator(square("s-shared") + " .badge")).to_have_text("1/1")
    expect(page.locator(NOTICE)).to_have_text("Recorded. Undo")
    expect(page.locator(square("s-shared"))).to_have_class(IS_DONE)  # a Step looks done
    b = box(page, NOTICE + " button")
    assert b["width"] >= 44 and b["height"] >= 44, b
    mutations = page.evaluate("window.__mutations")
    page.evaluate("window.__observer.disconnect()")
    assert [m for m in mutations if m["inside"]], "nothing changed inside the square, so the Done did nothing visible"
    outside = [m for m in mutations if not m["inside"]]
    assert not outside, f"a Done changed something outside the square, #notice and #agent-work: {outside[:5]}"
    assert page.evaluate("document.getElementById('grid').__marker") == "the-same-element", "#grid was replaced"


def test_after_a_reload_the_step_under_the_milestone_still_reads_done_with_its_undo(phone):
    page, expect = phone, phone.expect
    open_hold_m_p1(page)
    tap_and_wait(page, page.locator(sel(square("s-shared"), "done")), "record_event")
    expect(page.locator(square("s-shared") + " .badge")).to_have_text("1/1")
    page.reload()
    open_hold_m_p1(page)
    expect(page.locator(square("s-shared") + " .badge")).to_have_text("1/1")
    expect(page.locator(sel(square("s-shared"), "undo"))).to_have_count(1)
    expect(page.locator(sel(square("s-shared"), "done"))).to_have_count(0)


def test_the_write_of_a_nested_grid_carries_its_centre(phone):
    page = phone
    open_hold_m_p1(page)
    page.posts.clear()
    with page.expect_request(lambda r: r.method == "POST" and "/api/ops/record_event" in r.url) as info:
        page.locator(sel(square("s-shared"), "done")).tap()
    assert "centre=m-p1" in info.value.url, info.value.url  # the grid the page shows, sent with the write


# ---------------------------------------------------------------- acknowledge
def test_an_agents_work_is_listed_under_the_grid_and_acknowledged_from_there(phone):
    page, expect = phone, phone.expect
    open_hold_m_p1(page)  # twin of the empty state: nothing waits yet, so the section is hidden
    expect(page.locator(AGENT_WORK)).to_have_count(1)  # the section is in the shell, so "hidden" below is not "absent"
    expect(page.locator(AGENT_WORK)).to_be_hidden()
    event_id = agent_done(page, "s-og")
    page.reload()
    expect(page.locator(AGENT_WORK)).to_be_visible()
    expect(page.locator(AGENT_WORK + " [data-event]")).to_have_count(1)
    assert row_text(page) == "s-og: Done by helper. Awaiting your acknowledgement."
    assert page.locator(f'{AGENT_WORK} [data-event="{event_id}"]').count() == 1
    expect(page.locator(AGENT_WORK + " .evidence")).to_have_count(0)  # no evidence was recorded, so no element for it
    open_hold_ongoing(page)
    expect(page.locator(square("s-og") + " .waiting")).to_have_text(WAITING_TEXT)
    expect(page.locator(sel(square("s-og"), "done"))).to_have_count(0)
    os_dir = pathlib.Path(tempfile.gettempdir()) / "intendora-2l"
    os_dir.mkdir(exist_ok=True)
    shot = os_dir / "agent-work.png"
    page.screenshot(path=str(shot), full_page=True)
    print(f"\nSCREENSHOT {shot}")
    answer = tap_and_wait(page, page.locator(sel(AGENT_WORK + " [data-event]", "acknowledge")), "acknowledge")
    assert answer["ok"] is True
    expect(page.locator(AGENT_WORK + " [data-event]")).to_have_count(0)
    expect(page.locator(AGENT_WORK)).to_be_hidden()
    expect(page.locator(NOTICE)).to_have_text("Recorded. Undo")
    expect(page.locator(square("s-og") + " .waiting")).to_have_count(0)
    expect(page.locator(square("s-og") + " .badge")).to_have_text("1/1")


def test_the_twin_reopen_clears_the_row_and_the_step_is_open_again(phone):
    page, expect = phone, phone.expect
    agent_done(page, "s-gp")
    page.reload()
    expect(page.locator(AGENT_WORK + " [data-event]")).to_have_count(1)
    assert row_text(page) == "s-gp: Done by helper. Awaiting your acknowledgement."
    answer = tap_and_wait(page, page.locator(sel(AGENT_WORK + " [data-event]", "reopen")), "acknowledge")
    assert answer["ok"] is True
    expect(page.locator(AGENT_WORK + " [data-event]")).to_have_count(0)
    open_a_plain(page)
    expect(page.locator(square("s-gp") + " .badge")).to_have_text("0/1")
    expect(page.locator(sel(square("s-gp"), "done"))).to_be_visible()
    expect(page.locator(square("s-gp") + " .waiting")).to_have_count(0)


def test_the_acknowledge_and_reopen_buttons_say_acknowledge_and_reopen(phone):
    page, expect = phone, phone.expect
    agent_done(page, "s-gp")
    page.reload()
    row = page.locator(AGENT_WORK + " [data-event]")
    expect(row).to_have_count(1)
    expect(row.locator('button[data-action="acknowledge"]')).to_have_text("Acknowledge")
    expect(row.locator('button[data-action="reopen"]')).to_have_text("Reopen")


def test_an_agents_note_and_evidence_show_in_the_row(phone):
    page, expect = phone, phone.expect
    request = urllib.request.Request(
        page.base_url + "/api/ops/record_event",
        data=json.dumps({"kind": "done", "node_id": "s-gp", "idempotency_key": "browser-evidence",
                         "evidence": "https://example.test/proof", "note": "Booked it."}).encode(),  # fmt: skip
        headers={"Content-Type": "application/json", "Intendora-Agent": "helper"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as r:  # noqa: S310
        assert json.loads(r.read())["ok"] is True
    page.reload()
    expect(page.locator(AGENT_WORK + " [data-event]")).to_have_count(1)
    expect(page.locator(AGENT_WORK + " [data-event] .evidence")).to_contain_text("https://example.test/proof")
    assert row_text(page) == "s-gp: Done by helper. Awaiting your acknowledgement."  # the evidence is not part of the row text


# ---------------------------------------------------------------- a Quest
def test_a_quest_with_one_step_done_never_looks_finished_and_a_step_does(phone):
    page, expect = phone, phone.expect
    open_block(page, "g-hold", square("m-quest-open"))
    open_block(page, "m-quest-open", square("q-open"))
    expect(page.locator(square("q-open") + " .badge")).to_have_text("0/1")
    tap_and_wait(page, page.locator(sel(square("q-open"), "done")), "record_event")
    expect(page.locator(square("q-open") + " .badge")).to_have_text("1/1")
    expect(page.locator(square("q-open"))).not_to_have_class(IS_DONE)
    # the twin: a Step done in the same way does carry the look
    page.reload()
    open_hold_m_p1(page)
    tap_and_wait(page, page.locator(sel(square("s-shared"), "done")), "record_event")
    expect(page.locator(square("s-shared"))).to_have_class(IS_DONE)


# ---------------------------------------------------------------- sizes
def test_every_button_of_the_agent_work_list_is_at_least_44_by_44(phone):
    page, expect = phone, phone.expect
    agent_done(page, "s-gp")
    agent_done(page, "s-og")
    page.reload()
    expect(page.locator(AGENT_WORK + " [data-event]")).to_have_count(2)
    buttons = page.locator(AGENT_WORK + " button")
    assert buttons.count() == 4  # two rows, Acknowledge and Reopen each
    for i in range(buttons.count()):
        b = buttons.nth(i).bounding_box()
        assert b is not None and b["width"] >= 44 and b["height"] >= 44, (i, b)
