# ruff: noqa: F811
"""Slice fix-rehearsal-1, finding 2: the ChatGPT connection was named "AI". Written by the tester; the builder never edits tests/.

In the rehearsal the first call of the owner's ChatGPT made a connection with name "AI" and provider "AI" (kind oauth), so the page said "AI wants to connect",
"goes to AI under its terms" and every Keep line said "through AI". The name of a signed-in AI is the name its client registered under; "AI" is the last resort,
for a client that registered nothing and has no host to name it by.

Pinned through the live connector with the stand-in sign-in made to answer `get_client` as the real provider does (an object with `client_name` and `redirect_uris`):
  * a registered `client_name` is the connection's name, and the provider is not "AI" (a client id that is not an address: the provider is the name;
    a client id on chatgpt.com keeps the provider `OpenAI` it had);
  * (derived, an assumption of the tester's: ChatGPT may register with no `client_name` at all, which would explain the rehearsal) a client with no name whose
    registered redirect address is on chatgpt.com is "ChatGPT", provider "OpenAI", never "AI";
  * twins: a client with no registered name, a redirect that names nobody, and a client id that is not an address is still "AI" (what 11b's test already pins);
    a client id on a host keeps the host as its name when nothing was registered; a registered name with characters outside the allowed set is cleaned and still used.
"""

import asyncio
from types import SimpleNamespace

import pytest
from fastmcp.server.auth.providers.jwt import StaticTokenVerifier
from support_11b1 import OWNER_CLIENT, OWNER_ID, OWNER_TOKEN, PLAIN_CLIENT, oauth_connections
from support_11b1 import door_client
from test_public_sign_in_11b import PUBLIC, real, register, session, stand  # noqa: F401  (the fixtures)

from conftest import mod

PLAIN_TOKEN = "static-plain-token-fixreh1-zzz"
CHATGPT_REDIRECT = "https://chatgpt.com/connector/oauth/abc123"
ELSEWHERE_REDIRECT = "https://example.invalid/callback"


class SignInWithRegisteredClients(StaticTokenVerifier):
    """The stand-in sign-in, which also answers `get_client` the way the real provider does for a registered client."""

    def __init__(self, tokens, clients):
        super().__init__(tokens=tokens)
        self._clients = clients

    async def get_client(self, client_id):
        return self._clients.get(client_id)


def source_for(client_id, token, client):
    return SignInWithRegisteredClients(
        {token: {"client_id": client_id, "scopes": [], "sub": OWNER_ID}}, {client_id: client}
    )


def made_by(stand, client_id, token, client):
    s, live = stand(public=source_for(client_id, token, client))
    (first,) = session(live, token, "peek")
    (made,) = oauth_connections(s)
    assert first["caller"]["connection"] == made["id"] and made["oauth_client_id"] == client_id
    return made


def registered(name, redirect=CHATGPT_REDIRECT):
    return SimpleNamespace(client_name=name, redirect_uris=[redirect])


def test_a_client_that_registered_as_chatgpt_is_named_chatgpt_not_ai(stand):
    made = made_by(stand, PLAIN_CLIENT, PLAIN_TOKEN, registered("ChatGPT"))
    assert made["name"] == "ChatGPT"
    assert made["provider"] not in ("AI", None) and made["provider"] in ("ChatGPT", "OpenAI")
    assert made["slug"] == "chatgpt"


def test_a_registered_name_wins_over_the_host_of_a_client_id_on_chatgpt_com_and_the_provider_stays_openai(stand):
    made = made_by(stand, OWNER_CLIENT, OWNER_TOKEN, registered("ChatGPT"))
    assert made["name"] == "ChatGPT" and made["provider"] == "OpenAI"


def test_a_registered_name_is_cleaned_of_odd_characters_and_still_used(stand):
    made = made_by(stand, PLAIN_CLIENT, PLAIN_TOKEN, registered("  My <b>Assistant</b>  "))
    assert made["name"] and made["name"] != "AI" and "<" not in made["name"] and ">" not in made["name"]
    assert "Assistant" in made["name"]


def test_a_client_with_no_registered_name_but_a_chatgpt_redirect_is_chatgpt_openai_derived(stand):
    made = made_by(stand, PLAIN_CLIENT, PLAIN_TOKEN, registered(None))
    assert made["name"] == "ChatGPT" and made["provider"] == "OpenAI"


@pytest.mark.parametrize("client", [None, registered(None, ELSEWHERE_REDIRECT), registered("", ELSEWHERE_REDIRECT)])
def test_a_client_that_registered_nothing_that_names_it_is_still_named_ai(stand, client):
    """The twin of the three above: "AI" is kept as the last resort, so a fix that names everything ChatGPT cannot pass."""
    made = made_by(stand, PLAIN_CLIENT, PLAIN_TOKEN, client)
    assert made["name"] == "AI" and made["provider"] == "AI"


def test_a_client_id_on_a_host_with_no_registered_name_keeps_the_host(stand):
    made = made_by(stand, OWNER_CLIENT, OWNER_TOKEN, registered(None, ELSEWHERE_REDIRECT))
    assert made["name"] == "chatgpt.com" and made["provider"] == "OpenAI"


# ---------------------------------------------------------------- the real provider: the registered name is read back from what ChatGPT registered
def test_the_name_a_client_registered_with_the_real_provider_is_the_name_the_connector_reads_back(real):
    """Regression guard on the seam itself: register as the real provider is asked to, then read the name the way the connector does for a call."""
    from fastmcp.server.auth.auth import AccessToken

    s, app, env = real()
    with door_client(app) as c:
        made = register(c, [CHATGPT_REDIRECT])
        assert made.status_code == 201
        client_id = made.json()["client_id"]
    auth = mod("mcp.auth").build_auth(s, env=env, owner_github_id=OWNER_ID)
    token = AccessToken(token="t", client_id=client_id, scopes=[], claims={"sub": OWNER_ID})
    name = asyncio.run(mod("mcp")._registered_name(auth, token))
    assert name == "test client"  # `register` sends client_name "test client"
