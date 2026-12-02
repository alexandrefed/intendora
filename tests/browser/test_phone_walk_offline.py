"""Fault 2 of the phone walk of 30 Nov 2026: a stopped tunnel must show the Offline view. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_phone_walk_offline.py

A stopped tunnel answers the provider's own page (HTTP 530, 502, 503, 504, or a 200 that is not the app), not a network failure. The page
then shows the kept view as it does when the network fails: `Offline · view only`, `Retry`, the squares, none of the provider's words.
When the service answers again, `Retry` brings the live page back without a reload. An answer of the app itself that is a refusal (403 on
the day read, the sign-in 401 on the shell) is not offline. The service is the one of test_offline_worker.py: the real app behind a front that
can answer a path with something else. Waits are conditions. Phone 390 by 844.
"""

import os

import pytest
from test_offline_worker import BANNER, UNAVAILABLE, Phone, browser, service  # noqa: F401

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

PROVIDER_WORDS = "Cloudflare Tunnel error"
PROVIDER_PAGE = (
    f"<!doctype html><title>Tunnel error</title><h1>Error 1033</h1><p>{PROVIDER_WORDS}. Please try again in a few minutes.</p>"
).encode()
NOT_APP_PAGE = (
    b"<!doctype html><title>Welcome</title><p>Nothing here is Intendora. " + PROVIDER_WORDS.encode() + b".</p>"
)
SHELL_PATHS = ("/", "/app")
HTML = {"content-type": "text/html; charset=utf-8"}


def stop(front, status, body=PROVIDER_PAGE):
    """The tunnel provider's answer on every path the page and the worker read."""
    for path in (*SHELL_PATHS, "/api/day"):
        front.rules[path] = (status, HTML, body)


def banner_up(p):
    return p.page.evaluate(
        "(b) => [...document.querySelectorAll('.offline')].some((e) => e.innerText.includes(b))", BANNER
    )


def reload_to_offline_view(p):
    p.page.reload(wait_until="load")
    p.page.wait_for_function(
        "(b) => [...document.querySelectorAll('.offline')].some((e) => e.innerText.includes(b))",
        arg=BANNER,
        timeout=5000,
    )


@pytest.mark.parametrize("status", [530, 502, 503, 504])
def test_when_the_address_answers_the_providers_error_page_the_kept_view_shows(browser, status):  # noqa: F811
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            assert not banner_up(p), "must-allow: while the service answers there is no banner"
            seen = p.nodes()
            assert len(seen) > 0, "must-allow: the live grid has its squares"
            stop(front, status)
            reload_to_offline_view(p)
            text = p.text()
            assert UNAVAILABLE in text
            assert PROVIDER_WORDS not in text, "the provider's own error page reached the person"
            assert p.nodes() == seen, "the kept view must hold the same squares"
            assert p.page.locator('.offline button:text-is("Retry")').count() == 1
        finally:
            p.close()


def test_when_the_address_answers_something_that_is_not_the_app_the_kept_view_shows(browser):  # noqa: F811
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            for path in (*SHELL_PATHS, "/api/day"):
                front.rules[path] = (200, HTML, NOT_APP_PAGE)
            reload_to_offline_view(p)
            assert PROVIDER_WORDS not in p.text()
            assert len(p.nodes()) > 0
        finally:
            p.close()


def test_retry_brings_the_live_page_back_when_the_service_answers_again(browser):  # noqa: F811
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            stop(front, 530)
            reload_to_offline_view(p)
            p.page.evaluate("window.__same_page = 'not reloaded'")
            front.rules.clear()
            reads = front.count("GET", "/api/day")
            p.page.locator('.offline button:text-is("Retry")').tap()
            p.page.wait_for_function(
                "(b) => ![...document.querySelectorAll('.offline')].some((e) => e.innerText.includes(b))",
                arg=BANNER,
                timeout=5000,
            )
            assert front.count("GET", "/api/day") > reads, "Retry made no read of the live day"
            assert p.page.evaluate("window.__same_page") == "not reloaded", "the page was reloaded"
            assert len(p.nodes()) > 0
        finally:
            p.close()


