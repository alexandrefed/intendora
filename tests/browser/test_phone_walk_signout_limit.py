"""The three page faults the phone walk of 30 Nov 2026 found, as failing checks written before any fix. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_phone_walk_signout_limit.py
The Offline view (fault 2) is in test_phone_walk_offline.py: its module-scoped `browser` fixture and the phone fixtures cannot share one module.

The faults (each beside its must-allow twin, so a check that refuses everything cannot pass):
  1. Sign-out as a person. Settings on a phone session (the shell carries `<meta name="intendora-csrf">`) has a key named
     `Sign out of this phone`, 44 px or taller. Pressing it signs the phone out: the next load is the sign-in screen, the phone cookie
     is gone and `GET /api/day` answers 401. Where nobody signs in (the private way, no csrf meta) the key is absent.
  2. The Offline view when the address stops. A stopped tunnel answers the provider's own page (HTTP 530, 502, 503, 504, or a 200 that is
     not the app). The page then shows the kept view as it does when the network fails: `Offline · view only`, `Retry`, the squares,
     and none of the provider's words. When the service answers again, `Retry` brings the live page back. An answer of the app itself
     that is a refusal (403 on the day read, the sign-in 401 on the shell) is not offline.
  3. The code limit. After three codes in an hour from one phone, `Show a code on my computer` ends on a screen that says so in plain
     words (it names the limit or the wait, in /too many|wait|try again|limit|already/ terms) and offers no code field. The three
     codes before it each show a code field and print a code on the terminal.
All waits are conditions. Phone 390 by 844.
"""

import json
import os
import pathlib
import re
import sys

import pytest
from support_setup_app import pages  # noqa: F401
from support_setup_app import service as private_service  # noqa: F401  (a fixture the tests take by name)
from test_phone_browser import SQUARES, phone, served, sign_in, the_code  # noqa: F401,F811

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "service"))
from support_signin import SHOWN  # noqa: E402

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

SIGN_OUT = "Sign out of this phone"
PHONE_COOKIE = "intendora-phone"


# ---------------------------------------------------------------------------------------------- 1. sign out


def open_settings(page):
    page.get_by_role("button", name="Menu", exact=True).tap()
    (
        page.get_by_role("button", name="Settings", exact=True)
        .or_(page.get_by_role("link", name="Settings", exact=True))
        .or_(page.get_by_role("menuitem", name="Settings", exact=True))
    ).tap()
    page.expect(page.get_by_role("heading", name="Settings", exact=True)).to_be_visible()
    page.wait_for_function("() => document.getAnimations().length === 0")


def test_settings_on_a_phone_session_has_a_sign_out_key_and_it_signs_the_phone_out(phone):  # noqa: F811
    page, expect = phone, phone.expect
    sign_in(page)
    assert page.locator('meta[name="intendora-csrf"]').count() == 1, "this is a phone session"
    cookies = [c["name"] for c in page.context.cookies()]
    assert PHONE_COOKIE in cookies, f"the sign-in set no phone cookie: {cookies}"
    assert page.request.get(page.base + "/api/day").status == 200, "must-allow: signed in, the day reads"
    open_settings(page)
    key = page.get_by_role("button", name=SIGN_OUT, exact=True)
    expect(key).to_have_count(1)
    box = key.bounding_box()
    assert box and box["height"] >= 44, f"`{SIGN_OUT}` is {box and box['height']} px tall; 44 px or more"
    key.tap()
    page.wait_for_url(re.compile(r"/signin$"))
    expect(page.get_by_role("button", name="Show a code on my computer")).to_be_visible()
    assert PHONE_COOKIE not in [c["name"] for c in page.context.cookies()], "the phone cookie is still there"
    assert page.request.get(page.base + "/api/day").status == 401
    page.goto(page.base + "/")
    assert page.url.endswith("/signin"), f"the next load did not land on sign-in: {page.url}"


def test_settings_on_the_private_way_has_no_sign_out_key(tmp_path, private_service, pages):  # noqa: ARG001, F811
    from test_settings_rest import NOW

    from conftest import DEMO, mod

    def build(path):
        store = mod("store").open_store(str(path))
        mod("loader").load_grid(store, json.loads(DEMO.read_text()), now=NOW)
        mod("schema").ensure(store)
        return store

    url, _store, _ = private_service(build, now=NOW)
    p = pages(url)
    assert p.page.locator('meta[name="intendora-csrf"]').count() == 0, "this is not a phone session"
    open_settings_private(p)
    p.expect(p.page.get_by_role("heading", name="Connect your AI")).to_be_visible()  # must-allow: the screen is there
    assert p.page.get_by_role("button", name=SIGN_OUT).count() == 0, "a sign-out key where nobody signs in"


