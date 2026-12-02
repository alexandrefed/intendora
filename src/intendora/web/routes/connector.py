"""`GET /api/connector`: the two addresses an AI can be given (slice 11b-1), for the person only.

`public_address` is the public sign-in's address when the sign-in is on, else null. It was worked out once, when the app was built.
"""

from starlette.responses import JSONResponse
from starlette.routing import Route

from intendora.ops import Refused
from intendora.ops.result import error_body


async def connector(request):
    caller = request.scope.get("state", {}).get("caller", {})
    if caller.get("actor") != "person":
        refusal = Refused(
            "the_connector_addresses_are_for_the_person", "Only the person sees how an AI reaches Intendora."
        )
        return JSONResponse(error_body(refusal), status_code=403)
    return JSONResponse({"ok": True, "private_path": "/mcp", "public_address": request.app.state.public_address})


ROUTES = [Route("/api/connector", connector)]

PHONE_ROUTES = ["/api/connector"]
PHONE_OPERATIONS = []
