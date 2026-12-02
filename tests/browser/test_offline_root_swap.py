"""The service worker and the root: the shell opens at `/`, online and offline. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_offline_root_swap.py

The worker of 17b is network-first for the opening page and keeps the last good read. Today it covers `/app` only, and the installed phone app opens `/`
(the manifest's `start_url`), so the offline view works only for someone who opened `/app`. These tests are those of `test_offline_worker.py` that open
the page, with `/` as the address: the `Front`, `Phone` and `service` of that file are used as they are, the phone's `open` goes to `/`.

  * an online launch at `/` asks the server for `/` and paints its day, never a cached one, and shows no offline banner;
  * after one online visit to `/`, an offline launch at `/` paints the last grid under `Offline · view only`, with the time of that read;
  * a phone that last opened `/app` and launches `/` offline still paints its last grid;
  * a 403 on `/` reaches the page as the server sent it and is never kept: offline afterwards shows the last good grid, not the refusal.
"""

import os
import re

import pytest
from support_polling import let_the_page_idle, poll_until
from test_offline_worker import (  # noqa: F401  (the front, the phone and the service of the worker's own tests)
    BANNER,
    COMPUTER_ONLY,
    FETCH_DAY,
    NEXT_DAY,
    STAMP,
    Front,
    Phone,
    browser,
    service,
)

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

GRID = '[role="gridcell"][data-node]'


class RootPhone(Phone):
    """The phone of 17b, whose launches go to `/`."""

    def open(self):
        self.page.goto(self.url + "/", wait_until="load")
        self.page.wait_for_selector(GRID)

    def reload_offline(self):
        self.offline(True)
        self.page.reload(wait_until="load")
        self.page.wait_for_selector(GRID, timeout=5000)

    def seed(self):
        self.open()
        reg = self.registered()
        assert reg, "the shell registered no service worker"
        for _ in range(2):
            self.page.reload(wait_until="load")
            self.page.wait_for_selector(GRID)
        self.page.evaluate(FETCH_DAY)
        poll_until(lambda: self.page.evaluate("caches.match('/api/day').then((r) => !!r)"), 5)
        let_the_page_idle(self.page)


def test_an_online_launch_at_the_root_asks_the_server_for_the_root_and_paints_its_day(browser):  # noqa: F811
    with service() as (url, front):
        p = RootPhone(browser, url, front)
        try:
            p.seed()
            assert p.day()["day"] == "2026-12-07"
            before = front.count("GET", "/")
            front.clock["now"] = NEXT_DAY  # the server moved on while the page was closed
            p.page.reload(wait_until="load")
            p.page.wait_for_selector(GRID)
            assert front.count("GET", "/") == before + 1, "the launch did not ask the server for the root"
            assert p.day()["day"] == "2026-12-08", f"the page painted {p.day()['day']}: a cached day, not the server's"
            assert BANNER not in p.text(), "the offline banner is up while the server answers"  # must-refuse
        finally:
            p.close()


def test_offline_the_root_paints_the_last_grid_with_its_time_under_the_banner(browser):  # noqa: F811
    with service() as (url, front):
        p = RootPhone(browser, url, front)
        try:
            p.seed()
            online = p.nodes()
            assert online, "no squares online"
            front.clock["now"] = NEXT_DAY  # an offline phone shows the last read it made, not anything newer
            p.reload_offline()
            assert p.page.url == url + "/", p.page.url
            assert p.nodes() == online, "offline paints other squares than the last read"
            assert p.day()["generated_at"].startswith("2026-12-07T10:07"), p.day()["generated_at"]
            stamp = p.page.evaluate(STAMP, BANNER)
            assert stamp and stamp["own"].strip().startswith(BANNER), (
                f"no banner reading {BANNER!r}: {p.text()[:200]!r}"
            )
            assert re.search(r"\b10[:.h]07\b", stamp["own"] + " " + stamp["around"]), stamp
        finally:
            p.close()


def test_a_phone_that_last_opened_the_app_path_and_launches_the_root_offline_still_paints_its_last_grid(browser):  # noqa: F811
    with service() as (url, front):
        p = Phone(browser, url, front)  # opens `/app`, as a phone does that was set up before the swap
        try:
            p.seed()
            online = p.nodes()
            assert online
            p.offline(True)
            p.page.goto(url + "/", wait_until="load")
            p.page.wait_for_selector(GRID, timeout=5000)
            assert p.nodes() == online, "the root offline did not paint the grid the phone last read"
            assert BANNER in p.text(), "the offline words are missing"
        finally:
            p.close()


def test_a_403_on_the_root_reaches_the_page_as_sent_and_is_never_kept_for_offline(browser):  # noqa: F811
    with service() as (url, front):
        p = RootPhone(browser, url, front)
        try:
            p.seed()
            assert p.caches(), "the worker keeps nothing at all, so an offline phone has no last grid"
            front.answer("/", 403, COMPUTER_ONLY)
            front.answer("/api/day", 403, COMPUTER_ONLY)
            reply = p.page.request.get(url + "/")  # no worker on this one; the server's word
            assert reply.status == 403
            p.page.reload(wait_until="load")  # a navigation answered with the same status
            assert p.caches(), "a refusal emptied the caches (only the sign-in code does that)"
            front.rules.clear()  # twin: the server answers again
            p.reload_offline()  # what is kept is the last GOOD read, never the refusal
            assert p.nodes(), "offline shows no grid after a refusal was seen"
            assert BANNER in p.text()
            assert "this_is_done_on_the_computer" not in p.text() and "Use the computer." not in p.text()
        finally:
            p.close()
