"""The one-time sign-in code: one per pending sign-in, shown only through `show`, kept only as a SHA-256 digest.

The rule: the code is never logged; its one copy outside memory is the line appended to the owner-only file `log_path` names, for a person whose program runs in the background; it is returned only by `live`, for the owner's own page on the local port (GR30), from memory; a typed text is normalised (upper case, no spaces or dashes), hashed and compared with `hmac.compare_digest`. A code lives ten minutes, works once, dies after five wrong tries, and new codes are rationed per client and overall.
"""

import hashlib
import hmac
import os
import secrets

CODE_SECONDS = 600
MAX_WRONG = 5
CODES_PER_CLIENT_PER_HOUR = 3
CODES_PER_HOUR = 30
ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ23456789"
HOUR = 3600
PRIVATE_MODE = 0o600


def _digest(text):
    normal = "".join(ch for ch in text.upper() if not ch.isspace() and ch != "-")
    return hashlib.sha256(normal.encode()).digest()


class CodeBook:
    def __init__(self, show, clock, log_path=None):
        self._show = show
        self._log_path = log_path
        self._clock = clock
        self._records = {}  # txn_id -> {digest, expires_at, wrong, label}
        self._by_client = {}  # client_id -> [timestamps]
        self._all = []

    def _live(self, txn_id, now):
        record = self._records.get(txn_id)
        if record is not None and now >= record["expires_at"]:
            del self._records[txn_id]
            return None
        return record

    def issue(self, txn_id, client_id, label):
        now = self._clock()
        if self._live(txn_id, now) is not None:
            return "live", 0
        self._all = [t for t in self._all if now - t < HOUR]
        mine = [t for t in self._by_client.get(client_id, []) if now - t < HOUR]
        self._by_client[client_id] = mine
        waits = []
        if len(mine) >= CODES_PER_CLIENT_PER_HOUR:
            waits.append(mine[-CODES_PER_CLIENT_PER_HOUR] + HOUR - now)
        if len(self._all) >= CODES_PER_HOUR:
            waits.append(self._all[-CODES_PER_HOUR] + HOUR - now)
        if waits:
            return "wait", max(waits)
        code = "".join(secrets.choice(ALPHABET) for _ in range(8))
        shown = f"{code[:4]}-{code[4:]}"
        self._records[txn_id] = {
            "digest": _digest(code),
            "expires_at": now + CODE_SECONDS,
            "wrong": 0,
            "label": label,
            "shown": shown,
        }
        mine.append(now)
        self._all.append(now)
        line = f"Sign-in code for {label}: {shown} (works once, for 10 minutes)"
        self._show(line)
        self._append_to_log(line)
        return "shown", 0

    def _append_to_log(self, line):
        """Append `line` to the log file, made for its owner alone; a file that cannot be written never stops the sign-in."""
        if self._log_path is None:
            return
        try:
            fd = os.open(self._log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, PRIVATE_MODE)
            try:
                if hasattr(os, "fchmod"):
                    os.fchmod(fd, PRIVATE_MODE)
                os.write(fd, (line + "\n").encode())
            finally:
                os.close(fd)
        except OSError:
            pass

    def check(self, txn_id, text):
        record = self._live(txn_id, self._clock())
        if record is None:
            return "none", 0
        if hmac.compare_digest(record["digest"], _digest(text)):
            del self._records[txn_id]
            return "ok", MAX_WRONG - record["wrong"]
        record["wrong"] += 1
        left = MAX_WRONG - record["wrong"]
        if left <= 0:
            del self._records[txn_id]
            self._show(f"The sign-in code for {record['label']} was tried wrong {MAX_WRONG} times and no longer works.")
            return "spent", 0
        return "wrong", left

    def live(self):
        """The codes that still work, as `(label, code, seconds left)`: memory only, so a used, spent or expired code is gone."""
        now = self._clock()
        found = []
        for txn_id in list(self._records):
            record = self._live(txn_id, now)
            if record is not None:
                found.append((record["label"], record["shown"], max(0, int(record["expires_at"] - now))))
        return found

    def forget(self, txn_id):
        self._records.pop(txn_id, None)
