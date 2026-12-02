# ruff: noqa: F811  (the fixture `browser` comes from support_page_steps and is used by name)
"""A feature's `mount(app)` never awaits the network (the features contract, `features-contract.md`): `main.js` awaits every mount (`await mountAll(app)`) before the board goes in AND before it registers the offline worker
(`/sw.js`, in the `load` listener it adds after the mounts), so one held or slow read inside a mount stops the grid from painting and stops offline mode, as the Settings screen's mount did at 10f. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_mount_no_wait.py

The test holds EVERY `/api/**` request (a route handler that neither answers, continues nor aborts, for the whole test), loads `/app` (the shell and its day are served without `/api`, so the page can paint), and asserts, within a few
seconds, the two things that come after the mounts in `main.js`: the board takes its place (`slot.replaceWith(main.el)`: the gridcells are on the page) and the offline worker is registered
(`navigator.serviceWorker.getRegistration()` is set). `main.js` marks nothing else when the mounts are done, so these two are the markers. A feature that awaits a read in its mount keeps both from happening: the test fails, naming the held reads.
"""

import pytest
from support_page_steps import BROWSER, PHONE, browser, service  # noqa: F401
from support_polling import poll_until

pytestmark = [pytest.mark.browser, BROWSER]

SECONDS = 6.0


def registered(page):
    return page.evaluate("navigator.serviceWorker.getRegistration().then((r) => !!r)")


def test_every_feature_mounts_and_the_offline_worker_registers_while_every_api_request_is_held(browser):
    with service() as svc:
        context = browser.new_context(viewport=PHONE, has_touch=True, is_mobile=True, service_workers="allow")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        held = []
        page.route(
            "**/api/**", lambda route: held.append(f"{route.request.method} {route.request.url.split('/api', 1)[1]}")
        )  # never answered
        try:
            page.goto(svc.url + "/app", wait_until="load")
            grid = poll_until(lambda: page.locator('[role="gridcell"][data-node]').count() > 0, SECONDS, 0.1)
            worker = poll_until(lambda: registered(page), SECONDS, 0.1)
            assert grid, f"the board never took its place: a mount awaits the network (held reads: {held})"
            assert worker, f"the offline worker never registered: a mount awaits the network (held reads: {held})"
            assert errors == [], errors
        finally:
            context.close()


def test_the_same_page_with_the_network_answering_registers_the_worker_too(browser):
    """the twin: the check above is not red because the worker cannot register on this page at all."""
    with service() as svc:
        context = browser.new_context(viewport=PHONE, has_touch=True, is_mobile=True, service_workers="allow")
        page = context.new_page()
        try:
            page.goto(svc.url + "/app", wait_until="load")
            worker = poll_until(lambda: registered(page), SECONDS, 0.1)
            assert worker, "the offline worker does not register even when every read is answered"
        finally:
            context.close()
