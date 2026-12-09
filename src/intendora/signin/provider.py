"""The own sign-in provider: Intendora's OAuth server for an AI app that pairs with a code shown on the terminal.

It subclasses FastMCP's `OAuthProvider`, so the MCP SDK's own handlers serve the protocol (metadata, registration, PKCE S256, exact
redirect match, the token endpoint). What lives here is only what the SDK leaves to a provider: where clients and grants are kept,
the limits on registering, single-use authorization codes, refresh rotation with reuse detection, the one-time code of a sign-in, and
binding every token to one `:Connection` record.

The rule: a token or a code is kept only as a SHA-256 digest, and nothing here logs, writes or returns one except the response that
hands a new token to its owner and the `show` line that carries the sign-in code.
"""

import hashlib
import hmac
import json
import math
import re
import secrets
from contextvars import ContextVar
from dataclasses import dataclass, field
from urllib.parse import urlparse

import anyio.to_thread
from fastmcp.server.auth import AccessToken, OAuthProvider
from fastmcp.server.auth.auth import ClientRegistrationOptions
from key_value.aio.stores.filetree import (
    FileTreeStore,
    FileTreeV1CollectionSanitizationStrategy,
    FileTreeV1KeySanitizationStrategy,
)
from mcp.server.auth.provider import (
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from starlette.responses import JSONResponse
from starlette.routing import Route

from intendora import queries as q
from intendora import signin
from intendora.ops import connections
from intendora.signin import page
from intendora.signin.code import CodeBook

HOUR = 3600
AUTH_CODE_SECONDS = 120
ACCESS_SECONDS = 3600
REFRESH_SECONDS = 30 * 24 * HOUR
PENDING_SECONDS = 600
IDLE_CLIENT_SECONDS = 24 * HOUR
SPENT_CODE_SECONDS = HOUR
ENDED_GRANT_KEEP_SECONDS = 30 * 24 * HOUR
MAX_CLIENTS = 50
REGISTRATIONS_PER_HOUR = 20
MAX_PENDING = 20
MAX_CSRF = 5
MAX_REDIRECTS = 5
NAME_MAX = 100
ACCESS_PREFIX = "itdo_a_"
REFRESH_PREFIX = "itdo_r_"
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
MCP_PATH = "/mcp"


def _digest(secret):
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _display_name(client_name, host):
    """The name an AI registered under, with every character that could bend a terminal line dropped, else its host, else `AI`."""
    cleaned = re.sub(r"[^\w .:@()-]", "", str(client_name or "")).strip()[: connections.NAME_MAX]
    return cleaned or host or "AI"


@dataclass
class Approval:
    status: str  # ok | wrong | spent | none | unknown
    tries_left: int = 0
    redirect: str | None = None


@dataclass
class _Pending:
    client_id: str
    name: str
    host: str
    params: AuthorizationParams
    created_at: float
    raw_name: str = ""
    csrf: list = field(default_factory=list)  # sha256 of the form tokens given out, the last MAX_CSRF


_slot = ContextVar("intendora_registration_slot", default=None)


class _RegistrationLimit:
    """The `/register` route, behind the limiter: a refused request is a 429 with `Retry-After`, never read by the SDK's handler."""

    def __init__(self, app, provider):
        self.app = app
        self.provider = provider

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return
        slot = {"held": False}
        token = _slot.set(slot)
        try:
            wait = await self.provider.registration_wait()
            if wait:
                refusal = JSONResponse(
                    {
                        "error": "temporarily_unavailable",
                        "error_description": "Too many registrations. Try again later.",
                    },
                    status_code=429,
                    headers={"Retry-After": str(wait), "Cache-Control": "no-store"},
                )
                await refusal(scope, receive, send)
                return
            await self.app(scope, receive, send)
        finally:
            _slot.reset(token)
            self.provider.release_slot(slot)


class PairingProvider(OAuthProvider):
    def __init__(self, store, settings, codes=None):
        super().__init__(
            base_url=settings.base_url,
            client_registration_options=ClientRegistrationOptions(
                enabled=True, valid_scopes=[signin.SCOPE], default_scopes=[signin.SCOPE]
            ),
        )
        self.store = store
        self.settings = settings
        self.codes = codes or CodeBook(settings.show, settings.clock, settings.code_log)
        self._base = settings.base_url.rstrip("/")
        self._resource = self._base + MCP_PATH
        state = settings.state_dir
        state.mkdir(parents=True, exist_ok=True)
        state.chmod(0o700)
        self.files = FileTreeStore(
            data_directory=state,
            key_sanitization_strategy=FileTreeV1KeySanitizationStrategy(state),
            collection_sanitization_strategy=FileTreeV1CollectionSanitizationStrategy(state),
        )
        self._pending = {}  # txn_id -> _Pending; in memory only
        self._approved = {}  # sha256(authorization code) -> (AuthorizationCode, grant dict); in memory only
        self._spent = {}  # sha256(authorization code) -> (grant id, time spent)
        self._granted = set()  # client ids that were approved, until the grant is on disk
        self._registrations = []
        self._rotating = set()
        self._clients = None  # the index of registered clients, loaded once; changed only without an await in between
        self._reserved = 0  # registrations let through the limiter and not yet in the index

    def _now(self):
        return self.settings.clock()

    # ---------------------------------------------------------------- routes
    def get_routes(self, mcp_path=None):
        self._resource = self._base + (mcp_path or MCP_PATH)
        routes = []
        for route in super().get_routes(mcp_path):
            if isinstance(route, Route) and route.path == "/register":
                route = Route(route.path, endpoint=_RegistrationLimit(route.app, self), methods=route.methods)
            routes.append(route)
        return [*routes, *page.routes(self)]

    # ---------------------------------------------------------------- the kept state
    async def _get(self, collection, key):
        return await self.files.get(key, collection=collection)

    async def _put(self, collection, key, value):
        await self.files.put(key, value, collection=collection)

    async def _load_index(self):
        if self._clients is None:
            loaded = (await self._get("index", "clients")) or {"clients": {}}
            if self._clients is None:
                self._clients = loaded["clients"]
        return self._clients

    async def _save_index(self):
        await self._put("index", "clients", {"clients": dict(self._clients)})

    def release_slot(self, slot):
        if slot.get("held"):
            slot["held"] = False
            self._reserved -= 1

    async def registration_wait(self):
        """Seconds a registration must wait (0 when it may go on). A request let through holds a slot until its client is in the index.

        Everything from the checks to the reservation runs with no await, so requests that arrive together cannot all see room.
        """
        clients = await self._load_index()
        now = self._now()
        gone = [
            client_id
            for client_id, row in clients.items()
            if not row.get("granted")
            and client_id not in self._granted
            and now - row["registered_at"] >= IDLE_CLIENT_SECONDS
        ]
        for client_id in gone:
            del clients[client_id]
        self._registrations = [t for t in self._registrations if now - t < HOUR]
        if len(self._registrations) >= REGISTRATIONS_PER_HOUR:
            wait = max(1, math.ceil(self._registrations[0] + HOUR - now))
        elif len(clients) + self._reserved >= MAX_CLIENTS:
            wait = HOUR
        else:
            wait = 0
            self._registrations.append(now)
            self._reserved += 1
            slot = _slot.get()
            if slot is not None:
                slot["held"] = True
        for client_id in gone:
            await self.files.delete(client_id, collection="clients")
        if gone:
            await self._save_index()
        return wait

    # ---------------------------------------------------------------- clients
    async def get_client(self, client_id):
        row = await self._get("clients", client_id) if isinstance(client_id, str) and client_id else None
        return OAuthClientInformationFull.model_validate(row) if row else None

    def _redirect_allowed(self, address):
        try:
            parts = urlparse(address)
            host = (parts.hostname or "").lower()
            _ = parts.port  # a bad port raises here, and is refused below
        except ValueError:
            return False
        if parts.username or parts.password or parts.fragment:
            return False
        if parts.scheme == "https":
            return host in self.settings.redirect_hosts
        return parts.scheme == "http" and host in LOOPBACK_HOSTS

    async def register_client(self, client_info):
        addresses = [str(u) for u in client_info.redirect_uris or []]
        if len(addresses) > MAX_REDIRECTS or len(client_info.client_name or "") > NAME_MAX:
            raise RegistrationError(
                "invalid_client_metadata",
                f"At most {MAX_REDIRECTS} redirect addresses and a {NAME_MAX}-character name.",
            )
        if not addresses or not all(self._redirect_allowed(a) for a in addresses):
            raise RegistrationError(
                "invalid_redirect_uri", "Every redirect address must be one of the supported AI apps, or a local one."
            )
        clients = await self._load_index()
        clients[client_info.client_id] = {"registered_at": self._now(), "granted": False}
        self.release_slot(_slot.get() or {})
        await self._put("clients", client_info.client_id, client_info.model_dump(mode="json"))
        await self._save_index()

    async def _mark_granted(self, client_id):
        clients = await self._load_index()
        if client_id in clients and not clients[client_id].get("granted"):
            clients[client_id]["granted"] = True
            await self._save_index()

    # ---------------------------------------------------------------- a sign-in waiting for its code
    def _live_pending(self, txn_id):
        now = self._now()
        for key in [k for k, p in self._pending.items() if now - p.created_at >= PENDING_SECONDS]:
            del self._pending[key]
            self.codes.forget(key)
        return self._pending.get(txn_id) if isinstance(txn_id, str) else None

    async def authorize(self, client, params):
        if params.resource is not None and params.resource.rstrip("/") != self._resource:
            raise AuthorizeError("invalid_target", "This sign-in is only for the Intendora connector.")
        self._live_pending("")
        if len(self._pending) >= MAX_PENDING:
            raise AuthorizeError(
                "temporarily_unavailable", "Too many sign-ins are waiting. Try again in a few minutes."
            )
        host = (urlparse(str(params.redirect_uri)).hostname or "").lower()
        txn_id = secrets.token_urlsafe(24)
        self._pending[txn_id] = _Pending(
            client.client_id,
            _display_name(client.client_name, host),
            host,
            params,
            self._now(),
            raw_name=str(client.client_name or host or "AI"),
        )
        return f"{self._base}/consent?txn_id={txn_id}"

    def pending(self, txn_id):
        found = self._live_pending(txn_id)
        return {"client_name": found.name, "redirect_host": found.host} if found else None

    def asker(self, txn_id):
        """`(the name the AI registered, the host its answer goes to)` of a live sign-in, for the page (which escapes it); else None."""
        found = self._live_pending(txn_id)
        return (found.raw_name, found.host) if found else None

    def new_csrf(self, txn_id):
        """A fresh form token for a live sign-in; only its digest is kept, the last few."""
        found = self._live_pending(txn_id)
        token = secrets.token_urlsafe(32)
        if found is not None:
            found.csrf = [*found.csrf, _digest(token)][-MAX_CSRF:]
        return token

    def csrf_ok(self, txn_id, token):
        found = self._live_pending(txn_id)
        if found is None or not token:
            return False
        digest, ok = _digest(token), False
        for kept in found.csrf:  # no early exit: the time does not say which digest matched
            ok |= hmac.compare_digest(kept, digest)
        return ok

    def issue_code(self, txn_id):
        found = self._live_pending(txn_id)
        if found is None:
            return "unknown", 0
        return self.codes.issue(txn_id, found.client_id, f"{found.name} ({found.host})")

    def deny(self, txn_id):
        found = self._live_pending(txn_id)
        if found is None:
            return None
        del self._pending[txn_id]
        self.codes.forget(txn_id)
        return construct_redirect_uri(
            str(found.params.redirect_uri), error="access_denied", state=found.params.state, iss=str(self.issuer_url)
        )

    def approve(self, txn_id, text):
        found = self._live_pending(txn_id)
        if found is None:
            return Approval("unknown")
        status, left = self.codes.check(txn_id, text if isinstance(text, str) else "")
        if status != "ok":
            return Approval(status, left if status == "wrong" else 0)
        del self._pending[txn_id]
        self._forget_old_codes()
        read_only = not signin.PAIRING_APPROVES_WRITES
        record = connections.pair_connection(
            self.store,
            client_id=found.client_id,
            name=found.name,
            provider=connections.provider_for(str(found.params.redirect_uri), found.name),
            read_only=read_only,
            app=connections.app_of_address(found.params.redirect_uri),
        )
        params = found.params
        grant = {
            "id": secrets.token_urlsafe(16),
            "client_id": found.client_id,
            "connection_id": record["id"],
            "resource": self._resource,
        }
        code = secrets.token_urlsafe(32)
        self._approved[_digest(code)] = (
            AuthorizationCode(
                code="-",
                scopes=params.scopes or [signin.SCOPE],
                expires_at=self._now() + AUTH_CODE_SECONDS,
                client_id=found.client_id,
                code_challenge=params.code_challenge,
                redirect_uri=params.redirect_uri,
                redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
                resource=self._resource,
                subject=f"pair:{found.client_id}",
            ),
            grant,
        )
        self._granted.add(found.client_id)
        self.settings.show(
            f"Connected: {found.name} ({found.host}). Disconnect it any time on the page, under Connected AIs."
        )
        redirect = construct_redirect_uri(
            str(params.redirect_uri), code=code, state=params.state, iss=str(self.issuer_url)
        )
        return Approval("ok", left, redirect)

    def _forget_old_codes(self):
        now = self._now()
        for key in [k for k, (c, _) in self._approved.items() if now >= c.expires_at]:
            del self._approved[key]
        for key in [k for k, (_, t) in self._spent.items() if now - t >= SPENT_CODE_SECONDS]:
            del self._spent[key]

    # ---------------------------------------------------------------- grants and tokens
    async def _end_grant(self, grant_id):
        row = await self._get("grants", grant_id) or {}
        if row.get("ended") and "ended_at" in row:
            return
        await self._put("grants", grant_id, {**row, "ended": True, "ended_at": int(self._now())})

    async def sweep(self):
        """Delete what the sign-in no longer needs: expired access and refresh records, grants that ended 30 or more days ago.

        A rotated refresh token that has not expired stays: presenting it again is how reuse ends the whole grant.
        """
        await anyio.to_thread.run_sync(self._sweep_files, self._now())

    def _sweep_files(self, now):
        root = self.settings.state_dir
        for collection, gone in (
            ("access", lambda v: now >= v["expires_at"]),
            ("refresh", lambda v: now >= v["expires_at"]),
            (
                "grants",
                lambda v: bool(v.get("ended")) and "ended_at" in v and now - v["ended_at"] >= ENDED_GRANT_KEEP_SECONDS,
            ),
        ):
            for path in (root / collection).glob("*.json"):
                try:
                    if gone(json.loads(path.read_text())["value"]):
                        path.unlink(missing_ok=True)
                except (OSError, ValueError, KeyError, TypeError):
                    continue

    async def _grant_is_live(self, grant_id):
        row = await self._get("grants", grant_id)
        if not row or row.get("ended"):
            return None
        connection = await anyio.to_thread.run_sync(self.store.query, q.GET_CONNECTION, {"id": row["connection_id"]})
        if not connection or connection[0]["props"].get("revoked_at"):
            return None
        return row

    async def load_authorization_code(self, client, authorization_code):
        key = _digest(authorization_code)
        if key in self._spent:  # the same code again: whatever it produced is ended (RFC 6749 4.1.2)
            await self._end_grant(self._spent[key][0])
            return None
        found = self._approved.get(key)
        if found is None or found[0].client_id != client.client_id:
            return None
        if self._now() >= found[0].expires_at:
            del self._approved[key]
            return None
        return found[0].model_copy(update={"code": authorization_code})

    async def _issue(self, grant_id, client_id, scopes):
        await self.sweep()
        access, refresh = ACCESS_PREFIX + secrets.token_urlsafe(32), REFRESH_PREFIX + secrets.token_urlsafe(32)
        now = int(self._now())
        await self._put(
            "access",
            _digest(access),
            {"grant_id": grant_id, "client_id": client_id, "scopes": scopes, "expires_at": now + ACCESS_SECONDS},
        )
        await self._put(
            "refresh",
            _digest(refresh),
            {
                "grant_id": grant_id,
                "client_id": client_id,
                "scopes": scopes,
                "expires_at": now + REFRESH_SECONDS,
                "access_hash": _digest(access),
                "rotated": False,
            },
        )
        return OAuthToken(
            access_token=access,
            token_type="Bearer",
            expires_in=ACCESS_SECONDS,
            refresh_token=refresh,
            scope=" ".join(scopes),
        )

    async def exchange_authorization_code(self, client, authorization_code):
        key = _digest(authorization_code.code)
        found = self._approved.pop(key, None)  # no await before this: two exchanges of one code cannot both win
        if found is None:
            raise TokenError("invalid_grant", "Authorization code not found or already used.")
        code, grant = found
        self._spent[key] = (grant["id"], self._now())
        await self._put("grants", grant["id"], {k: v for k, v in grant.items() if k != "id"} | {"ended": False})
        await self._mark_granted(client.client_id)
        return await self._issue(grant["id"], client.client_id, code.scopes)

    async def load_refresh_token(self, client, refresh_token):
        if not isinstance(refresh_token, str) or not refresh_token.startswith(REFRESH_PREFIX):
            return None
        row = await self._get("refresh", _digest(refresh_token))
        if row is None or row["client_id"] != client.client_id:
            return None
        if row["rotated"]:  # an old refresh token again: the whole grant ends (OAuth 2.1 reuse detection)
            await self._end_grant(row["grant_id"])
            return None
        if self._now() >= row["expires_at"] or await self._grant_is_live(row["grant_id"]) is None:
            return None
        return RefreshToken(
            token=refresh_token,
            client_id=row["client_id"],
            scopes=row["scopes"],
            expires_at=row["expires_at"],
            resource=self._resource,
            subject=f"pair:{row['client_id']}",
        )

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        key = _digest(refresh_token.token)
        if key in self._rotating:
            raise TokenError("invalid_grant", "Refresh token already used.")
        self._rotating.add(key)
        try:
            row = await self._get("refresh", key)
            if row is None or row["rotated"]:
                raise TokenError("invalid_grant", "Refresh token already used.")
            await self._put("refresh", key, {**row, "rotated": True})
            await self.files.delete(row["access_hash"], collection="access")
            return await self._issue(row["grant_id"], client.client_id, scopes)
        finally:
            self._rotating.discard(key)

    async def load_access_token(self, token):
        if not isinstance(token, str) or not token.startswith(ACCESS_PREFIX):
            return None
        row = await self._get("access", _digest(token))
        if row is None or self._now() >= row["expires_at"]:
            return None
        grant = await self._grant_is_live(row["grant_id"])
        if grant is None or grant["resource"] != self._resource:
            return None
        return AccessToken(
            token=token,
            client_id=row["client_id"],
            scopes=row["scopes"],
            expires_at=row["expires_at"],
            resource=grant["resource"],
            subject=f"pair:{row['client_id']}",
            claims={"intendora_connection": grant["connection_id"]},
        )

    async def revoke_token(self, token):
        """Not offered as an endpoint (Disconnect on the page is the revocation); here so the provider is complete."""
        for collection in ("access", "refresh"):
            row = await self._get(collection, _digest(token.token))
            if row:
                await self._end_grant(row["grant_id"])
