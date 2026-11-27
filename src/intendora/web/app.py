"""The service: Starlette over one open store, served by uvicorn with one worker (architecture 9.4, 10, 11, 12).

`create_app(store, ...)` builds the ASGI app; `serve(...)` opens the store, brings it up to date, and listens.
Every store call runs on a worker thread (`anyio.to_thread`), because the store's own thread does the database work and
a request must not stall the event loop. Every refusal is the one error shape of architecture 8.1.
"""

import html
import json
import ipaddress
import pathlib
import socket
import sys
from urllib.parse import urlsplit
from contextlib import asynccontextmanager
from importlib import import_module, resources

import anyio.to_thread
import uvicorn
from fastmcp.server.auth import MultiAuth
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.datastructures import MutableHeaders
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from intendora import model, queries, schema
from intendora.ops import Invalid, NotFound, Refused, Unavailable
from intendora.ops.backup import DEFAULT_KEEP, backup, export_all
from intendora.ops.acknowledge import OPERATIONS as ACK_OPERATIONS
from intendora.ops.agent_work import read_agent_work
from intendora.ops.connections import connection_for_token
from intendora.ops.day import parse_date, read_day
from intendora.ops.low_capacity import set_low_capacity
from intendora.ops.node_read import read_node
from intendora.ops.page_grid import page_grid
from intendora.ops.record import OPERATIONS as RECORD_OPERATIONS
from intendora.ops.reflect import read_reflections, save_reflection
from intendora.ops.roll import roll_day
from intendora.ops.settings import mark_ai_list_seen, set_settings
from intendora.ops.result import HTTP_STATUS, STATUS_FOR_RULE, error_body
from intendora.mcp import build_mcp
from intendora.mcp.auth import build_auth, public_base_url
from intendora.store import open_store
from intendora.web.callers import CONNECTOR_PATHS, CallerGate, Callers, host_name

DEFAULT_PORT = 8771
MAX_BODY = 64 * 1024  # a request body over this many bytes is refused (65536 itself passes)
LOOPBACK_HOSTS = ("127.0.0.1", "localhost")
OPERATIONS = {
    **RECORD_OPERATIONS, **ACK_OPERATIONS, "set_settings": set_settings, "save_reflection": save_reflection,
    "mark_ai_list_seen": mark_ai_list_seen, "set_low_capacity": set_low_capacity,
}  # fmt: skip
# The page may load only from its own origin: no inline script or style, no outside request (architecture 10).
CSP = "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
_STATIC = resources.files("intendora.web") / "static"
ROUTES_PACKAGE = "intendora.web.routes"
# The connector's own paths (web/callers.py) carry their own credentials, so they are not asked for a door header (section 3).
PRIVATE_RULE = "a_private_token_works_only_on_your_network"
READ_METHODS = ("GET", "HEAD", "OPTIONS")


def _json(exc, status=None):
    body = error_body(exc)
    return JSONResponse(
        body, status_code=status or STATUS_FOR_RULE.get(body["error"]["rule"]) or HTTP_STATUS[body["error"]["code"]]
    )


def who_did_it(headers):
    """(actor, via) for a write from its headers (AD-7). A header can only lower trust: none gives the person on the web."""
    origin = headers.get("origin")
    client, agent = headers.get("intendora-client"), headers.get("intendora-agent")
    if client is None and agent is None:
        return "person", "web"
    if origin is not None:
        raise Invalid(
            "a_browser_cannot_claim_the_command_line",
            "A request from a page cannot name the command line or an agent.",
            "Intendora-Agent" if agent is not None else "Intendora-Client",
        )
    if client is not None and client != "cli":
        raise Invalid("a_client_is_cli", "Intendora-Client is 'cli' or absent.", "Intendora-Client")
    if agent is None:
        return "person", "cli"
    if not model.AGENT_NAME_FORM.match(agent):
        raise Invalid(
            "an_agent_name_is_lowercase_letters_digits_and_dashes",
            f"'{agent}' is not a usable agent name: lowercase letters, digits and dashes.",
            "Intendora-Agent",
        )
    return f"agent:{agent}", "cli"


