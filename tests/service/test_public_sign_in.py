"""Slice 11b-1: Sign in with GitHub, in the same door as the private tokens. Written by the tester; the builder never edits tests/.

Pins acceptance checks 1 and 2 (its `save_draft` and `skip_session` half: the write tool of a newly signed-in AI is refused until the person
approves it, shown here with a throwaway write tool because 5c is not merged), 6 and 7 (the sign-in is the owner's only; a private token and
a signed-in token are two doors into one connector) and the no-secret rule over every response and every log line at INFO.

Names the builder must implement (plan section 3, the 11b-1 contract; "derived" marks the tester's reading where the plan is silent):

    intendora.mcp.auth.build_auth(store, *, env=os.environ, public_auth=None, owner_github_id=None)
        all seven variables set (INTENDORA_PUBLIC_BASE_URL, INTENDORA_OWNER_GITHUB_ID, INTENDORA_OAUTH_STATE_DIR, INTENDORA_GITHUB_CLIENT_ID,
        INTENDORA_GITHUB_CLIENT_SECRET, INTENDORA_JWT_SIGNING_KEY, INTENDORA_STORAGE_ENCRYPTION_KEY): the sign-in is on and the result is
        `MultiAuth(server=<GitHubProvider>, verifiers={"intendora-tokens": IntendoraTokens(store)})`; none set: `IntendoraTokens(store)`
        alone; some set: raises `Invalid("the_public_sign_in_needs_every_setting", ...)` naming each missing variable and never a value
        (derived: a blank value counts as missing, as in the trial). `public_auth` is a stand-in token source used in place of the
        GitHubProvider, with `owner_github_id` (derived: given, it needs none of the seven).
        the GitHubProvider is the trial's: scope `read:user`, the two ChatGPT redirect addresses, the Fernet-encrypted file store in
        INTENDORA_OAUTH_STATE_DIR
    intendora.mcp.auth.public_base_url() -> the INTENDORA_PUBLIC_BASE_URL value without a trailing slash (derived: "gives the value")
    a token WITHOUT the `intendora_connection` claim is a public token: its `sub` must be the owner's id (an AuthMiddleware, and again in
        the wrapper). Another `sub`, or none, sees an empty tool list and every call is refused `This connector belongs to one person.`
    the wrapper, on the owner's public token, calls `connections.ensure_oauth_connection(client_id=<original client id>, subject=<sub>,
        name=<registered client's name, else the client id's host, else "AI">, provider=<provider_for>)` and acts as that connection:
        caller `{connection: c-..., actor: agent:<slug>, via: ai:<connection id>}`; the connection is read-only with no approved_at until
        `approve_connection`; the write tools are hidden from its tool list until then (derived: a connection that may not write does not
        see them, as for a private token)
    (derived) a disconnected sign-in connection is not made again by the next call: the same record answers, refused as disconnected

The five session tools of 5c are not in this tree. A tool that writes is therefore a throwaway module added to a COPY of the connector
package (`note`, through the operations' own writer check), and a tool that reads is `peek`; both return the caller they were given.
After 5c is merged the lead can add the real `save_draft` and `read_session_script` to the same arms.
"""

import json
import logging
from pathlib import Path

import pytest
from fastmcp.server.auth import MultiAuth
from fastmcp.server.auth.providers.github import GitHubProvider
from fastmcp.server.auth.providers.jwt import StaticTokenVerifier
from support_connector_serve import connect, forget_copies, make_store, refusal_in, run_client, text_of
from support_public_sign_in import (
    BASE,
    CHATGPT_REDIRECTS,
    CONNECTOR,
    DEVICE_RULE,
    FAKE_CLIENT_ID,
    FAKE_CLIENT_SECRET,
    FAKE_JWT_KEY,
    HOST,
    NOSUB_TOKEN,
    OTHER_ID,
    OTHER_TOKEN,
    OWNER_CLIENT,
    OWNER_ID,
    OWNER_REFUSAL,
    OWNER_TOKEN,
    PERSON,
    PLAIN_CLIENT,
    PRIVATE_RULE,
    SEVEN,
    InfoLogs,
    body_of,
    connections,
    door_app,
    door_client,
    initialize,
    mcp_headers,
    oauth_connections,
    put_env,
    rule_of,
    serve_stand_in,
    sign_in_env,
    stand_in,
    via,
)

