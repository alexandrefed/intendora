"""`GET /api/setup/state` and the start check of the session script.

The read is `setup_needs.read` for the request's caller, which `WriteDoor` stored in `request.scope["state"]["caller"]`; this module never
works it out. The page, the AI and the Home card all read this one answer. The start check makes `intendora serve` stop with exit 2 on a
script the check finds a problem with.
"""

import anyio.to_thread
from starlette.responses import JSONResponse
from starlette.routing import Route

from intendora import content
from intendora.ops import setup_needs


async def state(request):
    caller = request.scope.get("state", {}).get("caller") or {"actor": "person", "via": "web"}
    clock = request.app.state.clock
    now = clock() if callable(clock) else clock
    return JSONResponse(
        await anyio.to_thread.run_sync(
            lambda: setup_needs.read(request.app.state.store, caller, now=now, goal=request.query_params.get("goal"))
        )
    )


def script_problems():
    """One line per problem the session script has; none when it is sound (`content.check_script`)."""
    return content.check_script(content.load_script())


ROUTES = [Route("/api/setup/state", state)]
OPERATIONS = {}
START_CHECKS = [script_problems]

PHONE_ROUTES = ["/api/setup/state"]
PHONE_OPERATIONS = []
