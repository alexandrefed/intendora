"""The service's log file on a Mac: kept small, and clean of sign-in codes.

launchd sends what the service prints to one file and never trims it. When the service starts it cuts an oversize file to its newest
lines (the older ones go to `<name>.1`, replacing the one before), then takes the file over itself, and everything it prints
afterwards passes through `redact`, which hides the secret part of an address or header (a sign-in's `code` and `state`, a token).
"""

import os
import re
import sys

LIMIT = 5 * 1024 * 1024  # the file may grow to this before a start cuts it
KEEP = 1024 * 1024  # and keeps this much of the newest lines
_SECRET = re.compile(
    r"(?P<name>\b(?:code|state|token|access_token|refresh_token|id_token|client_secret|code_verifier)=)[^&\s\"'<>]+"
    r"|(?P<bearer>\bBearer\s+)[A-Za-z0-9._~+/=-]+",
    re.IGNORECASE,
)


def redact(text):
    """`text` with the value of every code, state, token or bearer credential replaced by `...`."""
    return _SECRET.sub(lambda m: (m.group("name") or m.group("bearer")) + "...", text)


def trim(path, limit=LIMIT, keep=KEEP):
    """Cut the file at `path` to the newest whole lines within `keep` bytes when it is over `limit`; the rest goes to `<path>.1`."""
    try:
        size = os.path.getsize(path)
    except OSError:
        return
    if size <= limit:
        return
    with open(path, "rb") as f:
        old = f.read()
    tail = old[-keep:]
    cut = tail.find(b"\n")
    tail = tail[cut + 1 :] if cut != -1 and len(old) > keep else tail
    # the older lines are kept once, in full
    with open(f"{path}.1", "wb") as f:
        f.write(old)
    os.chmod(f"{path}.1", 0o600)
    with open(path, "wb") as f:
        f.write(tail)


class _Clean:
    """A text stream that passes whole lines through `redact` before they reach the file."""

    def __init__(self, handle):
        self._handle = handle
        self._partial = ""
        self.encoding = "utf-8"

    def write(self, text):
        self._partial += text
        *lines, self._partial = self._partial.split("\n")
        if lines:
            self._handle.write("".join(redact(line) + "\n" for line in lines))
        return len(text)

    def flush(self):
        if self._partial:
            self._handle.write(redact(self._partial))
            self._partial = ""
        self._handle.flush()

    def isatty(self):
        return False

    def fileno(self):
        return self._handle.fileno()


def attach(path):
    """Trim the file, open it for appending, and make this process's output go to it through `redact`."""
    path = str(path)
    trim(path)
    handle = os.fdopen(os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", buffering=1, encoding="utf-8")
    for fd in (1, 2):
        os.dup2(handle.fileno(), fd)
    sys.stdout = sys.stderr = _Clean(handle)


def attach_if_stdout_is(path):
    """`attach(path)` only when this process's output already goes to that file (launchd's `StandardOutPath`); True when it did.

    A start run by hand, or by a test, keeps its own output.
    """
    try:
        here, there = os.fstat(1), os.stat(path)
    except OSError:
        return False
    if (here.st_dev, here.st_ino) != (there.st_dev, there.st_ino):
        return False
    attach(path)
    return True
