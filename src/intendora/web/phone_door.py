"""The public port's door for a signed-in phone (plan 2.3), in a fixed order, in place of `PublicRoute` when phones are on.

The rule: nothing on the public way answers without a live phone session, except the open paths; an AI's token never opens the page,
a phone cookie never reaches the connector, the command line and agents are the computer's, only what a route module declared is
reachable, and a write carries the page's own origin and the session's CSRF value. A refused request changes and renews nothing.
"""

import hmac
from urllib.parse import urlsplit

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse, RedirectResponse
from starlette.routing import compile_path

from intendora.ops import Refused
from intendora.ops.result import error_body
from intendora.signin.phone import COOKIE, IDLE_SECONDS, PLAIN_COOKIE, SESSION_PREFIX
from intendora.web import phone_reach
from intendora.web.callers import CONNECTOR_PATHS

RULE_AI = "an_ai_token_does_not_open_the_page"
RULE_CLI = "the_command_line_works_only_on_this_computer"
RULE_SIGN_IN = "sign_in_on_this_phone"
RULE_COMPUTER = "this_is_done_on_the_computer"
RULE_WRITE = "a_phone_write_carries_its_token"
MESSAGES = {
    RULE_AI: "An AI's token opens only the connector, not the page.",
    RULE_CLI: "The command line and agents reach Intendora only on the computer where it runs.",
    RULE_SIGN_IN: "Sign in on this phone first: open the page and type the code Intendora shows on your computer.",
    RULE_COMPUTER: "This is done on the computer where Intendora runs.",
    RULE_WRITE: "This change did not come from Intendora's page on this phone, so nothing was changed.",
}
READ_METHODS = ("GET", "HEAD", "OPTIONS")
NO_STORE_EXACT = ("/", "/signin", "/signout", "/app")
CLEAR_SITE_DATA = '"cache", "storage"'


def _refusal(rule, status):
    response = JSONResponse(error_body(Refused(rule, MESSAGES[rule])), status_code=status)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Vary"] = "Cookie"
    return response


def _cookies(raw_headers):
    """Every `name=value` the request's Cookie headers carry, in order."""
    pairs = []
    for key, value in raw_headers:
        if key == b"cookie":
            for part in value.decode("latin-1").split(";"):
                name, _, text = part.strip().partition("=")
                if name:
                    pairs.append((name, text))
    return pairs


class PhoneDoor:
    def __init__(self, app, phones, base_url, routes, operations):
        self.app, self.phones = app, phones
        parts = urlsplit(base_url)
        self.origin = f"{parts.scheme}://{parts.netloc}"
        self.secure = parts.scheme == "https"
        self.cookie_name = COOKIE if self.secure else PLAIN_COOKIE
        self.operations = frozenset(operations)
        self.templates = [(template, compile_path(template)[0]) for template in routes]

    def _declared(self, path):
        for template, regex in self.templates:
            found = regex.match(path)
            if found:
                if template == "/api/ops/{operation}":
                    return found.group("operation") in self.operations
                return True
        return False

    def _expire(self, response):
        response.delete_cookie(self.cookie_name, path="/", secure=self.secure, httponly=True, samesite="lax")
        response.headers["Clear-Site-Data"] = CLEAR_SITE_DATA
        return response

    def _renewal(self, token):
        secure = "; Secure" if self.secure else ""
        return f"{self.cookie_name}={token}; Max-Age={IDLE_SECONDS}; Path=/; SameSite=Lax{secure}; HttpOnly"

    async def __call__(self, scope, receive, send):  # noqa: C901 - one top-to-bottom sequence of checks; splitting it would scatter the order the rules run in
        if scope["type"] != "http" or not scope.get("state", {}).get("public_route"):
            return await self.app(scope, receive, send)
        path, method = scope["path"], scope["method"]
        raw = list(scope["headers"])
        headers = {k: v.decode("latin-1") for k, v in raw}
        # 1. the connector's own paths never see a phone cookie
        if path in CONNECTOR_PATHS:
            kept, removed = [], False
            for key, value in raw:
                if key != b"cookie":
                    kept.append((key, value))
                    continue
                parts = [
                    p
                    for p in value.decode("latin-1").split(";")
                    if p.strip().partition("=")[0] not in (COOKIE, PLAIN_COOKIE)
                ]
                removed = removed or len(parts) != len(value.decode("latin-1").split(";"))
                if parts:
                    kept.append((key, "; ".join(p.strip() for p in parts).encode("latin-1")))
            if removed:
                scope["headers"] = kept
            return await self.app(scope, receive, send)
        # 2. an AI's token is not a session
        if b"authorization" in headers:
            return await _refusal(RULE_AI, 403)(scope, receive, send)
        # 3. the command line and agents are the computer's
        if b"intendora-client" in headers or b"intendora-agent" in headers:
            return await _refusal(RULE_CLI, 403)(scope, receive, send)
        # 4. open paths
        if phone_reach.is_sessionless(method, path):
            return await self.app(scope, receive, self._with_headers(send, path, None))
        # 5. a live session
        sent = [value for name, value in _cookies(raw) if name == self.cookie_name]
        token, phone = (sent[-1] if sent else None), None
        if token is not None and token.startswith(SESSION_PREFIX):
            phone = await self.phones.verify(token)
        if phone is None:
            page_navigation = path == "/" or (path == "/app" and "text/html" in headers.get(b"accept", ""))
            if page_navigation and method in ("GET", "HEAD"):
                response = RedirectResponse("/signin", status_code=303)
                response.headers["X-Frame-Options"] = "DENY"
                response.headers["Cache-Control"] = "no-store"
                response.headers["Vary"] = "Cookie"
            else:
                response = _refusal(RULE_SIGN_IN, 401)
            if token is not None:
                self._expire(response)
            return await response(scope, receive, send)
        # 6. only what was declared
        if not self._declared(path):
            return await _refusal(RULE_COMPUTER, 403)(scope, receive, send)
        # 7. a write carries the page's own origin and the session's CSRF value
        if method not in READ_METHODS:
            fetch_site = headers.get(b"sec-fetch-site")
            ok = (
                headers.get(b"origin") == self.origin
                and (fetch_site is None or fetch_site == "same-origin")
                and hmac.compare_digest(
                    self.phones.csrf_for(token).encode("ascii"), headers.get(b"intendora-csrf", "").encode("utf-8")
                )
            )
            if not ok:
                return await _refusal(RULE_WRITE, 403)(scope, receive, send)
        # 8. pass on as the person on the web
        scope.setdefault("state", {})["phone"] = {"id": phone.id, "csrf": self.phones.csrf_for(token)}
        renew = None
        if phone.renew:
            await self.phones.touch(token)
            renew = self._renewal(token)
        return await self.app(scope, receive, self._with_headers(send, path, renew))

    def _with_headers(self, send, path, renew):
        async def wrapped(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Frame-Options"] = "DENY"
                vary = headers.get("vary")
                if not vary or "cookie" not in vary.lower():
                    headers["Vary"] = f"{vary}, Cookie" if vary else "Cookie"
                if path in NO_STORE_EXACT or path.startswith("/api/"):
                    headers["Cache-Control"] = "no-store"
                if renew is not None:
                    headers.append("Set-Cookie", renew)
            await send(message)

        return wrapped
