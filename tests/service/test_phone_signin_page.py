"""Slice P2 `phone-signin-page`: the page where a phone signs in and out, `intendora.signin.phone_page.routes(phones)`. Written by the tester; the builder never edits tests/.

The page is served in a bare Starlette app over a TestClient (`base_url="https://pair.example.org"`, redirects not followed, the peer is this machine and the phone's
address arrives in `X-Forwarded-For`, as a tunnel sends it). `phones` is a real `PhoneSessions` (slice P1) on a folder of its own. The phone sign-in plan,
sections 2.1 (what the person sees), 2.2 (the session), 2.4 (CSRF), 2.5 (limits) and 3 (threats). Everything here is invented and every secret-looking value is made at run
time; a value that must never reach a log or a file carries `DO-NOT-LEAK`.

The contract these tests pin:
  GET  /signin                   200: the heading `Sign in to Intendora on this phone`, the sentence of 2.1 step 2, the button `Show a code on my computer`; sets the pair cookie
                                 (`__Host-intendora-pair`: Secure, HttpOnly, SameSite=Strict, Path=/, Max-Age 600; `intendora-pair` without Secure on plain http) and a hidden
                                 field `csrf_token` equal to it. PRINTS NOTHING on the terminal. With a live phone session: 303 to `/`.
  POST /signin action=start      the code form (label `One-time code`, `autocomplete="one-time-code"`, button `Sign in`, the small text); the terminal gets exactly the two lines of 2.1 step 3.
                                 `wait` and `busy`: 429 `Too many sign-in attempts. Try again in <n> minutes.`; `full`: the cap sentence of 2.2.
  POST /signin action=code       ok: 303 to `/`, the phone cookie (`__Host-intendora-phone`: Secure, HttpOnly, SameSite=Lax, Path=/, Max-Age 90 days, no Domain) and the pair cookie
                                 expired; wrong: `That code is not right. <n> tries left.`; spent and none: `That code no longer works. Ask for a new one.` with the start button again.
  POST /signout                  a live session, the forgery rule and a `csrf_token` (form field or `Intendora-CSRF` header) equal to `phones.csrf_for(token)`: 303 to `/signin`, the phone cookie
                                 expired, `Clear-Site-Data: "cache", "storage"`, the session revoked.
  every response                 `page.CSP`, `X-Frame-Options: DENY`, `Cache-Control: no-store`, `Referrer-Policy: same-origin`.
  forgery rule (as /consent)     a POST is refused with 403 and `page.FORGED`, changing nothing and spending nothing, when the double-submit token and the pair cookie do not match, or the
                                 `Origin` is another address, or it is `null` without `Sec-Fetch-Site: same-origin`, or `Sec-Fetch-Site` is not `same-origin`.

Not pinned (the plan leaves it open): the status of the `full` answer, the terminal line `Signed in: ...` of 2.1 step 4, what `/signout` does with no session, and the markup beyond the words
and attributes above. Test 7 of the brief (the `/consent` tests still pass unchanged) is a run, not a test: `test_signin_page.py` and `test_signin_page_origin.py` beside this file.
"""

import asyncio
import html
import math
import re

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient
from support_signin import Clock, DebugLogs, every_file_bytes, input_value

import intendora.signin.phone_page as phone_page
from intendora.signin import OwnSignin, page
from intendora.signin.phone import (
    COOKIE,
    MAX_PENDING,
    MAX_PHONES,
    PAIR_COOKIE,
    PLAIN_COOKIE,
    PLAIN_PAIR_COOKIE,
    SESSION_PREFIX,
    PhoneSessions,
)

