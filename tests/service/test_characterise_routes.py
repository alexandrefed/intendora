"""Brief 6, tester first: `intendora.signin.phone_page.routes(phones)` (complexity 31 before the split), characterised at its entry point.

`routes(phones)` returns the routes of the page where a phone signs in and out (`/signin`, `/signout`) and the keeper's two phone routes (`/api/phones`, `/api/phones/sign-out`). It is served in a
bare Starlette app over a TestClient, as the phone's own tests serve it (`base_url` an https address, the peer this machine, the phone's address in `X-Forwarded-For`, redirects not followed), over a
real `PhoneSessions` on a folder of its own and a clock the case moves. Each case makes the requests that set it up, and then makes ONE request; the answer is that response (its status, the headers the
page sets, its cookies read as name, kind of value and attributes, its body with every secret made at run time replaced by `<token>`, `<code>` or `<phoneN>`), what the terminal was told, and how many
phones are signed in after it. It is compared with the answer RECORDED from the code before the split (`EXPECTED`, written by `characterise_record.py`, never typed). Every refusal sits beside a success of the
same route, so a page that refuses everything, or lets everything through, fails. The split may not change one answer. (The hosted sign-in golden is a different file and is not touched.)
"""

import asyncio
import html
import json
import re

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient
from support_signin import Clock, input_value

import intendora.signin.phone_page as phone_page
from intendora.signin import OwnSignin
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
ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
)
CODE = re.compile(r"[A-HJKMNP-TV-Z2-9]{4}-[A-HJKMNP-TV-Z2-9]{4}")
TOKEN = re.compile(r"[A-Za-z0-9_-]{32,}")
SHOWN = re.compile(r"^Sign-in code for .*: ([A-HJKMNP-TV-Z2-9]{4}-[A-HJKMNP-TV-Z2-9]{4}) ")
SET_HEADERS = (
    "location",
    "retry-after",
    "clear-site-data",
    "content-security-policy",
    "x-frame-options",
    "cache-control",
    "referrer-policy",
    "content-type",
)
UNREACHED = {}  # rule -> why no case can reach it (this function names no rule: its refusals are statuses)


def run(coro):
    return asyncio.run(coro)


class World:
    """The page served over a real `PhoneSessions`, and the terminal it prints on."""

    def __init__(self, tmp_path, base=HTTPS, peer=PEER):
        self.base, self.secure = base, base.startswith("https://")
        self.clock, self.lines = Clock(), []
        self.settings = OwnSignin(
            base_url=base, state_dir=tmp_path / "signin", show=self.lines.append, clock=self.clock
        )
        self.phones = PhoneSessions(self.settings)
        self.client = TestClient(
            Starlette(routes=phone_page.routes(self.phones)), base_url=base, client=peer, follow_redirects=False
        )
        self.pair_name = PAIR_COOKIE if self.secure else PLAIN_PAIR_COOKIE
        self.phone_name = COOKIE if self.secure else PLAIN_COOKIE
        self.secrets = {}

    def code(self):
        return [m.group(1) for line in self.lines if (m := SHOWN.match(line))][-1]


def send(
    w,
    method,
    path,
    cookie=None,
    headers=None,
    form=None,
    json_body=None,
    raw=None,
    origin="same",
    site=None,
    agent=IPHONE,
    device=DEVICE,
):
    """One request with exactly the headers asked. `origin="same"` sends this address, `"absent"` none, anything else as given; `site` is `Sec-Fetch-Site`."""
    w.client.cookies.clear()
    h = {
        "User-Agent": agent,
        **({"X-Forwarded-For": device} if device else {}),
        **({"Cookie": cookie} if cookie else {}),
    }
    if method == "POST" and origin != "absent":
        h["Origin"] = w.base if origin == "same" else origin
    if site is not None:
        h["Sec-Fetch-Site"] = site
    h.update(headers or {})
    if method == "GET":
        return w.client.get(path, headers=h)
    if json_body is not None:
        return w.client.post(path, json=json_body, headers=h)
    if raw is not None:
        return w.client.post(path, content=raw, headers={**h, "Content-Type": "application/json"})
    return w.client.post(path, data=form or {}, headers=h)


def cookies_of(response):
    out = {}
    for raw in response.headers.get_list("set-cookie"):
        parts = [p.strip() for p in raw.split(";")]
        name, _, value = parts[0].partition("=")
        out[name] = (value.strip('"'), {p.lower() for p in parts[1:] if p})
    return out


class Page:
    def __init__(self, w, response):
        self.csrf = input_value(response.text, "csrf_token") or ""
        name, (value, _) = next((n, v) for n, v in cookies_of(response).items() if n == w.pair_name)
        self.cookie = f"{name}={value}"


def open_page(w, **kw):
    return Page(w, send(w, "GET", "/signin", **kw))


def post_start(w, pg, **kw):
    return send(w, "POST", "/signin", cookie=pg.cookie, form={"csrf_token": pg.csrf, "action": "start"}, **kw)


def post_code(w, pg, code, **kw):
    return send(
        w, "POST", "/signin", cookie=pg.cookie, form={"csrf_token": pg.csrf, "action": "code", "code": code}, **kw
    )


def asked(w, device=DEVICE, agent=IPHONE):
    """The code form is open: returns the page (its token and cookie as the form holds them) and the code the terminal showed."""
    pg = open_page(w, device=device, agent=agent)
    r = post_start(w, pg, device=device, agent=agent)
    pg.csrf = input_value(r.text, "csrf_token") or pg.csrf
    for name, (value, _) in cookies_of(r).items():
        if name == w.pair_name and value:
            pg.cookie = f"{name}={value}"
    return pg, w.code()


def sign_in(w, device=DEVICE, agent=IPHONE):
    """The whole sign-in: the phone's session token and the `Cookie` header of the signed-in phone."""
    pg, code = asked(w, device, agent)
    done = post_code(w, pg, code, device=device, agent=agent)
    value = cookies_of(done)[w.phone_name][0]
    w.clock.advance(1)  # two phones signed in the same second would be listed in the order of their random ids
    return value, f"{w.phone_name}={value}"


