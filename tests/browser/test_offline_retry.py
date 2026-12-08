"""Step 17 fix: a `Retry` key in the offline banner, a tab icon with a monochrome icon, and offline reads that say why they are off.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_offline_retry.py

Sources: Story 12.1 (the tab uses `icon-tab.svg`; the manifest lists the 192 and 512 icons and the monochrome icon) and Story 12.2
(`Retry`: when the server answers again the banner leaves and the write controls return after the next successful read; offline,
browsing and opening panels work and no write is offered as if it would be saved); the walk of install and offline at phone
size (findings 1 to 3: no `Retry`, no recovery without a reload, no tab icon, `Details` and `Why` disabled with no words).
Offline is made as in test_offline_worker.py: one online visit, then `context.set_offline(True)`.

THE DOM CONTRACT (product words in backticks are the story's; "derived" marks a name the tests chose):
  * The offline banner is the element with class `offline` (the one that carries `Offline · view only · HH:MM` and
    `Intendora is not answering. It runs on your computer: wake it, or run intendora there again. Showing your last saved view; changes wait until then.`). It holds a `button` whose text is exactly
    `Retry`, 44 px or taller (derived: the touch minimum, TC-1). No `Retry` button exists on the day screen while the banner is
    away (derived).
  * Tapping `Retry` while the server cannot be reached: the banner stays, every write key stays disabled, nothing is written,
    and the page is not reloaded (derived).
  * Tapping `Retry` once the server answers: the page reads `GET /api/day` once more without a reload; after that read the banner
    and its `Retry` leave and the write keys are enabled again. A `window` marker set before the tap survives (derived).
  * The same without any reload (derived): the page open and online, the connection drops (the browser's `offline` event), and
    within 3 s the banner appears with the last read's time and its `Retry`; from there `Retry` works as above.
  * The page links a tab icon, `link[rel~=icon]`, whose href serves `icon-tab.svg` (200, `image/svg+xml`). `apple-touch-icon` does
    not count as one (its `rel` token is not `icon`). The manifest also lists an icon with purpose `monochrome` that loads
    (derived: 200, `image/svg+xml`, `icon-mono.svg`); the 192, 512 and maskable icons stay listed and load.
  * THE READ KEYS OFFLINE (derived; either shape is acceptable, decided by the orchestrator): `Details` and `Why` either (A) work
    from what the page already holds: enabled, and pressing one closes the panel and shows a view, with no request to the
    server at all; or (B) say plainly that they need the network: disabled (`disabled` or `aria-disabled="true"`) AND the open
    panel's own text names the server, the connection, the network or being online. REFUSED: a read key that is disabled while
    the panel's text says nothing of the kind (a dead key with no word), and a key that is enabled but does nothing. Online, the
    keys are enabled and the panel has no such words. Every write key (`done` and the like) is disabled offline and pressing any
    of them sends no request. The rule is `read_key_verdict`, itself tested below with a case of each shape and each refusal.
"""

import json
import os
import re
import time

import pytest
from support_grid_pages import wait_until
from test_offline_worker import BANNER, NEXT_DAY, STEP, UNAVAILABLE, Phone, service

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

RETRY = '.offline button:text-is("Retry")'
READ_KEYS = ("details", "why")
BANNER_UP = """(banner) => !![...document.querySelectorAll('.offline')].some((e) => e.innerText.includes(banner))"""
RETRY_BUTTONS = (
    """() => [...document.querySelectorAll('button')].filter((b) => b.innerText.trim() === 'Retry').length"""
)
KEYS = """() => [...document.querySelectorAll('[role="dialog"] button[data-action]')].map((b) => ({
  action: b.dataset.action, off: b.disabled || b.getAttribute('aria-disabled') === 'true',
  describedby: b.getAttribute('aria-describedby') }))"""
DIALOG_TEXT = """() => { const d = document.querySelector('[role="dialog"]'); return d ? d.innerText : ''; }"""
NEEDS_NETWORK = re.compile(r"server|connection|network|online|offline", re.I)


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def poll(check, seconds=4.0, what="the screen"):
    """Wait on the condition itself (the shared wait_until), never a fixed pause; no longer than `seconds`."""
    assert wait_until(check, seconds), f"never happened within {seconds}s: {what}"
    return check()


def banner_up(p):
    return p.page.evaluate(BANNER_UP, BANNER)