from conftest import mod

PLAIN_TOKEN = "static-plain-client-token-DO-NOT-LEAK-ddd444"
UNAPPROVED_TEXT = "This AI is not approved yet, so nothing was saved. Open your Intendora app, Settings, Connected AIs, approve it, then say go on."


# ---------------------------------------------------------------- build_auth
def build(store, **kw):
    return mod("mcp.auth").build_auth(store, **kw)


@pytest.fixture
def store(tmp_path):
    s = make_store(tmp_path / "store")
    yield s
    s.close()


def test_with_none_of_the_seven_set_the_connector_takes_private_tokens_only(store):
    assert type(build(store, env={})).__name__ == "IntendoraTokens"
    assert not isinstance(build(store, env={}), MultiAuth)


def test_with_all_seven_set_the_sign_in_is_on_beside_the_private_tokens(store, tmp_path):
    env = sign_in_env(tmp_path)
    auth = build(store, env=env)
    assert isinstance(auth, MultiAuth)
    assert isinstance(auth.server, GitHubProvider)
    assert [type(v).__name__ for v in auth.verifiers] == ["IntendoraTokens"]
    assert Path(env["INTENDORA_OAUTH_STATE_DIR"]).is_dir(), "the state folder is made when the provider is built"
    assert auth.required_scopes == ["read:user"] or auth.server.required_scopes == ["read:user"]


def test_the_environment_is_the_default_source_of_the_seven(store, tmp_path, monkeypatch):
    put_env(monkeypatch, sign_in_env(tmp_path))
    assert isinstance(build(store), MultiAuth)
    put_env(monkeypatch, {})
    assert not isinstance(build(store), MultiAuth)
    assert mod("mcp.auth").public_base_url is not None


def test_the_public_base_url_is_the_variable_without_a_trailing_slash(tmp_path, monkeypatch):
    put_env(monkeypatch, sign_in_env(tmp_path))
    assert mod("mcp.auth").public_base_url() == BASE
    put_env(monkeypatch, sign_in_env(tmp_path, INTENDORA_PUBLIC_BASE_URL=BASE + "/"))
    assert mod("mcp.auth").public_base_url() == BASE


@pytest.mark.parametrize("missing", SEVEN)
def test_a_missing_setting_refuses_by_name_and_never_shows_a_value(store, tmp_path, missing):
    env = sign_in_env(tmp_path, **{missing: None})
    assert missing not in env and len(env) == 6
    with pytest.raises(mod("ops").Invalid) as caught:
        build(store, env=env)
    exc = caught.value
    assert exc.rule == "the_public_sign_in_needs_every_setting"
    text = f"{exc.message} {exc.rule} {exc.path}"
    assert missing in text
    for name, value in env.items():
        assert value not in text, f"the refusal repeated the value of {name}"
        assert name not in text, f"the refusal named {name}, which is set"


def test_several_missing_settings_are_all_named(store, tmp_path):
    full = sign_in_env(tmp_path)
    three = {k: full[k] for k in SEVEN[:3]}
    with pytest.raises(mod("ops").Invalid) as caught:
        build(store, env=three)
    for name in SEVEN[3:]:
        assert name in caught.value.message
    for value in three.values():
        assert value not in caught.value.message


def test_a_blank_setting_counts_as_missing_derived(store, tmp_path):
    with pytest.raises(mod("ops").Invalid) as caught:
        build(store, env=sign_in_env(tmp_path, INTENDORA_GITHUB_CLIENT_SECRET="   "))
    assert caught.value.rule == "the_public_sign_in_needs_every_setting"
    assert "INTENDORA_GITHUB_CLIENT_SECRET" in caught.value.message


def test_a_stand_in_sign_in_takes_the_place_of_the_provider_derived(store):
    source = stand_in()
    auth = build(store, env={}, public_auth=source, owner_github_id=OWNER_ID)
    assert isinstance(auth, MultiAuth) and auth.server is source
    assert [type(v).__name__ for v in auth.verifiers] == ["IntendoraTokens"]


