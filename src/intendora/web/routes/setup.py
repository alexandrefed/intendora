"""`GET /api/setup/script`, the three setup operations, and the start check of the session script (slice 5c).

The read is `read_session_script` for the request's caller, which `WriteDoor` stored in `request.scope["state"]["caller"]`; this
module never works it out. The operations are served by the door at `POST /api/ops/<name>`. The start check makes `intendora serve`
stop with exit 2 on a script the check finds a problem with.
"""

import anyio.to_thread
from starlette.responses import JSONResponse
from starlette.routing import Route

from intendora import content
from intendora.ops.result import HTTP_STATUS, STATUS_FOR_RULE, error_body
from intendora.ops.setup_read import read_session_script
from intendora.ops.setup_write import open_session, save_draft, skip_session


def _refusal(exc):
    body = error_body(exc)
    error = body["error"]
    return JSONResponse(body, status_code=STATUS_FOR_RULE.get(error["rule"]) or HTTP_STATUS[error["code"]])


async def script(request):
    caller = request.scope.get("state", {}).get("caller", {})
    clock = request.app.state.clock
    now = clock() if callable(clock) else clock
    session = request.query_params.get("session") or None
    scope = request.query_params.get("scope") or None
    try:
        body = await anyio.to_thread.run_sync(
            lambda: read_session_script(
                request.app.state.store,
                actor=caller.get("actor", "person"),
                via=caller.get("via", "web"),
                session=session,
                scope=scope,
                now=now,
            )
        )
    except Exception as exc:  # a refusal keeps its own words; anything else is the 500 shape
        return _refusal(exc)
    return JSONResponse(body)


def script_problems():
    """One line per problem the session script has; none when it is sound (`content.check_script`)."""
    return content.check_script(content.load_script())


ROUTES = [Route("/api/setup/script", script)]
OPERATIONS = {"save_draft": save_draft, "open_session": open_session, "skip_session": skip_session}
START_CHECKS = [script_problems]

PHONE_ROUTES = ["/api/setup/script"]
PHONE_OPERATIONS = ["save_draft", "open_session", "skip_session"]
