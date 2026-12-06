"""`GET /demo` and `POST /demo/choose`: the demo entry screen, where the judge chooses how to start. Served by `intendora demo` only.

In the normal service both answer 404. Choosing replaces the served copy with a fresh, date-moved copy of the chosen grid and
answers 303 to `/`. The door (Origin) is judged by `WriteDoor` before this module sees the request.
"""

import pathlib
from urllib.parse import parse_qs

import anyio.to_thread
from starlette.responses import HTMLResponse, Response
from starlette.routing import Route

from intendora import demo

PHONE_ROUTES = []  # computer-only: the demo entry is a page for the computer
PHONE_OPERATIONS = []
DEMO_ONLY = True  # `gather` leaves this module out of every service but `intendora demo`

_PAGE = pathlib.Path(__file__).resolve().parent.parent / "static" / "demo.html"


def _not_found():
    return Response(
        '{"ok": false, "error": {"rule": "no_such_route", "message": "There is nothing at this address."}}',
        404,
        media_type="application/json",
    )


async def entry(request):
    if request.app.state.demo_var is None:
        return _not_found()
    return HTMLResponse(_PAGE.read_text(encoding="utf-8"), headers={"Cache-Control": "no-cache"})


async def choose(request):
    var = request.app.state.demo_var
    if var is None:
        return _not_found()
    body = parse_qs((await request.body()).decode("utf-8", "replace"), keep_blank_values=True)
    grid = (body.get("grid") or [""])[0]
    if grid not in (*demo.GRIDS, "blank"):
        return Response(
            '{"ok": false, "error": {"rule": "a_demo_grid_is_build_ohtani_or_blank", "message": "Choose build, ohtani or blank."}}',
            400,
            media_type="application/json",
        )
    await anyio.to_thread.run_sync(lambda: demo.swap(request.app.state.store, grid, var))
    request.app.state.demo_grid = None if grid == "blank" else grid
    return Response(status_code=303, headers={"Location": "/"})


ROUTES = [Route("/demo", entry, methods=["GET"]), Route("/demo/choose", choose, methods=["POST"])]