# ---------------------------------------------------------------- the answer
def scrub(w, text):
    """A body or a line with every secret made at run time replaced; the same secret by the same name."""
    text = TOKEN.sub(
        lambda m: w.secrets.setdefault(m.group(0), f"<token{len(w.secrets) + 1}>"), text
    )  # first: a code-shaped run inside a token is part of the token
    return CODE.sub("<code>", text)


def body_of(w, response):
    if response.headers.get("content-type", "").startswith("application/json"):
        text = json.dumps(response.json(), sort_keys=True)
        seen = []
        for ident in re.findall(r'"id": "([0-9a-f]{8})"', text):
            if ident not in seen:
                seen.append(ident)
        for n, ident in enumerate(seen, 1):
            text = text.replace(ident, f"<phone{n}>")
        return json.loads(text)
    text = re.sub(r"<style>.*?</style>", "<style/>", response.text, flags=re.S)
    return scrub(w, html.unescape(text))


def snapshot(w, response):
    """The response as the case records it: status, the headers the page sets, its cookies (name, what the value is, attributes), its body."""
    cookies = {}
    for name, (value, attrs) in cookies_of(response).items():
        kind = "" if value == "" else "<session token>" if value.startswith(SESSION_PREFIX) else "<token>"
        cookies[name] = [
            kind,
            sorted("expires=<date>" if a.startswith("expires=") else a for a in attrs),
        ]  # the date is the real clock's
    return {
        "status": response.status_code,
        "headers": {h: response.headers[h] for h in SET_HEADERS if h in response.headers},
        "cookies": cookies,
        "body": body_of(w, response),
        "terminal": [scrub(w, line) for line in w.lines],
        "phones_signed_in": len(run(w.phones.listing())),
    }


CASES = {}


def case(fn):
    CASES[fn.__name__] = fn
    return fn


def last(w, response):
    return snapshot(w, response)


# ---------------------------------------------------------------- GET /signin
@case
def the_page_opens_for_a_phone_with_no_session(w):
    return last(w, send(w, "GET", "/signin"))


@case
def the_page_opens_on_plain_http_with_the_plain_cookie_names(tmp_path):
    w = World(tmp_path, base=HTTP)
    return last(w, send(w, "GET", "/signin"))


@case
def the_page_sends_a_phone_with_a_session_to_the_grid(w):
    _, cookie = sign_in(w)
    return last(w, send(w, "GET", "/signin", cookie=cookie))


@case
def the_page_opens_for_a_cookie_the_store_does_not_know(w):
    return last(
        w, send(w, "GET", "/signin", cookie=f"{w.phone_name}={SESSION_PREFIX}never-minted-by-anyone-0123456789abcdef")
    )


@case
def the_page_opens_for_a_cookie_that_is_not_a_session(w):
    return last(w, send(w, "GET", "/signin", cookie=f"{w.phone_name}=not-a-session"))


# ---------------------------------------------------------------- POST /signin, the forgery rule
@case
def refused_a_post_with_no_pair_cookie(w):
    pg = open_page(w)
    return last(w, send(w, "POST", "/signin", form={"csrf_token": pg.csrf, "action": "start"}))


@case
def refused_a_post_with_no_token(w):
    pg = open_page(w)
    return last(w, send(w, "POST", "/signin", cookie=pg.cookie, form={"action": "start"}))


@case
def refused_a_post_whose_token_is_not_the_cookie(w):
    pg = open_page(w)
    return last(
        w,
        send(
            w, "POST", "/signin", cookie=pg.cookie, form={"csrf_token": "another-token-" + "x" * 30, "action": "start"}
        ),
    )


@case
def refused_a_post_from_another_origin(w):
    pg = open_page(w)
    return last(w, post_start(w, pg, origin="https://evil.example.net"))


@case
def refused_a_post_with_a_null_origin(w):
    pg = open_page(w)
    return last(w, post_start(w, pg, origin="null"))


@case
def refused_a_post_with_a_cross_site_fetch_mark(w):
    pg = open_page(w)
    return last(w, post_start(w, pg, site="cross-site"))


@case
def allowed_a_post_with_a_null_origin_that_is_the_same_origin_fetch(w):
    pg = open_page(w)
    return last(w, post_start(w, pg, origin="null", site="same-origin"))


@case
def allowed_a_post_with_no_origin_at_all(w):
    pg = open_page(w)
    return last(w, post_start(w, pg, origin="absent"))


# ---------------------------------------------------------------- POST /signin, asking for a code
@case
def asking_for_a_code_shows_the_code_form_and_prints_two_lines(w):
    pg = open_page(w)
    return last(w, post_start(w, pg))


@case
def asking_from_a_phone_the_tunnel_names_by_its_forwarded_address(w):
    pg = open_page(w, device="198.51.100.8", agent=ANDROID)
    return last(w, post_start(w, pg, device="198.51.100.8", agent=ANDROID))


@case
def asking_with_no_forwarded_address_on_this_machine(w):
    pg = open_page(w, device=None)
    return last(w, post_start(w, pg, device=None))


@case
def asking_from_a_peer_that_is_not_this_machine(tmp_path):
    w = World(tmp_path, peer=("198.51.100.20", 50000))
    pg = open_page(w, device=None)
    return last(w, post_start(w, pg, device=None))


@case
def asking_with_no_action_is_asking(w):
    pg = open_page(w)
    return last(w, send(w, "POST", "/signin", cookie=pg.cookie, form={"csrf_token": pg.csrf}))


@case
def refused_the_fourth_ask_from_one_phone_in_an_hour(w):
    for _ in range(3):
        post_start(w, open_page(w))
    return last(w, post_start(w, open_page(w)))


@case
def allowed_the_third_ask_from_one_phone_in_an_hour(w):
    for _ in range(2):
        post_start(w, open_page(w))
    return last(w, post_start(w, open_page(w)))


@case
def refused_too_many_pending_sign_ins(w):
    for n in range(MAX_PENDING):
        post_start(w, open_page(w, device=f"203.0.113.{n}"), device=f"203.0.113.{n}")
    return last(w, post_start(w, open_page(w, device="203.0.113.99"), device="203.0.113.99"))


