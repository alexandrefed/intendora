"""`GET /api/traceability`: the traceability lists with the title of every node they name, for the page (step 16b).

It is `traceability_with_titles` for the caller worked out from the headers exactly as for a write, answered as `{"ok": true, "lists": ..., "titles": ...}`.
A read changes nothing. The connector's own `read_traceability` answer is not this one and is unchanged.
"""

import anyio.to_thread
from starlette.responses import JSONResponse
from starlette.routing import Route

from intendora.ops.result import HTTP_STATUS, STATUS_FOR_RULE, error_body
from intendora.ops.traceability import traceability_with_titles


async def traceability(request):
    clock = request.app.state.clock
    now = clock() if callable(clock) else clock
    try:
        from intendora.web.app import (
            who_did_it,
        )  # the caller as for a write; imported here because the app loads this module

        actor, via = who_did_it(request.headers)
        body = await anyio.to_thread.run_sync(
            lambda: traceability_with_titles(request.app.state.store, actor=actor, via=via, now=now)
        )
    except Exception as exc:
        out = error_body(exc)
        error = out["error"]
        return JSONResponse(out, status_code=STATUS_FOR_RULE.get(error["rule"]) or HTTP_STATUS[error["code"]])
    return JSONResponse({"ok": True, **body})


ROUTES = [Route("/api/traceability", traceability)]

PHONE_ROUTES = []
PHONE_OPERATIONS = []  # computer-only
