"""Ids for what the service creates (AD-15). Node ids come from the file; these are for links and events."""

import secrets
import time

_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"  # base32 that sorts as it reads


def _base32(n, width):
    out = []
    for _ in range(width):
        out.append(_ALPHABET[n & 31])
        n >>= 5
    return "".join(reversed(out))


def link_id():
    return "l-" + "".join(secrets.choice(_ALPHABET) for _ in range(8))


def event_id():
    """`e-` plus the time in milliseconds (so ids sort by time) plus random characters."""
    return "e-" + _base32(int(time.time() * 1000), 10) + "".join(secrets.choice(_ALPHABET) for _ in range(6))


def idempotency_key(prefix):
    return f"{prefix}-" + "".join(secrets.choice(_ALPHABET) for _ in range(20))


def connection_id():
    """`c-` plus eight random characters of the file's base32 alphabet."""
    return "c-" + "".join(secrets.choice(_ALPHABET) for _ in range(8))
