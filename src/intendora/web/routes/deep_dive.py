"""The reads of the deep dive (step 16c): `GET /api/graph?page=N`, `GET /api/history?node_id=X&day=YYYY-MM-DD&include_note_shown=true&page=N` and `GET /api/audits`.

Each is the operation of the same name for the caller worked out from the headers as for a write, answered as `{"ok": true, ...}`. A read
changes nothing.
"""

import anyio.to_thread
from starlette.responses import JSONResponse
from starlette.routing import Route

from intendora.ops.audits import read_audits
from intendora.ops.graph import read_graph
from intendora.ops.history import read_history
from intendora.ops.result import HTTP_STATUS, STATUS_FOR_RULE, error_body


def _number(text, default=1):
    if text is None or text == "":
        return default
    try:
        return int(text)
    except ValueError:
        return text  # not a whole number: the operation refuses it in its own words


async def _answer(request, run):
    clock = request.app.state.clock
    now = clock() if callable(clock) else clock
    try:
        from intendora.web.app import who_did_it  # imported here because the app loads this module

        actor, via = who_did_it(request.headers)
        body = await anyio.to_thread.run_sync(lambda: run(request.app.state.store, actor, via, now))
    except Exception as exc:
        out = error_body(exc)
        error = out["error"]
        return JSONResponse(out, status_code=STATUS_FOR_RULE.get(error["rule"]) or HTTP_STATUS[error["code"]])
    return JSONResponse({"ok": True, **body})


async def graph(request):
    page = _number(request.query_params.get("page"))
    return await _answer(
        request, lambda store, actor, via, now: read_graph(store, actor=actor, via=via, page=page, now=now)
    )


async def history(request):
    page = _number(request.query_params.get("page"))
    node = request.query_params.get("node_id") or None
    day = request.query_params.get("day") or None  # a text that is not a date: read_history refuses it in its own words
    noted = request.query_params.get("include_note_shown")
    noted = {"true": True, "false": False}.get(noted, noted)  # anything else is refused by read_history, not guessed
    return await _answer(
        request,
        lambda store, actor, via, now: read_history(  # noqa: ARG005
            store, node_id=node, day=day, page=page, **({} if noted is None else {"include_note_shown": noted})
        ),
    )


async def audits(request):
    return await _answer(request, lambda store, actor, via, now: read_audits(store, actor=actor, via=via, now=now))


ROUTES = [Route("/api/graph", graph), Route("/api/history", history), Route("/api/audits", audits)]

PHONE_ROUTES = []
PHONE_OPERATIONS = []  # computer-only: the deep dive is read on the computer