SHEET_STILL = """() => {
  const d = document.querySelector('[role="dialog"]');
  if (!d) return true;
  const y = Math.round(d.getBoundingClientRect().top);
  const still = window.__sheetY === y;
  window.__sheetY = y;
  return still;
}"""


def settle(p):
    """Let a tap's own work end: two polls of 150 ms with nothing moving."""
    p.page.wait_for_function("() => document.getAnimations().length === 0", timeout=3000)
    # the sheet's spring is drawn frame by frame: wait until an open panel holds still across two frames
    p.page.wait_for_function(SHEET_STILL, polling="raf", timeout=3000)


def tap_retry(p):
    p.page.locator(RETRY).first.tap()
    settle(p)


def assert_retry_key(p):
    key = p.page.locator(RETRY)
    assert key.count() == 1, (
        f"the banner holds {key.count()} `Retry` buttons; it must hold one. Page says {p.text()[:200]!r}"
    )
    box = key.first.bounding_box()
    assert box and box["height"] >= 44, f"`Retry` is {box and box['height']} px tall; 44 px or more"


def assert_keys_off_in_panel(p):
    p.open_panel()
    keys = p.page.evaluate(KEYS)
    assert any(k["action"] == "done" for k in keys), f"no Done key in the panel: {keys}"
    assert all(k["off"] for k in keys), f"a key is enabled while the banner is up: {[k for k in keys if not k['off']]}"
    p.page.keyboard.press("Escape")


def assert_keys_on_in_panel(p):
    p.open_panel()
    keys = p.page.evaluate(KEYS)
    assert any(k["action"] == "done" for k in keys), f"no Done key in the panel: {keys}"
    assert all(not k["off"] for k in keys), f"a key stayed disabled after the read: {[k for k in keys if k['off']]}"


def mark(p):
    p.page.evaluate("window.__same_page = 'not reloaded'")


def assert_same_page(p):
    assert p.page.evaluate("window.__same_page") == "not reloaded", "the page was reloaded"


# ------------------------------------------------------------------------- 1. Retry after a reload made offline


