"""Own sign-in, the provider without its page: every protocol rule of the OAuth side, driven through the real routes.

Written by the tester; the builder never edits tests/. The page is a later slice, so these tests call `issue_code` and `approve` on the
provider directly. What is pinned: the metadata, who may register and how often, which sign-in requests are refused (a foreign redirect, a
foreign resource), single-use authorization codes, refresh rotation with reuse detection, what a token is worth once the person
disconnects the AI, tokens that survive a restart, nothing secret on disk or in any response or log, and the connection record a pairing makes.
Each refusal sits beside the case that must still be allowed.
"""

import logging
import stat

import pytest
from support_connector_serve import make_store
from support_signin import (
    BASE,
    CHATGPT,
    CLAUDE,
    HOUR,
    LOOPBACK,
    RESOURCE,
    VERIFIER,
    DebugLogs,
    authorize,
    error_of,
    every_file_bytes,
    make_rig,
    not_sent_on,
    oauth_connections,
    pair,
    query_of,
    refresh,
    register,
    registered,
    restarted,
    run,
    shown_code,
    sign_in,
    tokens,
    txn_of,
    verify,
)

from conftest import mod


@pytest.fixture
def rig(tmp_path):
    return make_rig(make_store(tmp_path / "store"), tmp_path)


# ---------------------------------------------------------------- 1. metadata
def test_the_authorization_server_metadata_names_this_address_and_only_s256(rig):
    doc = rig.client.get("/.well-known/oauth-authorization-server").json()
    assert doc["issuer"] == BASE + "/"
    assert doc["authorization_endpoint"] == BASE + "/authorize"
    assert doc["token_endpoint"] == BASE + "/token"
    assert doc["registration_endpoint"].startswith(BASE + "/register")
    assert doc["code_challenge_methods_supported"] == ["S256"]
    assert doc["scopes_supported"] == ["intendora"]
    assert "revocation_endpoint" not in doc, "there is no /revoke: Disconnect on the page is the revocation"


def test_the_protected_resource_metadata_names_the_connector_path(rig):
    doc = rig.client.get("/.well-known/oauth-protected-resource/mcp").json()
    assert doc["resource"] == RESOURCE


def test_the_constants_are_the_ones_the_design_names():
    provider = mod("signin.provider")
    assert provider.MAX_CLIENTS == 50 and provider.REGISTRATIONS_PER_HOUR == 20 and provider.MAX_PENDING == 20


# ---------------------------------------------------------------- 2. registering
@pytest.mark.parametrize(
    "uri",
    [
        "https://chatgpt.com/connector/oauth/abc123",
        "https://oauth-redirect.googleusercontent.com/r/some-path",
        "https://callback.mistral.ai/v1/integrations_auth/oauth2_callback",
        "https://console.x.ai/connectors-oauth-exchange-code/",
        "https://grok.com/connectors-oauth-exchange-code/",
    ],
)
def test_the_redirect_of_each_real_app_form_registers(rig, uri):
    r = register(rig, [uri])
    assert r.status_code == 201, r.text


@pytest.mark.parametrize("uri", [CHATGPT, CLAUDE, LOOPBACK])
@pytest.mark.parametrize("method", ["none", "client_secret_post"])
def test_a_named_app_or_a_loopback_redirect_registers(rig, uri, method):
    r = register(rig, [uri], method=method)
    assert r.status_code == 201, r.text
    assert r.json()["token_endpoint_auth_method"] == method
    assert bool(r.json().get("client_secret")) == (method == "client_secret_post")


@pytest.mark.parametrize(
    "redirects",
    [
        ["https://evil.example.org/cb"],
        ["https://gemini.google.com/cb"],
        ["https://chat.mistral.ai/cb"],
        ["https://evil.oauth-redirect.googleusercontent.com.example.org/cb"],
        ["https://sub.claude.ai/cb"],
        ["https://chatgpt.com.evil.example.org/x"],
        ["http://chatgpt.com/x"],
        [CHATGPT, "https://evil.example.org/cb"],
    ],
)
def test_a_redirect_outside_the_named_apps_is_refused(rig, redirects):
    r = register(rig, redirects)
    assert r.status_code == 400 and error_of(r) == "invalid_redirect_uri", r.text
    assert registered(rig)["client_id"], "a good registration still works after a refusal"