HTTPS = "https://pair.example.org"
HTTP = "http://127.0.0.1:8771"
PEER = ("127.0.0.1", 50000)
DEVICE = "203.0.113.7"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
HEADING = "Sign in to Intendora on this phone"
SENTENCE = "Intendora runs on your computer. To open it here, ask it for a one-time code; the code shows on your Intendora page on that computer, or in its terminal."
BUTTON = "Show a code on my computer"
SMALL = "The code works once, for 10 minutes. You sign in once on this phone."
CAP = "Ten phones are signed in already. On your computer, run `intendora phones` to sign one out."
NO_LONGER = "That code no longer works. Ask for a new one."
CODE_LINE = re.compile(
    r"^Sign-in code for (.+): ([A-HJKMNP-TV-Z2-9]{4}-[A-HJKMNP-TV-Z2-9]{4}) \(works once, for 10 minutes\)$"
)
WARNING_LINE = "Type it only on your own phone. If you did not ask for it, ignore it."
WRONG = "DO-NOT-LEAK-WRONG"
NINETY_DAYS = 90 * 24 * 3600
HOUR = 3600
CLEAR_SITE_DATA = '"cache", "storage"'


def run(coro):
    return asyncio.run(coro)


class World:
    def __init__(self, tmp_path, base=HTTPS):
        self.base = base
        self.secure = base.startswith("https://")
        self.clock = Clock()
        self.lines = []
        self.settings = OwnSignin(
            base_url=base, state_dir=tmp_path / "signin", show=self.lines.append, clock=self.clock
        )
        self.phones = PhoneSessions(self.settings)
        self.state_dir = self.settings.state_dir
        self.app = Starlette(routes=phone_page.routes(self.phones))
        self.client = TestClient(self.app, base_url=base, client=PEER, follow_redirects=False)
        self.pair_name = PAIR_COOKIE if self.secure else PLAIN_PAIR_COOKIE
        self.phone_name = COOKIE if self.secure else PLAIN_COOKIE

    def code(self):
        found = [m.group(2) for line in self.lines if (m := CODE_LINE.match(line))]
        assert found, self.lines
        return found[-1]

    def shown_count(self):
        return sum(1 for line in self.lines if CODE_LINE.match(line))


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


# ---------------------------------------------------------------- driving the page the way a phone's browser does
def send(w, method, path, cookie=None, headers=None, form=None, origin="same", site=None, agent=IPHONE, device=DEVICE):
    """One request with exactly the headers asked. `origin="same"` sends this address, `"absent"` none, anything else as given; `site` is `Sec-Fetch-Site`."""
    w.client.cookies.clear()
    h = {"User-Agent": agent}
    if device:
        h["X-Forwarded-For"] = device
    if cookie:
        h["Cookie"] = cookie
    if method == "POST" and origin != "absent":
        h["Origin"] = w.base if origin == "same" else origin
    if site is not None:
        h["Sec-Fetch-Site"] = site
    h.update(headers or {})
    if method == "GET":
        return w.client.get(path, headers=h)
    return w.client.post(path, data=form or {}, headers=h)


def set_cookies(response):
    return response.headers.get_list("set-cookie")


def parse_cookie(raw):
    """`(name, value, {lower-cased attributes})` of one Set-Cookie header."""
    parts = [p.strip() for p in raw.split(";")]
    name, _, value = parts[0].partition("=")
    return name, value.strip('"'), {p.lower() for p in parts[1:] if p}


def cookie_named(response, name):
    found = [parse_cookie(raw) for raw in set_cookies(response) if raw.startswith(name + "=")]
    assert len(found) == 1, (name, set_cookies(response))
    return found[0]


class Page:
    """The sign-in page a phone holds: the token of its form and the `Cookie` header it sends back."""

    def __init__(self, w, response):
        assert response.status_code == 200, (response.status_code, response.text[:300])
        self.response = response
        self.html = response.text
        self.csrf = input_value(response.text, "csrf_token") or ""
        name, value, _ = cookie_named(response, w.pair_name)
        assert self.csrf and value == self.csrf, "the hidden field must equal the pair cookie"
        self.cookie = f"{name}={value}"

    def moved_to(self, w, response):
        """The page after an answer: a fresh token and cookie when the answer carried them, else the same ones."""
        fresh = input_value(response.text, "csrf_token")
        if fresh:
            self.csrf = fresh
        for raw in set_cookies(response):
            if raw.startswith(w.pair_name + "="):
                name, value, _ = parse_cookie(raw)
                if value:
                    self.cookie = f"{name}={value}"
                    self.csrf = fresh or value
        return self