def _no_such_route(_request, exc):
    if exc.status_code == 404:
        return _json(NotFound("no_such_route", "There is nothing at this address."), 404)
    return _json(
        Invalid("that_method_is_not_allowed_here", "This address does not take that kind of request."), exc.status_code
    )


def _unexpected(_request, exc):
    return _json(exc)  # the 500 shape; the words do not say what failed


class ServedHosts:
    """Answer only the Hosts this service serves, before anything else looks at the request (finding 1: DNS rebinding)."""

    def __init__(self, app, hosts):
        self.app, self.hosts = app, frozenset(hosts)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            raw = dict(scope["headers"]).get(b"host", b"").decode("latin-1")
            if host_name(raw) not in self.hosts:
                refusal = Invalid("this_host_is_not_served", "This service does not answer to that host name.", "Host")
                return await _json(refusal)(scope, receive, send)
        return await self.app(scope, receive, send)


class PublicRoute:
    """On the public route (a connector device, or a public host name) only the eight connector paths answer; any other is 404.

    It sits inside `CallerGate`, so the device is judged first and a connector device on a page path is already refused there.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] == "http"
            and scope.get("state", {}).get("public_route")
            and scope["path"] not in CONNECTOR_PATHS
        ):
            return await _json(NotFound("no_such_route", "There is nothing at this address."), 404)(
                scope, receive, send
            )
        return await self.app(scope, receive, send)


class PrivateTokenRefusal:
    """A private token is the private network's: on the public route it is refused before the connector sees it."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("state", {}).get("public_route") and scope["path"] == "/mcp":
            auth = dict(scope["headers"]).get(b"authorization", b"").decode("latin-1")
            scheme, _, token = auth.partition(" ")
            if scheme.lower() == "bearer" and token.strip():
                found = await anyio.to_thread.run_sync(connection_for_token, scope["app"].state.store, token.strip())
                if found is not None:
                    own = getattr(scope["app"].state, "own_signin", False)
                    way = "sign in from your AI app with the code Intendora shows." if own else "sign in with GitHub."
                    refusal = Refused(
                        PRIVATE_RULE, f"A private token works only on your network. From elsewhere, {way}"
                    )
                    return await _json(refusal, 403)(scope, receive, send)
        return await self.app(scope, receive, send)