# ---------------------------------------------------------------- the real provider at the door (no network)
@pytest.fixture
def real(tmp_path, monkeypatch):
    """`start(**app_kw)` -> (store, app, env): the real app with the real GitHubProvider, built on invented settings."""
    made = []
    env = sign_in_env(tmp_path)
    put_env(monkeypatch, env)

    def start(**kw):
        s = make_store(tmp_path / f"real-{len(made)}")
        made.append(s)
        return s, door_app(s, **kw), env

    yield start
    for s in made:
        s.close()


PUBLIC = via(CONNECTOR, HOST)  # what Caddy and Tailscale Serve send: the VPS's address, the public name


def register(c, redirects, **more):
    return c.post(
        "/register",
        json={
            "redirect_uris": redirects,
            "client_name": "test client",
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
        },
        headers={**PUBLIC, **more},
    )


def test_the_authorization_server_metadata_names_the_public_address(real):
    _s, app, _env = real()
    with door_client(app) as c:
        r = c.get("/.well-known/oauth-authorization-server", headers=PUBLIC)
    assert r.status_code == 200
    m = r.json()
    assert m["issuer"] == BASE + "/"
    assert m["authorization_endpoint"] == f"{BASE}/authorize"
    assert m["token_endpoint"] == f"{BASE}/token"
    assert m["registration_endpoint"] == f"{BASE}/register"
    assert m["code_challenge_methods_supported"] == ["S256"]
    assert m["scopes_supported"] == ["read:user"]


def test_the_protected_resource_metadata_is_for_the_connector_path_only(real):
    _s, app, _env = real()
    with door_client(app) as c:
        ok = c.get("/.well-known/oauth-protected-resource/mcp", headers=PUBLIC)
        bare = c.get("/.well-known/oauth-protected-resource", headers=via(CONNECTOR))
        bare_public_from_here = c.get("/.well-known/oauth-protected-resource", headers={"Host": HOST})
        bare_here = c.get("/.well-known/oauth-protected-resource")
    assert ok.status_code == 200
    assert ok.json()["resource"] == f"{BASE}/mcp"
    assert ok.json()["authorization_servers"] == [BASE + "/"]
    assert (
        bare.status_code == 403 and rule_of(bare) == DEVICE_RULE
    )  # the VPS may not even ask: it is not one of the eight
    assert bare_public_from_here.status_code == 404
    assert bare_here.status_code == 404  # twin: this machine, the private Host: nothing is there either


def test_a_call_without_a_token_is_401_and_points_at_the_resource_metadata(real):
    _s, app, _env = real()
    with door_client(app) as c:
        r = c.post("/mcp", json={}, headers=mcp_headers(None, **PUBLIC))
    assert r.status_code == 401
    www = r.headers["www-authenticate"]
    assert www.startswith("Bearer")
    assert f'resource_metadata="{BASE}/.well-known/oauth-protected-resource/mcp"' in www


@pytest.mark.parametrize("redirect", CHATGPT_REDIRECTS)
def test_registration_accepts_the_two_chatgpt_redirects(real, redirect):
    _s, app, _env = real()
    with door_client(app) as c:
        r = register(c, [redirect])
    assert r.status_code == 201
    assert r.json()["client_id"] and r.json()["redirect_uris"] == [redirect]


@pytest.mark.parametrize(
    "bad",
    [
        "https://evil.example.org/cb",
        "https://chatgpt.com.evil.example.org/connector/oauth/abc",
        "http://chatgpt.com/connector/oauth/abc",
        "https://chatgpt.com/somewhere/else",
    ],
)
def test_registration_refuses_any_other_redirect(real, bad):
    _s, app, _env = real()
    with door_client(app) as c:
        r = register(c, [bad])
        mixed = register(c, [CHATGPT_REDIRECTS[0], bad])
    assert r.status_code == 400 and r.json()["error"] == "invalid_redirect_uri"
    assert mixed.status_code == 400


