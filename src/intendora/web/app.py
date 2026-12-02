"""The service: Starlette over one open store, served by uvicorn with one worker (architecture 9.4, 10, 11, 12).

`create_app(store, ...)` builds the ASGI app; `serve(...)` opens the store, brings it up to date, and listens.
Every store call runs on a worker thread (`anyio.to_thread`), because the store's own thread does the database work and
a request must not stall the event loop. Every refusal is the one error shape of architecture 8.1.
"""

import ipaddress
import json
import pathlib
import socket
import sys
from contextlib import asynccontextmanager
from importlib import import_module, resources
from urllib.parse import urlsplit

import anyio.to_thread
import uvicorn
from fastmcp.server.auth import MultiAuth
from starlette.applications import Starlette
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from intendora import content, model, queries, schema, view
from intendora.mcp import build_mcp
from intendora.mcp.auth import build_auth, public_base_url
from intendora.ops import Invalid, NotFound, Refused, Unavailable
from intendora.ops.acknowledge import OPERATIONS as ACK_OPERATIONS
from intendora.ops.agent_work import read_agent_work
from intendora.ops.backup import DEFAULT_KEEP, backup, export_all
from intendora.ops.connections import connection_for_token
from intendora.ops.day import parse_date, read_day
from intendora.ops.low_capacity import set_low_capacity
from intendora.ops.node_read import read_node
from intendora.ops.page_grid import page_grid
from intendora.ops.proposals import decide_proposal
from intendora.ops.record import OPERATIONS as RECORD_OPERATIONS
from intendora.ops.reflect import read_reflections, save_pause, save_reflection
from intendora.ops.result import HTTP_STATUS, STATUS_FOR_RULE, error_body
from intendora.ops.roll import roll_day
from intendora.ops.settings import mark_ai_list_seen, set_settings
from intendora.signin import phone_page
from intendora.signin.phone import PhoneSessions
from intendora.store import open_store
from intendora.web import phone_reach
from intendora.web.callers import CONNECTOR_PATHS, LOGO_FILES, LOGO_METHODS, CallerGate, Callers, host_name
from intendora.web.phone_door import PhoneDoor