@case
def asking_with_ten_phones_signed_in_still_shows_the_code_form(w):
    for n in range(MAX_PHONES):
        sign_in(w, device=f"203.0.113.{n}")
    return last(w, post_start(w, open_page(w, device="203.0.113.99"), device="203.0.113.99"))


# ---------------------------------------------------------------- POST /signin, typing the code
@case
def the_right_code_signs_the_phone_in(w):
    pg, code = asked(w)
    return last(w, post_code(w, pg, code))


@case
def the_right_code_signs_the_phone_in_on_plain_http(tmp_path):
    w = World(tmp_path, base=HTTP)
    pg, code = asked(w)
    return last(w, post_code(w, pg, code))


@case
def refused_a_wrong_code_says_how_many_tries_are_left(w):
    pg, _ = asked(w)
    return last(w, post_code(w, pg, "AAAA-AAAA"))


@case
def refused_a_second_wrong_code(w):
    pg, _ = asked(w)
    first = post_code(w, pg, "AAAA-AAAA")
    pg.csrf = input_value(first.text, "csrf_token") or pg.csrf
    return last(w, post_code(w, pg, "BBBB-BBBB"))


@case
def refused_a_blank_code(w):
    pg, _ = asked(w)
    return last(w, post_code(w, pg, ""))


@case
def refused_a_code_that_was_already_used(w):
    pg, code = asked(w)
    post_code(w, pg, code)
    return last(w, post_code(w, pg, code))


@case
def refused_a_code_with_no_code_asked_for(w):
    pg = open_page(w)
    return last(w, post_code(w, pg, "AAAA-AAAA"))


@case
def refused_a_code_after_the_ten_minutes(w):
    pg, code = asked(w)
    w.clock.advance(11 * 60)
    return last(w, post_code(w, pg, code))


@case
def refused_the_right_code_with_ten_phones_signed_in(w):
    pg, code = asked(w, device="203.0.113.99")
    for n in range(MAX_PHONES):
        sign_in(w, device=f"203.0.113.{n}")
    return last(w, post_code(w, pg, code, device="203.0.113.99"))


@case
def refused_a_code_after_too_many_wrong_ones(w):
    pg, code = asked(w)
    for _ in range(6):
        post_code(w, pg, "AAAA-AAAA")
    return last(w, post_code(w, pg, code))


# ---------------------------------------------------------------- POST /signout
@case
def signed_out_with_the_form_token(w):
    token, cookie = sign_in(w)
    return last(w, send(w, "POST", "/signout", cookie=cookie, form={"csrf_token": w.phones.csrf_for(token)}))


@case
def signed_out_with_the_csrf_header(w):
    token, cookie = sign_in(w)
    return last(w, send(w, "POST", "/signout", cookie=cookie, headers={"Intendora-CSRF": w.phones.csrf_for(token)}))


@case
def refused_signing_out_with_no_token(w):
    _, cookie = sign_in(w)
    return last(w, send(w, "POST", "/signout", cookie=cookie))


@case
def refused_signing_out_with_a_wrong_token(w):
    _, cookie = sign_in(w)
    return last(w, send(w, "POST", "/signout", cookie=cookie, form={"csrf_token": "a-wrong-token-" + "x" * 30}))


@case
def refused_signing_out_from_another_origin(w):
    token, cookie = sign_in(w)
    return last(
        w,
        send(
            w,
            "POST",
            "/signout",
            cookie=cookie,
            form={"csrf_token": w.phones.csrf_for(token)},
            origin="https://evil.example.net",
        ),
    )


@case
def signing_out_with_no_session_goes_to_the_sign_in_page(w):
    return last(w, send(w, "POST", "/signout"))


@case
def refused_signing_out_with_no_session_from_another_origin(w):
    return last(w, send(w, "POST", "/signout", origin="https://evil.example.net"))


# ---------------------------------------------------------------- the keeper's phone routes
@case
def the_keeper_lists_no_phones(w):
    return last(w, send(w, "GET", "/api/phones"))


@case
def the_keeper_lists_the_phones_signed_in(w):
    sign_in(w)
    sign_in(w, device="198.51.100.8", agent=ANDROID)
    return last(w, send(w, "GET", "/api/phones"))


def one_phone(w):
    sign_in(w)
    return run(w.phones.listing())[0]["id"]


@case
def the_keeper_signs_one_phone_out(w):
    ident = one_phone(w)
    return last(w, send(w, "POST", "/api/phones/sign-out", json_body={"id": ident}))


@case
def the_keeper_signs_every_phone_out(w):
    sign_in(w)
    sign_in(w, device="198.51.100.8", agent=ANDROID)
    return last(w, send(w, "POST", "/api/phones/sign-out", json_body={"all": True}))


@case
def the_keeper_signs_every_phone_out_when_there_are_none(w):
    return last(w, send(w, "POST", "/api/phones/sign-out", json_body={"all": True}))


@case
def refused_signing_out_a_phone_that_is_not_signed_in(w):
    one_phone(w)
    return last(w, send(w, "POST", "/api/phones/sign-out", json_body={"id": "deadbeef"}))


@case
def refused_signing_out_with_no_name_and_no_all(w):
    one_phone(w)
    return last(w, send(w, "POST", "/api/phones/sign-out", json_body={}))


@case
def refused_signing_out_with_a_blank_id(w):
    one_phone(w)
    return last(w, send(w, "POST", "/api/phones/sign-out", json_body={"id": ""}))


@case
def refused_signing_out_with_an_id_that_is_not_text(w):
    one_phone(w)
    return last(w, send(w, "POST", "/api/phones/sign-out", json_body={"id": 7}))


@case
def refused_signing_out_with_all_that_is_not_true(w):
    one_phone(w)
    return last(w, send(w, "POST", "/api/phones/sign-out", json_body={"all": "yes"}))


@case
def refused_a_body_that_is_a_list(w):
    one_phone(w)
    return last(w, send(w, "POST", "/api/phones/sign-out", json_body=["deadbeef"]))


@case
def refused_a_body_that_is_not_json(w):
    one_phone(w)
    return last(w, send(w, "POST", "/api/phones/sign-out", raw="{not json"))


