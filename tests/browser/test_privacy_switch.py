# ruff: noqa: F811  (the fixtures `pages` and `service` come from support_setup_app and are used by name)
"""Step 12a, the privacy switch on the page: the person switches off his AI's reading of his why, his look back and his obstacle plans, and sees that it is off.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_privacy_switch.py

Node check: with the switch off on the page, a read by an approved AI carries none of the three, and the page says so in one line.
Criteria: Story 4.5 (the filter: a marker planted in every private field, the look back, the obstacle plans and the private drafts; off: no read carries one; on:
the purposes and the look back are read, an obstacle plan never is) and Story 7.1 (the switch `Let connected AIs read my why and my look back`: on in a new store, a
tray with a sliding tile, a tap writes at once, with no Save key). The markers are the ones of tests/service/support_privacy.py.

How it runs, through the real page the whole way: Menu, Settings, `Make a key` (the AI's approved key is read off the page, once), then the AI reads through the
connector with that key (the way tests/service/test_privacy.py reads); the switch is tapped on the page; the stored setting is read back through `GET /api/settings`.

The one line (the design's own wording, mockups/views-2026-11-24/lists-and-states.html view 7, `#sw-state`; derived where it says "under"):
    off      a visible element of role `status` whose text is exactly `Off. No connected AI reads your why or your look back.`, once on the screen, below the
             switch (its top at or under the switch's bottom), with no digit in it (never a count)
    on       that sentence is nowhere on the screen (the old static line `Off: an AI no longer sees ...` is not the sentence and must not stand in for it)
A save the service refuses is not a save: the switch goes back, the line is not shown, the store and `GET /api/settings` still say on, the AI still reads.
"""

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from support_connector_serve import call_json, run_client
from support_polling import poll_until
from support_privacy import (
    FIELD_MARKERS,
    LOOK_BACK_MARKER,
    OBSTACLE_MARKERS,
    PRIVATE_MARKERS,
    leaks,
    parts_with_drafts,
    planted_store,
)
from support_setup_app import (  # noqa: F401, I001  (first: it puts tests/service on the path)
    BROWSER,
    DESKTOP,
    get_json,
    pages,
    service,
    settings_of,
    squash,
)

pytestmark = [pytest.mark.browser, BROWSER]

SWITCH = "Let connected AIs read my why and my look back"
OFF_LINE = "Off. No connected AI reads your why or your look back."
TOKEN = re.compile(r"itd_[A-Za-z0-9_-]{43}")
READS = ("read_node", "goal_chain", "read_history", "read_grid", "read_day", "read_session_script")


# ---------------------------------------------------------------- an AI that reads, with the key the page made
def page_key(p, name="walker"):
    """Menu, Settings, a name, `Make a key`: the AI's approved key, read off the page the one time it is shown."""
    p.tap(p.button("Menu"))
    p.tap(
        p.page.get_by_role("button", name="Settings", exact=True)
        .or_(p.page.get_by_role("link", name="Settings", exact=True))
        .or_(p.page.get_by_role("menuitem", name="Settings", exact=True))
    )
    p.expect(p.page.get_by_role("heading", name="Connect your AI")).to_be_visible()
    p.page.get_by_role("textbox", name="Name of the AI").fill(name)
    p.tap(p.button("Make a key"))
    p.expect(p.page.get_by_text("Copy this key now. It is shown only once.")).to_be_visible()
    found = set(TOKEN.findall(p.page.content())) | set(TOKEN.findall(p.page.locator("body").inner_text()))
    for value in p.page.evaluate("() => [...document.querySelectorAll('input,textarea')].map(e => e.value)"):
        found |= set(TOKEN.findall(value or ""))
    assert len(found) == 1, found
    return found.pop()


def open_settings(p):
    p.tap(p.button("Menu"))
    p.tap(
        p.page.get_by_role("button", name="Settings", exact=True)
        .or_(p.page.get_by_role("link", name="Settings", exact=True))
        .or_(p.page.get_by_role("menuitem", name="Settings", exact=True))
    )
    p.expect(p.page.get_by_role("heading", name="Connect your AI")).to_be_visible()