def test_the_registered_clients_are_kept_encrypted_in_the_state_folder(real):
    _s, app, env = real()
    with door_client(app) as c:
        assert register(c, [CHATGPT_REDIRECTS[0]]).status_code == 201
    files = [p for p in Path(env["INTENDORA_OAUTH_STATE_DIR"]).rglob("*") if p.is_file()]
    assert files, "the registration was not kept in the state folder"
    for path in files:
        data = path.read_bytes()
        assert b"connector_platform_oauth_redirect" not in data, f"{path.name} holds a client in the clear"
        assert FAKE_CLIENT_SECRET.encode() not in data and FAKE_JWT_KEY.encode() not in data


CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def authorize_params(client_id, resource):
    return {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": CHATGPT_REDIRECTS[0],
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
        "state": "state-123",
        "resource": resource,
        "scope": "read:user",
    }


def consent_page(c, client_id):
    import re

    r = c.get("/authorize", params=authorize_params(client_id, BASE + "/mcp"), headers=PUBLIC)
    assert r.status_code == 302 and r.headers["location"].startswith(f"{BASE}/consent?txn_id=")
    page = c.get(r.headers["location"].replace(BASE, ""), headers=PUBLIC)
    assert page.status_code == 200
    cookie = page.headers["set-cookie"].split(";")[0]
    txn = re.search(r'name="txn_id" value="([^"]+)"', page.text).group(1)
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    return cookie, {"txn_id": txn, "csrf_token": csrf, "submit": "true"}


def test_authorize_with_the_wrong_resource_is_refused_and_with_the_right_one_goes_on_to_consent(real):
    from urllib.parse import parse_qs, urlsplit

    _s, app, _env = real()
    with door_client(app) as c:
        cid = register(c, [CHATGPT_REDIRECTS[0]]).json()["client_id"]
        wrong = c.get("/authorize", params=authorize_params(cid, "https://evil.example.org/mcp"), headers=PUBLIC)
        right = c.get("/authorize", params=authorize_params(cid, BASE + "/mcp"), headers=PUBLIC)
    q = parse_qs(urlsplit(wrong.headers["location"]).query)
    assert wrong.status_code == 302 and q["error"] == ["invalid_target"] and "code" not in q
    assert right.status_code == 302 and right.headers["location"].startswith(f"{BASE}/consent?txn_id=")


def test_consent_goes_to_github_only_when_approved_with_its_cookie_and_token(real):
    from urllib.parse import parse_qs, urlsplit

    _s, app, _env = real()
    with door_client(app) as c:
        cid = register(c, [CHATGPT_REDIRECTS[0]]).json()["client_id"]
        cookie, form = consent_page(c, cid)
        approve = {**form, "action": "approve"}
        no_cookie = c.post("/consent", data=approve, headers=PUBLIC)
        bad_csrf = c.post("/consent", data={**approve, "csrf_token": "x" * 43}, headers={**PUBLIC, "Cookie": cookie})
        ok = c.post("/consent", data=approve, headers={**PUBLIC, "Cookie": cookie})
    for refused in (no_cookie, bad_csrf):
        assert not refused.headers.get("location", "").startswith("https://github.com/")
    assert ok.status_code == 302
    gh = urlsplit(ok.headers["location"])
    assert (gh.scheme, gh.netloc, gh.path) == ("https", "github.com", "/login/oauth/authorize")
    q = parse_qs(gh.query)
    assert q["redirect_uri"] == [f"{BASE}/auth/callback"]
    assert q["scope"] == ["read:user"] and q["client_id"] == [FAKE_CLIENT_ID]
    assert q["code_challenge_method"] == ["S256"]


def test_denying_the_consent_never_reaches_github(real):
    _s, app, _env = real()
    with door_client(app) as c:
        cid = register(c, [CHATGPT_REDIRECTS[0]]).json()["client_id"]
        cookie, form = consent_page(c, cid)
        deny = c.post("/consent", data={**form, "action": "deny"}, headers={**PUBLIC, "Cookie": cookie})
    assert not deny.headers.get("location", "").startswith("https://github.com/")


def test_the_private_token_door_still_opens_beside_the_sign_in(real):  # MultiAuth keeps both
    s, app, _env = real()
    token, _cid = connect(s)
    with door_client(app) as c:
        assert initialize(c, token, **via(PERSON)).status_code == 200
        assert initialize(c, token, **PUBLIC).status_code == 403  # and is the private network's, not the public route's
        assert rule_of(initialize(c, token, **PUBLIC)) == PRIVATE_RULE