def open_page(w, **kw):
    return Page(w, send(w, "GET", "/signin", **kw))


def post_start(w, pg, **kw):
    form = {"csrf_token": pg.csrf, "action": "start"}
    return send(w, "POST", "/signin", cookie=pg.cookie, form=form, **kw)


def post_code(w, pg, code, csrf=None, cookie=True, **kw):
    form = {"csrf_token": pg.csrf if csrf is None else csrf, "action": "code", "code": code}
    return send(w, "POST", "/signin", cookie=pg.cookie if cookie is True else cookie, form=form, **kw)


def ask_for_a_code(w, device=DEVICE, agent=IPHONE):
    """GET, then POST start: the page holding the code form, and the code the terminal showed."""
    pg = open_page(w, device=device, agent=agent)
    response = post_start(w, pg, device=device, agent=agent)
    assert response.status_code == 200, (response.status_code, response.text[:300])
    pg.moved_to(w, response)
    return pg, w.code()


def sign_in(w, device=DEVICE, agent=IPHONE):
    """The whole sign-in: returns `(the phone token, the Cookie header of the signed-in phone)`."""
    pg, code = ask_for_a_code(w, device, agent)
    done = post_code(w, pg, code, device=device, agent=agent)
    assert done.status_code == 303, (done.status_code, done.text[:300])
    name, token, _ = cookie_named(done, w.phone_name)
    assert token.startswith(SESSION_PREFIX), token
    return token, f"{name}={token}"


def attrs_of(w, secure_attrs, extra=()):
    return {a for a in secure_attrs} | set(extra)


def headers_ok(response):
    h = response.headers
    assert h["content-security-policy"] == page.CSP
    assert h["x-frame-options"] == "DENY"
    assert h["cache-control"] == "no-store"
    assert h["referrer-policy"] == "same-origin"


# ---------------------------------------------------------------- GET /signin: the words, the cookie, and nothing printed
def test_the_page_says_what_it_is_and_gives_one_button(w):
    pg = open_page(w)
    for words in (HEADING, SENTENCE, BUTTON):
        assert words in html.unescape(pg.html), words
    assert 'name="action"' in pg.html and 'value="start"' in pg.html
    assert "<script" not in pg.html.lower(), "the page carries no script"
    assert 'autocomplete="one-time-code"' not in pg.html, "no code field before a code was asked for"
    assert pg.response.headers["content-type"].startswith("text/html")


def test_1_opening_the_page_prints_nothing_on_the_terminal_and_asking_prints_exactly_two_lines(w):
    for _ in range(3):  # a reload, a link preview, a prefetch: none of them may print a code
        open_page(w)
    assert w.lines == [], w.lines
    pg = open_page(w)
    post_start(w, pg)
    assert len(w.lines) == 2, w.lines
    first = CODE_LINE.match(w.lines[0])
    assert first and first.group(1) == "a phone (iPhone, Safari, from 203.0.113.7)", w.lines
    assert w.lines[1] == WARNING_LINE


def test_every_open_gives_a_fresh_pair_token(w):
    assert open_page(w).csrf != open_page(w).csrf


# ---------------------------------------------------------------- with a live session
def test_with_a_live_phone_session_the_page_goes_straight_to_the_grid(w):
    token, cookie = sign_in(w)
    r = send(w, "GET", "/signin", cookie=cookie)
    assert r.status_code == 303 and r.headers["location"] == "/"
    headers_ok(r)