def arguments_for(tool):
    """Every way a read tool is called, built from the tool's own schema: the centre, December, each setup part that holds a planted draft."""
    props = (tool.inputSchema or {}).get("properties", {})
    required = set((tool.inputSchema or {}).get("required", []))
    base = {}
    for name in required:
        if name == "node_id":
            base[name] = "g-centre"
        elif name in ("from", "to"):
            base[name] = "2026-12-01" if name == "from" else "2026-12-31"
        else:
            pytest.fail(f"teach this test an argument for the required field '{name}' of {tool.name}")
    calls = [base]
    if "node_id" in props and "node_id" not in required:
        calls.append({"node_id": "g-centre"})
    if "session" in props:
        calls += [{"session": part} for part in parts_with_drafts()]
    return calls


def read_once(live, token, name, arguments):
    """One read, kept inside the connector's rate limit (a real rule, per connection): calls are spaced under five a second, and a refusal for the rate is waited out and
    asked again, never taken as an answer. Any other refusal is text too; what it says must carry no marker either."""
    for _attempt in range(8):
        time.sleep(0.3)
        try:
            return json.dumps(call_json(live, token, name, arguments))
        except Exception as exc:  # noqa: BLE001
            if "rate limit" not in str(exc).lower():
                return str(exc)
            time.sleep(2)
    pytest.fail(f"the connector kept refusing {name} for its rate limit")


def ai_reads(url, token):
    """Run in a thread of its own: the page's sync driver holds this thread's event loop, and the MCP client needs one of its own."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(_ai_reads, url, token).result()


def _ai_reads(url, token):
    """Everything the approved AI reads, as one text: each read tool the story names, called through the connector with the page's key."""
    live = SimpleNamespace(mcp_url=url + "/mcp")
    tools = {t.name: t for t in run_client(live, token, lambda c: c.list_tools())}
    missing = [n for n in READS if n not in tools]
    assert not missing, f"the connector lacks read tools: {missing}"
    out = {}
    for name in READS:
        text = []
        for arguments in arguments_for(tools[name]):
            text.append(read_once(live, token, name, arguments))
        out[name] = "\n".join(text)
    assert not [n for n, t in out.items() if "rate limit" in t.lower()], "a rate-limit refusal is never an answer"
    return out


def carries(reads, markers):
    return [m for m in markers if any(m in text for text in reads.values())]


# ---------------------------------------------------------------- what the page shows
def switch_of(p):
    return p.page.get_by_role("switch", name=SWITCH)


def line_count(p):
    """How many visible elements of role status say the off sentence, and where the first one is."""
    return p.page.evaluate(
        """(line) => {
            const hits = [...document.querySelectorAll('[role=status]')].filter(e => (e.textContent || '').split(/\\s+/).join(' ').trim() === line
                && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden');
            const sw = document.querySelector('[role=switch]');
            const box = (e) => { const r = e.getBoundingClientRect(); return {top: r.top, bottom: r.bottom}; };
            return {n: hits.length, line: hits.length ? box(hits[0]) : null, sw: sw ? box(sw) : null};
        }""",
        OFF_LINE,
    )


def settled(p):
    """Wait for the screen's transitions to end (the tile slides) before reading a position."""
    switch_of(p).evaluate("e => Promise.all(e.getAnimations({subtree: true}).map((a) => a.finished))")


def stored_reads_why(url, store):
    """What the service says (`GET /api/settings`, the page's door) and what the store holds: both must agree."""
    said = get_json(url, "/api/settings")["settings"].get("ai_reads_why", True)
    held = settings_of(store).get("ai_reads_why", True)
    assert said == held, ("the route and the store disagree", said, held)
    return said


def wait_stored(url, store, value):
    poll_until(lambda: stored_reads_why(url, store) is value, 5, 0.1)
    return stored_reads_why(url, store)


def build(reads_why):
    return lambda folder: planted_store(folder, reads_why)


