"""GR43 direction C: the morning strip no longer carries the first thing today; the Today Tray's raised key does (with its Done), and
its "Even just" line. On the first opening of the day (the strip is on show) the first screen still holds the board, the tray with the
raised key and Done, and the why-line. BROWSER TEST MACHINE ONLY. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_first_screen_with_strip.py

Pinned:
  * 390x844 (touch), light and dark, strip on show: the raised key, its Done and the why-line end inside 844 px; the strip has no
    `#strip-first` and no `strip_done`; the raised key says `Even just: <minimum> That counts.`
  * 1920x1080, strip on show: the raised key with its Done and its Even just line, the why-column and the strip's own keys all lie
    inside the first screen. 1280x800: the same (the board is sized so the tray under it is on the first screen).
  * One tap on the tray's Done sends one record_event {kind: done, node_id} for the suggested square, as the strip's Done did.
  * The strip still offers `Last night and yesterday` and, when the worst-day list holds something, the low-day question.
"""

from datetime import datetime

import pytest
from support_page_steps import BROWSER, TZ, record, service
from support_polling import poll_until

pytest_plugins = ["support_page_steps"]  # the fixture `browser`
pytestmark = [pytest.mark.browser, BROWSER]

SUPPER = "h-cook-supper"
MINIMUM = "Even just: Boil an egg and eat it at the table. That counts."
SCREENS = {"phone-390": (390, 844), "desktop-1280": (1280, 800), "desktop-1920": (1920, 1080)}
COMBOS = [(s, c) for s in SCREENS for c in ("light", "dark")]


def done_yesterday(store):
    """Yesterday has a done, so the app makes no two-quiet-days suggestion: the strip's low-day link is the only low-capacity question."""
    record(store, SUPPER, now=datetime(2026, 12, 6, 10, 0, tzinfo=TZ), key="yesterday-1")


def open_first_day(browser, url, screen, scheme):
    w, h = SCREENS[screen]
    phone = screen.startswith("phone")
    context = browser.new_context(
        viewport={"width": w, "height": h},
        color_scheme=scheme,
        has_touch=phone,
        is_mobile=phone,
        timezone_id="Europe/Lisbon",
    )
    page = context.new_page()
    page.set_default_timeout(12000)
    errors, posts = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: posts.append(r) if r.method == "POST" else None)
    page.goto(url + "/app", wait_until="load")
    page.wait_for_selector("section#strip")
    page.wait_for_selector("[data-tray] .is-next .done")
    page.wait_for_function(
        "document.querySelector('[data-why-line] [data-reason]') || document.querySelector('[data-why-column] [data-reason]')"
    )
    return context, page, errors, posts


def bottom(page, selector):
    return page.eval_on_selector(selector, "e => e.getBoundingClientRect().bottom")


@pytest.mark.parametrize("screen,scheme", COMBOS)
def test_the_first_screen_on_the_first_opening_of_the_day_holds_the_board_the_raised_key_done_and_the_why(
    browser, screen, scheme
):
    with service(seed=done_yesterday) as svc:
        context, page, errors, _ = open_first_day(browser, svc.url, screen, scheme)
        try:
            height = SCREENS[screen][1]
            assert page.locator("#strip-first").count() == 0, "the strip no longer carries the first thing today"
            assert page.locator('#strip button[data-action="strip_done"]').count() == 0
            assert "First today" not in page.locator("#strip").inner_text()
            assert page.eval_on_selector('[role="grid"]', "e => e.getBoundingClientRect().top") < height
            assert page.locator(f'[data-tray-node="{SUPPER}"].is-next').count() == 1
            assert bottom(page, "#strip") <= height
            # The tray stands under the board and the board is sized for it: at every screen, 1280 by 800 too, the raised key and its Done are on the first screen
            assert (
                page.eval_on_selector("[data-tray]", "e => e.getBoundingClientRect().top")
                >= page.eval_on_selector('[role="grid"]', "e => e.getBoundingClientRect().bottom") - 1
            ), "the tray is not under the board"
            assert bottom(page, "[data-tray] .is-next [data-tray-key]") <= height, (
                "the raised key ends inside the first screen"
            )
            assert bottom(page, "[data-tray] .is-next .done") <= height, "its Done ends inside the first screen"
            assert bottom(page, '#strip button[data-action="strip-low-day"]') <= height
            even = "[data-tray] .is-next [data-tray-even]"
            assert " ".join(page.inner_text(even).split()) == MINIMUM
            if screen.startswith("phone"):
                assert bottom(page, "[data-why-line]") <= height, "the why-line ends inside the first screen"
            else:
                assert bottom(page, even) <= height
                assert bottom(page, "[data-why-column]") <= height, "the why-column is inside the first screen"
                assert bottom(page, "#strip .strip-toggle") <= height
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert errors == []
        finally:
            context.close()


def test_one_tap_on_the_trays_done_records_the_suggested_square_as_the_strips_done_did(browser):
    with service(seed=done_yesterday) as svc:
        context, page, errors, posts = open_first_day(browser, svc.url, "phone-390", "light")
        try:
            assert poll_until(lambda: any(r.url.endswith("/api/ops/note_shown") for r in posts), 8)
            before = [r for r in posts if r.url.endswith("/api/ops/record_event")]
            page.locator("[data-tray] .is-next .done").tap()
            assert poll_until(
                lambda: len([r for r in posts if r.url.endswith("/api/ops/record_event")]) == len(before) + 1, 8
            )
            sent = [r for r in posts if r.url.endswith("/api/ops/record_event")][-1].post_data_json
            assert sent["kind"] == "done" and sent["node_id"] == SUPPER and "done_yesterday" not in sent, sent
            page.wait_for_timeout(500)
            assert len([r for r in posts if r.url.endswith("/api/ops/record_event")]) == len(before) + 1
            assert errors == []
        finally:
            context.close()


def test_the_strip_keeps_the_yesterday_lines_and_the_low_day_question(browser):
    with service(seed=done_yesterday) as svc:
        context, page, errors, _ = open_first_day(browser, svc.url, "phone-390", "light")
        try:
            toggle = page.locator('#strip button[data-action="strip_lines"]')
            assert toggle.inner_text() == "Last night and yesterday"
            link = page.locator('#strip button[data-action="strip-low-day"]')
            assert " ".join(link.inner_text().split()) == "Low on energy today? Show only your worst-day list."
            assert not page.locator("#strip-lines").is_visible()
            toggle.tap()
            assert page.locator("#strip-lines").is_visible()
            assert page.locator("#strip-lines input").count() == 3
            assert errors == []
        finally:
            context.close()