def open_settings_private(p):
    p.tap(p.button("Menu"))
    p.tap(
        p.page.get_by_role("button", name="Settings", exact=True)
        .or_(p.page.get_by_role("link", name="Settings", exact=True))
        .or_(p.page.get_by_role("menuitem", name="Settings", exact=True))
    )
    p.expect(p.page.get_by_role("heading", name="Settings", exact=True)).to_be_visible()
    p.page.wait_for_function("() => document.getAnimations().length === 0")


# ---------------------------------------------------------------------------------------------- 3. the code limit

ASK = "Show a code on my computer"
LIMIT_WORDS = re.compile(r"too many|wait|try again|limit|already", re.I)


def ask_for_a_code(page):
    """A fresh pair of cookies (a new sign-in screen of the same phone), then the key."""
    page.context.clear_cookies()
    page.goto(page.base + "/signin")
    page.get_by_role("button", name=ASK).tap()


def test_the_fourth_code_in_an_hour_says_the_limit_in_plain_words(phone):  # noqa: F811
    page, expect = phone, phone.expect
    page.context.set_extra_http_headers({"x-forwarded-for": "198.51.100.7"})  # one phone behind the tunnel
    for n in range(1, 4):  # must-allow: three codes are shown
        ask_for_a_code(page)
        expect(page.locator('input[autocomplete="one-time-code"]')).to_be_visible()
        codes = [line for line in list(page.world.lines) if SHOWN.match(line)]
        assert len(codes) == n, f"code {n}: the terminal showed {len(codes)} codes"
    ask_for_a_code(page)
    page.wait_for_load_state("load")
    assert page.locator('input[autocomplete="one-time-code"]').count() == 0, "a code field at the limit"
    assert len([line for line in list(page.world.lines) if SHOWN.match(line)]) == 3, "a fourth code was printed"
    expect(page.locator("main")).to_contain_text(LIMIT_WORDS)
    body = page.locator("main").inner_text()
    assert body.count(ASK) == 0 or LIMIT_WORDS.search(body), f"the screen is silent at the limit: {body!r}"
    # and the words are about the limit, not a fault of the page
    assert not re.search(r"undefined|null|NaN|Traceback", body)


# ---- Connect your AI is for the private way: a phone that came in through the public door does not see it (the server refuses connect_ai there)
CONNECT = "Connect your AI"
MAKE_KEY = "Make a key"


def test_settings_on_a_phone_session_hides_connect_your_ai_and_make_a_key(phone):  # noqa: F811
    page, expect = phone, phone.expect
    sign_in(page)
    assert page.locator('meta[name="intendora-csrf"]').count() == 1, "this is a phone session"
    open_settings(page)
    expect(page.get_by_role("heading", name="Settings", exact=True)).to_be_visible()  # must-allow: the screen is there
    page.wait_for_function("() => document.getAnimations().length === 0")
    assert page.get_by_role("heading", name=CONNECT).count() == 0, f"`{CONNECT}` is offered on a phone session"
    assert page.get_by_role("button", name=MAKE_KEY, exact=True).count() == 0, (
        f"`{MAKE_KEY}` is offered on a phone session"
    )


def test_settings_on_the_private_way_still_shows_connect_your_ai_and_make_a_key(tmp_path, private_service, pages):  # noqa: ARG001, F811
    from test_settings_rest import NOW

    from conftest import DEMO, mod

    def build(path):
        store = mod("store").open_store(str(path))
        mod("loader").load_grid(store, json.loads(DEMO.read_text()), now=NOW)
        mod("schema").ensure(store)
        return store

    url, _store, _ = private_service(build, now=NOW)
    p = pages(url)
    assert p.page.locator('meta[name="intendora-csrf"]').count() == 0
    open_settings_private(p)
    p.expect(p.page.get_by_role("heading", name=CONNECT)).to_be_visible()
    p.expect(p.page.get_by_role("button", name=MAKE_KEY, exact=True)).to_be_visible()