# ---------------------------------------------------------------- the owner, another account, and no account
@pytest.fixture
def stand(tmp_path):
    """`make(public=None, owner=OWNER_ID)` -> (store, live): the connector copy with `peek` and `note`, the stand-in sign-in on."""
    made = []

    def make(public=None, owner=OWNER_ID):
        s = make_store(tmp_path / f"stand-{len(made)}")
        live, _name = serve_stand_in(s, tmp_path, public=public, owner=owner)
        made.append((live, s))
        return s, live

    yield make
    for live, s in reversed(made):
        live.stop()
        s.close()
    forget_copies()


def session(live, token, *steps):
    """One MCP session as `token` (the connector allows 5 messages a second, so a test spends few of them): each step is `"list"`
    (the sorted tool names) or a tool name (its parsed result). A refused step gives the exception it raised, never raises."""

    async def go(c):
        out = []
        for step in steps:
            try:
                if step == "list":
                    out.append(sorted(t.name for t in await c.list_tools()))
                else:
                    out.append(json.loads(text_of(await c.call_tool(step, {}))))
            except Exception as exc:
                out.append(exc)
        return out

    return run_client(live, token, go)


def approve(store, connection_id, read_only=False):
    mod("ops.connections").approve_connection(
        store, {"connection_id": connection_id, "read_only": read_only}, actor="person", via="web"
    )


def test_gr31_the_owner_lists_every_tool_even_before_he_approves_the_ai(stand, monkeypatch):
    monkeypatch.setattr(mod("signin"), "PAIRING_APPROVES_WRITES", False)  # an old record, waiting for approval
    _s, live = stand()
    (first,) = session(live, OWNER_TOKEN, "list")
    assert "read_method_guide" in first and "peek" in first
    assert "note" in first, "GR31: the list never depends on approval, so an approval needs no reconnect"


def test_another_account_and_no_account_see_nothing_and_are_refused_every_call(stand):
    s, live = stand()
    for token in (OTHER_TOKEN, NOSUB_TOKEN):
        listing, *results = session(live, token, "list", "read_method_guide", "peek", "note")
        assert listing == [], token
        for tool, exc in zip(("read_method_guide", "peek", "note"), results, strict=True):
            assert isinstance(exc, Exception), f"{token} was allowed to call {tool}"
            assert OWNER_REFUSAL in str(exc)
            assert token not in str(exc)
    assert oauth_connections(s) == [], "a refused account must leave no connection behind"
    # twin: the owner, on the same server, is let in
    (mine,) = session(live, OWNER_TOKEN, "peek")
    assert mine["caller"]["via"].startswith("ai:c-")


def test_the_owner_is_whoever_the_owner_setting_names(stand):
    _s, live = stand(owner=OTHER_ID)
    listing, mine = session(live, OTHER_TOKEN, "list", "peek")
    assert "peek" in listing and mine["caller"]["via"].startswith("ai:c-")
    listing, exc = session(live, OWNER_TOKEN, "list", "peek")
    assert listing == [] and isinstance(exc, Exception) and OWNER_REFUSAL in str(exc)


def test_the_first_public_call_makes_one_approved_connection_that_may_write_and_acts_as_it(
    stand,
):  # GR30: it was read-only and unapproved
    s, live = stand()
    assert oauth_connections(s) == []
    first, second = session(live, OWNER_TOKEN, "peek", "peek")
    caller = first["caller"]
    (made,) = oauth_connections(s)
    assert made["id"].startswith("c-") and caller["connection"] == made["id"]
    assert caller["via"] == f"ai:{made['id']}"
    assert caller["actor"] == f"agent:{made['slug']}"
    assert made["kind"] == "oauth" and made["read_only"] is False and made.get("approved_at")
    assert made["oauth_client_id"] == OWNER_CLIENT and made["oauth_subject"] == OWNER_ID
    assert (
        made["name"] == "chatgpt.com" and made["provider"] == "OpenAI"
    )  # the client id's host; no registered name to read here
    assert second["caller"]["connection"] == made["id"], "a second call is the same connection"
    # and so is a call in another session
    (again,) = session(live, OWNER_TOKEN, "peek")
    assert again["caller"]["connection"] == made["id"]
    assert len(oauth_connections(s)) == 1
    assert connections(s) == oauth_connections(s), "the sign-in made nothing but its own connection"


