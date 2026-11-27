"""Connected AIs: one `:Connection` record each (architecture 7.5, AD-13; plan 5b).

A private token is made once, shown once and kept only as its SHA-256 hash. A signed-in (oauth) AI appears as waiting for
approval and is read-only until the person approves it. A connection change writes no event: the record's own times are its
history. Nothing here prints, logs or puts a token in a refusal: a refusal never repeats what the caller typed.
"""

import hashlib
import re
import secrets
from urllib.parse import urlparse

from intendora import queries as q
from intendora.ops import NotFound, Refused, ids
from intendora.ops.context import context_for

TOKEN_PREFIX = "itd_"
NAME_MAX = 40
UNKNOWN_TEXT = "This AI is not known to Intendora."
DISCONNECTED_TEXT = "This AI was disconnected in Intendora."
UNAPPROVED_TEXT = "This AI is not approved yet. Approve it in Intendora, under Connected AIs, then say go on."
READ_ONLY_TEXT = "This AI may read but not write. Change it in Intendora, under Connected AIs."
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


def _public(props):
    """The record as a door may show it: never the hash, and whether it waits for the person's approval."""
    record = {k: v for k, v in props.items() if k != "token_hash"}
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


def ensure_oauth_connection(store, *, client_id, subject, name, provider, now=None):
    """The `(client_id, subject)` connection, made read-only and unapproved the first time it is seen."""

    def job(tx):
        found = tx.query(q.GET_OAUTH_CONNECTION, {"client_id": client_id, "subject": subject})
        if found:
            row = found[0]["props"]
            changes = {}
            if row.get("name") == "AI" and name != "AI":  # only the last-resort name is replaced
                changes.update(name=name, provider=provider)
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
            "read_only": True,
            "created_at": stamp,
        }
        tx.query(q.CREATE_CONNECTION, {"props": props})
        return _public(props)

    return store.transaction(job)


def pair_connection(store, *, client_id, name, provider, read_only, now=None):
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
        if not read_only:
            props["approved_at"] = stamp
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
