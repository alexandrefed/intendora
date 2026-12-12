"""Slice P4: a phone signs in and taps Done in a real browser, and the page's own request carries the token. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1, so the Mac never runs it.

Run on the box:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_phone_browser.py
Optional:        INTENDORA_SCREENSHOT_DIR=<dir>   where the one screenshot goes (default: the test's tmp path)

The service: `phone_world` (the real app, own sign-in on, `phones=True`) under uvicorn in a thread on a free loopback port. That port is the PUBLIC port
(`public_port`) and the sign-in address (`base_url`) is the same plain-http address, so the page, its cookies (`intendora-phone`, no `Secure`) and the
public origin the door checks are all this one address, as they are behind a tunnel. The terminal is `world.lines`; the code is read from there.
The page is 390 px wide with touch. The day is Monday 2026-12-07 (`CLOCK_MON`); `h-daily` is a daily Habit with a target of 1 under the related goal `g-a`.

What the test relies on (all from the plan's section 2.4 and the existing page): `/signin` shows the button `Show a code on my computer`, then a field with
`autocomplete="one-time-code"` and a `Sign in` button; after it `/` is the shell, whose 81 squares carry `data-node` and a `[data-mark="count"]` (`d/t`) and, for a Habit that can be
done, `button[data-action="done"]`; a successful write shows `Recorded.` and an `Undo` key in `#notice`; the shell carries `<meta name="intendora-csrf">`.
"""

import os
import pathlib
import socket
import sys
import threading

import pytest
from support_polling import poll_until

sys.path.insert(
    0, str(pathlib.Path(__file__).resolve().parent.parent / "service")
)  # the service tests' own helpers: `phone_world` and the terminal's code line
from support_connector_serve import make_store
from support_panel_and_notice_pages import press_key
from support_signin import SHOWN, phone_world

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

HABIT = '[role="gridcell"][data-node="h-daily"]'
COUNT = HABIT + ' [data-mark="count"]'
CHECK = HABIT + ' [data-mark="check"]'
SQUARES = '[role="grid"][data-view="overview"] [role="gridcell"]'
RECORD = "/api/ops/record_event"
CSRF_META = 'meta[name="intendora-csrf"]'


@pytest.fixture
def served(tmp_path):
    """`(base url, world, store)`: the phone world on a free loopback port that is both the public port and the sign-in address."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    store = make_store(tmp_path / "store")
    world = phone_world(store, tmp_path, base=base, public_port=port)
    server = uvicorn.Server(uvicorn.Config(world.app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    yield base, world, store
    server.should_exit = True
    thread.join(timeout=10)
    store.close()


@pytest.fixture
def phone(served):
    """A 390 px wide touch browser, not yet signed in, at the service's address."""
    sync_api = pytest.importorskip("playwright.sync_api")
    base, world, store = served
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
        page = context.new_page()
        page.expect = sync_api.expect
        page.base, page.world, page.store = base, world, store
        yield page
        browser.close()


def the_code(world, timeout=15):
    """The code of the newest `Sign-in code for ...` line the terminal was shown."""

    def shown():
        return [m.group(1) for line in list(world.lines) if (m := SHOWN.match(line))]

    if poll_until(shown, timeout, 0.1):
        return shown()[-1]
    raise AssertionError(f"no code was shown on the terminal: {world.lines}")


def sign_in(page):
    """Open the address, follow the redirect to `/signin`, ask for a code, type it: the grid is then on the screen."""
    expect = page.expect
    page.goto(page.base + "/")
    assert page.url.endswith("/signin"), page.url
    assert page.world.lines == [], "opening the sign-in page printed a code"
    page.get_by_role("button", name="Show a code on my computer").tap()
    field = page.locator('input[autocomplete="one-time-code"]')
    expect(field).to_be_visible()
    field.fill(the_code(page.world))
    page.get_by_role("button", name="Sign in").tap()
    expect(
        page.locator('[data-node="g-a"]:visible').first
    ).to_be_visible()  # the board, or the pillar's 3x3 it starts in


STILL = "Promise.all(document.getAnimations().map((a) => a.finished))"