def test_gr30_the_owners_signed_in_ai_writes_at_once_with_no_approval(stand):
    s, live = stand()
    wrote, listing = session(live, OWNER_TOKEN, "note", "list")
    (made,) = oauth_connections(s)
    assert wrote["caller"]["connection"] == made["id"] and "note" in listing
    assert made.get("approved_at") and made["read_only"] is False and made.get("last_write_at")


def test_an_old_signed_in_ai_is_read_only_until_the_person_approves_it_then_may_write(
    stand, monkeypatch
):  # GR30: a record made before it
    monkeypatch.setattr(mod("signin"), "PAIRING_APPROVES_WRITES", False)
    s, live = stand()
    guide, exc = session(live, OWNER_TOKEN, "read_method_guide", "note")
    assert guide["guide"], "reading works at once"
    (made,) = oauth_connections(s)
    assert isinstance(exc, Exception), "an unapproved AI wrote"
    error = refusal_in(exc)
    assert error["rule"] == "this_connection_is_read_only"
    assert error["message"] == UNAPPROVED_TEXT
    assert not oauth_connections(s)[0].get("last_write_at"), "a refused write left a mark"
    # the person approves it, on the page
    approve(s, made["id"])
    wrote, listing = session(live, OWNER_TOKEN, "note", "list")
    assert wrote["caller"]["via"] == f"ai:{made['id']}" and wrote["caller"]["connection"] == made["id"]
    (after,) = oauth_connections(s)
    assert after["id"] == made["id"] and after.get("approved_at") and after.get("last_write_at")
    assert "note" in listing, "an approved AI is offered the writing tool"
    # approved as read-only: reads yes, writes no, and the refusal is the read-only one, not the approval one
    approve(s, made["id"], read_only=True)
    exc, listing = session(live, OWNER_TOKEN, "note", "list")
    assert isinstance(exc, Exception) and refusal_in(exc)["rule"] == "this_connection_is_read_only"
    assert "note" in listing, "GR31: the list does not change with approval"


def test_a_disconnected_signed_in_ai_is_not_made_again_by_its_next_call(stand):
    s, live = stand()
    session(live, OWNER_TOKEN, "peek")
    (made,) = oauth_connections(s)
    approve(s, made["id"])
    mod("ops.connections").revoke_ai(s, {"connection_id": made["id"]}, actor="person", via="web")
    (exc,) = session(live, OWNER_TOKEN, "note")
    assert isinstance(exc, Exception) and refusal_in(exc)["rule"] == "this_connection_was_disconnected"
    assert len(oauth_connections(s)) == 1, "signing in again must not bring a disconnected AI back as a fresh one"
    assert oauth_connections(s)[0]["id"] == made["id"] and oauth_connections(s)[0].get("revoked_at")


def test_two_clients_of_the_owner_are_two_connections_and_a_client_with_no_host_is_named_ai(stand):
    source = StaticTokenVerifier(
        tokens={
            OWNER_TOKEN: {"client_id": OWNER_CLIENT, "scopes": [], "sub": OWNER_ID},
            PLAIN_TOKEN: {"client_id": PLAIN_CLIENT, "scopes": [], "sub": OWNER_ID},
        }
    )
    s, live = stand(public=source)
    (first,) = session(live, OWNER_TOKEN, "peek")
    (second,) = session(live, PLAIN_TOKEN, "peek")
    assert first["caller"]["connection"] != second["caller"]["connection"]
    by_client = {c["oauth_client_id"]: c for c in oauth_connections(s)}
    assert set(by_client) == {OWNER_CLIENT, PLAIN_CLIENT}
    assert (by_client[OWNER_CLIENT]["name"], by_client[OWNER_CLIENT]["provider"]) == ("chatgpt.com", "OpenAI")
    assert by_client[PLAIN_CLIENT]["name"] == "AI"
    assert all(c["read_only"] is False and c.get("approved_at") for c in by_client.values())  # GR30


