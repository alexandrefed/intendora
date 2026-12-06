"""Own sign-in, the page: `/consent`, the new branch of `build_auth`, and `create_app(own_signin=...)`. Written by the tester; the builder never edits tests/.

What is pinned: the code page asks for the code shown on the terminal and nothing else is trusted (a double-submit token, an `Origin` check, its
own content-security policy, everything shown escaped, the AI that asks named); a wrong code spends a try and a forged request spends none;
the own sign-in and the GitHub sign-in are never both on; the pair host answers only the eight connector paths; and a private token does not
open the public route in either mode. Each refusal sits beside the case that must still be allowed.
Everything here is invented; every secret-looking value is made at run time.
"""

import re

import pytest
from support_connector_serve import connect, make_store
from support_public_sign_in import (
    CONNECTOR,
    OWNER_ID,
    PRIVATE_RULE,
    connections,
    door_app,
    door_client,
    initialize,
    put_env,
    rule_of,
    sign_in_env,
    stand_in,
    via,
)
from support_public_sign_in import (
    HOST as HOSTED_HOST,
)
from support_signin import (
    ASKS,
    BASE,
    CHATGPT,
    COOKIE_NAME,
    CSP,
    EXPIRED,
    SHOWN,
    SPENT,
    codes_shown,
    follow_params,
    input_value,
    newest,
    open_page,
    page_client,
    page_world,
    read_page,
    start_sign_in,
    submit,
)

from conftest import mod

WRONG = "ZZZZ-ZZZZ"
PUBLIC = via(CONNECTOR, HOSTED_HOST)  # what the hosted route is reached with: the VPS's address, the public name


@pytest.fixture
def world(tmp_path):
    store = make_store(tmp_path / "store")
    yield page_world(store, tmp_path)
    store.close()


def sign_in_page(world, c, **kw):
    """Register, authorize and open the page. Returns `(client, page, the code Intendora showed)`."""
    before = len(world.lines)
    client, txn = start_sign_in(c, **kw)
    page = read_page(open_page(c, txn), txn)
    return client, page, newest(world, before)


# ---------------------------------------------------------------- 1. the pair host
def test_the_pair_host_answers_the_sign_in_and_only_the_connector(world):
    with page_client(world) as c:
        meta = c.get("/.well-known/oauth-authorization-server")
        assert meta.status_code == 200 and meta.json()["issuer"] == BASE + "/"
        denied = c.post("/mcp", json={}, headers={"Accept": "application/json, text/event-stream"})
        assert denied.status_code == 401
        assert (
            f'resource_metadata="{BASE}/.well-known/oauth-protected-resource/mcp"' in denied.headers["www-authenticate"]
        )
        day = c.get("/api/day")
        assert (day.status_code, rule_of(day)) == (404, "no_such_route")
    with page_client(world, base_url="http://127.0.0.1") as c:  # twin: the person's own page, on the loopback Host
        assert c.get("/api/day").status_code == 200


# ---------------------------------------------------------------- 2. the page
def test_the_page_prints_one_code_and_names_the_ai_that_asks(world):
    with page_client(world) as c:
        before = len(world.lines)
        client, page, code = sign_in_page(world, c, name="Walker AI")
        assert len(codes_shown(world)) == 1 and len(world.lines) == before + 1
        assert "Sign in to Intendora" in page.html
        assert f"Walker AI (chatgpt.com) {ASKS}" in page.html
        assert "Type the code shown on your Intendora page or in the terminal where Intendora runs." in page.html
        assert code not in page.html and code.replace("-", "") not in page.html, "the page must not carry the code"
        assert page.csrf and page.txn
        for field in ("txn_id", "csrf_token", "code"):
            assert input_value(page.html, field) is not None, field
        actions = re.findall(
            r"<button\b[^>]*\bname=[\"']?action[\"']?[^>]*>", page.html
        )  # the two actions are submit buttons
        assert [re.search(r"""\bvalue=["']?(\w+)""", a).group(1) for a in actions] == ["connect", "deny"], actions
        assert input_value(page.html, "txn_id") == page.txn


def test_what_the_ai_registered_as_its_name_is_shown_escaped(world):
    with page_client(world) as c:
        _client, page, _code = sign_in_page(world, c, name="<b>x</b>")
    assert "&lt;b&gt;x&lt;/b&gt;" in page.html
    assert "<b>x</b>" not in page.html


