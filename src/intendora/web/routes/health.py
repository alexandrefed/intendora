"""`GET /api/health`: which store is served, and whether it is the rehearsal one (the served store, plan section 3)."""

import pathlib

import anyio.to_thread
from starlette.responses import JSONResponse
from starlette.routing import Route

from intendora import queries

REHEARSAL_PREFIX = "store-rehearsal"


def is_rehearsal(store):
    """The one rule: a store whose file name starts with the rehearsal prefix is the rehearsal store."""
    return pathlib.Path(str(store.path)).name.startswith(REHEARSAL_PREFIX)


def _health(store):
    name = pathlib.Path(str(store.path)).name
    seq = store.query(queries.GET_SEQ)
    settings = store.query(queries.GET_SETTINGS)
    props = settings[0]["props"] if settings else {}
    return {
        "ok": True,
        "store": name,
        "rehearsal": is_rehearsal(store),
        "seq": int(seq[0]["seq"]) if seq and seq[0]["seq"] is not None else 0,
        "setup_complete": props.get("setup_complete_on") is not None,
    }


async def health(request):
    return JSONResponse(await anyio.to_thread.run_sync(_health, request.app.state.store))


ROUTES = [Route("/api/health", health)]

PHONE_ROUTES = ["/api/health"]
PHONE_OPERATIONS = []
