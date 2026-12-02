"""The day read that fails with Intendora's own error: the page keeps its grid and says so in one line. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_day_refresh_line.py

Where the page reads the day: `js/freshness.js` (`sync`, through `load` and api.js `read`). It reads when the page comes back into view
(`visibilitychange`), when a write's answer shows the page is behind, when the day changes, and when Retry in the Offline banner is pressed.
The tests take the person's way in: the page open, the person leaves and comes back (the page's `visibilitychange`), the day is read once.
A person's other paths into the same read (a write's answer, the day changing) share that one function.

THE CONTRACT (the wording is the lead's example, "Could not refresh today: <server's words>. Showing the grid from 09:12." plus Retry; the
pieces pinned are the ones the example names, the rest is left to the builder):
  * When `GET /api/day` answers Intendora's own error (a JSON 5xx in the one error shape `{ok:false, error:{code, rule, message}}`, or a 4xx
    that is not the sign-in refusal), the page keeps the squares it has and shows ONE line that starts `Could not refresh today`, holds the
    server's own message, holds `Showing the grid from HH:MM` (HH:MM in the viewer's zone, the `generated_at` of the grid on show, NOT the time
    of the failed read) and has one `Retry` key (a button, 44 px or taller, outside the Offline banner). No Offline banner, no `Offline` words.
  * Retry while the server answers again: the line goes, the page refreshes (the new day's label is on screen), no reload.
  * A normal read shows no such line. The sign-in refusal (401 `sign_in_on_this_phone`) still sends the page to /signin, with no such line.
  * A stopped tunnel (the provider's HTML 5xx) still shows the kept Offline view and not this line. Skipped where the served worker does not
    know the provider's answers yet (before the phone-walk worker is merged).
Phone 390 by 844 and desktop 1280 by 800. Waits are conditions.
"""

import os
import re

import pytest
from support_grid_pages import wait_until
from test_offline_worker import BANNER, NEXT_DAY, SIGN_IN, Phone, browser, fetch_plain, service  # noqa: F401

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

SIZES = [pytest.param((390, 844), id="phone"), pytest.param((1280, 800), id="desktop")]
LINE = "Could not refresh today"
LAST_LOADED = "10:07"  # the first read's time (test_offline_worker.FIRST_READ); the failed read happens at 11:33
INTERNAL = (
    500,
    {
        "ok": False,
        "error": {
            "code": "internal",
            "rule": "something_went_wrong",
            "message": "Something went wrong inside Intendora. Nothing was written.",
        },
    },
)
REFUSED = (
    403,
    {
        "ok": False,
        "error": {"code": "forbidden", "rule": "not_for_this_phone", "message": "This phone may not read the day."},
    },
)
FAILURES = [pytest.param(INTERNAL, id="json-500"), pytest.param(REFUSED, id="json-403")]
COME_BACK = "() => document.dispatchEvent(new Event('visibilitychange'))"
SHOWN = "(t) => document.body.innerText.includes(t)"
RETRY_IN_LINE = """(line) => {
  const els = [...document.querySelectorAll('body *')].filter((e) => e.innerText && e.innerText.includes(line));
  if (!els.length) return null;
  const el = els.reduce((a, b) => (b.innerText.length < a.innerText.length ? b : a));
  const holder = el.closest('[role=status], [role=alert], .notice, .refresh-line, section, div') || el;
  const keys = [...holder.querySelectorAll('button')].filter((b) => b.innerText.trim() === 'Retry');
  return { text: holder.innerText, keys: keys.length, height: keys[0] ? keys[0].getBoundingClientRect().height : 0,
           inBanner: keys.some((b) => b.closest('.offline')) };
}"""


def sized(p, size):
    p.page.set_viewport_size({"width": size[0], "height": size[1]})


def come_back_and_wait(p, front):
    """The person returns to the page; wait until the page has made its one read of the day."""
    reads = front.count("GET", "/api/day")
    p.page.evaluate(COME_BACK)
    assert wait_until(lambda: front.count("GET", "/api/day") > reads, 5), "the page made no read of the day"


def fail_the_read(p, front, failure):
    status, body = failure
    p.seed()
    front.clock["now"] = NEXT_DAY  # the failed read is at 11:33; the grid on show was loaded at 10:07
    front.answer("/api/day", status, body)
    come_back_and_wait(p, front)
    return body["error"]["message"]


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("failure", FAILURES)
def test_the_line_names_the_servers_words_and_when_the_grid_was_loaded(browser, size, failure):  # noqa: F811
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            sized(p, size)
            words = fail_the_read(p, front, failure)
            p.page.wait_for_function(SHOWN, arg=LINE, timeout=5000)
            info = p.page.evaluate(RETRY_IN_LINE, LINE)
            assert words in info["text"], f"the line lacks the server's words {words!r}: {info['text']!r}"
            assert f"Showing the grid from {LAST_LOADED}" in info["text"], (
                f"not the time the shown grid was loaded: {info['text']!r}"
            )
            assert "11:33" not in info["text"], "the time of the failed read is given as the grid's time"
            assert info["keys"] == 1 and not info["inBanner"], f"one Retry key outside the Offline banner: {info}"
            assert info["height"] >= 44, f"Retry is {info['height']} px tall"
            assert p.page.evaluate("document.body.innerText").count(LINE) == 1, "more than one line"
        finally:
            p.close()


