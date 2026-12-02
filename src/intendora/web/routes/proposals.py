"""`GET /api/proposals`: the proposals an AI made that still wait for the person, for the setup screen to show one at a time.

It is `read_proposals` for the caller worked out from the headers exactly as for a write (`who_did_it`), answered as `{"ok": true, "proposals": [...]}`; `?status=`, `?batch_id=`,
`?session=` and `?question=` pass through. A read changes nothing.
"""

import anyio.to_thread
from starlette.responses import JSONResponse
from starlette.routing import Route

from intendora.ops.proposals import read_proposals
from intendora.ops.result import HTTP_STATUS, STATUS_FOR_RULE, error_body


async def proposals(request):
    clock = request.app.state.clock
    now = clock() if callable(clock) else clock
    status = request.query_params.get("status") or "waiting"
    batch = request.query_params.get("batch_id") or None
    session = request.query_params.get("session") or None
    question = request.query_params.get("question") or None
    try:
        from intendora.web.app import (
            who_did_it,
        )  # the caller as for a write; imported here because the app loads this module

        actor, via = who_did_it(request.headers)
        body = await anyio.to_thread.run_sync(
            lambda: read_proposals(
                request.app.state.store,
                batch_id=batch,
                status=status,
                session=session,
                question=question,
                actor=actor,
                via=via,
                now=now,
            )
        )
    except Exception as exc:
        out = error_body(exc)
        error = out["error"]
        return JSONResponse(out, status_code=STATUS_FOR_RULE.get(error["rule"]) or HTTP_STATUS[error["code"]])
    return JSONResponse({"ok": True, **body})


ROUTES = [Route("/api/proposals", proposals)]

PHONE_ROUTES = []
PHONE_OPERATIONS = []
