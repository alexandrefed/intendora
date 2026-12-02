"""`GET /api/settings`: the settings the person sees on the page (slice 12a2), for the person only.

The answer is what the connector's `read_settings` returns, from the one operations function both call.
"""

import anyio
from starlette.responses import JSONResponse
from starlette.routing import Route

from intendora.ops import Refused
from intendora.ops import settings as settings_ops
from intendora.ops.result import error_body


async def settings(request):
    caller = request.scope.get("state", {}).get("caller", {})
    if caller.get("actor") != "person":
        refusal = Refused("the_settings_are_for_the_person", "Only the person reads the settings, in Intendora.")
        return JSONResponse(error_body(refusal), status_code=403)
    out = await anyio.to_thread.run_sync(settings_ops.read_settings, request.app.state.store)
    return JSONResponse({"ok": True, **out})


ROUTES = [Route("/api/settings", settings)]

PHONE_ROUTES = ["/api/settings"]
PHONE_OPERATIONS = []
