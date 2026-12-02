"""`GET /api/chain?node=<id>`: the chain from a square up to the centre Goal, for the page (13d2's first day, 16a's Why).

It is exactly the connector's `goal_chain` (one function, `ops.chain.goal_chain`), answered as `{"ok": true, ...}`, so the
page never rebuilds the chain from node reads. An agent caller is answered through the page door's privacy filter like
every other /api read. A read changes nothing.
"""

import anyio.to_thread
from starlette.responses import JSONResponse
from starlette.routing import Route

from intendora.ops import chain
from intendora.ops.result import HTTP_STATUS, STATUS_FOR_RULE, error_body


async def goal_chain(request):
    node_id = request.query_params.get("node")
    try:
        body = await anyio.to_thread.run_sync(lambda: chain.goal_chain(request.app.state.store, node_id))
    except Exception as exc:
        out = error_body(exc)
        error = out["error"]
        return JSONResponse(out, status_code=STATUS_FOR_RULE.get(error["rule"]) or HTTP_STATUS[error["code"]])
    return JSONResponse({"ok": True, **body})


ROUTES = [Route("/api/chain", goal_chain)]

PHONE_ROUTES = ["/api/chain"]
PHONE_OPERATIONS = []