# ================================================================ the whole path
def test_off_on_the_page_the_ai_reads_none_of_the_three_and_the_page_says_so_in_one_line(service, pages):
    url, store, _ = service(build(True))
    p = pages(url)
    token = page_key(p)

    # ON (a new store, planted): the AI reads the purposes and the look back; an obstacle plan never reaches it. The must-allow twin of the off read below.
    on = ai_reads(url, token)
    assert carries(on, [FIELD_MARKERS["purpose_for_me_counted"], FIELD_MARKERS["why_more"]]) == [
        FIELD_MARKERS["purpose_for_me_counted"],
        FIELD_MARKERS["why_more"],
    ], "with the switch on the AI reads the purposes"
    assert LOOK_BACK_MARKER in on["read_node"], "with the switch on the AI reads the look back"
    assert carries(on, OBSTACLE_MARKERS) == [], "an obstacle plan never reaches an AI, the switch on or off"
    switch = switch_of(p)
    p.expect(switch).to_have_attribute("aria-checked", "true")
    settled(p)
    assert line_count(p)["n"] == 0, "the off sentence is not shown while the switch is on"
    assert stored_reads_why(url, store) is True

    # OFF, tapped on the page.
    p.tap(switch)
    p.expect(switch).to_have_attribute("aria-checked", "false")
    assert wait_stored(url, store, False) is False, "the store and GET /api/settings say off"
    settled(p)
    seen = line_count(p)
    assert seen["n"] == 1, ("the one line, once, as a visible status", seen)
    assert seen["line"]["top"] >= seen["sw"]["bottom"] - 1, ("the line stands under the switch", seen)
    assert not re.search(r"\d", OFF_LINE), "never a count"
    assert OFF_LINE in squash(p.page.locator("body").inner_text())
    (sent,) = p.writes("set_settings")
    assert sent["ai_reads_why"] is False and sent.get("idempotency_key"), sent

    # The same approved AI, the same key, now reads none of the three (and none of the drafts and event the filter also keeps back).
    off = ai_reads(url, token)
    assert carries(off, PRIVATE_MARKERS) == [], carries(off, PRIVATE_MARKERS)
    assert leaks(" ".join(off.values())) == []

    # The line is still there after a reload: the page reads the stored switch, it does not remember the tap.
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    open_settings(p)
    p.expect(switch_of(p)).to_have_attribute("aria-checked", "false")
    settled(p)
    assert line_count(p)["n"] == 1

    # ON again: the line goes, the purposes and the look back are read again.
    p.tap(switch_of(p))
    p.expect(switch_of(p)).to_have_attribute("aria-checked", "true")
    assert wait_stored(url, store, True) is True
    settled(p)
    assert line_count(p)["n"] == 0, "the off sentence goes when the switch is back on"
    back = ai_reads(url, token)
    assert FIELD_MARKERS["purpose_for_me_counted"] in " ".join(back.values())
    assert LOOK_BACK_MARKER in back["read_node"]
    assert carries(back, OBSTACLE_MARKERS) == []
    assert p.console_errors == [], p.console_errors


def test_a_store_that_is_already_off_opens_with_the_switch_off_and_the_line_shown_and_the_ai_reads_none(service, pages):
    url, store, _ = service(build(False))
    p = pages(url)
    token = page_key(p)
    p.expect(switch_of(p)).to_have_attribute("aria-checked", "false")
    settled(p)
    assert line_count(p)["n"] == 1, "off on opening: the line is there without a tap"
    assert p.writes("set_settings") == []
    assert stored_reads_why(url, store) is False
    assert carries(ai_reads(url, token), PRIVATE_MARKERS) == []
    assert p.console_errors == [], p.console_errors


def test_a_save_the_service_refuses_is_not_a_save_the_switch_goes_back_and_the_ai_still_reads(service, pages):
    url, store, _ = service(build(True))
    p = pages(url)
    token = page_key(p)
    p.page.route(
        "**/api/ops/set_settings",
        lambda route: route.fulfill(
            status=422,
            content_type="application/json",
            body=json.dumps({"ok": False, "error": {"rule": "refused_for_the_test", "message": "Not saved."}}),
        ),
    )
    p.tap(switch_of(p))
    poll_until(lambda: p.writes("set_settings"), 5, 0.1)
    assert p.writes("set_settings"), "the tap tried to save"
    p.expect(switch_of(p)).to_have_attribute("aria-checked", "true")
    settled(p)
    assert line_count(p)["n"] == 0, "no line saying off over a save that did not happen"
    assert stored_reads_why(url, store) is True
    assert FIELD_MARKERS["purpose_for_me_counted"] in " ".join(ai_reads(url, token).values()), (
        "the AI still reads: nothing was switched off"
    )


def test_the_line_fits_a_desktop_without_overflow(service, pages):
    url, store, _ = service(build(False))
    p = pages(url, size=DESKTOP)
    open_settings(p)
    p.expect(switch_of(p)).to_have_attribute("aria-checked", "false")
    settled(p)
    assert line_count(p)["n"] == 1
    assert p.page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
