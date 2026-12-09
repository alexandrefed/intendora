"""Phone sessions: a phone signs in once with a code shown on the terminal, then holds a long-lived cookie (plan 2.2, 2.5, 3).

The rule: the token is never kept, logged or listed; only its SHA-256 digest is the key of a record. The one-time code goes through
`show` alone (its own `CodeBook`, so a phone never spends the AI sign-in budget). The CSRF value is derived from the token, never stored.
"""

import base64
import hashlib
import hmac
import math
import re
import secrets
from dataclasses import dataclass

from key_value.aio.stores.filetree import (
    FileTreeStore,
    FileTreeV1CollectionSanitizationStrategy,
    FileTreeV1KeySanitizationStrategy,
)

from intendora.signin import OwnSignin
from intendora.signin.code import CodeBook

IDLE_SECONDS = 90 * 24 * 3600
RENEW_SECONDS = 24 * 3600
MAX_PHONES = 10
MAX_PENDING = 10
PENDING_SECONDS = 600
SESSION_PREFIX = "itdo_p_"
COOKIE = "__Host-intendora-phone"
PLAIN_COOKIE = "intendora-phone"
PAIR_COOKIE = "__Host-intendora-pair"
PLAIN_PAIR_COOKIE = "intendora-pair"
WARNING = "Type it only on your own phone. If you did not ask for it, ignore it."
MAX_TOKEN = 200

_DEVICES = (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Macintosh", "Mac"), ("Mac OS X", "Mac"),
            ("Windows", "Windows"), ("Linux", "Linux"))  # fmt: skip
_BROWSERS = (("EdgiOS", "Edge"), ("EdgA", "Edge"), ("Edg/", "Edge"), ("SamsungBrowser", "Samsung Internet"),
             ("FxiOS", "Firefox"), ("Firefox", "Firefox"), ("CriOS", "Chrome"), ("Chrome", "Chrome"), ("Safari", "Safari"))  # fmt: skip


def _digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _first(table, text):
    return next((name for needle, name in table if needle in text), None)


@dataclass
class Phone:
    id: str
    label: str
    created_at: float
    last_seen_at: float
    renew: bool


