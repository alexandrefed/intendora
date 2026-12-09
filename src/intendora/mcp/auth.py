"""Who may call the connector: a private token the person made (plan 5b), and, when its seven settings are all present, GitHub.

A private token is never kept, logged or returned here; only its hash is looked up, by `connections.connection_for_token`.
The seven settings are read here and nowhere else, once, when the app is built, and no value of them is printed, logged or put in
an error message: a refusal names the variable that is missing, never one that is set.
"""

import base64
import json
import logging
import os
from pathlib import Path

import anyio.to_thread
from cryptography.fernet import Fernet, InvalidToken
from fastmcp.server.auth import AccessToken, MultiAuth, TokenVerifier
from fastmcp.server.auth.providers.github import GitHubProvider
from key_value.aio.stores.filetree import (
    FileTreeStore,
    FileTreeV1CollectionSanitizationStrategy,
    FileTreeV1KeySanitizationStrategy,
)
from key_value.aio.wrappers.encryption import FernetEncryptionWrapper

from intendora.mcp import _consent_page as consent_page
from intendora.ops import Invalid, connections

BASE_URL = "INTENDORA_PUBLIC_BASE_URL"
OWNER = "INTENDORA_OWNER_GITHUB_ID"
STATE_DIR = "INTENDORA_OAUTH_STATE_DIR"
CLIENT_ID = "INTENDORA_GITHUB_CLIENT_ID"
CLIENT_SECRET = "INTENDORA_GITHUB_CLIENT_SECRET"
JWT_KEY = "INTENDORA_JWT_SIGNING_KEY"
ENCRYPTION_KEY = "INTENDORA_STORAGE_ENCRYPTION_KEY"
SETTINGS = (BASE_URL, OWNER, STATE_DIR, CLIENT_ID, CLIENT_SECRET, JWT_KEY, ENCRYPTION_KEY)
REDIRECTS = ["https://chatgpt.com/connector_platform_oauth_redirect", "https://chatgpt.com/connector/oauth/*"]


REGISTERED_CLIENT_CLAIM = "intendora_registered_client_id"


class _Provider(GitHubProvider):
    """The GitHub sign-in, handing its tools the client that registered: the token the proxy returns names only the GitHub account."""

    intendora_store = None  # set by build_auth: where a completed sign-in is recorded

    async def exchange_authorization_code(self, client, authorization_code):
        """The library's exchange, then the record that this registered client signed in now (what lets an AI come back after a Disconnect)."""
        result = await super().exchange_authorization_code(client, authorization_code)
        if self.intendora_store is not None:
            await anyio.to_thread.run_sync(connections.record_sign_in, self.intendora_store, str(client.client_id))
        return result

    async def load_access_token(self, token):
        result = await super().load_access_token(token)
        if result is None:
            return None
        try:
            registered = self.jwt_issuer.verify_token(token).get("client_id")
        except Exception:
            registered = None
        if not registered:
            return result
        return result.model_copy(update={"claims": {**(result.claims or {}), REGISTERED_CLIENT_CLAIM: str(registered)}})


class IntendoraTokens(TokenVerifier):
    def __init__(self, store):
        super().__init__()
        self.store = store

    async def verify_token(self, token):
        found = await anyio.to_thread.run_sync(connections.connection_for_token, self.store, token)
        if found is None:
            return None
        return AccessToken(token=token, client_id=found["id"], scopes=[], claims={"intendora_connection": found["id"]})


def _value(env, name):
    return (env.get(name) or "").strip()


def public_base_url(env=None):
    """The public base address without a trailing slash, or None when it is not set."""
    value = _value(os.environ if env is None else env, BASE_URL).rstrip("/")
    return value or None


def owner_of(auth):
    """The GitHub id of the one person the sign-in admits, as `build_auth` recorded it; None when there is no sign-in."""
    return getattr(auth, "intendora_owner", None)


def _quiet_http_clients():
    """An HTTP client logs the address of each request at INFO, and a sign-in's addresses carry codes: keep them out of the log."""
    for name in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


