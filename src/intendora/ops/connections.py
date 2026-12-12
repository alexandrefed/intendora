"""Connected AIs: one `:Connection` record each.

A private token is made once, shown once and kept only as its SHA-256 hash. A signed-in (oauth) AI of the owner is approved at once (GR30); an old record that is read-only stays so until the person approves it. A connection change writes no event: the record's own times are its
history. Nothing here prints, logs or puts a token in a refusal: a refusal never repeats what the caller typed.
"""

import hashlib
import re
import secrets
from datetime import datetime
from urllib.parse import urlparse

from intendora import queries as q
from intendora import signin
from intendora.ops import NotFound, Refused, ids
from intendora.ops.context import context_for

TOKEN_PREFIX = "itd_"
NAME_MAX = 40
UNKNOWN_TEXT = "This AI is not known to Intendora."
DISCONNECTED_TEXT = "This AI was disconnected in Intendora."
UNAPPROVED_TEXT = "This AI is not approved yet, so nothing was saved. Open your Intendora app, Settings, Connected AIs, approve it, then say go on."
READ_ONLY_TEXT = "This AI may read but not write, so nothing was saved. Open your Intendora app, Settings, Connected AIs, to let it write."
THE_PERSON = (("person", "web"), ("person", "cli"))


def _hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def slug_of(name):
    """The name in lowercase, spaces as dashes, every other character dropped."""
    return re.sub(r"[^a-z0-9-]", "", name.lower().replace(" ", "-"))


def provider_for(client_id, name):
    """`OpenAI` for a client id on chatgpt.com or openai.com, `Anthropic` for claude.ai or anthropic.com, else the name."""
    if (name or "").strip().lower() == "chatgpt":
        return "OpenAI"
    host = (urlparse(client_id or "").hostname or "").lower()
    for domain, provider in (
        ("chatgpt.com", "OpenAI"),
        ("openai.com", "OpenAI"),
        ("claude.ai", "Anthropic"),
        ("anthropic.com", "Anthropic"),
    ):
        if host == domain or host.endswith("." + domain):
            return provider
    return name


APP_HOSTS = (("chatgpt.com", "chatgpt"), ("claude.ai", "claude"))


def app_of_address(address):
    """`chatgpt` or `claude` for an address whose host is that app's (or a subdomain of it), else None. The exact host, never a name or a part of one."""
    host = (urlparse(str(address or "")).hostname or "").lower()
    for domain, app in APP_HOSTS:
        if host == domain or host.endswith("." + domain):
            return app
    return None


def app_of_addresses(addresses):
    """The app of the first registered redirect address that names one, else None."""
    for address in addresses or []:
        found = app_of_address(address)
        if found:
            return found
    return None


def _public(props):
    """The record as a door may show it: never the hash, whether it waits for the person's approval, and which app it is (`app`)."""
    record = {k: v for k, v in props.items() if k != "token_hash"}
    record["app"] = props.get("app")
    record["waiting_for_approval"] = (
        record.get("kind") == "oauth" and not record.get("approved_at") and not record.get("revoked_at")
    )
    return record


def _stamp(query, actor, via, now):
    return context_for(query, actor, via, now=now).clock().isoformat()


def _only_the_person(actor, via, allowed, rule, message):
    if (actor, via) not in allowed:
        raise Refused(rule, message)


def _get(query, connection_id):
    rows = query(q.GET_CONNECTION, {"id": connection_id}) if isinstance(connection_id, str) else []
    return rows[0]["props"] if rows else None


def _free_slug(query, slug):
    """`slug`, or `slug-2`, `slug-3`... when another live connection already has it."""
    taken = {r["slug"] for r in query(q.LIVE_SLUGS)}
    if slug not in taken:
        return slug
    n = 2
    while f"{slug}-{n}" in taken:
        n += 1
    return f"{slug}-{n}"