def open_the_habit(page):
    """Press the related goal (it travels to its 3x3), let the travel end, then press the Habit's square in that 3x3: its panel opens with `Done`.
    While the block travels in, the overview's copy of the Habit is still painted but the block lies over it, so the overview copy is never the one to tap."""
    if page.locator('[data-view="block"]').count() == 0:  # with one pillar the page already starts in its 3x3
        goal = page.locator('[data-view="overview"] [role="gridcell"][data-node="g-a"]:visible').first
        goal.wait_for(state="visible")
        goal.tap()
    page.wait_for_selector('[data-view="block"]', state="attached")
    page.evaluate(STILL)
    habit = page.locator('[data-view="block"] [data-node="h-daily"]')
    habit.wait_for(state="visible")
    habit.tap()
    page.wait_for_selector('[role="dialog"] button[data-action="done"]', state="attached")


def done_events(store):
    return store.query("MATCH (e:Event {kind: 'done'})-[:ON]->(n:Node {id: 'h-daily'}) RETURN count(e) AS n")[0]["n"]


def test_a_phone_signs_in_sees_the_grid_and_its_tap_carries_the_csrf_value(phone, tmp_path):
    page, expect = phone, phone.expect
    sign_in(page)
    assert page.locator(SQUARES).count() == 81, "the root is the shell: its 81 squares"
    assert page.locator(CSRF_META).count() == 1, "the shell carries the token for this phone"
    token = page.eval_on_selector(CSRF_META, "e => e.content")
    assert token and len(token) >= 20
    open_the_habit(page)
    expect(page.locator(COUNT).first).to_have_text("0/1")
    expect(page.locator('[role="dialog"] button[data-action="done"]')).to_have_count(
        1
    )  # the must-allow: the Done key is there before the tap
    sent = []
    page.on("request", lambda r: sent.append(r) if r.method == "POST" and RECORD in r.url else None)
    before = done_events(page.store)
    press_key(page, "done", phone=False)
    expect(page.locator(CHECK).first).to_be_attached()
    expect(page.locator("#notice")).to_contain_text("Recorded.")  # the notice may carry a reward line after it
    expect(page.locator('#notice button[data-action="undo"]')).to_have_count(1)
    assert len(sent) == 1, [r.url for r in sent]
    headers = sent[0].all_headers()
    assert headers.get("intendora-csrf") == token, "the page's own request must carry the CSRF value"
    assert headers.get("ngrok-skip-browser-warning") == "1"
    assert headers.get("origin") == page.base
    assert done_events(page.store) == before + 1, "the event was stored"
    shots = os.environ.get("INTENDORA_SCREENSHOT_DIR") or str(tmp_path)
    os.makedirs(shots, exist_ok=True)
    page.screenshot(path=os.path.join(shots, "intendora-p4-phone-390.png"))


def test_the_same_page_without_the_meta_is_refused_and_shows_no_saved_state(phone):  # the twin
    page, expect = phone, phone.expect
    sign_in(page)
    open_the_habit(page)
    expect(page.locator(COUNT).first).to_have_text("0/1")
    page.evaluate("document.querySelector('" + CSRF_META + "').remove()")
    assert page.locator(CSRF_META).count() == 0
    answers = []
    page.on("response", lambda r: answers.append(r) if r.request.method == "POST" and RECORD in r.url else None)
    before = done_events(page.store)
    press_key(page, "done", phone=False)
    poll_until(
        lambda: (page.evaluate("true"), answers)[1], 15, 0.1
    )  # a Playwright call each round delivers the response events
    assert answers, "the tap sent nothing"
    assert answers[0].status == 403, answers[0].status
    assert answers[0].json()["error"]["rule"] == "a_phone_write_carries_its_token"
    assert "intendora-csrf" not in answers[0].request.all_headers()
    expect(page.locator(COUNT).first).to_have_text("0/1")
    expect(page.locator("body")).to_contain_text(
        answers[0].json()["error"]["message"]
    )  # the refusal's own words are on screen
    assert "Recorded" not in (page.locator("#notice").inner_text() or ""), (
        "the page says it saved what the door refused"
    )
    assert page.locator(CHECK).count() == 0, "the square looks done though the door refused"
    assert done_events(page.store) == before, "a refused write stored an event"


def test_the_sign_in_page_itself_prints_nothing_and_a_wrong_code_does_not_open_the_grid(
    phone,
):  # the twin of the sign-in
    page, expect = phone, phone.expect
    page.goto(page.base + "/")
    assert page.world.lines == []
    page.get_by_role("button", name="Show a code on my computer").tap()
    field = page.locator('input[autocomplete="one-time-code"]')
    expect(field).to_be_visible()
    field.fill("ZZZZ-ZZZZ")
    page.get_by_role("button", name="Sign in").tap()
    expect(page.get_by_text("That code is not right.", exact=False)).to_be_visible()
    assert page.locator('[data-node="g-a"]').count() == 0