def test_twin_a_cookie_the_store_does_not_know_opens_the_page_and_is_never_adopted(w):
    forged = f"{w.phone_name}={SESSION_PREFIX}DO-NOT-LEAK-never-minted"
    r = send(w, "GET", "/signin", cookie=forged)
    assert r.status_code == 200 and HEADING in html.unescape(r.text)
    assert not any(raw.startswith(w.phone_name + "=") and "itdo_p_DO-NOT-LEAK" in raw for raw in set_cookies(r)), (
        "an unknown cookie was adopted"
    )


# ---------------------------------------------------------------- POST /signin action=start
def test_asking_for_a_code_shows_the_code_form_with_its_words(w):
    pg = open_page(w)
    r = post_start(w, pg)
    assert r.status_code == 200
    text = html.unescape(r.text)
    assert "One-time code" in text and 'autocomplete="one-time-code"' in r.text
    assert ">Sign in<" in r.text.replace(" ", "") or "Sign in</button>" in r.text
    assert SMALL in text
    assert 'value="code"' in r.text, "the form must say which step it is"
    assert w.shown_count() == 1
    assert w.code() not in r.text, "the page never carries the code"
    headers_ok(r)


def test_the_fourth_ask_from_one_phone_in_an_hour_is_told_to_wait(w):
    for _ in range(3):
        assert post_start(w, open_page(w)).status_code == 200
    shown = w.shown_count()
    r = post_start(w, open_page(w))
    assert r.status_code == 429
    m = re.search(r"Try again in (\d+) minutes\.", html.unescape(r.text))
    assert "Too many sign-in attempts." in html.unescape(r.text) and m, r.text
    assert int(m.group(1)) == max(1, math.ceil(HOUR / 60))
    assert w.shown_count() == shown, "a refused ask printed a code"
    headers_ok(r)


def test_twin_another_phone_is_not_held_up_by_the_first_ones_budget(w):
    for _ in range(3):
        post_start(w, open_page(w))
    other = post_start(w, open_page(w, device="198.51.100.8"), device="198.51.100.8")
    assert other.status_code == 200


def test_the_eleventh_pending_sign_in_is_told_to_wait(w):
    for n in range(MAX_PENDING):
        assert post_start(w, open_page(w, device=f"203.0.113.{n}"), device=f"203.0.113.{n}").status_code == 200
    r = post_start(w, open_page(w, device="203.0.113.99"), device="203.0.113.99")
    assert r.status_code == 429
    assert re.search(r"Too many sign-in attempts\. Try again in \d+ minutes\.", html.unescape(r.text)), r.text


def test_with_ten_phones_signed_in_the_cap_sentence_is_said_and_no_cookie_is_minted(w):
    for n in range(MAX_PHONES):
        sign_in(w, device=f"203.0.113.{n}")
    pg = open_page(w, device="203.0.113.99")
    r = post_start(w, pg, device="203.0.113.99")
    assert r.status_code < 500, r.status_code
    if CAP not in html.unescape(r.text):  # the cap may be met when the code is typed instead of when it is asked for
        pg.moved_to(w, r)
        r = post_code(w, pg, w.code(), device="203.0.113.99")
    assert CAP in html.unescape(r.text), r.text
    assert not any(raw.startswith(w.phone_name + "=") and "itdo_p_" in raw for raw in set_cookies(r)), (
        "an eleventh phone was signed in"
    )
    assert len(run(w.phones.listing())) == MAX_PHONES