@pytest.mark.parametrize("size", SIZES)
def test_the_grid_stays_the_same_and_no_offline_banner_comes_up(browser, size):  # noqa: F811
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            sized(p, size)
            p.seed()
            seen, label = p.nodes(), p.page.inner_text("#day-label")
            assert seen and BANNER not in p.text(), "must-allow: a grid and no banner before the failure"
            front.clock["now"] = NEXT_DAY
            front.answer("/api/day", *INTERNAL)
            come_back_and_wait(p, front)
            p.page.wait_for_function(SHOWN, arg=LINE, timeout=5000)
            assert p.nodes() == seen, "the squares changed"
            assert p.page.inner_text("#day-label") == label, "the day label moved on a failed read"
            assert BANNER not in p.text() and "Offline" not in p.text(), (
                "the Offline view came up for the app's own error"
            )
            assert len(p.page.locator(".offline").all()) == 0
        finally:
            p.close()


@pytest.mark.parametrize("size", SIZES)
def test_retry_with_the_server_answering_again_clears_the_line_and_refreshes(browser, size):  # noqa: F811
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            sized(p, size)
            fail_the_read(p, front, INTERNAL)
            p.page.wait_for_function(SHOWN, arg=LINE, timeout=5000)
            p.page.evaluate("window.__same_page = 'not reloaded'")
            front.rules.clear()  # the server answers again, on the next day
            reads = front.count("GET", "/api/day")
            p.page.get_by_role("button", name="Retry", exact=True).click()
            p.page.wait_for_function("(t) => !document.body.innerText.includes(t)", arg=LINE, timeout=5000)
            assert front.count("GET", "/api/day") > reads, "Retry read nothing"
            assert p.page.evaluate("window.__same_page") == "not reloaded", "the page was reloaded"
            p.page.wait_for_function(
                "() => document.getElementById('day-label').innerText.includes('Tuesday')", timeout=5000
            )
            assert BANNER not in p.text()
        finally:
            p.close()


def test_a_retry_that_fails_again_keeps_the_one_line(browser):  # noqa: F811
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            fail_the_read(p, front, INTERNAL)
            p.page.wait_for_function(SHOWN, arg=LINE, timeout=5000)
            reads = front.count("GET", "/api/day")
            p.page.get_by_role("button", name="Retry", exact=True).click()
            assert wait_until(lambda: front.count("GET", "/api/day") > reads, 5), "Retry read nothing"
            info = p.page.evaluate(RETRY_IN_LINE, LINE)
            assert info and info["keys"] == 1, f"the line or its key went after a failed Retry: {info}"
            assert p.page.evaluate("document.body.innerText").count(LINE) == 1, "a second line"
        finally:
            p.close()


# ------------------------------------------------------------------------------------------------------------ the must-allow twins


@pytest.mark.parametrize("size", SIZES)
def test_a_normal_read_shows_no_line(browser, size):  # noqa: F811
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            sized(p, size)
            p.seed()
            front.clock["now"] = NEXT_DAY
            come_back_and_wait(p, front)
            p.page.wait_for_function(
                "() => document.getElementById('day-label').innerText.includes('Tuesday')", timeout=5000
            )
            assert LINE not in p.text() and BANNER not in p.text()
        finally:
            p.close()


def test_the_sign_in_refusal_still_goes_to_sign_in_with_no_line(browser):  # noqa: F811
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            front.answer("/api/day", 401, SIGN_IN)
            p.page.evaluate(COME_BACK)
            p.page.wait_for_url(re.compile(r"/signin$"), timeout=5000)
            assert LINE not in p.text() and BANNER not in p.text()
        finally:
            p.close()


def worker_knows_the_providers_answers(url):
    status, _, body = fetch_plain(url + "/sw.js")
    return status == 200 and b"notTheApp" in body


PROVIDER = b"<!doctype html><title>Tunnel error</title><h1>Error 1033</h1><p>Cloudflare Tunnel error.</p>"
HTML = {"content-type": "text/html; charset=utf-8"}


@pytest.mark.parametrize("status", [530, 502])
def test_a_stopped_tunnel_still_shows_the_kept_offline_view_and_not_this_line(browser, status):  # noqa: F811
    with service() as (url, front):
        if not worker_knows_the_providers_answers(url):
            pytest.skip(
                "the served worker does not yet treat the provider's answers as offline (phone-walk not merged)"
            )
        p = Phone(browser, url, front)
        try:
            p.seed()
            seen = p.nodes()
            for path in ("/", "/app", "/api/day"):
                front.rules[path] = (status, HTML, PROVIDER)
            p.page.reload(wait_until="load")
            p.page.wait_for_function(
                "(b) => [...document.querySelectorAll('.offline')].some((e) => e.innerText.includes(b))",
                arg=BANNER,
                timeout=5000,
            )
            assert LINE not in p.text(), "the provider's page was taken for the app's own error"
            assert p.nodes() == seen
        finally:
            p.close()