def connect_ai(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Make a private-token connection. The token is in the result once and nowhere else."""
    del centre, connection  # unused: the signature is fixed by its callers
    _only_the_person(
        actor, via, THE_PERSON, "connecting_an_ai_happens_in_the_app", "Only the person connects an AI, in Intendora."
    )
    name = body.get("name")
    name = name.strip() if isinstance(name, str) else ""
    if not 1 <= len(name) <= NAME_MAX:
        raise Refused("an_ai_name_is_1_to_40_characters", "An AI's name is 1 to 40 characters.", "name")
    slug = slug_of(name)
    if not slug:
        raise Refused("an_ai_name_is_1_to_40_characters", "An AI's name needs at least one letter or digit.", "name")
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)

    def job(tx):
        if slug in {r["slug"] for r in tx.query(q.LIVE_SLUGS)}:
            raise Refused("an_ai_name_is_already_used", "Another connected AI already has this name.", "name")
        stamp = _stamp(tx.query, actor, via, now)
        props = {
            "id": ids.connection_id(),
            "name": name,
            "slug": slug,
            "kind": "token",
            "provider": name,
            "token_hash": _hash(token),
            "read_only": bool(body.get("read_only", False)),
            "created_at": stamp,
            "approved_at": stamp,
        }
        tx.query(q.CREATE_CONNECTION, {"props": props})
        return _public(props)

    record = store.transaction(job)
    return {"ok": True, "result": {"connection": record, "token": token}}


def _latest_disconnected(rows):
    return max(rows, key=lambda r: str(r.get("revoked_at")))


def oauth_connection_of(query, client_id, subject):
    """The one connection a signed-in AI is: its live record, else its most recently disconnected one, else None.

    One rule for every reader (the tool list, a call's caller), so what an AI is offered is what it may do. Reads only."""
    found = [r["props"] for r in query(q.GET_OAUTH_CONNECTION, {"client_id": client_id, "subject": subject})]
    live = [r for r in found if not r.get("revoked_at")]
    if live:
        return live[0]
    return _latest_disconnected(found) if found else None


def record_sign_in(store, client_id, now=None):
    """The provider calls this when it exchanges an authorization code: this registered client signed in now (a refresh never calls it)."""
    store.transaction(
        lambda tx: tx.query(q.RECORD_SIGN_IN, {"client_id": client_id, "at": _stamp(tx.query, "system", "oauth", now)})
    )


def ensure_oauth_connection(store, *, client_id, subject, name, provider, now=None, app=None):
    """The `(client_id, subject)` connection, made the first time it is seen, for the owner's own sign-in only (GR30).

    A new record is approved at once and may write, by the same rule as pair_connection (`signin.PAIRING_APPROVES_WRITES`); an old
    record that is read-only stays so. A disconnected one is never brought back: when this client completed a sign-in (record_sign_in,
    at a code exchange) after the latest Disconnect, a new connection is made as for a first sign-in; otherwise (an old or a
    refreshed token) the call maps to the disconnected record, which the caller refuses."""

    def job(tx):
        found = [r["props"] for r in tx.query(q.GET_OAUTH_CONNECTION, {"client_id": client_id, "subject": subject})]
        live = [r for r in found if not r.get("revoked_at")]
        if not live and found:
            latest = _latest_disconnected(found)
            signed = tx.query(q.GET_SIGN_IN, {"client_id": client_id})
            signed_at = signed[0]["at"] if signed else None
            if not (signed_at and latest.get("revoked_at") and str(signed_at) > str(latest["revoked_at"])):
                return _public(latest)
            found = []  # signed in again after the Disconnect: a new record, below
        if live:
            row = live[0]
            changes = {}
            if row.get("name") == "AI" and name != "AI":  # only the last-resort name is replaced
                changes.update(name=name, provider=provider)
            if app and not row.get("app"):  # the registration's host, read once the sign-in can say it
                changes["app"] = app
            if changes:
                tx.query(q.UPDATE_CONNECTION, {"id": row["id"], "props": changes})
                row = _get(tx.query, row["id"])
            return _public(row)
        stamp = _stamp(tx.query, "system", "oauth", now)
        props = {
            "id": ids.connection_id(),
            "name": name,
            "slug": _free_slug(tx.query, slug_of(name) or "ai"),
            "kind": "oauth",
            "provider": provider,
            "oauth_client_id": client_id,
            "oauth_subject": subject,
            "read_only": not signin.PAIRING_APPROVES_WRITES,
            "created_at": stamp,
        }
        if app:
            props["app"] = app
        _approve_new(props, stamp)
        tx.query(q.CREATE_CONNECTION, {"props": props})
        return _public(props)

    return store.transaction(job)


def _approve_new(props, stamp):
    """A new connection that is not read-only is approved at once: the person's own sign-in is the approval (GR30, one place)."""
    if not props["read_only"]:
        props["approved_at"] = stamp


def pair_connection(store, *, client_id, name, provider, read_only, now=None, app=None):
    """The connection of an AI that signed in with Intendora's own sign-in: the live one paired for this client, else a new one.

    A new record is approved at once unless `read_only` (the person's code is the approval). A disconnected record is never
    reused, so pairing again after Disconnect makes a fresh record and the revoked one stays.
    """

    def job(tx):
        found = tx.query(q.GET_LIVE_PAIRED_CONNECTION, {"client_id": client_id})
        if found:
            return _public(found[0]["props"])
        stamp = _stamp(tx.query, "system", "oauth", now)
        props = {
            "id": ids.connection_id(),
            "name": name,
            "slug": _free_slug(tx.query, slug_of(name) or "ai"),
            "kind": "oauth",
            "provider": provider,
            "oauth_client_id": client_id,
            "oauth_subject": "pair",
            "read_only": bool(read_only),
            "created_at": stamp,
        }
        if app:
            props["app"] = app
        _approve_new(props, stamp)
        tx.query(q.CREATE_CONNECTION, {"props": props})
        return _public(props)

    return store.transaction(job)


def _known(query, body):
    found = _get(query, body.get("connection_id"))
    if found is None:
        raise NotFound(
            "this_connection_is_unknown", UNKNOWN_TEXT, "connection_id"
        )  # never repeats what the caller sent
    return found


def approve_connection(store, body, *, actor, via, now=None, connection=None, centre=None):
    """The person, on the page, approves an AI and says whether it may write."""
    del centre, connection  # unused: the signature is fixed by its callers
    _only_the_person(
        actor,
        via,
        (("person", "web"),),
        "approving_an_ai_happens_in_the_app",
        "Only the person approves an AI, in Intendora, under Connected AIs.",
    )

    def job(tx):
        found = _known(tx.query, body)
        if found.get("revoked_at"):
            raise Refused("this_connection_was_disconnected", DISCONNECTED_TEXT)
        stamp = found.get("approved_at") or _stamp(tx.query, actor, via, now)
        tx.query(
            q.UPDATE_CONNECTION,
            {"id": found["id"], "props": {"approved_at": stamp, "read_only": bool(body.get("read_only", False))}},
        )
        return _public(_get(tx.query, found["id"]))

    return {"ok": True, "result": {"connection": store.transaction(job)}}


def revoke_ai(store, body, *, actor, via, now=None, connection=None, centre=None):
    """The person disconnects an AI. The record stays; a second call writes nothing."""
    del centre, connection  # unused: the signature is fixed by its callers
    _only_the_person(
        actor,
        via,
        THE_PERSON,
        "connecting_an_ai_happens_in_the_app",
        "Only the person disconnects an AI, in Intendora.",
    )

    def job(tx):
        found = _known(tx.query, body)
        if not found.get("revoked_at"):
            tx.query(
                q.UPDATE_CONNECTION, {"id": found["id"], "props": {"revoked_at": _stamp(tx.query, actor, via, now)}}
            )
        return _public(_get(tx.query, found["id"]))

    return {"ok": True, "result": {"connection": store.transaction(job)}}


def list_connections(store):
    """Every connection, never with a hash or a token."""
    return [_public(r["props"]) for r in store.query(q.LIST_CONNECTIONS)]


def connection_for_token(store, token):
    """The live connection whose token this is, else None (unknown or disconnected)."""
    if not isinstance(token, str) or not token:
        return None
    rows = store.query(q.GET_CONNECTION_BY_HASH, {"token_hash": _hash(token)})
    if not rows or rows[0]["props"].get("revoked_at"):
        return None
    return _public(rows[0]["props"])


def writer_check(query, connection_id):
    """Refuse a write by a connection that is unknown, disconnected, not approved yet, or read-only. Writes nothing."""
    found = _get(query, connection_id)
    if found is None:
        raise Refused("this_connection_is_unknown", UNKNOWN_TEXT)
    if found.get("revoked_at"):
        raise Refused("this_connection_was_disconnected", DISCONNECTED_TEXT)
    if found.get("kind") == "oauth" and not found.get("approved_at"):
        raise Refused("this_connection_is_read_only", UNAPPROVED_TEXT)
    if found.get("read_only"):
        raise Refused("this_connection_is_read_only", READ_ONLY_TEXT)


def mark_write(tx, connection_id, stamp):
    tx.query(q.UPDATE_CONNECTION, {"id": connection_id, "props": {"last_write_at": stamp}})


READ_STAMP_SECONDS = 60

REFRESH_SAY = "Intendora was updated since we last spoke, and what I can do in it changed. If something I try seems missing, refresh Intendora in your AI app's connector settings, or start a new conversation."


def tools_changed(store, connection_id, fingerprint):
    """True once when the tool list's fingerprint differs from the one this connection last saw; the first sight of a connection only records it."""

    def job(tx):
        rows = tx.query(q.GET_CONNECTION, {"id": connection_id})
        if not rows or rows[0]["props"].get("revoked_at"):
            return False
        seen = rows[0]["props"].get("tools_seen")
        if seen == fingerprint:
            return False
        tx.query(q.UPDATE_CONNECTION, {"id": connection_id, "props": {"tools_seen": fingerprint}})
        return seen is not None

    return store.transaction(job)


def mark_read(store, connection_id, now=None):
    """Stamp `last_read_at` after a successful read: when it is empty or at least a minute old. Writes no event and moves no `Meta.seq`."""

    def job(tx):
        rows = tx.query(q.GET_CONNECTION, {"id": connection_id})
        if not rows or rows[0]["props"].get("revoked_at"):
            return
        stamp = _stamp(tx.query, "person", "web", now)
        last = rows[0]["props"].get("last_read_at")
        if last is not None:
            before = last if isinstance(last, datetime) else datetime.fromisoformat(str(last))
            if (datetime.fromisoformat(stamp) - before).total_seconds() < READ_STAMP_SECONDS:
                return
        tx.query(q.UPDATE_CONNECTION, {"id": connection_id, "props": {"last_read_at": stamp}})

    store.transaction(job)