# ---------------------------------------------------------------- POST /signin action=code
def test_the_right_code_signs_the_phone_in_with_the_exact_cookie_and_expires_the_pair_cookie(w):
    pg, code = ask_for_a_code(w)
    r = post_code(w, pg, code)
    assert r.status_code == 303 and r.headers["location"] == "/"
    name, token, attrs = cookie_named(r, COOKIE)
    assert token.startswith(SESSION_PREFIX) and len(token) >= len(SESSION_PREFIX) + 32
    assert attrs == {"httponly", "secure", "samesite=lax", "path=/", f"max-age={NINETY_DAYS}"}, attrs
    _, pair_value, pair_attrs = cookie_named(r, PAIR_COOKIE)
    assert pair_value == "" and "max-age=0" in pair_attrs, "the pre-sign-in cookie must be deleted"
    assert {"secure", "path=/"} <= pair_attrs and not any(a.startswith("domain=") for a in pair_attrs), (
        "a __Host- cookie is deleted with Secure and Path=/ or the browser keeps it"
    )
    phone = run(w.phones.verify(token))
    assert phone is not None and phone.label == "a phone (iPhone, Safari, from 203.0.113.7)"
    headers_ok(r)


def test_a_wrong_code_says_how_many_tries_are_left_and_the_right_one_still_works(w):
    pg, code = ask_for_a_code(w)
    for left in (4, 3):
        r = post_code(w, pg, WRONG)
        pg.moved_to(w, r)
        assert r.status_code == 200 and f"That code is not right. {left} tries left." in html.unescape(r.text), r.text
        assert 'autocomplete="one-time-code"' in r.text, "the form to try again is shown"
    assert post_code(w, pg, code).status_code == 303


@pytest.mark.parametrize("how", ["five wrong tries then the right code", "the code after ten minutes"])
def test_a_spent_or_expired_code_says_it_no_longer_works_and_offers_to_start_again(w, how):
    pg, code = ask_for_a_code(w)
    if how.startswith("five"):
        for _ in range(5):
            last = post_code(w, pg, WRONG)
            pg.moved_to(w, last)
        assert NO_LONGER in html.unescape(last.text), "the fifth wrong try said the code is spent"
    else:
        w.clock.advance(601)
    r = post_code(w, pg, code)
    assert r.status_code == 200 and NO_LONGER in html.unescape(r.text), r.text
    assert BUTTON in html.unescape(r.text), "the start button is offered again"
    assert not any(raw.startswith(w.phone_name + "=") for raw in set_cookies(r))
    headers_ok(r)


# ---------------------------------------------------------------- 2 forgery: every refusal beside the case that must pass
FORGERIES = {
    "no pair cookie": dict(cookie=False),
    "another csrf_token": dict(csrf="not-the-token"),
    "an empty csrf_token": dict(csrf=""),
    "Origin of another address": dict(origin="https://evil.example.org"),
    "Origin of another scheme": dict(origin="http://pair.example.org"),
    "Origin null with no Sec-Fetch-Site": dict(origin="null"),
    "Origin null with cross-site": dict(origin="null", site="cross-site"),
    "Origin null with same-site": dict(origin="null", site="same-site"),
    "Origin null with none": dict(origin="null", site="none"),
    "Origin null with an empty Sec-Fetch-Site": dict(origin="null", site=""),
    "Sec-Fetch-Site cross-site": dict(site="cross-site"),
    "Sec-Fetch-Site same-site": dict(site="same-site"),
}


def forged_start(w, pg, how):
    spec = dict(FORGERIES[how])
    csrf = spec.pop("csrf", pg.csrf)
    cookie = pg.cookie if spec.pop("cookie", True) else None
    return send(w, "POST", "/signin", cookie=cookie, form={"csrf_token": csrf, "action": "start"}, **spec)


def forged_code(w, pg, how, code):
    spec = dict(FORGERIES[how])
    csrf = spec.pop("csrf", pg.csrf)
    cookie = pg.cookie if spec.pop("cookie", True) else None
    return send(w, "POST", "/signin", cookie=cookie, form={"csrf_token": csrf, "action": "code", "code": code}, **spec)