def test_the_page_has_its_own_policy_and_cannot_be_framed_or_kept(world):
    with page_client(world) as c:
        _client, page, _code = sign_in_page(world, c)
    h = page.response.headers
    assert h["content-security-policy"] == CSP
    assert "form-action" not in h["content-security-policy"]
    assert h["x-frame-options"] == "DENY"
    assert h["cache-control"] == "no-store"
    assert "<script" not in page.html.lower()


def test_the_cookie_is_host_bound_http_only_secure_and_lax(world):
    with page_client(world) as c:
        _client, page, _code = sign_in_page(world, c)
    raw = page.response.headers["set-cookie"]
    assert raw.startswith(f"{COOKIE_NAME}=")
    flags = {part.strip().lower() for part in raw.split(";")[1:]}
    assert {"httponly", "secure", "samesite=lax", "path=/"} <= flags
    assert not any(f.startswith("domain=") for f in flags), "a __Host- cookie carries no Domain"


def test_every_render_gives_a_fresh_token(world):
    with page_client(world) as c:
        _client, first, _code = sign_in_page(world, c)
        second = read_page(open_page(c, first.txn), first.txn)
    assert first.csrf != second.csrf


# ---------------------------------------------------------------- 3. the right code, and the forged requests
def test_the_right_code_with_its_cookie_and_token_goes_back_to_the_ai_with_state_and_issuer(world):
    with page_client(world) as c:
        client, page, code = sign_in_page(world, c, state="the-state-9")
        r = submit(c, page, code)
    assert r.headers["location"].startswith(CHATGPT + "?")
    got = follow_params(r)
    assert got["state"] == "the-state-9" and got["code"] and got["iss"].rstrip("/") == BASE
    assert "error" not in got


def test_a_browser_that_sends_no_origin_header_is_still_let_in(world):  # twin of the evil-origin refusal
    with page_client(world) as c:
        _client, page, code = sign_in_page(world, c)
        assert submit(c, page, code, origin=None).status_code == 302


def test_the_code_is_typed_the_way_a_person_types_it(world):
    with page_client(world) as c:
        _client, page, code = sign_in_page(world, c)
        assert submit(c, page, " " + code.lower().replace("-", " ") + " ").status_code == 302


FORGERIES = {
    "no cookie": lambda c, page, code: submit(c, page, code, cookie=False),
    "another token in the form": lambda c, page, code: submit(c, page, code, csrf="not-the-token-" + page.csrf),
    "an empty token in the form": lambda c, page, code: submit(c, page, code, csrf=""),
    "a cookie that is not the page's": lambda c, page, code: submit(c, page, code, cookie=f"{COOKIE_NAME}=forged"),
    "another origin": lambda c, page, code: submit(c, page, code, origin="https://evil.example.org"),
    "the origin of another scheme": lambda c, page, code: submit(c, page, code, origin=BASE.replace("https", "http")),
}


@pytest.mark.parametrize("how", FORGERIES)
def test_a_forged_request_is_refused_and_spends_nothing(world, how):
    with page_client(world) as c:
        _client, page, code = sign_in_page(world, c)
        before = len(world.lines)
        right = FORGERIES[how](c, page, code)
        assert right.status_code == 403, (how, right.status_code)
        assert "location" not in right.headers
        wrong = FORGERIES[how](c, page, WRONG)
        assert wrong.status_code == 403
        assert len(world.lines) == before, "a refused request must not print or change anything the person sees"
        again = submit(c, page, WRONG)  # a real wrong try: all five are still there
        assert again.status_code == 200 and "4 tries left" in again.text
        assert submit(c, page, code).status_code == 302, "the code still works after the forgeries"


def test_a_form_that_does_not_belong_to_the_sign_in_is_refused(world):
    with page_client(world) as c:
        _a, first, code_a = sign_in_page(world, c, name="first")
        _b, second, _code_b = sign_in_page(world, c, name="second")
        crossed = type(first)(first.txn, second.csrf, second.cookie, first.html, first.response)
        assert submit(c, crossed, code_a).status_code == 403, (
            "the token and cookie of another sign-in open nothing here"
        )
        assert submit(c, first, code_a).status_code == 302