# ---------------------------------------------------------------- what the module does not answer
@case
def nothing_answers_get_on_signout(w):
    return last(w, send(w, "GET", "/signout"))


@case
def nothing_answers_post_on_consent(w):
    return last(w, send(w, "POST", "/consent"))


def run_case(name, tmp_path):
    fn = CASES[name]
    arg = tmp_path if "tmp_path" in fn.__code__.co_varnames[:1] else World(tmp_path)
    return fn(arg)


def record_all():
    import pathlib
    import tempfile

    out = {}
    for name in CASES:
        with tempfile.TemporaryDirectory() as d:
            out[name] = run_case(name, pathlib.Path(d))
    return out


def rules_of_the_function():
    return set()  # `routes` answers with statuses, not with refusal rules


# BEGIN RECORDED
EXPECTED = {
    "the_page_opens_for_a_phone_with_no_session": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; "
            "base-uri 'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this '
        "phone</h1><p>Intendora runs on your computer. To open it here, ask it for a "
        "one-time code; the code shows on your Intendora page on that computer, or in its terminal.</p><form "
        'method="post" action="/signin"><input type="hidden" name="csrf_token" '
        'value="<token1>"><input type="hidden" name="action" value="start"><div '
        'class="keys"><button class="go" type="submit">Show a code on my '
        "computer</button></div></form></main></body></html>",
        "terminal": [],
        "phones_signed_in": 0,
    },
    "the_page_opens_on_plain_http_with_the_plain_cookie_names": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {"intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict"]]},
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta '
        'name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        "Intendora</title><style/></head><body><main><div "
        'class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora '
        "on this phone</h1><p>Intendora runs on your computer. To open it "
        "here, ask it for a one-time code; the code shows on your Intendora page on that computer, or in its terminal."
        '</p><form method="post" '
        'action="/signin"><input type="hidden" name="csrf_token" '
        'value="<token1>"><input type="hidden" name="action" '
        'value="start"><div class="keys"><button class="go" '
        'type="submit">Show a code on my '
        "computer</button></div></form></main></body></html>",
        "terminal": [],
        "phones_signed_in": 0,
    },
    "the_page_sends_a_phone_with_a_session_to_the_grid": {
        "status": 303,
        "headers": {
            "location": "/",
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
        },
        "cookies": {},
        "body": "",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 1,
    },
    "the_page_opens_for_a_cookie_the_store_does_not_know": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta '
        'name="viewport" content="width=device-width,initial-scale=1"><title>Sign '
        "in to Intendora</title><style/></head><body><main><div "
        'class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on '
        "this phone</h1><p>Intendora runs on your computer. To open it here, ask "
        "it for a one-time code; the code shows on your Intendora page on that computer, or in its terminal."
        '</p><form method="post" action="/signin"><input type="hidden" '
        'name="csrf_token" value="<token1>"><input type="hidden" name="action" '
        'value="start"><div class="keys"><button class="go" type="submit">Show a '
        "code on my computer</button></div></form></main></body></html>",
        "terminal": [],
        "phones_signed_in": 0,
    },
    "the_page_opens_for_a_cookie_that_is_not_a_session": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta '
        'name="viewport" content="width=device-width,initial-scale=1"><title>Sign '
        'in to Intendora</title><style/></head><body><main><div class="brand"><span '
        'class="mark" aria-hidden="true"></span>Intendora</div><h1>Sign in to '
        "Intendora on this phone</h1><p>Intendora runs on your computer. To open it "
        "here, ask it for a one-time code; the code shows on your Intendora page on that computer, or in its terminal."
        '</p><form method="post" action="/signin"><input '
        'type="hidden" name="csrf_token" value="<token1>"><input type="hidden" '
        'name="action" value="start"><div class="keys"><button class="go" '
        'type="submit">Show a code on my '
        "computer</button></div></form></main></body></html>",
        "terminal": [],
        "phones_signed_in": 0,
    },
    "refused_a_post_with_no_pair_cookie": {
        "status": 403,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri "
            "'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {},
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this '
        "phone</h1><p>This request did not come from the sign-in page. Open the sign-in again from "
        "your AI app.</p></main></body></html>",
        "terminal": [],
        "phones_signed_in": 0,
    },
    "refused_a_post_with_no_token": {
        "status": 403,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {},
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this phone</h1><p>This '
        "request did not come from the sign-in page. Open the sign-in again from your AI "
        "app.</p></main></body></html>",
        "terminal": [],
        "phones_signed_in": 0,
    },
    "refused_a_post_whose_token_is_not_the_cookie": {
        "status": 403,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; "
            "base-uri 'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {},
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta '
        'name="viewport" content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span '
        'class="mark" aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora '
        "on this phone</h1><p>This request did not come from the sign-in page. Open the "
        "sign-in again from your AI app.</p></main></body></html>",
        "terminal": [],
        "phones_signed_in": 0,
    },
    "refused_a_post_from_another_origin": {
        "status": 403,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri "
            "'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {},
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this '
        "phone</h1><p>This request did not come from the sign-in page. Open the sign-in again from "
        "your AI app.</p></main></body></html>",
        "terminal": [],
        "phones_signed_in": 0,
    },
    "refused_a_post_with_a_null_origin": {
        "status": 403,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri "
            "'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {},
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this '
        "phone</h1><p>This request did not come from the sign-in page. Open the sign-in again from "
        "your AI app.</p></main></body></html>",
        "terminal": [],
        "phones_signed_in": 0,
    },
    "refused_a_post_with_a_cross_site_fetch_mark": {
        "status": 403,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; "
            "base-uri 'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {},
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span '
        'class="mark" aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora '
        "on this phone</h1><p>This request did not come from the sign-in page. Open the "
        "sign-in again from your AI app.</p></main></body></html>",
        "terminal": [],
        "phones_signed_in": 0,
    },
    "allowed_a_post_with_a_null_origin_that_is_the_same_origin_fetch": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri "
            "'none'; frame-ancestors "
            "'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta '
        'charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in '
        "to Intendora</title><style/></head><body><main><div "
        'class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to '
        'Intendora on this phone</h1><form method="post" '
        'action="/signin"><input type="hidden" name="csrf_token" '
        'value="<token1>"><input type="hidden" name="action" '
        'value="code"><label for="code">One-time code</label><input '
        'id="code" name="code" class="pit" type="text" '
        'autocomplete="one-time-code" autocapitalize="characters" '
        'spellcheck="false" enterkeyhint="go" maxlength="12" '
        'autofocus><div class="keys"><button class="go" '
        'type="submit">Sign in</button></div></form><p '
        'class="small">The code works once, for 10 minutes. You sign '
        "in once on this phone.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 0,
    },
    "allowed_a_post_with_no_origin_at_all": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri "
            "'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this '
        'phone</h1><form method="post" action="/signin"><input type="hidden" name="csrf_token" '
        'value="<token1>"><input type="hidden" name="action" value="code"><label '
        'for="code">One-time code</label><input id="code" name="code" class="pit" type="text" '
        'autocomplete="one-time-code" autocapitalize="characters" spellcheck="false" '
        'enterkeyhint="go" maxlength="12" autofocus><div class="keys"><button class="go" '
        'type="submit">Sign in</button></div></form><p class="small">The code works once, for 10 '
        "minutes. You sign in once on this phone.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 0,
    },
    "asking_for_a_code_shows_the_code_form_and_prints_two_lines": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta '
        'name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        "Intendora</title><style/></head><body><main><div "
        'class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora '
        'on this phone</h1><form method="post" action="/signin"><input '
        'type="hidden" name="csrf_token" value="<token1>"><input '
        'type="hidden" name="action" value="code"><label '
        'for="code">One-time code</label><input id="code" name="code" '
        'class="pit" type="text" autocomplete="one-time-code" '
        'autocapitalize="characters" spellcheck="false" enterkeyhint="go" '
        'maxlength="12" autofocus><div class="keys"><button class="go" '
        'type="submit">Sign in</button></div></form><p class="small">The '
        "code works once, for 10 minutes. You sign in once on this "
        "phone.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 0,
    },
    "asking_from_a_phone_the_tunnel_names_by_its_forwarded_address": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri "
            "'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta '
        'charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        "Intendora</title><style/></head><body><main><div "
        'class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to '
        'Intendora on this phone</h1><form method="post" '
        'action="/signin"><input type="hidden" name="csrf_token" '
        'value="<token1>"><input type="hidden" name="action" '
        'value="code"><label for="code">One-time code</label><input '
        'id="code" name="code" class="pit" type="text" '
        'autocomplete="one-time-code" autocapitalize="characters" '
        'spellcheck="false" enterkeyhint="go" maxlength="12" '
        'autofocus><div class="keys"><button class="go" '
        'type="submit">Sign in</button></div></form><p '
        'class="small">The code works once, for 10 minutes. You sign in '
        "once on this phone.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (Android, Chrome, from 198.51.100.8): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 0,
    },
    "asking_with_no_forwarded_address_on_this_machine": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta '
        'name="viewport" content="width=device-width,initial-scale=1"><title>Sign in '
        'to Intendora</title><style/></head><body><main><div class="brand"><span '
        'class="mark" aria-hidden="true"></span>Intendora</div><h1>Sign in to '
        'Intendora on this phone</h1><form method="post" action="/signin"><input '
        'type="hidden" name="csrf_token" value="<token1>"><input type="hidden" '
        'name="action" value="code"><label for="code">One-time code</label><input '
        'id="code" name="code" class="pit" type="text" autocomplete="one-time-code" '
        'autocapitalize="characters" spellcheck="false" enterkeyhint="go" '
        'maxlength="12" autofocus><div class="keys"><button class="go" '
        'type="submit">Sign in</button></div></form><p class="small">The code works '
        "once, for 10 minutes. You sign in once on this "
        "phone.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 0,
    },
    "asking_from_a_peer_that_is_not_this_machine": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; "
            "base-uri 'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span '
        'class="mark" aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora '
        'on this phone</h1><form method="post" action="/signin"><input type="hidden" '
        'name="csrf_token" value="<token1>"><input type="hidden" name="action" '
        'value="code"><label for="code">One-time code</label><input id="code" name="code" '
        'class="pit" type="text" autocomplete="one-time-code" autocapitalize="characters" '
        'spellcheck="false" enterkeyhint="go" maxlength="12" autofocus><div '
        'class="keys"><button class="go" type="submit">Sign in</button></div></form><p '
        'class="small">The code works once, for 10 minutes. You sign in once on this '
        "phone.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 198.51.100.20): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 0,
    },
    "asking_with_no_action_is_asking": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri "
            "'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this phone</h1><form '
        'method="post" action="/signin"><input type="hidden" name="csrf_token" '
        'value="<token1>"><input type="hidden" name="action" value="code"><label for="code">One-time '
        'code</label><input id="code" name="code" class="pit" type="text" '
        'autocomplete="one-time-code" autocapitalize="characters" spellcheck="false" '
        'enterkeyhint="go" maxlength="12" autofocus><div class="keys"><button class="go" '
        'type="submit">Sign in</button></div></form><p class="small">The code works once, for 10 '
        "minutes. You sign in once on this phone.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 0,
    },
    "refused_the_fourth_ask_from_one_phone_in_an_hour": {
        "status": 429,
        "headers": {
            "retry-after": "3600",
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {},
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta '
        'name="viewport" content="width=device-width,initial-scale=1"><title>Sign in '
        'to Intendora</title><style/></head><body><main><div class="brand"><span '
        'class="mark" aria-hidden="true"></span>Intendora</div><h1>Sign in to '
        "Intendora on this phone</h1><p>Too many sign-in attempts. Try again in 60 "
        "minutes.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 0,
    },
    "allowed_the_third_ask_from_one_phone_in_an_hour": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta '
        'name="viewport" content="width=device-width,initial-scale=1"><title>Sign in '
        'to Intendora</title><style/></head><body><main><div class="brand"><span '
        'class="mark" aria-hidden="true"></span>Intendora</div><h1>Sign in to '
        'Intendora on this phone</h1><form method="post" action="/signin"><input '
        'type="hidden" name="csrf_token" value="<token1>"><input type="hidden" '
        'name="action" value="code"><label for="code">One-time code</label><input '
        'id="code" name="code" class="pit" type="text" autocomplete="one-time-code" '
        'autocapitalize="characters" spellcheck="false" enterkeyhint="go" '
        'maxlength="12" autofocus><div class="keys"><button class="go" '
        'type="submit">Sign in</button></div></form><p class="small">The code works '
        "once, for 10 minutes. You sign in once on this "
        "phone.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 0,
    },
    "refused_too_many_pending_sign_ins": {
        "status": 429,
        "headers": {
            "retry-after": "1",
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri "
            "'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {},
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this phone</h1><p>Too '
        "many sign-in attempts. Try again in 1 minutes.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.0): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.1): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.2): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.3): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.4): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.5): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.6): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.8): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.9): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 0,
    },
    "asking_with_ten_phones_signed_in_still_shows_the_code_form": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta '
        'name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        "Intendora</title><style/></head><body><main><div "
        'class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora '
        'on this phone</h1><form method="post" action="/signin"><input '
        'type="hidden" name="csrf_token" value="<token1>"><input '
        'type="hidden" name="action" value="code"><label '
        'for="code">One-time code</label><input id="code" name="code" '
        'class="pit" type="text" autocomplete="one-time-code" '
        'autocapitalize="characters" spellcheck="false" enterkeyhint="go" '
        'maxlength="12" autofocus><div class="keys"><button class="go" '
        'type="submit">Sign in</button></div></form><p class="small">The '
        "code works once, for 10 minutes. You sign in once on this "
        "phone.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.0): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.1): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.2): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.3): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.4): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.5): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.6): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.8): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.9): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.99): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 10,
    },
    "the_right_code_signs_the_phone_in": {
        "status": 303,
        "headers": {
            "location": "/",
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri "
            "'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
        },
        "cookies": {
            "__Host-intendora-phone": [
                "<session token>",
                ["httponly", "max-age=7776000", "path=/", "samesite=lax", "secure"],
            ],
            "__Host-intendora-pair": [
                "",
                ["expires=<date>", "httponly", "max-age=0", "path=/", "samesite=strict", "secure"],
            ],
        },
        "body": "",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 1,
    },
    "the_right_code_signs_the_phone_in_on_plain_http": {
        "status": 303,
        "headers": {
            "location": "/",
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
        },
        "cookies": {
            "intendora-phone": ["<session token>", ["httponly", "max-age=7776000", "path=/", "samesite=lax"]],
            "intendora-pair": ["", ["expires=<date>", "httponly", "max-age=0", "path=/", "samesite=strict"]],
        },
        "body": "",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 1,
    },
    "refused_a_wrong_code_says_how_many_tries_are_left": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta '
        'name="viewport" content="width=device-width,initial-scale=1"><title>Sign '
        'in to Intendora</title><style/></head><body><main><div class="brand"><span '
        'class="mark" aria-hidden="true"></span>Intendora</div><h1>Sign in to '
        'Intendora on this phone</h1><p class="note">That code is not right. 4 '
        'tries left.</p><form method="post" action="/signin"><input type="hidden" '
        'name="csrf_token" value="<token1>"><input type="hidden" name="action" '
        'value="code"><label for="code">One-time code</label><input id="code" '
        'name="code" class="pit" type="text" autocomplete="one-time-code" '
        'autocapitalize="characters" spellcheck="false" enterkeyhint="go" '
        'maxlength="12" autofocus><div class="keys"><button class="go" '
        'type="submit">Sign in</button></div></form><p class="small">The code works '
        "once, for 10 minutes. You sign in once on this "
        "phone.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 0,
    },
    "refused_a_second_wrong_code": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this phone</h1><p '
        'class="note">That code is not right. 3 tries left.</p><form method="post" '
        'action="/signin"><input type="hidden" name="csrf_token" value="<token1>"><input type="hidden" '
        'name="action" value="code"><label for="code">One-time code</label><input id="code" name="code" '
        'class="pit" type="text" autocomplete="one-time-code" autocapitalize="characters" '
        'spellcheck="false" enterkeyhint="go" maxlength="12" autofocus><div class="keys"><button '
        'class="go" type="submit">Sign in</button></div></form><p class="small">The code works once, for '
        "10 minutes. You sign in once on this phone.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 0,
    },
    "refused_a_blank_code": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this phone</h1><p '
        'class="note">That code is not right. 4 tries left.</p><form method="post" action="/signin"><input '
        'type="hidden" name="csrf_token" value="<token1>"><input type="hidden" name="action" value="code"><label '
        'for="code">One-time code</label><input id="code" name="code" class="pit" type="text" '
        'autocomplete="one-time-code" autocapitalize="characters" spellcheck="false" enterkeyhint="go" '
        'maxlength="12" autofocus><div class="keys"><button class="go" type="submit">Sign '
        'in</button></div></form><p class="small">The code works once, for 10 minutes. You sign in once on this '
        "phone.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 0,
    },
    "refused_a_code_that_was_already_used": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri "
            "'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this phone</h1><p '
        'class="note">That code no longer works. Ask for a new one.</p><p>Intendora runs on your '
        "computer. To open it here, ask it for a one-time code; the code shows on your Intendora page on that computer, or in its terminal."
        '</p><form method="post" action="/signin"><input type="hidden" '
        'name="csrf_token" value="<token1>"><input type="hidden" name="action" '
        'value="start"><div class="keys"><button class="go" type="submit">Show a code on my '
        "computer</button></div></form></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 1,
    },
    "refused_a_code_with_no_code_asked_for": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri "
            "'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this phone</h1><p '
        'class="note">That code no longer works. Ask for a new one.</p><p>Intendora runs on '
        "your computer. To open it here, ask it for a one-time code; the code shows on your Intendora page on that computer, or in its terminal."
        '</p><form method="post" action="/signin"><input '
        'type="hidden" name="csrf_token" value="<token1>"><input type="hidden" name="action" '
        'value="start"><div class="keys"><button class="go" type="submit">Show a code on my '
        "computer</button></div></form></main></body></html>",
        "terminal": [],
        "phones_signed_in": 0,
    },
    "refused_a_code_after_the_ten_minutes": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri "
            "'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this phone</h1><p '
        'class="note">That code no longer works. Ask for a new one.</p><p>Intendora runs on your '
        "computer. To open it here, ask it for a one-time code; the code shows on your Intendora page on that computer, or in its terminal."
        '</p><form method="post" action="/signin"><input type="hidden" '
        'name="csrf_token" value="<token1>"><input type="hidden" name="action" '
        'value="start"><div class="keys"><button class="go" type="submit">Show a code on my '
        "computer</button></div></form></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
        ],
        "phones_signed_in": 0,
    },
    "refused_the_right_code_with_ten_phones_signed_in": {
        "status": 409,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta '
        'name="viewport" content="width=device-width,initial-scale=1"><title>Sign in '
        'to Intendora</title><style/></head><body><main><div class="brand"><span '
        'class="mark" aria-hidden="true"></span>Intendora</div><h1>Sign in to '
        'Intendora on this phone</h1><p class="note">Ten phones are signed in '
        "already. On your computer, run `intendora phones` to sign one "
        "out.</p><p>Intendora runs on your computer. To open it here, ask it for a "
        "one-time code; the code shows on your Intendora page on that computer, or in its terminal."
        '</p><form method="post" action="/signin"><input type="hidden" '
        'name="csrf_token" value="<token1>"><input type="hidden" name="action" '
        'value="start"><div class="keys"><button class="go" type="submit">Show a '
        "code on my computer</button></div></form></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.99): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.0): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.1): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.2): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.3): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.4): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.5): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.6): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.8): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.9): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 10,
    },
    "refused_a_code_after_too_many_wrong_ones": {
        "status": 200,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; "
            "base-uri 'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {
            "__Host-intendora-pair": ["<token>", ["httponly", "max-age=600", "path=/", "samesite=strict", "secure"]]
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this '
        'phone</h1><p class="note">That code no longer works. Ask for a new '
        "one.</p><p>Intendora runs on your computer. To open it here, ask it for a one-time "
        'code; the code shows on your Intendora page on that computer, or in its terminal.</p><form method="post" '
        'action="/signin"><input type="hidden" name="csrf_token" value="<token1>"><input '
        'type="hidden" name="action" value="start"><div class="keys"><button class="go" '
        'type="submit">Show a code on my computer</button></div></form></main></body></html>',
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "The sign-in code for a phone (iPhone, Safari, from 203.0.113.7) was tried "
            "wrong 5 times and no longer works.",
        ],
        "phones_signed_in": 0,
    },
    "signed_out_with_the_form_token": {
        "status": 303,
        "headers": {
            "location": "/signin",
            "clear-site-data": '"cache", "storage"',
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri "
            "'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
        },
        "cookies": {
            "__Host-intendora-phone": [
                "",
                ["expires=<date>", "httponly", "max-age=0", "path=/", "samesite=lax", "secure"],
            ]
        },
        "body": "",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 0,
    },
    "signed_out_with_the_csrf_header": {
        "status": 303,
        "headers": {
            "location": "/signin",
            "clear-site-data": '"cache", "storage"',
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri "
            "'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
        },
        "cookies": {
            "__Host-intendora-phone": [
                "",
                ["expires=<date>", "httponly", "max-age=0", "path=/", "samesite=lax", "secure"],
            ]
        },
        "body": "",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 0,
    },
    "refused_signing_out_with_no_token": {
        "status": 403,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri "
            "'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {},
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this '
        "phone</h1><p>This request did not come from the sign-in page. Open the sign-in again from "
        "your AI app.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 1,
    },
    "refused_signing_out_with_a_wrong_token": {
        "status": 403,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; "
            "base-uri 'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {},
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this '
        "phone</h1><p>This request did not come from the sign-in page. Open the sign-in again "
        "from your AI app.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 1,
    },
    "refused_signing_out_from_another_origin": {
        "status": 403,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; "
            "base-uri 'none'; frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {},
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span class="mark" '
        'aria-hidden="true"></span>Intendora</div><h1>Sign in to Intendora on this '
        "phone</h1><p>This request did not come from the sign-in page. Open the sign-in again "
        "from your AI app.</p></main></body></html>",
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 1,
    },
    "signing_out_with_no_session_goes_to_the_sign_in_page": {
        "status": 303,
        "headers": {
            "location": "/signin",
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
        },
        "cookies": {},
        "body": "",
        "terminal": [],
        "phones_signed_in": 0,
    },
    "refused_signing_out_with_no_session_from_another_origin": {
        "status": 403,
        "headers": {
            "content-security-policy": "default-src 'none'; style-src "
            "'unsafe-inline'; base-uri 'none'; "
            "frame-ancestors 'none'",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
            "referrer-policy": "same-origin",
            "content-type": "text/html; charset=utf-8",
        },
        "cookies": {},
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta '
        'name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Sign in to '
        'Intendora</title><style/></head><body><main><div class="brand"><span '
        'class="mark" aria-hidden="true"></span>Intendora</div><h1>Sign in to '
        "Intendora on this phone</h1><p>This request did not come from the "
        "sign-in page. Open the sign-in again from your AI "
        "app.</p></main></body></html>",
        "terminal": [],
        "phones_signed_in": 0,
    },
    "the_keeper_lists_no_phones": {
        "status": 200,
        "headers": {"content-type": "application/json"},
        "cookies": {},
        "body": {"ok": True, "phones": []},
        "terminal": [],
        "phones_signed_in": 0,
    },
    "the_keeper_lists_the_phones_signed_in": {
        "status": 200,
        "headers": {"content-type": "application/json"},
        "cookies": {},
        "body": {
            "ok": True,
            "phones": [
                {
                    "id": "<phone1>",
                    "label": "a phone (iPhone, Safari, from 203.0.113.7)",
                    "last_used_at": "2027-01-15T08:00:00+00:00",
                    "signed_in_at": "2027-01-15T08:00:00+00:00",
                },
                {
                    "id": "<phone2>",
                    "label": "a phone (Android, Chrome, from 198.51.100.8)",
                    "last_used_at": "2027-01-15T08:00:01+00:00",
                    "signed_in_at": "2027-01-15T08:00:01+00:00",
                },
            ],
        },
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (Android, Chrome, from 198.51.100.8): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (Android, Chrome). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 2,
    },
    "the_keeper_signs_one_phone_out": {
        "status": 200,
        "headers": {"content-type": "application/json"},
        "cookies": {},
        "body": {"ok": True, "signed_out": 1},
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 0,
    },
    "the_keeper_signs_every_phone_out": {
        "status": 200,
        "headers": {"content-type": "application/json"},
        "cookies": {},
        "body": {"ok": True, "signed_out": 2},
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
            "Sign-in code for a phone (Android, Chrome, from 198.51.100.8): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (Android, Chrome). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 0,
    },
    "the_keeper_signs_every_phone_out_when_there_are_none": {
        "status": 200,
        "headers": {"content-type": "application/json"},
        "cookies": {},
        "body": {"ok": True, "signed_out": 0},
        "terminal": [],
        "phones_signed_in": 0,
    },
    "refused_signing_out_a_phone_that_is_not_signed_in": {
        "status": 404,
        "headers": {"content-type": "application/json"},
        "cookies": {},
        "body": {
            "error": {
                "code": "not_found",
                "field": "id",
                "fix": "",
                "message": "No phone 'deadbeef' is signed in.",
                "nothing_written": True,
                "rule": "no_such_phone",
            },
            "ok": False,
        },
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 1,
    },
    "refused_signing_out_with_no_name_and_no_all": {
        "status": 422,
        "headers": {"content-type": "application/json"},
        "cookies": {},
        "body": {
            "error": {
                "code": "invalid",
                "field": "id",
                "fix": "",
                "message": "Name a phone with 'id', or sign every phone out with 'all'.",
                "nothing_written": True,
                "rule": "name_a_phone_or_all",
            },
            "ok": False,
        },
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 1,
    },
    "refused_signing_out_with_a_blank_id": {
        "status": 422,
        "headers": {"content-type": "application/json"},
        "cookies": {},
        "body": {
            "error": {
                "code": "invalid",
                "field": "id",
                "fix": "",
                "message": "Name a phone with 'id', or sign every phone out with 'all'.",
                "nothing_written": True,
                "rule": "name_a_phone_or_all",
            },
            "ok": False,
        },
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 1,
    },
    "refused_signing_out_with_an_id_that_is_not_text": {
        "status": 422,
        "headers": {"content-type": "application/json"},
        "cookies": {},
        "body": {
            "error": {
                "code": "invalid",
                "field": "id",
                "fix": "",
                "message": "Name a phone with 'id', or sign every phone out with 'all'.",
                "nothing_written": True,
                "rule": "name_a_phone_or_all",
            },
            "ok": False,
        },
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 1,
    },
    "refused_signing_out_with_all_that_is_not_true": {
        "status": 422,
        "headers": {"content-type": "application/json"},
        "cookies": {},
        "body": {
            "error": {
                "code": "invalid",
                "field": "id",
                "fix": "",
                "message": "Name a phone with 'id', or sign every phone out with 'all'.",
                "nothing_written": True,
                "rule": "name_a_phone_or_all",
            },
            "ok": False,
        },
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 1,
    },
    "refused_a_body_that_is_a_list": {
        "status": 422,
        "headers": {"content-type": "application/json"},
        "cookies": {},
        "body": {
            "error": {
                "code": "invalid",
                "field": "",
                "fix": "",
                "message": "The body must be a JSON object.",
                "nothing_written": True,
                "rule": "a_body_is_a_json_object",
            },
            "ok": False,
        },
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 1,
    },
    "refused_a_body_that_is_not_json": {
        "status": 422,
        "headers": {"content-type": "application/json"},
        "cookies": {},
        "body": {
            "error": {
                "code": "invalid",
                "field": "",
                "fix": "",
                "message": "The body must be a JSON object.",
                "nothing_written": True,
                "rule": "a_body_is_a_json_object",
            },
            "ok": False,
        },
        "terminal": [
            "Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): <code> (works once, for 10 minutes)",
            "Type it only on your own phone. If you did not ask for it, ignore it.",
            "Signed in: a phone (iPhone, Safari). Sign it out any time with: intendora phones",
        ],
        "phones_signed_in": 1,
    },
    "nothing_answers_get_on_signout": {
        "status": 405,
        "headers": {"content-type": "text/plain; charset=utf-8"},
        "cookies": {},
        "body": "Method Not Allowed",
        "terminal": [],
        "phones_signed_in": 0,
    },
    "nothing_answers_post_on_consent": {
        "status": 404,
        "headers": {"content-type": "text/plain; charset=utf-8"},
        "cookies": {},
        "body": "Not Found",
        "terminal": [],
        "phones_signed_in": 0,
    },
}