class _SaysWhenItCannotDecrypt(FernetEncryptionWrapper):
    """A saved sign-in the key cannot open still reads as absent (the person signs in again), but the log now says so, without its content."""

    def _decrypt_value(self, value):
        opened = super()._decrypt_value(value)
        if opened is None and value is not None:
            logging.getLogger(__name__).warning(
                "A saved sign-in record could not be decrypted and was ignored: INTENDORA_STORAGE_ENCRYPTION_KEY may have changed."
            )
        return opened


def _check_saved_records_open(state, fernet):
    """Stop the start when a saved sign-in record exists that the key cannot open (a changed key would silently drop every client)."""
    for path in sorted(state.glob("*/*.json")):
        if path.name.endswith("-info.json"):
            continue
        try:
            sealed = json.loads(path.read_text(encoding="utf-8")).get("value", {}).get("__encrypted_data__")
            if sealed is None:
                continue
            fernet.decrypt(base64.b64decode(sealed, validate=True))
        except (OSError, ValueError, AttributeError):
            continue  # not a record of ours, or not readable: the library's own reading deals with it
        except InvalidToken:
            raise Invalid(
                "the_storage_encryption_key_does_not_open_the_saved_sign_ins",
                f"Saved sign-ins cannot be opened with the key in {ENCRYPTION_KEY}: set it back to the key they were saved with.",
                "environment",
            ) from None


def _provider(env):
    state = Path(_value(env, STATE_DIR))
    try:
        fernet = Fernet(_value(env, ENCRYPTION_KEY))
    except (ValueError, TypeError):
        raise Invalid(
            "the_storage_encryption_key_is_not_a_key", f"{ENCRYPTION_KEY} is not a valid key.", "environment"
        ) from None
    state.mkdir(parents=True, exist_ok=True)
    _check_saved_records_open(state, fernet)
    files = FileTreeStore(
        data_directory=state,
        key_sanitization_strategy=FileTreeV1KeySanitizationStrategy(state),
        collection_sanitization_strategy=FileTreeV1CollectionSanitizationStrategy(state),
    )
    return _Provider(
        client_id=_value(env, CLIENT_ID),
        client_secret=_value(env, CLIENT_SECRET),
        base_url=public_base_url(env),
        required_scopes=["read:user"],
        jwt_signing_key=_value(env, JWT_KEY),
        client_storage=_SaysWhenItCannotDecrypt(key_value=files, fernet=fernet, raise_on_decryption_error=False),
        allowed_client_redirect_uris=REDIRECTS,
    )


def build_auth(store, *, env=os.environ, public_auth=None, owner_github_id=None, own_signin=None):
    """Private tokens alone; with all seven settings (or a stand-in `public_auth` and `owner_github_id`), GitHub beside them.

    Some of the seven set and some not is a refusal that names only the ones missing.
    """
    tokens = IntendoraTokens(store)
    if own_signin is not None:
        if public_auth is not None or any(_value(env, name) for name in SETTINGS):
            raise Invalid(
                "one_sign_in_at_a_time", "Intendora uses its own sign-in or the GitHub one, not both.", "environment"
            )
        from intendora.signin.provider import PairingProvider

        paired = MultiAuth(
            server=PairingProvider(store, own_signin), verifiers={"intendora-tokens": tokens}, required_scopes=[]
        )
        paired.intendora_owner = None
        return paired
    if public_auth is not None:
        owner, server = (str(owner_github_id) if owner_github_id is not None else None), public_auth
    else:
        missing = [name for name in SETTINGS if not _value(env, name)]
        if len(missing) == len(SETTINGS):
            return tokens
        if missing:
            raise Invalid(
                "the_public_sign_in_needs_every_setting",
                f"The public sign-in needs all seven settings; these are missing: {', '.join(missing)}.",
                "environment",
            )
        owner = _value(env, OWNER)
        if not (owner.isascii() and owner.isdigit()):
            raise Invalid(
                "the_owner_github_id_is_digits", f"{OWNER} is the digits of a GitHub account id.", "environment"
            )
        server = _provider(env)
        server.intendora_store = store
        _quiet_http_clients()
    # A private token carries no GitHub scope; the provider checks the scope of its own tokens when it verifies them.
    auth = MultiAuth(server=server, verifiers={"intendora-tokens": tokens}, required_scopes=[])
    auth.intendora_owner = owner
    return auth


consent_page.install()  # the page an AI app's first connection shows is Intendora's (night plan E); the library keeps the flow
