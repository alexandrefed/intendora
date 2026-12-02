"""Which device is calling (step 3, slice 3a): the one place that reads the forwarded address.

Tailscale Serve sits in front of the service and sets `X-Forwarded-For` to the source address of the connection, replacing
any value the client sent. The service listens on loopback only, so a request that carries the header and comes from a
local peer went through Serve, and its device is the LAST entry. A header from any other peer is never believed: a header
can only lower trust. uvicorn's own proxy-header handling is turned off so that this is the only reader.

`Callers` decides the device and who is admitted; `CallerGate` is the ASGI middleware that stores the answer in the scope
and, when the gate is on, refuses every other device on every path before anything else looks at the request.
"""

import ipaddress

from starlette.responses import JSONResponse

from intendora.ops import Refused
from intendora.ops.result import HTTP_STATUS, STATUS_FOR_RULE, error_body

DEVICE_RULE = "this_device_cannot_open_this_grid"
# The connector's own paths: the only ones a connector device (the VPS) reaches, and the only ones the public name answers.
CONNECTOR_PATHS = frozenset(
    {
        "/mcp",
        "/.well-known/oauth-authorization-server",
        "/.well-known/oauth-protected-resource/mcp",
        "/authorize",
        "/token",
        "/register",
        "/consent",
        "/auth/callback",
    }
)
# The connector's logo (decision 0008), which the AI app shows beside the connector: the only files the public way also answers, to GET and HEAD.
LOGO_FILES = frozenset(
    {"/favicon.ico", "/static/icons/icon-192.png", "/static/icons/icon-512.png", "/static/icons/icon-tab.svg"}
)
LOGO_METHODS = frozenset({"GET", "HEAD"})


def normal(address):
    """An address in one spelling: parsed addresses by `ipaddress` (an IPv4-mapped IPv6 one as its IPv4), anything else as it is."""
    text = (address or "").strip()
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return text
    return str(getattr(ip, "ipv4_mapped", None) or ip)


def host_name(raw):
    """The Host header without its port, lowercase: `localhost:8771` -> `localhost`, `[::1]:80` -> `[::1]`."""
    raw = (raw or "").strip().lower()
    if raw.startswith("["):
        end = raw.find("]")
        return raw[: end + 1] if end > 0 else raw
    return raw.rsplit(":", 1)[0] if raw.count(":") == 1 else raw


class Callers:
    """The calling device, and who is admitted. `person_devices=None` means the gate is off: everyone is admitted."""

    def __init__(
        self,
        local_peers=("127.0.0.1", "::1"),
        person_devices=None,
        connector_devices=(),
        public_hosts=(),
        open_connector=False,
        public_port=None,
        open_page=False,
    ):
        self.local_peers = frozenset(normal(p) for p in local_peers)
        self.person_devices = None if person_devices is None else frozenset(normal(d) for d in person_devices)
        self.connector_devices = frozenset(normal(d) for d in connector_devices)
        self.public_hosts = frozenset(h.strip().lower() for h in public_hosts)
        self.open_connector = bool(open_connector)
        self.public_port = public_port
        self.open_page = bool(
            open_page
        )  # phones on: any device is admitted on the public way; the phone door judges it there

    def device_of(self, scope):
        """`(device, through_proxy)` for a request scope."""
        client = scope.get("client")
        peer = normal(client[0]) if client else ""
        if peer in self.local_peers:
            forwarded = [v.decode("latin-1") for k, v in scope.get("headers", ()) if k == b"x-forwarded-for"]
            if forwarded:
                return normal(",".join(forwarded).split(",")[-1]), True
        return peer, False

    def admits(self, device, through_proxy, path=None, public=False):
        """True when the gate is off, or for this machine (a local peer, not through a proxy), or a listed device.

        A connector device is admitted on the eight connector paths only, whatever else lists it: a header can only lower trust.
        With `open_connector` (own sign-in) any device is admitted on those eight paths, as a cloud AI arrives through a tunnel
        from an address nobody listed; every other path keeps the rule above.
        """
        if self.person_devices is None or (self.open_page and public):
            return True
        if self.open_connector and (path in CONNECTOR_PATHS or path in LOGO_FILES):
            return True
        if device in self.connector_devices:
            return (
                path in CONNECTOR_PATHS or path in LOGO_FILES
            )  # the method is judged by PublicPaths: GET and HEAD only
        return device in self.person_devices or (not through_proxy and device in self.local_peers)

    def public_route(self, device, host, through_proxy=False, port=None):
        """True for a request that came by the public way: from a connector device, or under a public host name.

        With `open_connector` also any forwarded request (a tunnel, whatever Host it sends) and any request that arrived on
        `public_port`. Without it the proxy flag and the port are ignored, as before.
        """
        if self.open_connector and (through_proxy or (self.public_port is not None and port == self.public_port)):
            return True
        return device in self.connector_devices or host in self.public_hosts


def refusal_response(device):
    body = error_body(Refused(DEVICE_RULE, f"This device ({device or 'unknown'}) cannot open this grid.", "device"))
    return JSONResponse(body, status_code=STATUS_FOR_RULE.get(DEVICE_RULE) or HTTP_STATUS["refused"])


class CallerGate:
    """Store the device in `scope["state"]`; with the gate on, answer 403 to any device that is not admitted."""

    def __init__(self, app, callers):
        self.app, self.callers = app, callers

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        device, through_proxy = self.callers.device_of(scope)
        host = host_name(dict(scope["headers"]).get(b"host", b"").decode("latin-1"))
        server = scope.get("server")
        port = server[1] if server and len(server) > 1 else None
        public = self.callers.public_route(device, host, through_proxy, port)
        scope.setdefault("state", {}).update(device=device, through_proxy=through_proxy, public_route=public)
        if not self.callers.admits(device, through_proxy, scope["path"], public):
            return await refusal_response(device)(scope, receive, send)
        return await self.app(scope, receive, send)