@pytest.mark.parametrize("how", FORGERIES)
def test_2_a_forged_ask_is_refused_prints_nothing_and_spends_no_budget(w, how):
    pg = open_page(w)
    for _ in range(4):  # more than the three an hour a device has: a refused ask must not count
        r = forged_start(w, pg, how)
        assert (
            r.status_code == 403
            and html.escape(page.FORGED) in r.text.replace("&#x27;", "&#39;")
            or page.FORGED in html.unescape(r.text)
        ), (how, r.status_code)
        assert r.status_code == 403 and "location" not in r.headers
        headers_ok(r)
    assert w.lines == [], "a refused request printed on the terminal"
    assert post_start(w, pg).status_code == 200, "the forgeries spent the device's budget"
    assert w.shown_count() == 1


@pytest.mark.parametrize("how", FORGERIES)
def test_2_a_forged_code_is_refused_spends_no_try_and_the_code_still_works_afterwards(w, how):
    pg, code = ask_for_a_code(w)
    before = list(w.lines)
    for attempt in (code, WRONG):
        r = forged_code(w, pg, how, attempt)
        assert r.status_code == 403 and page.FORGED in html.unescape(r.text), (how, r.status_code)
        assert "location" not in r.headers and not any(raw.startswith(w.phone_name + "=") for raw in set_cookies(r))
    assert w.lines == before
    again = post_code(w, pg, WRONG)  # a real wrong try: all five are still there
    pg.moved_to(w, again)
    assert again.status_code == 200 and "4 tries left" in html.unescape(again.text), again.text
    assert post_code(w, pg, code).status_code == 303, "the code stopped working after the forgeries"


def test_2_twin_origin_null_with_sec_fetch_site_same_origin_passes(w):
    pg = open_page(w)
    started = post_start(w, pg, origin="null", site="same-origin")
    assert started.status_code == 200
    pg.moved_to(w, started)
    assert post_code(w, pg, w.code(), origin="null", site="same-origin").status_code == 303


def test_2_twin_a_browser_that_sends_no_origin_is_still_let_in(w):
    pg = open_page(w)
    started = post_start(w, pg, origin="absent")
    assert started.status_code == 200
    pg.moved_to(w, started)
    assert post_code(w, pg, w.code(), origin="absent").status_code == 303


def test_2_twin_a_pair_token_of_another_page_opens_nothing_here(w):
    first, second = open_page(w), open_page(w)
    crossed = send(w, "POST", "/signin", cookie=first.cookie, form={"csrf_token": second.csrf, "action": "start"})
    assert crossed.status_code == 403
    assert post_start(w, first).status_code == 200


# ---------------------------------------------------------------- 3 the label is never put in the page
def test_3_the_user_agent_and_the_address_are_never_shown_in_the_page(w):
    evil = "<b>x</b>"
    pg = open_page(w, agent=evil)
    r = post_start(w, pg, agent=evil)
    for response in (pg.response, r):
        assert "<b>x</b>" not in response.text and "&lt;b&gt;x&lt;/b&gt;" not in response.text, (
            "the user agent reached the page"
        )
        assert "a phone (" not in html.unescape(response.text), "the label reached the page"
        assert DEVICE not in response.text, "the address reached the page"
    assert HEADING in html.unescape(pg.response.text)
    assert CODE_LINE.match(w.lines[0]), "the terminal still names the phone, as before"


# ---------------------------------------------------------------- 4 the cookie attributes, exactly
def test_4_the_pair_cookie_on_https_is_host_bound_secure_http_only_and_strict(w):
    name, value, attrs = cookie_named(send(w, "GET", "/signin"), PAIR_COOKIE)
    assert name == "__Host-intendora-pair" and len(value) >= 20
    assert attrs == {"httponly", "secure", "samesite=strict", "path=/", "max-age=600"}, attrs


