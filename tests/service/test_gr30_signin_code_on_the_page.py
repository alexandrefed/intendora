"""GR30: the one-time sign-in code shows on the app's own page on this computer, and never through the public way.

The real app (own sign-in, phones on) is driven as the AI app's browser, the person's page and a phone would drive it. The local way
is this machine's own port; the public way is a request that comes forwarded under the pair host (the tunnel).
"""

import pytest
from fastmcp.server.auth.providers.jwt import StaticTokenVerifier  # noqa: F401 - keeps the import graph of the other sign-in tests
from support_connector_serve import make_store
from support_signin import (
    BASE,
    HOST,
    SHOWN,
    input_value,
    open_page,
    page_client,
    phone_world,
    start_sign_in,
    submit,
)

from intendora.signin.phone import COOKIE

LOCAL = "http://127.0.0.1:48011"
PUBLIC_HEADERS = {"X-Forwarded-For": "203.0.113.7", "Host": HOST}
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
PATH = "/api/signin-code"


@pytest.fixture
def world(tmp_path):
    store = make_store(tmp_path / "store")
    w = phone_world(store, tmp_path / "w")
    yield w
    store.close()


@pytest.fixture
def local(world):
    with page_client(world, base_url=LOCAL) as c:
        yield c


def start_ai_sign_in(world, name="ChatGPT"):
    """An AI app starts a sign-in; opening its page makes the code appear. Returns `(page, code)`."""
    with page_client(world, base_url=BASE) as c:
        _client, txn = start_sign_in(c, name=name)
        page = _page(c, txn)
    code = [m.group(1) for line in world.lines if (m := SHOWN.match(line))][-1]
    return page, code


def _page(c, txn):
    from support_signin import read_page

    return read_page(open_page(c, txn), txn)


def codes_on_the_page(local):
    out = local.get(PATH)
    assert out.status_code == 200, (out.status_code, out.text)
    return out.json()["codes"]


def test_gr30_nothing_waits_nothing_is_shown(local):
    assert codes_on_the_page(local) == []


def test_gr30_the_local_page_gets_the_live_code_with_the_app_name(world, local):
    _page_, code = start_ai_sign_in(world)
    (shown,) = codes_on_the_page(local)
    assert shown["code"] == code and shown["label"].startswith("ChatGPT")
    assert 0 < shown["seconds"] <= 600
    assert local.get(PATH).headers["cache-control"] == "no-store"


def test_gr30_the_public_way_never_gets_the_code_with_no_session_or_an_ai_token_or_a_signed_in_phone(world, local):
    start_ai_sign_in(world)
    with page_client(world, base_url=LOCAL) as c:
        no_session = c.get(PATH, headers=PUBLIC_HEADERS)
        token = c.get(PATH, headers={**PUBLIC_HEADERS, "Authorization": "Bearer DO-NOT-LEAK-a-bearer-value"})
        cookie = _phone_cookie(world, c)
        phone = c.get(PATH, headers={**PUBLIC_HEADERS, "Cookie": cookie})
        assert c.get("/api/health", headers={**PUBLIC_HEADERS, "Cookie": cookie}).status_code == 200, (
            "the phone is signed in"
        )
        port = c.get(PATH, headers={"Host": HOST})
    code = [m.group(1) for line in world.lines if (m := SHOWN.match(line))][-1]
    for answer in (no_session, token, phone, port):
        assert answer.status_code in (401, 403, 404), (answer.status_code, answer.text[:200])
        assert code not in answer.text and "codes" not in answer.text
    assert codes_on_the_page(local), "the local page still gets it"


def _phone_cookie(world, c):
    """Sign a phone in over the public way, as its browser does; returns its `Cookie` header value."""
    got = c.get("/signin", headers={**PUBLIC_HEADERS, "User-Agent": IPHONE})
    pair = next(raw.split(";")[0] for raw in got.headers.get_list("set-cookie") if "pair" in raw.split("=")[0])
    csrf = input_value(got.text, "csrf_token")
    head = {**PUBLIC_HEADERS, "Cookie": pair, "Origin": BASE, "User-Agent": IPHONE}
    c.post("/signin", data={"csrf_token": csrf, "action": "start"}, headers=head)
    code = [m.group(1) for line in world.lines if (m := SHOWN.match(line))][-1]
    typed = c.post("/signin", data={"csrf_token": csrf, "action": "code", "code": code}, headers=head)
    assert typed.status_code == 303, typed.status_code
    return next(raw.split(";")[0] for raw in typed.headers.get_list("set-cookie") if raw.startswith(COOKIE + "="))


def test_gr30_an_agent_on_the_local_port_is_not_given_the_code(world, local):
    start_ai_sign_in(world)
    for headers in ({"Intendora-Agent": "helper"}, {"Authorization": "Bearer DO-NOT-LEAK-a-bearer-value"}):
        assert local.get(PATH, headers=headers).status_code in (401, 403, 404)


def test_gr30_the_code_is_gone_once_used(world, local):
    page, code = start_ai_sign_in(world)
    assert codes_on_the_page(local)
    with page_client(world, base_url=BASE) as c:
        done = submit(c, page, code=code)
    assert done.status_code == 302
    assert codes_on_the_page(local) == []


def test_gr30_the_code_is_gone_once_expired(world, local):
    start_ai_sign_in(world)
    assert codes_on_the_page(local)
    world.clock.advance(601)
    assert codes_on_the_page(local) == []


def test_gr30_the_code_is_gone_after_five_wrong_tries(world, local):
    page, _code = start_ai_sign_in(world)
    with page_client(world, base_url=BASE) as c:
        for _ in range(5):
            submit(c, page, code="AAAA-AAAA")
    assert codes_on_the_page(local) == []


def _phone_starts(world, c):
    """A phone asks for a code over the public way and does not type it yet; returns the code the phone book showed."""
    got = c.get("/signin", headers={**PUBLIC_HEADERS, "User-Agent": IPHONE})
    pair = next(raw.split(";")[0] for raw in got.headers.get_list("set-cookie") if "pair" in raw.split("=")[0])
    csrf = input_value(got.text, "csrf_token")
    head = {**PUBLIC_HEADERS, "Cookie": pair, "Origin": BASE, "User-Agent": IPHONE}
    c.post("/signin", data={"csrf_token": csrf, "action": "start"}, headers=head)
    return [m.group(1) for line in world.lines if (m := SHOWN.match(line))][-1]


def test_gr30_a_phones_code_shows_on_the_local_page_and_never_on_the_public_way(world, local):
    with page_client(world, base_url=LOCAL) as c:
        code = _phone_starts(world, c)
    (shown,) = codes_on_the_page(local)
    assert shown["code"] == code and shown["label"] and 0 < shown["seconds"] <= 600
    with page_client(world, base_url=LOCAL) as c:
        public = c.get(PATH, headers=PUBLIC_HEADERS)
        with_token = c.get(PATH, headers={**PUBLIC_HEADERS, "Authorization": "Bearer DO-NOT-LEAK-a-bearer-value"})
    for answer in (public, with_token):
        assert answer.status_code in (401, 403, 404) and code not in answer.text