def test_a_private_token_and_a_signed_in_token_are_two_doors_into_one_connector(stand):
    s, live = stand()
    token, cid = connect(s, name="Walker")
    private, wrote = session(live, token, "list", "note")
    assert {"read_method_guide", "peek", "note"} <= set(private), "a private token is not asked who it is on GitHub"
    assert wrote["caller"]["via"] == f"ai:{cid}"
    (public,) = session(live, OWNER_TOKEN, "peek")
    assert public["caller"]["connection"] != cid
    assert sorted(c["kind"] for c in connections(s)) == ["oauth", "token"]
    with pytest.raises(Exception):  # noqa: B017 - the transport refuses an unknown token before any tool is reached
        session(live, "itd_DO-NOT-LEAK-never-made-0000000000000000", "list")


# ---------------------------------------------------------------- nothing secret anywhere
def test_no_secret_or_token_reaches_a_response_or_an_info_log_on_the_real_provider(real):
    s, app, env = real()
    token, _cid = connect(s, name="Walker")
    logs = InfoLogs().start()
    seen = []
    try:
        logging.getLogger("intendora.probe_11b1").info("probe-marker")
        with door_client(app) as c:
            seen.append(c.post("/mcp", json={}, headers=mcp_headers(None, **PUBLIC)))
            seen.append(initialize(c, token, **PUBLIC))  # refused: the private token on the public route
            seen.append(initialize(c, token, **via(PERSON)))
            seen.append(initialize(c, "bearer-DO-NOT-LEAK-garbage", **PUBLIC))
            cid = register(c, [CHATGPT_REDIRECTS[0]]).json()["client_id"]
            seen.append(
                c.get("/authorize", params=authorize_params(cid, "https://evil.example.org/mcp"), headers=PUBLIC)
            )
            cookie, form = consent_page(c, cid)
            seen.append(c.post("/consent", data={**form, "action": "approve"}, headers={**PUBLIC, "Cookie": cookie}))
            seen.append(c.get("/auth/callback", params={"code": "code-DO-NOT-LEAK", "state": "x"}, headers=PUBLIC))
            seen.append(c.get("/api/connector", headers=via(PERSON)))
            seen.append(c.get("/api/day", headers=PUBLIC))  # the VPS may not open a page: 403
            seen.append(c.get("/api/day", headers=via(PERSON, HOST)))  # the person's device by the public name: 404
    finally:
        logs.stop()
    text = logs.text()
    assert "probe-marker" in text, "the capture works, so silence below means something"
    secrets = [
        env["INTENDORA_GITHUB_CLIENT_SECRET"],
        env["INTENDORA_JWT_SIGNING_KEY"],
        env["INTENDORA_STORAGE_ENCRYPTION_KEY"],
        token,
        "bearer-DO-NOT-LEAK-garbage",
        "code-DO-NOT-LEAK",
    ]
    for secret in secrets:
        assert secret not in text, f"a secret of {len(secret)} characters reached the logs"
        for r in seen:
            assert secret not in body_of(r), (
                f"a secret of {len(secret)} characters reached a response ({r.status_code})"
            )
    assert token[:12] not in text
    assert len(seen) == 10 and {r.status_code for r in seen} >= {401, 403, 404}


def test_no_token_reaches_an_info_log_or_an_error_with_the_stand_in_sign_in(stand):
    s, live = stand()
    token, cid = connect(s)
    logs = InfoLogs().start()
    errors = []
    try:
        logging.getLogger("intendora.probe_11b1").info("probe-marker")
        for who, steps in (
            (OWNER_TOKEN, ("list", "peek", "note")),
            (OTHER_TOKEN, ("list", "peek")),
            (NOSUB_TOKEN, ("list", "note")),
            (token, ("list", "note")),
        ):
            errors += [str(r) for r in session(live, who, *steps) if isinstance(r, Exception)]
        with pytest.raises(Exception) as unknown:
            session(live, "itd_DO-NOT-LEAK-nope", "list")
        errors.append(str(unknown.value))
    finally:
        logs.stop()
    text = logs.text()
    assert "probe-marker" in text
    for secret in (OWNER_TOKEN, OTHER_TOKEN, NOSUB_TOKEN, token, "itd_DO-NOT-LEAK-nope"):
        assert secret not in text, f"a token of {len(secret)} characters reached the logs"
        assert all(secret not in e for e in errors), "a token reached an error text"
        assert secret[:12] not in text
    assert any(
        OWNER_REFUSAL in e for e in errors
    )  # the refusals were real ones, so the silence above is about something