RULES = []
# END RECORDED


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_answer_is_the_one_recorded(name, tmp_path):
    assert name in EXPECTED, "record the answers: uv run python tests/service/characterise_record.py routes"
    assert run_case(name, tmp_path) == EXPECTED[name]


def test_every_case_is_recorded_and_no_other():
    assert set(EXPECTED) == set(CASES)


def test_the_cases_hold_both_refusals_and_successes_on_every_route():
    status = {n: a["status"] for n, a in EXPECTED.items()}
    assert sum(1 for s in status.values() if s in (403, 409, 422, 429, 404, 405)) >= 20
    assert sum(1 for s in status.values() if s in (200, 303)) >= 25
    assert {403, 429, 409}.issubset(set(status.values())), sorted(set(status.values()))
    # a refusal changes nothing and a sign-in changes something: the count of phones tells them apart
    assert EXPECTED["the_right_code_signs_the_phone_in"]["phones_signed_in"] == 1
    assert EXPECTED["refused_a_wrong_code_says_how_many_tries_are_left"]["phones_signed_in"] == 0
    assert EXPECTED["the_keeper_signs_every_phone_out"]["phones_signed_in"] == 0
    assert EXPECTED["refused_signing_out_with_no_name_and_no_all"]["phones_signed_in"] == 1
