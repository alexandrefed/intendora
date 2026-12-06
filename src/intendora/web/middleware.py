"""The layers every request passes before a route answers it, outermost first: security headers, served hosts, the caller's device,
the public route, the write door, the AI read filter and the body limit."""

import json
from urllib.parse import urlsplit

import anyio.to_thread
from starlette.datastructures import MutableHeaders

from intendora import content, queries, view
from intendora.ops import Invalid, NotFound, Refused
from intendora.ops.connections import connection_for_token
from intendora.web import phone_reach
from intendora.web.answers import _json, who_did_it
from intendora.web.callers import CONNECTOR_PATHS, LOGO_FILES, LOGO_METHODS, CallerGate, host_name
from intendora.web.phone_door import PhoneDoor

MAX_BODY = 64 * 1024  # a request body over this many bytes is refused (65536 itself passes)
LOOPBACK_HOSTS = ("127.0.0.1", "localhost")
# The page may load only from its own origin: no inline script or style, no outside request.
CSP = "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
# The connector's own paths (web/callers.py) carry their own credentials, so they are not asked for a door header.
PRIVATE_RULE = "a_private_token_works_only_on_your_network"
READ_METHODS = ("GET", "HEAD", "OPTIONS")
HEALTH_PATH = "/api/health"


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
        # an AI's token opens the connector and nothing else: never read as the person, and never repeated in the words
        if (
            scope["path"] not in CONNECTOR_PATHS
            and scope["path"] != HEALTH_PATH
            and headers.get("authorization", "").lower().startswith("bearer ")
        ):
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
    """The privacy filter of the page door: what an `ai:` or `agent:` caller is answered on any `/api` path
    passes `view.ai_filter` once, here, so no route carries its own copy. The caller is the one `WriteDoor` worked out from the headers.

    The one other caller who does not read the person's obstacle plans is the person on the command line (or any caller other than the
    person in the app): `/api/node/...` drops them for that caller here too, so no route strips them itself.

    The day's header keeps `obstacle_plans` as an empty list for such a caller (the page's own contract); the filter would drop the key."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        caller = scope.get("state", {}).get("caller") if scope["type"] == "http" else None
        if caller is None or not scope["path"].startswith("/api/") or scope["path"] == HEALTH_PATH:
            return await self.app(scope, receive, send)
        ai = caller["actor"].startswith("agent:") or str(caller["via"]).startswith("ai:")
        if not ai and (caller["actor"], caller["via"]) == ("person", "web"):
            return await self.app(scope, receive, send)
        if not ai and not scope["path"].startswith("/api/node/"):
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
                body = await anyio.to_thread.run_sync(self._filtered, scope["app"].state.store, body, ai)
            start["headers"] = [(k, v) for k, v in start["headers"] if k.lower() != b"content-length"]
            start["headers"].append((b"content-length", str(len(body)).encode()))
            await send(start)
            await send({"type": "http.response.body", "body": body})

        return await self.app(scope, receive, hold)

    @staticmethod
    def _filtered(store, body, ai):
        try:
            result = json.loads(body)
        except ValueError:
            return body
        if not ai:  # the person on the command line: not an AI, but obstacle plans are for the person in the app only
            if isinstance(result, dict) and isinstance(result.get("node"), dict):
                result["node"] = {k: v for k, v in result["node"].items() if k not in ("obstacles_json", "obstacles")}
            return json.dumps(result).encode()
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

        # the connector's and the sign-in's own paths carry their own policy, in the page or not at all
        sign_in = scope.get("path") in CONNECTOR_PATHS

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


def add_middleware(app, *, hosts, callers, phones, sessions, own_signin, routes_package):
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
    # outermost but for the headers: nothing is read before the Host is known
    app.add_middleware(ServedHosts, hosts=hosts)
    app.add_middleware(SecurityHeaders)


def served_hosts(allowed_hosts, allowed_origins, public_hosts):
    hosts = {*LOOPBACK_HOSTS, *(h.lower() for h in allowed_hosts)}
    hosts |= {urlsplit(o).hostname for o in allowed_origins if urlsplit(o).hostname}
    hosts |= {h.strip().lower() for h in public_hosts}
    return hosts