def test_retry_after_an_offline_reload_stays_while_the_server_is_gone_and_clears_when_it_answers(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            p.open()
            # must-allow beside the refusals below: online, the day screen has no banner and no Retry at all
            assert not banner_up(p), "the banner is up while the server answers"
            assert p.page.evaluate(RETRY_BUTTONS) == 0, "a `Retry` button is on the day screen while online"
            front.clock["now"] = NEXT_DAY
            p.reload_offline()
            mark(p)
            assert banner_up(p), f"no banner reading {BANNER!r}; the page says {p.text()[:200]!r}"
            assert_retry_key(p)
            before = len(p.requests)
            tap_retry(p)
            # must-refuse: tapped while still offline
            assert banner_up(p), "the banner left on a Retry made while the server is still gone"
            assert UNAVAILABLE in p.text()
            assert p.page.locator(RETRY).count() == 1, "`Retry` went away while the server is still gone"
            assert_keys_off_in_panel(p)
            assert front.writes() == 0 and not p.posts(), "something was written while offline"
            assert_same_page(p)
            assert len(p.requests) >= before  # a failed read is allowed to show up as a request; a write is not
            # must-allow: the network is back and Retry is tapped
            reads = front.count("GET", "/api/day")
            p.offline(False)
            tap_retry(p)
            poll(
                lambda: front.count("GET", "/api/day") > reads, what="Retry reads GET /api/day once the server answers"
            )
            poll(lambda: not banner_up(p), what="the banner leaves after the successful read")
            assert p.page.evaluate(RETRY_BUTTONS) == 0, "`Retry` stayed after the read"
            assert UNAVAILABLE not in p.text()
            assert_keys_on_in_panel(p)
            assert_same_page(p)
            assert front.writes() == 0, "a Retry wrote something"
        finally:
            p.close()


def test_the_write_keys_return_only_after_a_successful_read_not_on_the_tap_alone(browser):
    """Must-refuse: the network is back but the read is not answered yet, so nothing is enabled early."""
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            p.reload_offline()
            mark(p)
            held = []

            def hold(route):
                held.append(route)  # the read is held: the server has not answered yet

            p.context.route("**/api/day*", hold)
            p.offline(False)
            # the browser can bring the page's network back a moment before its worker's; a Retry tapped in that moment
            # fails on the kept copy and the banner stays, so the person taps again: tap until a read reaches the network
            end = time.time() + 6.0
            while not held and time.time() < end:
                if p.page.locator(RETRY).count():
                    p.page.locator(RETRY).first.tap()
                wait_until(lambda: held, 1.0)
            poll(lambda: held, seconds=0.5, what="Retry makes its read")
            assert banner_up(p), "the banner left before the read was answered"
            assert_keys_off_in_panel(p)
            for route in (
                held
            ):  # answer the held read first: unroute settles a route it still holds, and continue_ would then raise
                route.continue_()
            p.context.unroute("**/api/day*")
            poll(lambda: not banner_up(p), what="the banner leaves once the read is answered")
            assert_keys_on_in_panel(p)
            assert_same_page(p)
        finally:
            p.close()


# ------------------------------------------------------------------- 2. the same with the page open and no reload ever


def test_retry_appears_when_the_connection_drops_with_the_page_open_and_works_without_a_reload(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            p.open()
            mark(p)
            # must-allow beside it: online and open, nothing is shown
            assert not banner_up(p) and p.page.evaluate(RETRY_BUTTONS) == 0, "banner or Retry shown while online"
            p.offline(True)  # the browser fires `offline`; the page was never reloaded
            poll(lambda: banner_up(p), 3.0, "the banner appears when the connection drops")
            stamp = p.page.evaluate(
                "() => [...document.querySelectorAll('.offline')].map((e) => e.innerText).join(' ')"
            )
            assert re.search(r"\b10[:.h]07\b", stamp), f"the banner carries no 10:07 (the last read): {stamp!r}"
            assert UNAVAILABLE in p.text()
            assert_retry_key(p)
            assert_keys_off_in_panel(p)
            tap_retry(p)
            assert banner_up(p) and p.page.locator(RETRY).count() == 1, "Retry made the banner leave while offline"
            assert front.writes() == 0 and not p.posts()
            reads = front.count("GET", "/api/day")
            p.offline(False)
            tap_retry(p)
            poll(lambda: front.count("GET", "/api/day") > reads, what="Retry reads GET /api/day")
            poll(lambda: not banner_up(p), what="the banner leaves after the successful read")
            assert p.page.evaluate(RETRY_BUTTONS) == 0
            assert_keys_on_in_panel(p)
            assert_same_page(p)
            assert front.writes() == 0
        finally:
            p.close()


# ------------------------------------------------------------------------------------------- 3. the tab icon (Story 12.1)


def get(p, href):
    out = p.page.context.request.get(href)
    return out.status, out.headers.get("content-type", ""), out.body()


def test_the_page_links_a_tab_icon_that_serves_icon_tab_svg_and_the_old_icons_still_load(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.open()
            icons = p.page.evaluate(
                "() => [...document.querySelectorAll('link[rel~=icon]')].map((l) => ({ rel: l.rel, href: l.href }))"
            )
            assert icons, "the page links no tab icon (`link[rel~=icon]`); only the apple-touch-icon is there"
            tab = [i for i in icons if i["href"].split("?")[0].endswith("icon-tab.svg")]
            assert tab, f"no tab icon is icon-tab.svg: {icons}"
            status, kind, body = get(p, tab[0]["href"])
            assert status == 200, f"the tab icon answered {status}"
            assert kind.split(";")[0].strip() == "image/svg+xml", f"the tab icon is served as {kind!r}"
            assert b"<svg" in body, "the tab icon is not an svg"
            # beside it: the touch icon and the manifest's own icons are still served
            touch = p.page.evaluate("() => document.querySelector('link[rel=apple-touch-icon]').href")
            assert get(p, touch)[0] == 200
        finally:
            p.close()


def test_the_manifest_lists_a_monochrome_icon_that_loads_beside_the_three_it_had(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.open()
            href = p.page.evaluate("() => document.querySelector('link[rel=manifest]').href")
            status, kind, body = get(p, href)
            assert status == 200, f"the manifest answered {status}"
            icons = json.loads(body)["icons"]
            purposes = [(i.get("sizes"), i.get("purpose", "any").split()) for i in icons]
            assert ("192x192", ["any"]) in purposes and ("512x512", ["any"]) in purposes, (
                f"the 192 or 512 icon is gone: {purposes}"
            )
            assert any(i.get("purpose") == "maskable" for i in icons), f"the maskable icon is gone: {purposes}"
            mono = [i for i in icons if "monochrome" in i.get("purpose", "").split()]
            assert mono, f"the manifest lists no icon with purpose `monochrome`: {purposes}"
            for i in icons:  # every listed icon loads (a listed 404 is worse than none)
                s, k, _ = get(p, p.url + i["src"] if i["src"].startswith("/") else i["src"])
                assert s == 200, f"{i['src']} answered {s}"
            assert mono[0]["src"].split("?")[0].endswith("icon-mono.svg"), mono[0]
            s, k, b = get(p, p.url + mono[0]["src"] if mono[0]["src"].startswith("/") else mono[0]["src"])
            assert k.split(";")[0].strip() == "image/svg+xml" and b"<svg" in b, f"the monochrome icon is {k!r}"
        finally:
            p.close()


# -------------------------------------------------------------------- 4. the keys that only read, offline, are never dead without a word


def read_key_verdict(off, panel_text, opened):
    """None when the key is acceptable, else the reason it is refused.

    `off`: the key is disabled. `panel_text`: the panel's own text. `opened`: pressing the key showed a view (the panel closed or changed)."""
    if off:
        if NEEDS_NETWORK.search(panel_text):
            return None  # shape B: disabled, and the panel says why
        return "a read key is disabled and nothing on the panel says why"
    if opened:
        return None  # shape A: it works from what the page holds
    return "a read key is enabled and does nothing"


def test_the_verdict_allows_each_shape_and_refuses_the_dead_key_and_the_idle_key():
    assert read_key_verdict(True, "Done  Details  Why", False)  # refused: dead, no word
    assert read_key_verdict(True, "Done  Details  Why\nNeeds the server, so Details and Why wait.", False) is None
    assert read_key_verdict(False, "Done  Details  Why", True) is None
    assert read_key_verdict(False, "Done  Details  Why", False)  # refused: enabled, does nothing
    assert read_key_verdict(True, "Server unavailable.", False) is None


def test_offline_a_read_key_works_or_says_why_and_never_stands_dead_and_the_write_keys_send_nothing(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            # must-allow: online, the read keys work and the panel has no words about the network
            p.open_panel()
            keys = {k["action"]: k for k in p.page.evaluate(KEYS)}
            present = [a for a in READ_KEYS if a in keys]
            assert present, f"the panel for {STEP} has neither Details nor Why online: {sorted(keys)}"
            assert all(not keys[a]["off"] for a in present), f"a read key is disabled online: {keys}"
            assert not NEEDS_NETWORK.search(p.page.evaluate(DIALOG_TEXT)), "the panel talks of the network while online"
            p.page.keyboard.press("Escape")
            # offline: every read key is judged on its own
            p.reload_offline()
            for action in present:
                p.open_panel()
                keys = {k["action"]: k for k in p.page.evaluate(KEYS)}
                assert action in keys, f"{action} vanished offline: {sorted(keys)}"
                text = p.page.evaluate(DIALOG_TEXT)
                before = len(p.requests)
                if not keys[action]["off"]:
                    p.page.locator(f'[role="dialog"] button[data-action="{action}"]').first.tap()
                    settle(p)
                    opened = not p.page.locator('[role="dialog"]').is_visible() or p.page.evaluate(DIALOG_TEXT) != text
                    assert not [r for r in p.requests[before:] if "/api/" in r.url], (
                        f"{action} asked the server while offline"
                    )
                else:
                    opened = False
                problem = read_key_verdict(keys[action]["off"], text, opened)
                assert problem is None, f"{action}: {problem}. Panel says {text!r}"
                if p.page.locator('[role="dialog"]').is_visible():
                    p.page.keyboard.press("Escape")
                p.reload_offline()
            # the write keys: disabled, and pressing any of them sends nothing
            p.open_panel()
            settle(p)  # the sheet rises with a spring: its keys reach the screen only once it has come to rest
            keys = {k["action"]: k for k in p.page.evaluate(KEYS)}
            writes = [k for k in keys.values() if k["action"] not in READ_KEYS]
            assert any(k["action"] == "done" for k in writes), f"no Done key offline: {sorted(keys)}"
            assert all(k["off"] for k in writes), (
                f"a write key is enabled offline: {[k for k in writes if not k['off']]}"
            )
            before = len(p.requests)
            for k in writes:
                p.page.locator(f'[role="dialog"] button[data-action="{k["action"]}"]').first.dispatch_event(
                    "click"
                )  # a disabled key is pressed as the page receives it, wherever the sheet rests
            settle(p)
            sent = [r for r in p.requests[before:] if "/api/" in r.url and r.method != "GET"]
            assert not sent and front.writes() == 0 and not p.posts(), (
                f"a key wrote offline: {[(r.method, r.url) for r in sent]}"
            )
        finally:
            p.close()