# ---------------------------------------------------------------- 4. wrong, spent, reload
def test_a_wrong_code_says_how_many_tries_are_left_and_the_right_one_still_works(world):
    with page_client(world) as c:
        _client, page, code = sign_in_page(world, c)
        before = len(world.lines)
        r = submit(c, page, WRONG)
        assert r.status_code == 200 and "That code is not right. 4 tries left." in r.text
        assert len(world.lines) == before, "a wrong try must not print a second code"
        assert code not in r.text
        r = submit(c, page, WRONG)
        assert "3 tries left" in r.text
        assert submit(c, page, code).status_code == 302


def test_five_wrong_codes_spend_the_code_and_the_right_one_no_longer_works(world):
    with page_client(world) as c:
        _client, page, code = sign_in_page(world, c)
        answers = [submit(c, page, WRONG) for _ in range(5)]
        assert [a.status_code for a in answers] == [200] * 5
        assert [f"{left} tries left" in a.text for left, a in zip((4, 3, 2), answers, strict=False)] == [True] * 3
        assert SPENT in answers[-1].text
        refused = submit(c, page, code)
        assert refused.status_code != 302 and SPENT in refused.text, "a spent code stays spent, even typed right"


def test_opening_the_page_again_after_a_spend_prints_a_new_code_that_works(world):
    with page_client(world) as c:
        _client, page, old = sign_in_page(world, c)
        for _ in range(5):
            submit(c, page, WRONG)
        before = len(world.lines)
        reopened = read_page(open_page(c, page.txn), page.txn)
        fresh = newest(world, before)
        assert fresh != old
        assert submit(c, reopened, old).status_code != 302
        assert submit(c, reopened, fresh).status_code == 302


def test_opening_the_page_again_while_the_code_lives_does_not_print_another(world):
    with page_client(world) as c:
        _client, page, code = sign_in_page(world, c)
        before = len(world.lines)
        again = read_page(open_page(c, page.txn), page.txn)
        assert len(world.lines) == before
        assert submit(c, again, code).status_code == 302


def test_too_many_sign_ins_are_told_to_wait_and_the_hour_lets_them_through(world):
    with page_client(world) as c:
        client = None
        for _ in range(3):  # three codes an hour for one AI
            client, txn = start_sign_in(c, client=client)
            assert open_page(c, txn).status_code == 200
        before = len(world.lines)
        client, txn = start_sign_in(c, client=client)
        blocked = open_page(c, txn)
        assert blocked.status_code < 500 and not [m for m in map(SHOWN.match, world.lines[before:]) if m]
        said = re.search(r"Too many sign-in attempts\. Try again in (\d+) minutes\.", blocked.text)
        assert said and 1 <= int(said.group(1)) <= 60, blocked.text[:400]
        world.clock.advance(3601)
        client, txn = start_sign_in(c, client=client)
        assert open_page(c, txn).status_code == 200 and len(codes_shown(world)) == 4


def test_an_unknown_or_expired_sign_in_is_a_400_with_the_words(world):
    with page_client(world) as c:
        unknown = open_page(c, "no-such-sign-in")
        assert unknown.status_code == 400 and EXPIRED in unknown.text
        _client, page, _code = sign_in_page(world, c)  # twin: a live one opens
        world.clock.advance(601)
        expired = open_page(c, page.txn)
        assert expired.status_code == 400 and EXPIRED in expired.text
        assert submit(c, page, _code).status_code != 302


# ---------------------------------------------------------------- 5. deny
def test_deny_sends_the_ai_back_with_access_denied_and_ends_the_sign_in(world):
    with page_client(world) as c:
        _client, page, code = sign_in_page(world, c, state="s-1")
        r = submit(c, page, "", action="deny")
        got = follow_params(r)
        assert got["error"] == "access_denied" and got["state"] == "s-1" and "code" not in got
        assert r.headers["location"].startswith(CHATGPT + "?")
        assert open_page(c, page.txn).status_code == 400, "the sign-in is over"
        assert submit(c, page, code).status_code == 400
        assert [r for r in connections(world.store) if r.get("kind") == "oauth"] == []


def test_deny_with_a_forged_request_is_refused_and_the_sign_in_goes_on(
    world,
):  # a stranger cannot end the person's sign-in
    with page_client(world) as c:
        _client, page, code = sign_in_page(world, c)
        assert submit(c, page, "", action="deny", cookie=False).status_code == 403
        assert submit(c, page, "", action="deny", origin="https://evil.example.org").status_code == 403
        assert submit(c, page, code).status_code == 302