def test_five_redirects_and_a_100_character_name_are_the_limit(rig):
    five = [f"https://chatgpt.com/connector/oauth/{n}" for n in range(5)]
    assert register(rig, five).status_code == 201
    assert register(rig, five + ["https://chatgpt.com/connector/oauth/5"]).status_code == 400
    r = register(rig, five + ["https://chatgpt.com/connector/oauth/5"])
    assert error_of(r) == "invalid_client_metadata"
    assert register(rig, name="n" * 100).status_code == 201
    r = register(rig, name="n" * 101)
    assert r.status_code == 400 and error_of(r) == "invalid_client_metadata"


# ---------------------------------------------------------------- 3. registration limits
def test_the_21st_registration_in_an_hour_waits_and_an_hour_later_it_goes_through(rig):
    for _ in range(20):
        assert register(rig).status_code == 201
    r = register(rig)
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
    rig.clock.advance(HOUR + 1)
    assert register(rig).status_code == 201


def test_fifty_clients_are_kept_and_the_next_one_is_refused_however_long_the_wait(rig):
    n = 0
    for batch in (20, 20, 10):
        for _ in range(batch):
            n += 1
            r = register(rig)
            assert r.status_code == 201, (n, r.status_code, r.text)
        rig.clock.advance(HOUR + 1)
    r = register(rig)
    assert r.status_code == 429, ("51st", r.status_code, r.text, "50 are kept and the hourly allowance is fresh")


def register_together(rig, count):
    """`count` registrations fired at once at the one app, interleaving at every await. Returns the responses."""
    import asyncio

    import httpx2 as httpx
    from support_signin import register_body

    async def go():
        transport = httpx.ASGITransport(app=rig.client.app)
        async with httpx.AsyncClient(transport=transport, base_url=BASE) as c:
            return await asyncio.gather(*(c.post("/register", json=register_body()) for _ in range(count)))

    return asyncio.run(go())


def test_sixty_registrations_at_once_in_one_hour_let_through_no_more_than_the_hourly_allowance(rig):
    responses = register_together(rig, 60)
    codes = sorted(r.status_code for r in responses)
    made = [r for r in responses if r.status_code == 201]
    assert set(codes) <= {201, 429}, codes
    assert len(made) == 20 and codes.count(429) == 40, (len(made), codes.count(429), set(codes))
    assert all(run(rig.provider.get_client(r.json()["client_id"])) is not None for r in made)
    assert register(rig).status_code == 429, "the allowance is spent for this hour"
    rig.clock.advance(HOUR + 1)
    assert register(rig).status_code == 201, "an hour later one more is let through"


def test_registrations_at_once_keep_exactly_fifty_clients_and_refuse_the_rest(rig):
    made = 0
    refused = 0
    for _ in range(3):
        responses = register_together(rig, 20)
        made += sum(r.status_code == 201 for r in responses)
        refused += sum(r.status_code == 429 for r in responses)
        assert made + refused == 20 * (_ + 1), [r.status_code for r in responses]
        rig.clock.advance(HOUR + 1)
    assert (made, refused) == (50, 10), (made, refused)
    assert register(rig).status_code == 429, "50 are kept and the hourly allowance is fresh"


def test_a_client_with_no_grant_is_forgotten_after_a_day_and_one_with_a_grant_stays(rig):
    idle = registered(rig)
    held = pair(rig).client
    rig.clock.advance(25 * HOUR)
    assert register(rig).status_code == 201
    assert run(rig.provider.get_client(idle["client_id"])) is None
    assert run(rig.provider.get_client(held["client_id"])) is not None


# ---------------------------------------------------------------- 4. authorize
def test_only_the_exact_registered_redirect_is_accepted(rig):
    client = registered(rig)
    assert txn_of(authorize(rig, client))
    r = authorize(rig, client, redirect=CHATGPT + "?x=1")
    assert r.status_code == 400, "a redirect that is the registered one plus a query is not the registered one"


def test_only_s256_is_accepted(rig):
    client = registered(rig)
    assert txn_of(authorize(rig, client, method="S256"))
    r = authorize(rig, client, method="plain")
    assert not_sent_on(r), (r.status_code, r.headers.get("location"))


@pytest.mark.parametrize(
    "resource",
    ["https://evil.example.org/mcp", BASE + ".evil.example.org/mcp", BASE + "/other", BASE],
)
def test_a_resource_other_than_the_connector_is_refused_with_invalid_target(rig, resource):
    client = registered(rig)
    r = authorize(rig, client, resource=resource)
    assert r.status_code == 302, (r.status_code, r.text)
    q = query_of(r.headers["location"])
    assert q["error"] == "invalid_target" and "code" not in q and q["state"] == "state-123"
    assert "/consent" not in r.headers["location"]