def test_a_refusal_from_the_app_itself_is_not_offline(browser):  # noqa: F811
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            # the app's own 403 on the day read: a refusal, shown as the app shows it, never the kept view
            front.answer("/api/day", 403, {"ok": False, "error": {"code": "forbidden", "message": "No."}})
            out = p.page.evaluate(
                "async () => { const r = await fetch('/api/day'); return { status: r.status, kept: r.headers.get('x-intendora-kept') }; }"
            )
            assert out == {"status": 403, "kept": None}, (
                f"the worker answered a refusal from its kept copy: status {out['status']}, kept mark {out['kept']!r}"
            )
            # the app's own sign-in 401 on the shell: the sign-in screen, not the Offline view
            front.answer(
                "/app",
                401,
                {"ok": False, "error": {"code": "sign_in_on_this_phone", "message": "Sign in on this phone."}},
            )
            p.page.goto(url + "/app", wait_until="load")
            assert p.page.url.endswith("/signin"), p.page.url
            assert BANNER not in p.text()
        finally:
            p.close()


# ----------------------------------------------------------- an error of the app itself is not the provider's page (the lead's change)
# The app's one error shape on a 5xx: {ok: false, error: {code, rule, message, ...}} (`ops/result.py`, `internal` / `something_went_wrong`).
APP_ERROR = {
    "ok": False,
    "error": {
        "code": "internal",
        "rule": "something_went_wrong",
        "message": "Something went wrong inside Intendora. Nothing was written.",
        "nothing_written": True,
    },
}
READ_DAY = """async () => {
  const r = await fetch('/api/day');
  let body = null;
  try { body = await r.json(); } catch (_) {}
  return { status: r.status, kept: r.headers.get('x-intendora-kept'), body };
}"""
SYNC_ON_RETURN = """() => { document.dispatchEvent(new Event('visibilitychange')); }"""


def test_a_json_5xx_from_the_app_on_the_day_read_is_passed_on_not_answered_from_the_kept_copy(browser):  # noqa: F811
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            ok = p.page.evaluate(READ_DAY)
            assert ok["status"] == 200 and ok["body"]["ok"] is True, (
                f"must-allow: the live read answers: status {ok['status']}"
            )
            front.answer("/api/day", 500, APP_ERROR)
            out = p.page.evaluate(READ_DAY)
            assert out["status"] == 500, (
                f"the worker answered the app's own error from its kept copy: status {out['status']}, kept mark {out['kept']!r}"
            )
            assert out["kept"] is None, (
                f"the app's own error was marked as a kept copy: status {out['status']}, kept mark {out['kept']!r}"
            )
            assert out["body"]["error"]["rule"] == "something_went_wrong"
        finally:
            p.close()


def test_a_json_5xx_from_the_app_on_the_day_read_does_not_bring_up_the_offline_view(browser):  # noqa: F811
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            seen = p.nodes()
            front.answer("/api/day", 500, APP_ERROR)
            reads = front.count("GET", "/api/day")
            p.page.evaluate(SYNC_ON_RETURN)  # the page comes back into view: it reads the day once
            from support_grid_pages import wait_until

            assert wait_until(lambda: front.count("GET", "/api/day") > reads, 5), "the page made no read of the day"
            assert BANNER not in p.text(), "the app's own error brought up the Offline view"
            assert p.nodes() == seen, "the squares changed after the app's own error"
        finally:
            p.close()


def test_an_html_502_from_the_tunnel_on_the_day_read_is_answered_from_the_kept_copy(browser):  # noqa: F811
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            front.rules["/api/day"] = (502, HTML, PROVIDER_PAGE)
            out = p.page.evaluate(READ_DAY)
            assert out["status"] == 200 and out["kept"] == "1", (
                f"the provider's 502 reached the page: status {out['status']}, kept mark {out['kept']!r}"
            )
            assert out["body"]["ok"] is True
            stop(front, 502)
            reload_to_offline_view(p)  # and the whole page shows the kept view
            assert PROVIDER_WORDS not in p.text()
        finally:
            p.close()