def test_a_right_code_makes_one_connection_that_is_approved_and_may_write(world):
    with page_client(world) as c:
        _client, page, code = sign_in_page(world, c, name="Walker AI")
        assert submit(c, page, code).status_code == 302
    paired = [r for r in connections(world.store) if r.get("kind") == "oauth"]
    assert len(paired) == 1 and paired[0]["name"] == "Walker AI" and paired[0].get("approved_at")
    assert any(line.startswith("Connected: Walker AI (chatgpt.com)") for line in world.lines)


# ---------------------------------------------------------------- 6. the modes
def test_own_sign_in_beside_the_seven_github_settings_is_refused(tmp_path):
    store = make_store(tmp_path / "store")
    settings = page_world(store, tmp_path).settings
    with pytest.raises(mod("ops").Invalid) as caught:
        mod("mcp.auth").build_auth(store, env=sign_in_env(tmp_path), own_signin=settings)
    assert caught.value.rule == "one_sign_in_at_a_time"
    assert "own sign-in or the GitHub one, not both" in caught.value.message
    store.close()


def test_own_sign_in_beside_a_stand_in_for_the_github_sign_in_is_refused(tmp_path):
    store = make_store(tmp_path / "store")
    settings = page_world(store, tmp_path).settings
    with pytest.raises(mod("ops").Invalid) as caught:
        mod("mcp.auth").build_auth(store, env={}, public_auth=stand_in(), owner_github_id=OWNER_ID, own_signin=settings)
    assert caught.value.rule == "one_sign_in_at_a_time"
    store.close()


def test_own_sign_in_alone_builds_the_pairing_provider_beside_the_private_tokens(tmp_path):
    from fastmcp.server.auth import MultiAuth

    store = make_store(tmp_path / "store")
    settings = page_world(store, tmp_path).settings
    auth = mod("mcp.auth").build_auth(store, env={}, own_signin=settings)
    assert isinstance(auth, MultiAuth)
    assert isinstance(auth.server, mod("signin.provider").PairingProvider)
    assert auth.intendora_owner is None
    store.close()


def test_without_an_own_sign_in_the_private_tokens_stay_alone(tmp_path):  # twin
    store = make_store(tmp_path / "store")
    auth = mod("mcp.auth").build_auth(store, env={})
    assert isinstance(auth, mod("mcp.auth").IntendoraTokens)
    store.close()


# ---------------------------------------------------------------- 7. the address the page shows
def test_the_connector_page_gives_the_pair_address(world):
    with page_client(world, base_url="http://127.0.0.1") as c:
        r = c.get("/api/connector")
        assert r.status_code == 200 and r.json()["public_address"] == f"{BASE}/mcp"


def test_without_an_own_sign_in_there_is_no_public_address(tmp_path, monkeypatch):  # twin
    put_env(monkeypatch, {})
    store = make_store(tmp_path / "store")
    with door_client(door_app(store, public_hosts=())) as c:
        assert c.get("/api/connector").json()["public_address"] is None
    store.close()


# ---------------------------------------------------------------- 8. a private token on the public route
def test_a_private_token_on_the_pair_host_is_told_to_sign_in_from_the_ai_app(world):
    token, _id = connect(world.store)
    with page_client(world) as c:
        r = initialize(c, token)
        assert (r.status_code, rule_of(r)) == (403, PRIVATE_RULE)
        assert "sign in from your AI app" in r.json()["error"]["message"]
    with page_client(world, base_url="http://127.0.0.1") as c:  # twin: on the person's own network it opens
        assert initialize(c, token).status_code == 200


def test_the_github_text_of_the_refusal_is_unchanged(
    tmp_path, monkeypatch
):  # twin, guard: passes today and must keep passing
    put_env(monkeypatch, {})
    store = make_store(tmp_path / "store")
    token, _id = connect(store)
    app = door_app(store, public_auth=stand_in(), owner_github_id=OWNER_ID)
    with door_client(app) as c:
        r = initialize(c, token, **PUBLIC)
        assert (r.status_code, rule_of(r)) == (403, PRIVATE_RULE)
        assert (
            r.json()["error"]["message"]
            == "A private token works only on your network. From elsewhere, sign in with GitHub."
        )
    store.close()