@pytest.mark.parametrize("resource", [RESOURCE, RESOURCE + "/", None])
def test_the_connector_resource_with_or_without_a_slash_or_none_goes_to_the_sign_in_page(rig, resource):
    client = registered(rig)
    assert txn_of(authorize(rig, client, resource=resource))


def test_the_21st_waiting_sign_in_is_refused_until_one_has_waited_out_its_ten_minutes(rig):
    client = registered(rig)
    first = txn_of(authorize(rig, client))
    for _ in range(19):
        assert txn_of(authorize(rig, client))
    assert not_sent_on(authorize(rig, client))
    assert rig.provider.pending(first) == {"client_name": "test client", "redirect_host": "chatgpt.com"}
    rig.clock.advance(601)
    assert rig.provider.pending(first) is None
    assert txn_of(authorize(rig, client)), "the waiting ones expired, so there is room again"


def test_a_sign_in_waiting_601_seconds_is_unknown_and_at_599_it_is_known(rig):
    client = registered(rig)
    txn = txn_of(authorize(rig, client))
    rig.clock.advance(599)
    assert rig.provider.approve(txn, "AAAA-AAAA").status in {"wrong", "none"}
    other = txn_of(authorize(rig, client))
    rig.clock.advance(601)
    assert rig.provider.approve(other, "AAAA-AAAA").status == "unknown"
    assert oauth_connections(rig.store) == []


# ---------------------------------------------------------------- 5. approve and deny
def test_the_right_code_approves_and_makes_one_connection_to_write_through(rig):
    done = pair(rig)
    assert done.approval.status == "ok"
    q = query_of(done.redirect)
    assert done.redirect.startswith(CHATGPT) and q["state"] == "state-123" and q["iss"] == BASE + "/" and q["code"]
    assert "Connected: test client (chatgpt.com). Disconnect it any time on the page, under Connected AIs." in rig.lines
    (one,) = oauth_connections(rig.store)
    assert (one["kind"], one["oauth_subject"], one["read_only"], one["provider"]) == ("oauth", "pair", False, "OpenAI")
    assert one["approved_at"]
    assert one["oauth_client_id"] == done.client["client_id"]


def test_a_claude_redirect_names_the_provider_anthropic(rig):
    pair(rig, redirects=(CLAUDE,))
    (one,) = oauth_connections(rig.store)
    assert one["provider"] == "Anthropic"


def test_a_wrong_code_approves_nothing_and_makes_no_connection(rig):
    client = registered(rig)
    txn = txn_of(authorize(rig, client))
    assert rig.provider.issue_code(txn)[0] == "shown"
    real = shown_code(rig)
    wrong = "ABCD-EFGH" if real != "ABCD-EFGH" else "ABCD-EFGJ"
    refused = rig.provider.approve(txn, wrong)
    assert (refused.status, refused.tries_left) == ("wrong", 4)
    assert oauth_connections(rig.store) == []
    assert not any(line.startswith("Connected:") for line in rig.lines)
    assert rig.provider.approve(txn, real).status == "ok", "the right code still works after a wrong try"


def test_deny_redirects_with_access_denied_and_the_same_state_and_ends_the_sign_in(rig):
    client = registered(rig)
    txn = txn_of(authorize(rig, client))
    q = query_of(rig.provider.deny(txn))
    assert q["error"] == "access_denied" and q["state"] == "state-123" and "code" not in q
    assert rig.provider.approve(txn, "AAAA-AAAA").status == "unknown"
    assert rig.provider.deny(txn) is None
    assert oauth_connections(rig.store) == []


