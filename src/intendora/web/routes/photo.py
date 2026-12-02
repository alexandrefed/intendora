"""`POST /api/node/<id>/image` keeps a photo for a square and `GET /api/image/<name>` serves it back (night plan I; ops/photo.py has the rules).

The write door before these routes has refused a write from another site and worked out the caller; the operation refuses any caller but the
person. The photo's bytes are read here, never passed on: the store holds only the name.
"""

import anyio.to_thread
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from intendora.ops import photo
from intendora.ops.result import HTTP_STATUS, STATUS_FOR_RULE, error_body


def _refusal(exc):
    out = error_body(exc)
    error = out["error"]
    return JSONResponse(out, status_code=STATUS_FOR_RULE.get(error["rule"]) or HTTP_STATUS[error["code"]])


async def set_image(request):
    caller = (request.scope.get("state") or {}).get("caller") or {}
    data = await request.body()
    try:
        out = await anyio.to_thread.run_sync(
            lambda: photo.set_node_image(
                request.app.state.store, request.path_params["node_id"], data, request.headers.get("content-type"),
                actor=caller.get("actor"), via=caller.get("via"), now=request.app.state.clock(),
            )
        )  # fmt: skip
    except Exception as exc:  # every refusal is answered in the server's words, as every /api write is
        return _refusal(exc)
    return JSONResponse(out)


async def get_image(request):
    try:
        body, kind = await anyio.to_thread.run_sync(
            photo.read_image, request.app.state.store, request.path_params["name"]
        )
    except Exception as exc:
        return _refusal(exc)
    return Response(body, media_type=kind, headers={"Cache-Control": "private, max-age=31536000, immutable"})


ROUTES = [
    Route("/api/node/{node_id}/image", set_image, methods=["POST"]),
    Route("/api/image/{name}", get_image, methods=["GET"]),
]

PHONE_ROUTES = ["/api/node/{node_id}/image", "/api/image/{name}"]
PHONE_OPERATIONS = []
