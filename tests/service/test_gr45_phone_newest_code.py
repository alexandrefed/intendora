"""GR45 (release 0.3.4): when a phone asks for a new code, the computer's page shows the newest one, and the newest is the one that signs the phone in.

Decision: an older code asked for by the same phone (same label: device, browser and address) stops working when the newer one is issued, so no code works that the page no longer shows. A different phone's code is left alone.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_gr45_phone_newest_code.py
"""

import pytest
from support_connector_serve import make_store
from support_signin import BASE, SHOWN, input_value, page_client, phone_world

from intendora.signin.phone import COOKIE

LOCAL = "http://127.0.0.1:48011"
PATH = "/api/signin-code"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
)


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


def shown_codes(world):
    return [m.group(1) for line in world.lines if (m := SHOWN.match(line))]


def ask(world, c, agent=IPHONE):
    """A phone presses the button: a fresh sign-in page, then `start`. Returns what it needs to type the code: `(csrf, headers)`."""
    got = c.get("/signin", headers={"User-Agent": agent})
    pair = next(raw.split(";")[0] for raw in got.headers.get_list("set-cookie") if "pair" in raw.split("=")[0])
    csrf = input_value(got.text, "csrf_token")
    head = {"Cookie": pair, "Origin": BASE, "User-Agent": agent}
    assert c.post("/signin", data={"csrf_token": csrf, "action": "start"}, headers=head).status_code == 200
    return csrf, head


def type_code(c, asked, code):
    csrf, head = asked
    return c.post("/signin", data={"csrf_token": csrf, "action": "code", "code": code}, headers=head)


def on_the_page(local):
    out = local.get(PATH)
    assert out.status_code == 200, out.text
    return out.json()["codes"]


def test_1_two_requests_in_a_row_the_page_shows_the_second_only_and_the_second_signs_in(world, local):
    with page_client(world, base_url=BASE) as c:
        first = ask(world, c)
        second = ask(world, c)
        one, two = shown_codes(world)[-2:]
        assert one != two
        (shown,) = on_the_page(local)
        assert shown["code"] == two
        assert type_code(c, first, one).status_code == 200, "the older code still signed the phone in"
        done = type_code(c, second, two)
        assert done.status_code == 303
        assert any(raw.startswith(COOKIE + "=") for raw in done.headers.get_list("set-cookie"))
    assert on_the_page(local) == []


def test_2_the_older_code_is_refused_without_spending_the_newer_one(world, local):
    with page_client(world, base_url=BASE) as c:
        first = ask(world, c)
        second = ask(world, c)
        one, two = shown_codes(world)[-2:]
        for _ in range(6):
            type_code(c, first, one)
        assert [s["code"] for s in on_the_page(local)] == [two]
        assert type_code(c, second, two).status_code == 303


def test_3_another_phones_code_is_left_alone(world, local):
    with page_client(world, base_url=BASE) as c:
        ask(world, c, IPHONE)
        second = ask(world, c, ANDROID)
        one, two = shown_codes(world)[-2:]
        assert sorted(s["code"] for s in on_the_page(local)) == sorted([one, two])
        assert type_code(c, second, two).status_code == 303