# ---------------------------------------------------------------- 6. the token
def test_the_right_verifier_gives_a_pair_of_tokens_for_an_hour(rig):
    done = pair(rig)
    r = rig.client.post(
        "/token",
        data={
            "client_id": done.client["client_id"],
            "grant_type": "authorization_code",
            "code": done.auth_code,
            "code_verifier": VERIFIER,
            "redirect_uri": CHATGPT,
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["access_token"] and body["refresh_token"] and body["expires_in"] == 3600
    assert body["token_type"].lower() == "bearer"


def test_a_wrong_verifier_is_invalid_grant_and_a_changed_redirect_is_refused(rig):
    from support_signin import exchange

    bad = pair(rig)
    r = exchange(rig, bad, verifier="w" * 60)
    assert r.status_code in {400, 401} and error_of(r) == "invalid_grant", r.text
    moved = pair(rig, redirects=(CHATGPT, "https://chatgpt.com/connector/oauth/other"))
    r = exchange(rig, moved, redirect="https://chatgpt.com/connector/oauth/other")
    assert r.status_code in {400, 401} and "access_token" not in r.text
    assert exchange(rig, pair(rig)).status_code == 200, "the same flow with the right values goes through"


def test_an_authorization_code_lives_120_seconds(rig):
    from support_signin import exchange

    late = pair(rig)
    rig.clock.advance(121)
    r = exchange(rig, late)
    assert r.status_code in {400, 401} and error_of(r) == "invalid_grant"
    ontime = pair(rig)
    rig.clock.advance(119)
    assert exchange(rig, ontime).status_code == 200


def test_a_code_used_twice_fails_the_second_time_and_ends_the_grant_of_the_first(rig):
    from support_signin import exchange

    done = pair(rig)
    first = tokens(rig, done)
    assert verify(rig.provider, first["access_token"]) is not None
    again = exchange(rig, done)
    assert again.status_code in {400, 401} and error_of(again) == "invalid_grant"
    assert verify(rig.provider, first["access_token"]) is None, "replaying a code ends the grant it produced"
    assert refresh(rig, done.client, first["refresh_token"]).status_code in {400, 401}


# ---------------------------------------------------------------- 7. refresh
def test_a_refresh_gives_a_new_pair_and_the_old_refresh_token_is_then_refused(rig):
    done = pair(rig)
    first = tokens(rig, done)
    r = refresh(rig, done.client, first["refresh_token"])
    assert r.status_code == 200, r.text
    second = r.json()
    assert second["access_token"] != first["access_token"] and second["refresh_token"] != first["refresh_token"]
    assert verify(rig.provider, second["access_token"]) is not None
    again = refresh(rig, done.client, first["refresh_token"])
    assert again.status_code in {400, 401} and error_of(again) == "invalid_grant"


def test_presenting_a_rotated_refresh_token_ends_the_whole_grant(rig):
    done = pair(rig)
    first = tokens(rig, done)
    second = refresh(rig, done.client, first["refresh_token"]).json()
    assert verify(rig.provider, second["access_token"]) is not None, "before the reuse the newest token works"
    assert refresh(rig, done.client, first["refresh_token"]).status_code in {400, 401}
    assert verify(rig.provider, second["access_token"]) is None
    assert verify(rig.provider, first["access_token"]) is None
    assert refresh(rig, done.client, second["refresh_token"]).status_code in {400, 401}


def test_another_clients_refresh_token_is_invalid_grant_and_the_owner_can_still_use_it(rig):
    done = pair(rig)
    other = registered(rig)
    first = tokens(rig, done)
    r = refresh(rig, other, first["refresh_token"])
    assert r.status_code in {400, 401} and error_of(r) == "invalid_grant"
    assert refresh(rig, done.client, first["refresh_token"]).status_code == 200


# ---------------------------------------------------------------- 8. verifying a token
def test_a_valid_access_token_names_its_connection_and_the_connector_resource(rig):
    done = pair(rig)
    got = verify(rig.provider, tokens(rig, done)["access_token"])
    assert got is not None
    (one,) = oauth_connections(rig.store)
    assert got.claims["intendora_connection"] == one["id"]
    assert got.resource == RESOURCE
    assert got.subject.startswith("pair:")
    assert verify(rig.provider, "itdo_a_" + "x" * 43) is None, "an unknown token is simply not valid"


def test_disconnecting_the_ai_ends_its_tokens_at_once(rig):
    done = pair(rig)
    got = tokens(rig, done)
    (one,) = oauth_connections(rig.store)
    assert verify(rig.provider, got["access_token"]) is not None
    mod("ops.connections").revoke_ai(rig.store, {"connection_id": one["id"]}, actor="person", via="web")
    assert verify(rig.provider, got["access_token"]) is None
    assert refresh(rig, done.client, got["refresh_token"]).status_code in {400, 401}


def test_an_access_token_expires_at_an_hour_and_the_refresh_token_still_works(rig):
    done = pair(rig)
    got = tokens(rig, done)
    rig.clock.advance(3599)
    assert verify(rig.provider, got["access_token"]) is not None
    rig.clock.advance(2)
    assert verify(rig.provider, got["access_token"]) is None
    r = refresh(rig, done.client, got["refresh_token"])
    assert r.status_code == 200 and verify(rig.provider, r.json()["access_token"]) is not None


# ---------------------------------------------------------------- 9. a restart
def test_tokens_and_clients_survive_a_restart(rig):
    done = pair(rig)
    got = tokens(rig, done)
    later = restarted(rig)
    assert verify(later.provider, got["access_token"]) is not None
    assert run(later.provider.get_client(done.client["client_id"])) is not None
    r = refresh(later, done.client, got["refresh_token"])
    assert r.status_code == 200, r.text
    assert verify(later.provider, r.json()["access_token"]) is not None


def test_a_restart_forgets_a_sign_in_that_was_waiting(rig):
    client = registered(rig)
    txn = txn_of(authorize(rig, client))
    later = restarted(rig)
    assert later.provider.pending(txn) is None
    assert txn_of(authorize(later, client)), "the AI starts again and is let in"


# ---------------------------------------------------------------- 10. files
def test_the_state_folder_holds_no_token_no_code_and_is_private(rig):
    done = pair(rig, method="client_secret_post")
    got = tokens(rig, done)
    files = every_file_bytes(rig.state_dir)
    assert files and any(done.client["client_id"].encode() in blob for blob in files), "the registration is on disk"
    secrets_ = [got["access_token"], got["refresh_token"], done.auth_code, done.code, done.code.replace("-", "")]
    for secret in secrets_:
        assert all(secret.encode() not in blob for blob in files), f"a secret of {len(secret)} characters is on disk"
    assert stat.S_IMODE(rig.state_dir.stat().st_mode) == 0o700


# ---------------------------------------------------------------- 11. re-pairing
def test_pairing_the_same_client_again_reuses_its_connection_until_it_is_disconnected(rig):
    first = pair(rig)
    again = sign_in(rig, first.client)
    assert again.approval.status == "ok"
    (one,) = oauth_connections(rig.store)
    mod("ops.connections").revoke_ai(rig.store, {"connection_id": one["id"]}, actor="person", via="web")
    third = sign_in(rig, first.client)
    assert third.approval.status == "ok"
    both = oauth_connections(rig.store)
    assert len(both) == 2
    old, new = sorted(both, key=lambda c: bool(c.get("revoked_at")) is False)
    assert old["id"] == one["id"] and old.get("revoked_at") and not new.get("revoked_at")
    assert verify(rig.provider, tokens(rig, third)["access_token"]).claims["intendora_connection"] == new["id"]


# ---------------------------------------------------------------- 12. the writing default
def test_when_pairing_does_not_approve_writes_the_new_connection_is_read_only(rig, monkeypatch):
    monkeypatch.setattr(mod("signin"), "PAIRING_APPROVES_WRITES", False)
    for name in ("signin.provider", "ops.connections"):
        monkeypatch.setattr(mod(name), "PAIRING_APPROVES_WRITES", False, raising=False)
    pair(rig)
    (one,) = oauth_connections(rig.store)
    assert one["read_only"] is True and not one.get("approved_at")


# ---------------------------------------------------------------- 13. nothing secret in a response or a log
def test_no_code_or_token_reaches_a_response_or_a_log(rig):
    logs = DebugLogs().start()
    try:
        logging.getLogger("intendora.probe_signin").info("probe-marker")
        done = pair(rig, method="client_secret_post")
        got = tokens(rig, done)
        refreshed = refresh(rig, done.client, got["refresh_token"]).json()
        verify(rig.provider, refreshed["access_token"])
        authorize(rig, done.client, resource="https://evil.example.org/mcp")
    finally:
        logs.stop()
    text = logs.text()
    assert "probe-marker" in text, "the capture works, so silence below means something"
    code = done.code
    private = [code, code.replace("-", ""), done.auth_code]
    for secret in private:
        assert secret not in text, f"a secret of {len(secret)} characters reached a log"
        assert all(secret not in body for body in rig.seen), f"a secret of {len(secret)} characters reached a response"
    for secret in (got["access_token"], got["refresh_token"], refreshed["access_token"], refreshed["refresh_token"]):
        assert secret not in text
    assert len(rig.seen) >= 5
    assert any(code in line for line in rig.lines), "the one place the code appears is the shown line"
