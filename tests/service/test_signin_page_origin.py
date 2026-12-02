"""Own sign-in page: what the code page accepts as a same-origin request. Written by the tester; the builder never edits tests/.

A browser that opens the page from another site's redirect sends `Origin: null` on the form post, with the cookie and every field, and
`Sec-Fetch-Site: same-origin`. The page must let that through, and must still refuse everything a forger can do: the literal `null` with no
proof (or a cross-site or same-site proof), a real foreign origin, a cross-site fetch with our own origin, and any request without the
double-submit token and cookie. Each refusal sits beside the case that must be allowed.
"""

import pytest
from support_connector_serve import make_store
from support_signin import (
    BASE,
    CHATGPT,
    SHOWN,
    follow_params,
    open_page,
    page_client,
    page_world,
    read_page,
    start_sign_in,
)

from conftest import mod  # noqa: F401


@pytest.fixture
def world(tmp_path):
    store = make_store(tmp_path / "store")
    yield page_world(store, tmp_path)
    store.close()


def opened(world, c):
    """Register, authorize, open the page: `(page, the code shown)`."""
    before = len(world.lines)
    _client, txn = start_sign_in(c)
    page = read_page(open_page(c, txn), txn)
    fresh = [m.group(1) for line in world.lines[before:] if (m := SHOWN.match(line))]
    assert len(fresh) == 1, world.lines[before:]
    return page, fresh[0]


def post(c, page, code, origin="absent", site=None, csrf=None, cookie=True):
    """The form post with exactly the headers asked: `origin="absent"` sends none; `site` is `Sec-Fetch-Site`."""
    c.cookies.clear()
    headers = {}
    if cookie:
        headers["Cookie"] = page.cookie if cookie is True else cookie
    if origin != "absent":
        headers["Origin"] = origin
    if site is not None:
        headers["Sec-Fetch-Site"] = site
    form = {
        "txn_id": page.txn,
        "csrf_token": page.csrf if csrf is None else csrf,
        "code": code,
        "action": "connect",
    }
    return c.post("/consent", data=form, headers=headers)


def approved(r):
    got = follow_params(r)
    assert r.headers["location"].startswith(CHATGPT + "?") and got["code"] and "error" not in got
    return got


# ---------------------------------------------------------------- the browser that sends Origin: null
def test_a_top_level_navigation_from_another_site_sends_origin_null_and_is_let_in(world):
    with page_client(world) as c:
        page, code = opened(world, c)
        approved(post(c, page, code, origin="null", site="same-origin"))


@pytest.mark.parametrize(
    "site", [None, "cross-site", "same-site", "none", ""], ids=["no header", "cross-site", "same-site", "none", "empty"]
)
def test_origin_null_without_a_same_origin_proof_is_refused_and_spends_nothing(world, site):
    with page_client(world) as c:
        page, code = opened(world, c)
        before = len(world.lines)
        refused = post(c, page, code, origin="null", site=site)
        assert refused.status_code == 403 and "location" not in refused.headers
        assert post(c, page, "ZZZZ-ZZZZ", origin="null", site=site).status_code == 403
        assert len(world.lines) == before
        again = post(c, page, "ZZZZ-ZZZZ", origin=BASE)
        assert again.status_code == 200 and "4 tries left" in again.text, "the refused requests spent no try"
        approved(post(c, page, code, origin=BASE))  # twin: the code still works


# ---------------------------------------------------------------- a real foreign origin
@pytest.mark.parametrize("site", [None, "same-origin", "same-site", "cross-site"])
def test_a_real_foreign_origin_is_refused_whatever_the_fetch_site_says(world, site):
    with page_client(world) as c:
        page, code = opened(world, c)
        refused = post(c, page, code, origin="https://evil.example.org", site=site)
        assert refused.status_code == 403 and "location" not in refused.headers
        approved(post(c, page, code, origin=BASE, site=site if site == "same-origin" else None))  # twin


# ---------------------------------------------------------------- no Origin header at all
def test_no_origin_with_a_same_origin_proof_is_let_in(world):
    with page_client(world) as c:
        page, code = opened(world, c)
        approved(post(c, page, code, site="same-origin"))


def test_no_origin_and_no_proof_is_let_in_as_before(world):  # guard: a client that sends neither header keeps working
    with page_client(world) as c:
        page, code = opened(world, c)
        approved(post(c, page, code))


# ---------------------------------------------------------------- our own origin, from another site
@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_a_cross_site_fetch_is_refused_even_with_our_own_origin(world, site):
    with page_client(world) as c:
        page, code = opened(world, c)
        refused = post(c, page, code, origin=BASE, site=site)
        assert refused.status_code == 403 and "location" not in refused.headers
        approved(post(c, page, code, origin=BASE, site="same-origin"))  # twin


# ---------------------------------------------------------------- the double submit stays mandatory
ACCEPTED = {
    "origin null, same-origin": {"origin": "null", "site": "same-origin"},
    "our origin": {"origin": BASE},
    "our origin, same-origin": {"origin": BASE, "site": "same-origin"},
    "no origin, same-origin": {"site": "same-origin"},
}


@pytest.mark.parametrize("how", ACCEPTED)
@pytest.mark.parametrize("fault", ["no cookie", "wrong form token", "empty form token", "wrong cookie"])
def test_the_token_and_the_cookie_are_needed_in_every_accepted_case(world, how, fault):
    with page_client(world) as c:
        page, code = opened(world, c)
        kw = dict(ACCEPTED[how])
        if fault == "no cookie":
            kw["cookie"] = False
        elif fault == "wrong form token":
            kw["csrf"] = "not-the-token-" + page.csrf
        elif fault == "empty form token":
            kw["csrf"] = ""
        else:
            kw["cookie"] = page.cookie.split("=")[0] + "=forged"
        refused = post(c, page, code, **kw)
        assert refused.status_code == 403 and "location" not in refused.headers, (how, fault)
        approved(post(c, page, code, **ACCEPTED[how]))  # twin: the same headers with the token and the cookie


# ---------------------------------------------------------------- Referrer-Policy: the browser must be able to send a real Origin
def test_the_code_page_does_not_tell_the_browser_to_send_no_referrer(world):
    with page_client(world) as c:
        page, _code = opened(world, c)
    policy = page.response.headers.get("referrer-policy", "")
    assert policy in ("same-origin", "strict-origin-when-cross-origin"), f"the page sets Referrer-Policy {policy!r}"


def test_the_rest_of_the_app_keeps_its_no_referrer_policy(world):  # guard: only the code page changes
    with page_client(world, base_url="http://127.0.0.1") as c:
        assert c.get("/api/day").headers["referrer-policy"] == "no-referrer"