DEFAULT_PORT = 8771
MAX_BODY = 64 * 1024  # a request body over this many bytes is refused (65536 itself passes)
LOOPBACK_HOSTS = ("127.0.0.1", "localhost")
OPERATIONS = {
    **RECORD_OPERATIONS, **ACK_OPERATIONS, "set_settings": set_settings, "save_reflection": save_reflection, "save_pause": save_pause,
    "mark_ai_list_seen": mark_ai_list_seen, "set_low_capacity": set_low_capacity,
    "decide_proposal": decide_proposal,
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
HEALTH_PATH = "/api/health"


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
            and not (scope["path"] in LOGO_FILES and scope["method"] in LOGO_METHODS)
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
        if (
            scope["path"] not in CONNECTOR_PATHS
            and scope["path"] != HEALTH_PATH
            and headers.get("authorization", "").lower().startswith("bearer ")
        ):  # an AI's token opens the connector and nothing else: never read as the person, and never repeated in the words
            refusal = Refused(
                "an_ai_token_does_not_open_the_page_door",
                "An AI's token does not open the page. An AI reaches Intendora through its own connection.",
            )
            return await _json(refusal, 403)(scope, receive, send)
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


class AiReadFilter:
    """The privacy filter of the page door (architecture B3, AD-23): what an `ai:` or `agent:` caller is answered on any `/api` path
    passes `view.ai_filter` once, here, so no route carries its own copy. The caller is the one `WriteDoor` worked out from the headers.

    The day's header keeps `obstacle_plans` as an empty list for such a caller (the page's own contract); the filter would drop the key."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        caller = scope.get("state", {}).get("caller") if scope["type"] == "http" else None
        if (
            caller is None
            or not (caller["actor"].startswith("agent:") or str(caller["via"]).startswith("ai:"))
            or not scope["path"].startswith("/api/")
            or scope["path"] == HEALTH_PATH
        ):
            return await self.app(scope, receive, send)
        start, chunks = None, []

        async def hold(message):
            nonlocal start
            if message["type"] == "http.response.start":
                start = message
            elif message["type"] == "http.response.body":
                chunks.append(message.get("body", b""))
                if message.get("more_body"):
                    return
                await release()

        async def release():
            headers = {k.lower(): v for k, v in start["headers"]}
            body = b"".join(chunks)
            if headers.get(b"content-type", b"").startswith(b"application/json"):
                body = await anyio.to_thread.run_sync(self._filtered, scope["app"].state.store, body)
            start["headers"] = [(k, v) for k, v in start["headers"] if k.lower() != b"content-length"]
            start["headers"].append((b"content-length", str(len(body)).encode()))
            await send(start)
            await send({"type": "http.response.body", "body": body})

        return await self.app(scope, receive, hold)

    @staticmethod
    def _filtered(store, body):
        try:
            result = json.loads(body)
        except ValueError:
            return body
        stored = store.query(queries.GET_SETTINGS)
        found = stored[0]["props"].get("ai_reads_why") if stored else None
        out = view.ai_filter(
            result, True if found is None else bool(found), content.private_questions(content.load_script())
        )
        header = result.get("header") if isinstance(result, dict) else None
        if isinstance(header, dict) and "obstacle_plans" in header and isinstance(out.get("header"), dict):
            out["header"]["obstacle_plans"] = []
        return json.dumps(out).encode()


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

        sign_in = (
            scope.get("path") in CONNECTOR_PATHS
        )  # the connector's and the sign-in's own paths carry their own policy, in the page or not at all

        async def with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    if sign_in and name == "Content-Security-Policy":
                        continue  # never `form-action 'self'` here: Chrome applies it to the consent form's redirect to GitHub and to the AI app
                    if name not in headers:
                        headers[name] = value
            await send(message)

        return await self.app(scope, receive, with_headers)


class _Handlers:
    """The routes the app answers itself, over one store. `app`, `connector` and `operations` are set once the app is built."""

    def __init__(self, store, callers, page_modules_dir, app_features_dir):
        self.store = store
        self.callers = callers
        self.page_modules_dir = page_modules_dir
        self.app_features_dir = app_features_dir
        self.app = None
        self.connector = None
        self.operations = None

    def now(self):
        clock = self.app.state.clock
        return clock() if callable(clock) else clock

    async def grid(self, request):
        node_id = request.path_params.get("node_id")
        try:
            body = await anyio.to_thread.run_sync(page_grid, self.store, node_id, self.now())
        except KeyError:
            return _json(NotFound("no_such_node", f"There is no node '{node_id}'.", "node_id"))
        except Exception as exc:  # the next request is still answered
            return _json(exc)
        return JSONResponse(body)

    async def day(self, request):
        try:
            text = request.query_params.get("date")
            the_day = parse_date(text) if text is not None else None
            centre = request.query_params.get("centre")  # absent is the default; present and empty is refused
            actor, via = who_did_it(
                request.headers
            )  # the caller as for a write: obstacle plans go to the person in the app only
            body = await anyio.to_thread.run_sync(
                lambda: read_day(self.store, actor=actor, via=via, day=the_day, now=self.now(), centre=centre)
            )
        except Exception as exc:  # a refusal keeps its own words; anything else is the 500 shape
            return _json(exc)
        return JSONResponse({"ok": True, **body})

    async def agent_work(self, _request):
        try:
            body = await anyio.to_thread.run_sync(lambda: read_agent_work(self.store, now=self.now()))
        except Exception as exc:
            return _json(exc)
        return JSONResponse({"ok": True, **body})

    async def node(self, request):
        try:
            actor, via = who_did_it(request.headers)  # as for the day: obstacle plans go to the person in the app only
            found = await anyio.to_thread.run_sync(
                lambda: read_node(self.store, request.path_params["node_id"], actor=actor, via=via, now=self.now())
            )
            if (actor, via) != ("person", "web"):
                found["node"] = {k: v for k, v in found["node"].items() if k not in ("obstacles_json", "obstacles")}
        except Exception as exc:
            return _json(exc)
        return JSONResponse({"ok": True, **found})

    async def caller(self, request):
        device, through_proxy = self.callers.device_of(request.scope)
        try:
            actor, via = who_did_it(request.headers)
        except Exception as exc:
            return _json(exc)
        return JSONResponse({"ok": True, "device": device, "through_proxy": through_proxy, "actor": actor, "via": via})

    @asynccontextmanager
    async def lifespan(self, _app):
        await anyio.to_thread.run_sync(
            lambda: roll_day(self.store, now=self.now())
        )  # the day rolls when the service starts
        async with self.connector.lifespan(self.connector):  # the connector's own, entered after the day roll
            yield

    def _foreign_origin(self, request):
        """A 403 response when the request names an Origin this app does not serve; no Origin at all is the command line."""
        origin = request.headers.get("origin")
        if origin is not None and origin not in self.app.state.allowed_origins:
            return _json(
                Refused("a_write_must_come_from_this_app", "This write did not come from this app, so it was refused."),
                403,
            )
        return None

    def _no_door(self, request):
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

    async def operation(self, request):
        name = request.path_params["operation"]
        refusal = self._no_door(request) or self._foreign_origin(request)
        if refusal is not None:
            return refusal
        try:
            run_it = self.operations.get(name)
            if run_it is None:
                raise NotFound("no_such_operation", f"There is no operation '{name}'.")
            try:
                body = await request.json()
            except ValueError:
                body = None
            if not isinstance(body, dict):
                raise Invalid("a_body_is_a_json_object", "The body must be a JSON object.")
            actor, via = who_did_it(request.headers)
            now = self.now()
            centre = request.query_params.get("centre")  # a query parameter only, never a body field
            result = await anyio.to_thread.run_sync(
                lambda: run_it(self.store, body, actor=actor, via=via, now=now, centre=centre)
            )
        except Exception as exc:  # a refusal keeps its own words; anything else is the 500 shape
            return _json(exc)
        return JSONResponse(result)

    async def reflections(self, request):
        try:
            found = await anyio.to_thread.run_sync(
                lambda: read_reflections(self.store, request.query_params.get("from"), request.query_params.get("to"))
            )
        except Exception as exc:
            return _json(exc)
        return JSONResponse({"ok": True, "reflections": found})

    async def make_backup(self, request):
        refusal = self._foreign_origin(request)
        if refusal is not None:
            return refusal
        try:
            if self.app.state.backup_dir is None:
                raise Unavailable("backups_are_not_configured", "This service was started without a backup folder.")
            raw = await request.body()
            body = json.loads(raw) if raw.strip() else {}
            if not isinstance(body, dict):
                raise Invalid("a_body_is_a_json_object", "The body must be a JSON object.")
            unknown = sorted(set(body) - {"label", "keep"})
            if unknown:
                raise Invalid("a_backup_takes_only_label_and_keep", f"Unknown field '{unknown[0]}'.", unknown[0])
            who_did_it(request.headers)  # the caller's headers are checked as for any write
            keep_now = body.get("keep", self.app.state.keep)
            now, label_now, dest = self.now(), body.get("label"), self.app.state.backup_dir
            result = await anyio.to_thread.run_sync(
                lambda: backup(self.store, dest, keep=keep_now, label=label_now, now=now)
            )
        except ValueError:
            return _json(Invalid("a_body_is_a_json_object", "The body must be a JSON object."))
        except Exception as exc:
            return _json(exc)
        return JSONResponse(result)

    async def export(self, request):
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
            body = await anyio.to_thread.run_sync(lambda: export_all(self.store, now=self.now()))
        except Exception as exc:
            return _json(exc)
        return JSONResponse({"ok": True, **body})

    async def page_modules(self, _request):
        folder = pathlib.Path(self.page_modules_dir) if self.page_modules_dir is not None else _STATIC / "modules"
        if not folder.is_dir():
            return Response("", media_type="text/javascript")
        names = sorted(p.name for p in folder.iterdir() if p.name.endswith(".js") and not p.name.startswith("_"))
        return Response("".join(f'import "/static/modules/{n}";\n' for n in names), media_type="text/javascript")

    def _feature_files(self, ext):
        folder = pathlib.Path(self.app_features_dir) if self.app_features_dir is not None else _STATIC / "features"
        return sorted(p for p in folder.iterdir() if p.name.endswith(ext) and not p.name.startswith("_"))

    async def app_features_js(self, _request):
        names = [p.name for p in self._feature_files(".js")]
        lines = [f'import * as f{i} from "/static/features/{n}";\n' for i, n in enumerate(names)]
        calls = "".join(f"  await f{i}.mount(app);\n" for i in range(len(names)))
        body = "".join(lines) + f"\nexport async function mountAll(app) {{\n{calls}}}\n"
        return Response(body, media_type="text/javascript")

    async def app_features_css(self, _request):
        parts = [f"/* {p.name} */\n{p.read_text(encoding='utf-8')}\n" for p in self._feature_files(".css")]
        return Response("".join(parts), media_type="text/css")

    async def favicon(self, _request):
        """The app icon at the address browsers and AI apps look for a site's icon."""
        return FileResponse(_STATIC / "icons" / "icon-192.png", media_type="image/png")

    def routes(self):
        """The routes the app itself answers, before the optional pages and the connector."""
        return [
            Route("/api/backup", self.make_backup, methods=["POST"]),
            Route("/api/export", self.export),
            Route("/api/day", self.day),
            Route("/api/caller", self.caller),
            Route("/api/agent_work", self.agent_work),
            Route("/api/ops/{operation}", self.operation, methods=["POST"]),
            Route("/api/reflections", self.reflections),
            Route("/api/node/{node_id}", self.node),
            Route("/api/grid", self.grid),
            Route("/api/grid/{node_id}", self.grid),
            Route("/page-modules.js", self.page_modules),
            Route("/app-features.js", self.app_features_js),
            Route("/app-features.css", self.app_features_css),
            Route("/favicon.ico", self.favicon),
            Mount("/static", StaticFiles(directory=str(_STATIC)), name="static"),
        ]


def _own_addresses(phones, own_signin, allowed_origins, public_hosts):
    """Check that phones have the own sign-in, then add its public address: an origin the app serves and a public host."""
    if phones and own_signin is None:
        raise Invalid(
            "phones_need_the_own_sign_in",
            "A phone signs in with the code of the own sign-in; turn that on first.",
            "phones",
        )
    if phones:  # the page's own public address is an origin this app serves
        allowed_origins = (*allowed_origins, own_signin.base_url.rstrip("/"))
    if own_signin is not None:  # the pair host is a public host: only the eight connector paths answer on it
        public_hosts = (*public_hosts, urlsplit(own_signin.base_url).hostname)
    return allowed_origins, public_hosts


def _add_middleware(app, *, hosts, callers, phones, sessions, own_signin, routes_package):
    app.add_middleware(BodyLimit)
    app.add_middleware(AiReadFilter)  # inside WriteDoor, which has worked out the caller
    app.add_middleware(WriteDoor)  # inside CallerGate and ServedHosts: the Host and the device are judged first
    app.add_middleware(PrivateTokenRefusal)  # on the public route only
    if phones:  # in PublicRoute's place: a signed-in phone is served the page, everything else is the door's refusal
        reach_routes, reach_operations = phone_reach.collect(routes_package)
        app.add_middleware(
            PhoneDoor,
            phones=sessions,
            base_url=own_signin.base_url,
            routes=[*phone_reach.APP_PHONE_ROUTES, *reach_routes],
            operations=[*phone_reach.APP_PHONE_OPERATIONS, *reach_operations],
        )
    else:
        app.add_middleware(PublicRoute)  # on the public route only: the device was judged just before
    app.add_middleware(CallerGate, callers=callers)  # inside ServedHosts: the Host is known before the device is judged
    app.add_middleware(
        ServedHosts, hosts=hosts
    )  # outermost but for the headers: nothing is read before the Host is known
    app.add_middleware(SecurityHeaders)


def _served_hosts(allowed_hosts, allowed_origins, public_hosts):
    hosts = {*LOOPBACK_HOSTS, *(h.lower() for h in allowed_hosts)}
    hosts |= {urlsplit(o).hostname for o in allowed_origins if urlsplit(o).hostname}
    hosts |= {h.strip().lower() for h in public_hosts}
    return hosts


def _public_address(own_signin, auth):
    base = own_signin.base_url.rstrip("/") if own_signin is not None else None
    if base is None and isinstance(auth, MultiAuth):
        base = public_base_url()  # read once, with the sign-in's other settings
    return f"{base}/mcp" if base else None


def create_app(
    store,
    *,
    label="Intendora",
    allowed_origins=(),
    allowed_hosts=(),
    clock=None,
    backup_dir=None,
    keep=DEFAULT_KEEP,
    person_devices=None,
    local_peers=("127.0.0.1", "::1"),
    routes_package=ROUTES_PACKAGE,
    page_modules_dir=None,
    app_features_dir=None,
    connector_devices=(),
    public_hosts=(),
    public_auth=None,
    owner_github_id=None,
    own_signin=None,
    public_port=None,
    demo=False,
    phones=False,
):
    """The ASGI app over an open `store`. It answers only the Hosts it serves: loopback, `allowed_hosts`, the allowed origins' hosts.

    `person_devices=None` has no device gate; a tuple turns it on: only this machine (a peer in `local_peers`) and the listed
    devices are answered, every other device gets 403 `this_device_cannot_open_this_grid` on every path.
    `routes_package` names the package whose modules add routes, operations and start checks (r-split); `page_modules_dir` is the
    folder whose `.js` files `GET /page-modules.js` imports (default: `web/static/modules`).
    `app_features_dir` is the folder the /app shell's features are read from (`GET /app-features.js`, `GET /app-features.css`; default: `web/static/features`).
    `connector_devices` (the VPS, through Serve) reach the eight connector paths only; `public_hosts` are served host names on which
    only those eight paths answer. `public_auth` and `owner_github_id` stand in for the public sign-in's settings (see `mcp/auth.py`).
    """
    allowed_origins, public_hosts = _own_addresses(phones, own_signin, allowed_origins, public_hosts)
    callers = Callers(
        local_peers,
        person_devices,
        connector_devices,
        public_hosts,
        open_connector=own_signin is not None,
        public_port=public_port,
        open_page=bool(phones),
    )
    handlers = _Handlers(store, callers, page_modules_dir, app_features_dir)
    own_routes = handlers.routes()
    # The connector at /mcp; its own host protection is off because ServedHosts answers only the hosts this app serves.
    auth = build_auth(store, public_auth=public_auth, owner_github_id=owner_github_id, own_signin=own_signin)
    public = _public_address(own_signin, auth)
    connector = build_mcp(
        store, auth=auth, now=handlers.now, public_base=public.removesuffix("/mcp") if public else None
    ).http_app(path="/mcp", host_origin_protection=False)
    handlers.connector = connector
    taken = {(m, r.path): "app" for r in own_routes if isinstance(r, Route) for m in r.methods if m != "HEAD"}
    sessions = PhoneSessions(own_signin) if phones else None
    phone_routes = phone_page.routes(sessions) if phones else []
    more_routes, more_operations, start_checks = import_module(routes_package).gather(
        taken, {name: "app" for name in OPERATIONS}, **({"demo": True} if demo else {})
    )
    handlers.operations = {**OPERATIONS, **more_operations}
    app = Starlette(
        routes=[*own_routes, *phone_routes, *more_routes, *connector.routes],
        middleware=connector.user_middleware,  # the connector's own auth middleware: without it every valid token is refused
        lifespan=handlers.lifespan,
        exception_handlers={HTTPException: _no_such_route, Exception: _unexpected},
    )
    handlers.app = app
    hosts = _served_hosts(allowed_hosts, allowed_origins, public_hosts)
    _add_middleware(
        app, hosts=hosts, callers=callers, phones=phones, sessions=sessions, own_signin=own_signin,
        routes_package=routes_package,
    )  # fmt: skip

    app.state.allowed_origins = tuple(allowed_origins)
    app.state.clock = clock
    app.state.backup_dir = str(backup_dir) if backup_dir is not None else None
    app.state.keep = keep
    app.state.store = store
    app.state.label = label
    app.state.demo = bool(demo)
    app.state.demo_grid = (
        demo if isinstance(demo, str) else None
    )  # which demo grid is served; the `Demo data` mark says so
    app.state.own_signin = own_signin is not None
    app.state.phones = sessions
    app.state.public_address = public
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


def _run_on_two_sockets(app, host, port, public_port, page_socket=None, public_socket=None):
    """Serve `app` on this machine's own port and on the public port (the tunnel's), one process, both bound before listening.

    A socket the caller already holds (it chose the port by binding it) is used as it is.
    """
    sockets = []
    try:
        for number, held in ((port, page_socket), (public_port, public_socket)):
            sockets.append(held if held is not None else _loopback_socket(host, number))
        config = uvicorn.Config(app, host=host, port=port, workers=1, log_level="warning", proxy_headers=False)
        uvicorn.Server(config).run(sockets=sockets)
    finally:
        for sock in sockets:
            sock.close()


def serve(
    store_path,
    host="127.0.0.1",
    port=DEFAULT_PORT,
    label="Intendora",
    allowed_origins=(),
    allowed_hosts=(),
    backup_dir=None,
    person_devices=(),
    connector_devices=(),
    public_hosts=(),
    announce=True,
    own_signin=None,
    public_port=None,
    demo=False,
    page_socket=None,
    public_socket=None,
    phones=False,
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
            **({"demo": demo} if demo else {}),
            **(
                {"own_signin": own_signin, "public_port": public_port, "phones": bool(phones)}
                if own_signin is not None
                else {}
            ),
        )
        problems = [line for check in app.state.start_checks for line in check()]
        if problems:
            raise Invalid("a_start_check_failed", "; ".join(problems), "START_CHECKS")
        if announce:  # `start` prints its own lines for a newcomer
            print(f"Intendora serves the store {pathlib.Path(store_path).absolute()}", file=sys.stderr, flush=True)  # noqa: T201
        # the door reads X-Forwarded-For itself, and only from a local peer
        if own_signin is None or public_port is None:
            if page_socket is None:
                uvicorn.run(app, host=host, port=port, workers=1, log_level="warning", proxy_headers=False)
            else:  # the caller holds the port it chose: serve on that very socket
                config = uvicorn.Config(app, host=host, port=port, workers=1, log_level="warning", proxy_headers=False)
                try:
                    uvicorn.Server(config).run(sockets=[page_socket])
                finally:
                    page_socket.close()
        else:
            _run_on_two_sockets(app, host, port, public_port, page_socket, public_socket)
    finally:
        store.close()
