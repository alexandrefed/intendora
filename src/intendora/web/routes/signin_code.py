"""`GET /api/signin-code` (GR30): the one-time sign-in code, for the app's page on this computer's own port.

While an AI's sign-in waits, the page shows its code in the notices band, so a person with no terminal (a background service) can
read it. The rule: never through the public way. A request that came by the public port, a tunnel or a connector device is answered
as if the path did not exist, whatever it carries (a phone session, an AI token); this path is in no `PHONE_ROUTES`, so the phone
door refuses it too. Only the person's own page on the local port gets the code, from memory, never stored.
"""

from starlette.responses import JSONResponse
from starlette.routing import Route

from intendora.ops import NotFound
from intendora.ops.result import error_body


def _nothing_here():
    return JSONResponse(error_body(NotFound("no_such_route", "There is nothing at this address.")), status_code=404)


async def signin_code(request):
    state = request.scope.get("state", {})
    if state.get("public_route") or state.get("through_proxy") or request.headers.get("authorization"):
        return _nothing_here()
    if state.get("caller", {}).get("actor") != "person":
        return _nothing_here()
    books = [
        getattr(request.app.state, "signin_codes", None),
        getattr(getattr(request.app.state, "phones", None), "codes", None),
    ]
    codes = [
        {"label": label, "code": code, "seconds": left} for book in books if book for label, code, left in book.live()
    ]
    return JSONResponse({"ok": True, "codes": codes}, headers={"Cache-Control": "no-store"})


ROUTES = [Route("/api/signin-code", signin_code)]

PHONE_ROUTES = []  # never reachable by a phone
PHONE_OPERATIONS = []
