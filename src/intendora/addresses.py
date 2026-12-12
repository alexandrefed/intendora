"""The three addresses a person is given (GR29): the app, the connector and your graph.

The app is the page a phone opens: the public address when the public port serves the page to signed-in phones, else the optional
`INTENDORA_APP_URL` (for an install whose page lives elsewhere, such as a Tailscale address). The connector is the address AIs use, the
public address ending in `/mcp`. Your graph is the store folder. An address that is not known is None, never a guess.
"""

import os
from urllib.parse import urlsplit

from intendora.ops import Invalid

APP_URL = "INTENDORA_APP_URL"


def app_url(env=None):
    """The address `INTENDORA_APP_URL` names, without a trailing slash; None when it is not set. Anything but http(s) and a host is refused."""
    value = (os.environ if env is None else env).get(APP_URL, "").strip().rstrip("/")
    if not value:
        return None
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.query or parts.fragment:
        raise Invalid(
            "the_app_address_is_http_and_a_host",
            f"{APP_URL} is an address such as https://name.example.org, with a host name.",
            "app_url",
        )
    return value


def build(store, *, phones_base=None, connector=None, env=None):
    """`{app, connector, graph, here}`: the app's address, the connector's (ends in /mcp), the store folder's path and, once the app is served,
    the page's address on this computer itself (`serve` fills `here`)."""
    return {"app": app_url(env) or phones_base, "connector": connector, "graph": str(store.path), "here": None}


def of(store):
    """What the app built for this store; a store no app has served has only its folder."""
    return getattr(store, "addresses", None) or {"app": None, "connector": None, "graph": str(store.path), "here": None}