class PhoneSessions:
    def __init__(self, settings: OwnSignin, codes=None):
        self.settings = settings
        self.codes = codes or CodeBook(settings.show, settings.clock, settings.code_log)
        self._base = settings.base_url.rstrip("/")
        state = settings.state_dir
        state.mkdir(parents=True, exist_ok=True)
        state.chmod(0o700)
        self.files = FileTreeStore(
            data_directory=state,
            key_sanitization_strategy=FileTreeV1KeySanitizationStrategy(state),
            collection_sanitization_strategy=FileTreeV1CollectionSanitizationStrategy(state),
        )
        self._pending = {}  # pair_key -> (label, started_at); in memory only

    def _now(self):
        return self.settings.clock()

    # ---------------------------------------------------------------- the label
    def label_for(self, user_agent, device):
        agent = str(user_agent or "")
        what = _first(_DEVICES, agent) or "a device"
        browser = _first(_BROWSERS, agent) or "a browser"
        where = re.sub(r"[^0-9A-Fa-f.:]", "", str(device or ""))[:45]
        return f"a phone ({what}, {browser}{', from ' + where if where else ''})"

    # ---------------------------------------------------------------- signing in
    def _sweep(self, now):
        for key in [k for k, (_, at) in self._pending.items() if now - at >= PENDING_SECONDS]:
            del self._pending[key]
            self.codes.forget(key)

    def start(self, pair_key, device, user_agent):
        now = self._now()
        self._sweep(now)
        if pair_key in self._pending:
            return "shown", 0  # a reload of the page: the code on the terminal is still the one
        if len(self._pending) >= MAX_PENDING:
            return "busy", 0
        label = self.label_for(user_agent, device)
        status, seconds = self.codes.issue(pair_key, device or pair_key, label)
        if status == "wait":
            return "wait", math.ceil(seconds)
        if status == "shown":
            # GR45: the newest code of a phone is the one the computer's page shows; its older one stops working
            for key in [k for k, (older, _) in self._pending.items() if older == label]:
                del self._pending[key]
                self.codes.forget(key)
            self._pending[pair_key] = (label, now)
            self.settings.show(WARNING)
        return "shown", 0

    async def check(self, pair_key, text):
        self._sweep(self._now())
        status, left = self.codes.check(pair_key, text if isinstance(text, str) else "")
        if status == "wrong":
            return "wrong", left, None
        pending = self._pending.pop(pair_key, None)
        if status != "ok":
            return status, 0, None
        if pending is None:
            return "none", 0, None
        if len(await self.listing()) >= MAX_PHONES:
            return "full", 0, None
        token = SESSION_PREFIX + secrets.token_urlsafe(32)
        now = self._now()
        record = {
            "id": secrets.token_hex(4),
            "label": pending[0],
            "base": self._base,
            "created_at": now,
            "last_seen_at": now,
        }
        digest = _digest(token)
        await self.files.put(digest, record, collection="phones")
        index = await self._index()
        index[record["id"]] = digest
        await self._save_index(index)
        return "ok", left, token

    # ---------------------------------------------------------------- the kept records
    async def _index(self):
        return dict((await self.files.get("all", collection="phone_index")) or {})

    async def _save_index(self, index):
        await self.files.put("all", index, collection="phone_index")

    async def _drop(self, phone_id, digest):
        await self.files.delete(digest, collection="phones")
        index = await self._index()
        if index.pop(phone_id, None) is not None:
            await self._save_index(index)

    def _alive(self, record, now):
        return record.get("base") == self._base and now - record["last_seen_at"] <= IDLE_SECONDS

    async def verify(self, token):
        if not isinstance(token, str) or not token.startswith(SESSION_PREFIX) or len(token) > MAX_TOKEN:
            return None
        digest = _digest(token)
        record = await self.files.get(digest, collection="phones")
        if not record:
            return None
        now = self._now()
        if not self._alive(record, now):
            await self._drop(record["id"], digest)
            return None
        return Phone(
            record["id"], record["label"], record["created_at"], record["last_seen_at"],
            now - record["last_seen_at"] > RENEW_SECONDS,
        )  # fmt: skip

    async def touch(self, token):
        if await self.verify(token) is None:
            return
        digest = _digest(token)
        record = await self.files.get(digest, collection="phones")
        record["last_seen_at"] = self._now()
        await self.files.put(digest, record, collection="phones")

    async def listing(self):
        now = self._now()
        index = await self._index()
        rows = []
        for phone_id, digest in index.items():
            record = await self.files.get(digest, collection="phones")
            if not record or not self._alive(record, now):
                await self._drop(phone_id, digest)
            else:
                rows.append({k: record[k] for k in ("id", "label", "created_at", "last_seen_at")})
        return sorted(rows, key=lambda r: (r["created_at"], r["id"]))

    async def revoke(self, phone_id):
        index = await self._index()
        digest = index.get(phone_id) if isinstance(phone_id, str) else None
        if digest is None:
            return False
        await self._drop(phone_id, digest)
        return True

    async def revoke_all(self):
        index = await self._index()
        for digest in index.values():
            await self.files.delete(digest, collection="phones")
        await self._save_index({})
        return len(index)

    # ---------------------------------------------------------------- CSRF (plan 2.4)
    def csrf_for(self, token):
        mac = hmac.new(token.encode("utf-8"), b"intendora-csrf", hashlib.sha256).digest()
        return base64.urlsafe_b64encode(mac).rstrip(b"=").decode("ascii")

    def csrf_ok(self, token, sent):
        mine = self.csrf_for(token).encode("ascii")
        theirs = sent.encode("utf-8") if isinstance(sent, str) else b""
        return hmac.compare_digest(mine, theirs)