def test_4_on_plain_loopback_http_the_names_are_plain_and_there_is_no_secure(tmp_path):
    world = World(tmp_path, HTTP)
    r = send(world, "GET", "/signin")
    name, value, attrs = cookie_named(r, PLAIN_PAIR_COOKIE)
    assert name == "intendora-pair" and value
    assert attrs == {"httponly", "samesite=strict", "path=/", "max-age=600"}, attrs
    assert not any(raw.startswith("__Host-") for raw in set_cookies(r))
    pg = Page(world, r)
    started = post_start(world, pg)
    pg.moved_to(world, started)
    done = post_code(world, pg, world.code())
    assert done.status_code == 303
    phone_name, token, phone_attrs = cookie_named(done, PLAIN_COOKIE)
    assert phone_name == "intendora-phone" and token.startswith(SESSION_PREFIX)
    assert phone_attrs == {"httponly", "samesite=lax", "path=/", f"max-age={NINETY_DAYS}"}, phone_attrs
    _, expired, expired_attrs = cookie_named(done, PLAIN_PAIR_COOKIE)
    assert expired == "" and "max-age=0" in expired_attrs


def test_4_the_phone_cookie_never_carries_a_domain_on_either_address(w, tmp_path):
    token, _ = sign_in(w)
    other = World(tmp_path / "other", HTTP)
    _, cookie = sign_in(other)
    assert "domain" not in cookie.lower()
    done = send(w, "GET", "/signin", cookie=f"{COOKIE}={token}")
    assert not any("domain=" in raw.lower() for raw in set_cookies(done))


# ---------------------------------------------------------------- 5 /signout
def signed_in(w):
    token, cookie = sign_in(w)
    return token, cookie, w.phones.csrf_for(token)


def test_5_signout_with_the_session_and_the_csrf_value_signs_the_phone_out(w):
    token, cookie, csrf = signed_in(w)
    r = send(w, "POST", "/signout", cookie=cookie, form={"csrf_token": csrf})
    assert r.status_code == 303 and r.headers["location"] == "/signin"
    assert r.headers["clear-site-data"] == CLEAR_SITE_DATA
    _, value, attrs = cookie_named(r, COOKIE)
    assert (
        value == ""
        and "max-age=0" in attrs
        and {"secure", "path=/"} <= attrs
        and not any(a.startswith("domain=") for a in attrs)
    )
    assert run(w.phones.verify(token)) is None, "the session was not revoked"
    headers_ok(r)


def test_5_the_csrf_value_may_come_in_the_intendora_csrf_header_instead_of_the_form(w):
    token, cookie, csrf = signed_in(w)
    r = send(w, "POST", "/signout", cookie=cookie, form={}, headers={"Intendora-CSRF": csrf})
    assert r.status_code == 303 and run(w.phones.verify(token)) is None


@pytest.mark.parametrize(
    "how",
    [
        "no value",
        "an empty value",
        "another token's value",
        "the token itself",
        "a wrong value in the header",
        "Origin of another address",
        "Sec-Fetch-Site cross-site",
        "Origin null alone",
    ],
)
def test_5_signout_without_the_right_csrf_value_or_from_another_origin_is_403_and_the_session_stays(w, how):
    token, cookie, csrf = signed_in(w)
    other_token, _ = sign_in(w, device="198.51.100.8")
    cases = {
        "no value": dict(form={}),
        "an empty value": dict(form={"csrf_token": ""}),
        "another token's value": dict(form={"csrf_token": w.phones.csrf_for(other_token)}),
        "the token itself": dict(form={"csrf_token": token}),
        "a wrong value in the header": dict(form={}, headers={"Intendora-CSRF": "DO-NOT-LEAK-wrong"}),
        "Origin of another address": dict(form={"csrf_token": csrf}, origin="https://evil.example.org"),
        "Sec-Fetch-Site cross-site": dict(form={"csrf_token": csrf}, site="cross-site"),
        "Origin null alone": dict(form={"csrf_token": csrf}, origin="null"),
    }
    r = send(w, "POST", "/signout", cookie=cookie, **cases[how])
    assert r.status_code == 403, (how, r.status_code)
    assert "clear-site-data" not in r.headers and not any(raw.startswith(w.phone_name + "=") for raw in set_cookies(r))
    assert run(w.phones.verify(token)) is not None, "a refused sign-out signed the phone out"
    assert run(w.phones.verify(other_token)) is not None
    headers_ok(r)