class WriteDoor:
    """The one door every route passes, decided here and nowhere else (r-split): a write names its door and comes from this app,
    and the caller is worked out once and stored in `scope["state"]["caller"]` as `{"actor", "via"}`.

    It sits inside `CallerGate` and outside the routes, so a route module never carries its own copy of these checks and never
    reads a header to learn who called.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope["headers"]}
        origin = headers.get("origin")
        if scope["method"] not in READ_METHODS and scope["path"] not in CONNECTOR_PATHS:
            if origin is None and "intendora-client" not in headers and "intendora-agent" not in headers:
                refusal = Refused(
                    "a_write_names_its_door",
                    "A write must say which door it came through: the page, the command line or an agent.",
                    "Origin",
                )
                return await _json(refusal, 403)(scope, receive, send)
            if origin is not None and origin not in scope["app"].state.allowed_origins:
                refusal = Refused(
                    "a_write_must_come_from_this_app", "This write did not come from this app, so it was refused."
                )
                return await _json(refusal, 403)(scope, receive, send)
        try:
            actor, via = who_did_it(headers)
        except Invalid as exc:
            return await _json(exc)(scope, receive, send)
        scope.setdefault("state", {})["caller"] = {"actor": actor, "via": via}
        return await self.app(scope, receive, send)


class BodyLimit:
    """Refuse a request body over MAX_BODY bytes, counted as it arrives when there is no Content-Length."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        too_large = Invalid("the_request_body_is_too_large", f"A request body is at most {MAX_BODY} bytes.", "body")
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > MAX_BODY:
            return await _json(too_large)(scope, receive, send)
        seen = 0
        started = False

        async def counted():
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > MAX_BODY:
                    raise too_large
            return message

        async def watching(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            return await self.app(scope, counted, watching)
        except Invalid as exc:
            if exc is not too_large or started:
                raise
            return await _json(exc)(scope, receive, send)


class SecurityHeaders:
    """Add the policy and its companions to every response, static files and errors included."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    if name not in headers:
                        headers[name] = value
            await send(message)

        return await self.app(scope, receive, with_headers)


def create_app(
    store,
    *,
    label="Goal grid",
    allowed_origins=(),
    allowed_hosts=(),
    clock=None,
    backup_dir=None,
    keep=DEFAULT_KEEP,
    person_devices=None,
    local_peers=("127.0.0.1", "::1"),
    routes_package=ROUTES_PACKAGE,
    page_modules_dir=None,
    connector_devices=(),
    public_hosts=(),
    public_auth=None,
    owner_github_id=None,
    own_signin=None,
    public_port=None,
):
    """The ASGI app over an open `store`. It answers only the Hosts it serves: loopback, `allowed_hosts`, the allowed origins' hosts.

    `person_devices=None` has no device gate; a tuple turns it on: only this machine (a peer in `local_peers`) and the listed
    devices are answered, every other device gets 403 `this_device_cannot_open_this_grid` on every path.
    `routes_package` names the package whose modules add routes, operations and start checks (r-split); `page_modules_dir` is the
    folder whose `.js` files `GET /page-modules.js` imports (default: `web/static/modules`).
    `connector_devices` (the VPS, through Serve) reach the eight connector paths only; `public_hosts` are served host names on which
    only those eight paths answer. `public_auth` and `owner_github_id` stand in for the public sign-in's settings (see `mcp/auth.py`).
    """
    if own_signin is not None:  # the pair host is a public host: only the eight connector paths answer on it
        public_hosts = (*public_hosts, urlsplit(own_signin.base_url).hostname)
    callers = Callers(
        local_peers,
        person_devices,
        connector_devices,
        public_hosts,
        open_connector=own_signin is not None,
        public_port=public_port,
    )
    shell = (_STATIC / "index.html").read_text(encoding="utf-8").replace("{{LABEL}}", html.escape(label))

    def _now():
        clock = app.state.clock
        return clock() if callable(clock) else clock

    async def home(_request):
        return HTMLResponse(shell)

    async def grid(request):
        node_id = request.path_params.get("node_id")
        try:
            body = await anyio.to_thread.run_sync(page_grid, store, node_id, _now())
        except KeyError:
            return _json(NotFound("no_such_node", f"There is no node '{node_id}'.", "node_id"))
        except Exception as exc:  # the next request is still answered
            return _json(exc)
        return JSONResponse(body)

    async def day(request):
        try:
            text = request.query_params.get("date")
            the_day = parse_date(text) if text is not None else None
            centre = request.query_params.get("centre")  # absent is the default; present and empty is refused
            actor, via = who_did_it(
                request.headers
            )  # the caller as for a write: obstacle plans go to the person in the app only
            body = await anyio.to_thread.run_sync(
                lambda: read_day(store, actor=actor, via=via, day=the_day, now=_now(), centre=centre)
            )
        except Exception as exc:  # a refusal keeps its own words; anything else is the 500 shape
            return _json(exc)
        return JSONResponse({"ok": True, **body})

    async def agent_work(_request):
        try:
            body = await anyio.to_thread.run_sync(lambda: read_agent_work(store, now=_now()))
        except Exception as exc:
            return _json(exc)
        return JSONResponse({"ok": True, **body})

    async def node(request):
        try:
            actor, via = who_did_it(request.headers)  # as for the day: obstacle plans go to the person in the app only
            found = await anyio.to_thread.run_sync(
                lambda: read_node(store, request.path_params["node_id"], actor=actor, via=via, now=_now())
            )
            if (actor, via) != ("person", "web"):
                found["node"] = {k: v for k, v in found["node"].items() if k not in ("obstacles_json", "obstacles")}
        except Exception as exc:
            return _json(exc)
        return JSONResponse({"ok": True, **found})

    async def caller(request):
        device, through_proxy = callers.device_of(request.scope)
        try:
            actor, via = who_did_it(request.headers)
        except Exception as exc:
            return _json(exc)
        return JSONResponse({"ok": True, "device": device, "through_proxy": through_proxy, "actor": actor, "via": via})

    @asynccontextmanager
    async def lifespan(_app):
        await anyio.to_thread.run_sync(lambda: roll_day(store, now=_now()))  # the day rolls when the service starts
        async with connector.lifespan(connector):  # the connector's own, entered after the day roll
            yield

    def _foreign_origin(request):
        """A 403 response when the request names an Origin this app does not serve; no Origin at all is the command line."""
        origin = request.headers.get("origin")
        if origin is not None and origin not in app.state.allowed_origins:
            return _json(
                Refused("a_write_must_come_from_this_app", "This write did not come from this app, so it was refused."),
                403,
            )
        return None

    def _no_door(request):
        """A 403 response when a write names no door: an Origin this app serves, `Intendora-Client` or `Intendora-Agent`."""
        h = request.headers
        if h.get("origin") is None and h.get("intendora-client") is None and h.get("intendora-agent") is None:
            return _json(
                Refused(
                    "a_write_names_its_door",
                    "A write must say which door it came through: the page, the command line or an agent.",
                    "Origin",
                ),
                403,
            )
        return None

    async def operation(request):
        name = request.path_params["operation"]
        refusal = _no_door(request) or _foreign_origin(request)
        if refusal is not None:
            return refusal
        try:
            run_it = operations.get(name)
            if run_it is None:
                raise NotFound("no_such_operation", f"There is no operation '{name}'.")
            try:
                body = await request.json()
            except ValueError:
                body = None
            if not isinstance(body, dict):
                raise Invalid("a_body_is_a_json_object", "The body must be a JSON object.")
            actor, via = who_did_it(request.headers)
            now = _now()
            centre = request.query_params.get("centre")  # a query parameter only, never a body field
            result = await anyio.to_thread.run_sync(
                lambda: run_it(store, body, actor=actor, via=via, now=now, centre=centre)
            )
        except Exception as exc:  # a refusal keeps its own words; anything else is the 500 shape
            return _json(exc)
        return JSONResponse(result)

    async def reflections(request):
        try:
            found = await anyio.to_thread.run_sync(
                lambda: read_reflections(store, request.query_params.get("from"), request.query_params.get("to"))
            )
        except Exception as exc:
            return _json(exc)
        return JSONResponse({"ok": True, "reflections": found})

    async def make_backup(request):
        refusal = _foreign_origin(request)
        if refusal is not None:
            return refusal
        try:
            if app.state.backup_dir is None:
                raise Unavailable("backups_are_not_configured", "This service was started without a backup folder.")
            raw = await request.body()
            body = json.loads(raw) if raw.strip() else {}
            if not isinstance(body, dict):
                raise Invalid("a_body_is_a_json_object", "The body must be a JSON object.")
            unknown = sorted(set(body) - {"label", "keep"})
            if unknown:
                raise Invalid("a_backup_takes_only_label_and_keep", f"Unknown field '{unknown[0]}'.", unknown[0])
            who_did_it(request.headers)  # the caller's headers are checked as for any write
            keep_now = body.get("keep", app.state.keep)
            now, label_now, dest = _now(), body.get("label"), app.state.backup_dir
            result = await anyio.to_thread.run_sync(
                lambda: backup(store, dest, keep=keep_now, label=label_now, now=now)
            )
        except ValueError:
            return _json(Invalid("a_body_is_a_json_object", "The body must be a JSON object."))
        except Exception as exc:
            return _json(exc)
        return JSONResponse(result)

    async def export(request):
        try:
            actor, _via = who_did_it(request.headers)
            if actor.startswith("agent:"):
                return _json(
                    Refused(
                        "exporting_is_for_the_person",
                        "Only the person can export everything.",
                    ),
                    403,
                )
            body = await anyio.to_thread.run_sync(lambda: export_all(store, now=_now()))
        except Exception as exc:
            return _json(exc)
        return JSONResponse({"ok": True, **body})

    async def page_modules(_request):
        folder = pathlib.Path(page_modules_dir) if page_modules_dir is not None else _STATIC / "modules"
        names = sorted(p.name for p in folder.iterdir() if p.name.endswith(".js") and not p.name.startswith("_"))
        return Response("".join(f'import "/static/modules/{n}";\n' for n in names), media_type="text/javascript")

    own_routes = [
        Route("/api/backup", make_backup, methods=["POST"]),
        Route("/api/export", export),
        Route("/", home),
        Route("/api/day", day),
        Route("/api/caller", caller),
        Route("/api/agent_work", agent_work),
        Route("/api/ops/{operation}", operation, methods=["POST"]),
        Route("/api/reflections", reflections),
        Route("/api/node/{node_id}", node),
        Route("/api/grid", grid),
        Route("/api/grid/{node_id}", grid),
        Route("/page-modules.js", page_modules),
        Mount("/static", StaticFiles(directory=str(_STATIC)), name="static"),
    ]
    # The connector at /mcp; its own host protection is off because ServedHosts answers only the hosts this app serves.
    auth = build_auth(store, public_auth=public_auth, owner_github_id=owner_github_id, own_signin=own_signin)
    connector = build_mcp(store, auth=auth, now=lambda: _now()).http_app(path="/mcp", host_origin_protection=False)
    taken = {(m, r.path): "app" for r in own_routes if isinstance(r, Route) for m in r.methods if m != "HEAD"}
    more_routes, more_operations, start_checks = import_module(routes_package).gather(
        taken, {name: "app" for name in OPERATIONS}
    )
    operations = {**OPERATIONS, **more_operations}
    app = Starlette(
        routes=[*own_routes, *more_routes, *connector.routes],
        middleware=connector.user_middleware,  # the connector's own auth middleware: without it every valid token is refused
        lifespan=lifespan,
        exception_handlers={HTTPException: _no_such_route, Exception: _unexpected},
    )

    hosts = {*LOOPBACK_HOSTS, *(h.lower() for h in allowed_hosts)}
    hosts |= {urlsplit(o).hostname for o in allowed_origins if urlsplit(o).hostname}
    hosts |= {h.strip().lower() for h in public_hosts}
    app.add_middleware(BodyLimit)
    app.add_middleware(WriteDoor)  # inside CallerGate and ServedHosts: the Host and the device are judged first
    app.add_middleware(PrivateTokenRefusal)  # on the public route only
    app.add_middleware(PublicRoute)  # on the public route only: the device was judged just before
    app.add_middleware(CallerGate, callers=callers)  # inside ServedHosts: the Host is known before the device is judged
    app.add_middleware(
        ServedHosts, hosts=hosts
    )  # outermost but for the headers: nothing is read before the Host is known
    app.add_middleware(SecurityHeaders)

    app.state.allowed_origins = tuple(allowed_origins)
    app.state.clock = clock
    app.state.backup_dir = str(backup_dir) if backup_dir is not None else None
    app.state.keep = keep
    app.state.store = store
    base = own_signin.base_url.rstrip("/") if own_signin is not None else None
    if base is None and isinstance(auth, MultiAuth):
        base = public_base_url()  # read once, with the sign-in's other settings
    app.state.own_signin = own_signin is not None
    app.state.public_address = f"{base}/mcp" if base else None
    app.state.start_checks = tuple(start_checks)
    return app


def listens_on_every_interface(host):
    """True for any spelling of 'all interfaces': 0.0.0.0, ::, 0:0:0:0:0:0:0:0, '0', '', ::ffff:0.0.0.0."""
    if host in ("", "*"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_unspecified or bool(getattr(ip, "ipv4_mapped", None) and ip.ipv4_mapped.is_unspecified)
    except ValueError:
        pass
    try:
        return socket.inet_aton(host) == b"\x00\x00\x00\x00"  # the short spellings, such as '0'
    except OSError:
        return False


def _loopback_socket(host, port):
    sock = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
    except OSError:
        sock.close()
        raise
    return sock


def _run_on_two_sockets(app, host, port, public_port):
    """Serve `app` on this machine's own port and on the public port (the tunnel's), one process, both bound before listening."""
    sockets = []
    try:
        for number in (port, public_port):
            sockets.append(_loopback_socket(host, number))
        config = uvicorn.Config(app, host=host, port=port, workers=1, log_level="warning", proxy_headers=False)
        uvicorn.Server(config).run(sockets=sockets)
    finally:
        for sock in sockets:
            sock.close()


def serve(
    store_path,
    host="127.0.0.1",
    port=DEFAULT_PORT,
    label="Goal grid",
    allowed_origins=(),
    allowed_hosts=(),
    backup_dir=None,
    person_devices=(),
    connector_devices=(),
    public_hosts=(),
    announce=True,
    own_signin=None,
    public_port=None,
):
    """Open the store (a held one raises StoreLocked), bring it up to date, then listen with one worker until stopped."""
    if listens_on_every_interface(host):
        raise Invalid(
            "the_service_never_listens_on_every_interface",
            "Use the address of one interface, such as 127.0.0.1.",
            "host",
        )
    devices = []
    for value in person_devices:
        try:
            devices.append(str(ipaddress.ip_address(value)))
        except ValueError:
            raise Invalid(
                "a_person_device_is_an_ip_address",
                f"'{value}' is not an IP address. Name each of his devices by its address.",
                "person_devices",
            ) from None
    connectors = []
    for value in connector_devices:
        try:
            connectors.append(str(ipaddress.ip_address(value)))
        except ValueError:
            raise Invalid(
                "a_connector_device_is_an_ip_address",
                f"'{value}' is not an IP address. Name each connector device by its address.",
                "connector_devices",
            ) from None
    names = [str(h).strip().lower() for h in public_hosts]
    if not all(names):
        raise Invalid("a_public_host_is_a_name", "A public host is a host name, not an empty value.", "public_hosts")
    store = open_store(store_path)
    try:
        if backup_dir is None:  # the default: a `backups` folder beside the store
            backup_dir = pathlib.Path(store_path).absolute().parent / "backups"
        stored = store.query(queries.GET_META)
        old, new = (stored[0]["version"] if stored else None), model.SCHEMA_VERSION
        if old is not None and old < new:  # a migration never runs without a copy taken just before
            try:
                backup(store, backup_dir, label=f"before-migration-{old}-to-{new}")
            except Exception as e:
                why = getattr(e, "message", None) or str(e)
                raise Invalid(
                    "the_backup_before_a_migration_failed",
                    f"The store needs an update and the backup before it failed: {why}. Nothing was changed.",
                    "backup_dir",
                ) from e
        schema.ensure(store)  # migrations run before anything listens
        origins = [f"http://127.0.0.1:{port}", f"http://localhost:{port}", *allowed_origins]
        served = [*allowed_hosts, host, *([f"[{host}]"] if ":" in host else [])]
        app = create_app(
            store,
            label=label,
            allowed_origins=origins,
            allowed_hosts=served,
            backup_dir=backup_dir,
            person_devices=tuple(devices),
            connector_devices=tuple(connectors),
            public_hosts=tuple(names),
            local_peers=("127.0.0.1", "::1"),
            **({"own_signin": own_signin, "public_port": public_port} if own_signin is not None else {}),
        )
        problems = [line for check in app.state.start_checks for line in check()]
        if problems:
            raise Invalid("a_start_check_failed", "; ".join(problems), "START_CHECKS")
        if announce:  # `start` prints its own lines for a newcomer
            print(f"Intendora serves the store {pathlib.Path(store_path).absolute()}", file=sys.stderr, flush=True)
        # the door reads X-Forwarded-For itself, and only from a local peer
        if own_signin is None or public_port is None:
            uvicorn.run(app, host=host, port=port, workers=1, log_level="warning", proxy_headers=False)
        else:
            _run_on_two_sockets(app, host, port, public_port)
    finally:
        store.close()
