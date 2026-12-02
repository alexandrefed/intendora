"""`GET /api/connections` and the operations that connect, approve and disconnect an AI (slice 5b).

The caller is the one `WriteDoor` stored in `request.scope["state"]["caller"]`; this module never works it out. A token is in
the one response that makes it and in no other.
"""

import anyio.to_thread
from starlette.responses import JSONResponse
from starlette.routing import Route

from intendora.ops import Refused
from intendora.ops.connections import approve_connection, connect_ai, list_connections, revoke_ai
from intendora.ops.result import error_body


async def connections(request):
    caller = request.scope.get("state", {}).get("caller", {})
    if caller.get("actor") != "person":
        refusal = Refused(
            "connecting_an_ai_happens_in_the_app", "Only the person sees the connected AIs, in Intendora."
        )
        return JSONResponse(error_body(refusal), status_code=403)
    listed = await anyio.to_thread.run_sync(list_connections, request.app.state.store)
    return JSONResponse({"ok": True, "connections": listed})


ROUTES = [Route("/api/connections", connections)]
OPERATIONS = {"connect_ai": connect_ai, "approve_connection": approve_connection, "revoke_ai": revoke_ai}

PHONE_ROUTES = ["/api/connections"]
PHONE_OPERATIONS = ["approve_connection", "revoke_ai"]  # not connect_ai: a phone never makes a private token