def test_5_twin_origin_null_with_same_origin_proof_and_the_right_value_signs_out(w):
    token, cookie, csrf = signed_in(w)
    r = send(w, "POST", "/signout", cookie=cookie, form={"csrf_token": csrf}, origin="null", site="same-origin")
    assert r.status_code == 303 and run(w.phones.verify(token)) is None


def test_5_signing_one_phone_out_leaves_the_others_signed_in(w):
    one, cookie_one, csrf_one = signed_in(w)
    two, _ = sign_in(w, device="198.51.100.8")
    send(w, "POST", "/signout", cookie=cookie_one, form={"csrf_token": csrf_one})
    assert run(w.phones.verify(one)) is None and run(w.phones.verify(two)) is not None


# ---------------------------------------------------------------- headers on everything it answers
def test_every_answer_carries_the_policy_the_frame_ban_no_store_and_the_referrer_rule(w):
    answers = []
    pg = open_page(w)
    answers.append(pg.response)
    answers.append(forged_start(w, pg, "Origin of another address"))
    started = post_start(w, pg)
    answers.append(started)
    pg.moved_to(w, started)
    answers.append(post_code(w, pg, WRONG))
    done = post_code(w, pg, w.code())
    answers.append(done)
    _, token, _ = cookie_named(done, COOKIE)
    cookie = f"{COOKIE}={token}"
    answers.append(send(w, "GET", "/signin", cookie=cookie))
    answers.append(send(w, "POST", "/signout", cookie=cookie, form={}))
    answers.append(send(w, "POST", "/signout", cookie=cookie, form={"csrf_token": w.phones.csrf_for(token)}))
    assert [a.status_code for a in answers] == [200, 403, 200, 200, 303, 303, 403, 303]
    for answer in answers:
        headers_ok(answer)
        assert "<script" not in answer.text.lower()


# ---------------------------------------------------------------- 6 nothing secret in a log or under the folder
def test_6_no_code_token_or_csrf_value_reaches_a_log_record_or_a_file(w):
    logs = DebugLogs().start()
    try:
        pg = open_page(w)
        started = post_start(w, pg)
        pg.moved_to(w, started)
        code = w.code()
        post_code(w, pg, WRONG)
        done = post_code(w, pg, code)
        _, token, _ = cookie_named(done, COOKIE)
        cookie = f"{COOKIE}={token}"
        csrf = w.phones.csrf_for(token)
        send(w, "GET", "/signin", cookie=cookie)
        send(w, "POST", "/signout", cookie=cookie, form={"csrf_token": "DO-NOT-LEAK-bad"})
        send(w, "POST", "/signout", cookie=cookie, form={"csrf_token": csrf})
    finally:
        logs.stop()
    pair_value = pg.cookie.split("=", 1)[1]
    secrets_ = {
        "the phone token": token,
        "its body": token[len(SESSION_PREFIX) :],
        "the code": code,
        "the code without its dash": code.replace("-", ""),
        "the csrf value": csrf,
        "the pair cookie": pair_value,
        "a typed guess": WRONG,
        "a refused value": "DO-NOT-LEAK-bad",
    }
    text = logs.text()
    for what, value in secrets_.items():
        assert value not in text, f"{what} reached a log record"
    blobs = every_file_bytes(w.state_dir) + [str(p.relative_to(w.state_dir)).encode() for p in w.state_dir.rglob("*")]
    for blob in blobs:
        for what, value in secrets_.items():
            assert value.encode() not in blob, f"{what} is under the sign-in folder"
    assert logs.records is not None