# ---------------------------------------------------------------- serve
class Run:
    """uvicorn.run faked: the keywords, and what the app it was handed answers while the store is still open."""

    def __init__(self):
        self.calls, self.answers = [], {}

    def __call__(self, app, **kw):
        self.calls.append(kw)
        probes = {
            "metadata-through-the-vps": ("/.well-known/oauth-authorization-server", via(CONNECTOR, HOST)),
            "page-through-the-vps": ("/api/day", via(CONNECTOR, HOST)),
            "page-by-the-public-name": ("/api/day", {"Host": HOST}),
            "page-on-this-machine": ("/api/day", {}),
        }
        with door_client(app) as c:
            for name, (path, headers) in probes.items():
                r = c.get(path, headers=headers)
                self.answers[name] = (r.status_code, rule_of(r))


@pytest.fixture
def run(monkeypatch):
    out = Run()
    monkeypatch.setattr(mod("web.app").uvicorn, "run", out)
    return out


def serve(*argv):
    return mod("cli").main(["serve", *map(str, argv)])


def loaded(tmp_path):
    from support_cli import loaded_path

    return loaded_path(tmp_path)


def test_serve_with_three_of_the_seven_set_exits_2_names_the_four_missing_and_listens_nowhere(
    run, tmp_path, monkeypatch, capsys
):
    env = sign_in_env(tmp_path)
    three = {k: env[k] for k in SEVEN[:3]}
    put_env(monkeypatch, three)
    assert serve("--store", loaded(tmp_path)) == 2
    seen = capsys.readouterr()
    text = seen.err
    assert "the_public_sign_in_needs_every_setting" in text
    for name in SEVEN[3:]:
        assert name in text, f"{name} is missing and was not named"
    for name, value in three.items():
        assert value not in seen.out + seen.err, f"the value of {name} was printed"
    for secret in (FAKE_CLIENT_SECRET, FAKE_JWT_KEY, env["INTENDORA_STORAGE_ENCRYPTION_KEY"]):
        assert secret not in seen.out + seen.err
    assert run.calls == [], "uvicorn.run was called although the sign-in settings were not whole"


def test_serve_with_none_of_the_seven_set_reaches_uvicorn(run, tmp_path, monkeypatch):  # the twin
    put_env(monkeypatch, {})
    assert serve("--store", loaded(tmp_path), "--public-host", HOST, "--connector-device", CONNECTOR) == 0
    (kw,) = run.calls
    assert kw["proxy_headers"] is False
    assert run.answers["page-on-this-machine"] == (200, None)


def test_serve_with_all_seven_set_serves_the_sign_in_through_the_public_name(run, tmp_path, monkeypatch):
    put_env(monkeypatch, sign_in_env(tmp_path))
    assert serve("--store", loaded(tmp_path), "--public-host", HOST, "--connector-device", CONNECTOR) == 0
    assert len(run.calls) == 1
    assert run.answers["metadata-through-the-vps"] == (200, None)
    assert run.answers["page-through-the-vps"] == (403, DEVICE_RULE)
    assert run.answers["page-by-the-public-name"] == (404, "no_such_route")
    assert run.answers["page-on-this-machine"] == (200, None)


def test_the_environment_is_read_when_the_app_is_built_not_while_it_serves(tmp_path, monkeypatch):
    """The settings are read once (plan section 3): changing them after the app exists changes nothing."""
    put_env(monkeypatch, sign_in_env(tmp_path))
    s = make_store(tmp_path / "once")
    try:
        app = door_app(s)
        put_env(monkeypatch, {})  # a later change must not matter
        with door_client(app) as c:
            r = c.get("/.well-known/oauth-authorization-server", headers=PUBLIC)
            assert r.status_code == 200 and r.json()["issuer"] == BASE + "/"
    finally:
        s.close()
