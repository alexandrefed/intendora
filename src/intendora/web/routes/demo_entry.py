"""`GET /demo` and `GET /demo/replay.json`: the demo opens straight on Doug's grid; these are only its old address and the replay's turns.

`/demo` answers 303 to `/` (older links and the printed address keep working); `/demo/replay.json` is `demo/doug-replay.json`, the turns of
Doug's first sitting that the replay steps through. In the normal service both answer 404.
"""

from starlette.responses import FileResponse, Response
from starlette.routing import Route

from intendora import demo

PHONE_ROUTES = []  # computer-only
PHONE_OPERATIONS = []
DEMO_ONLY = True  # `gather` leaves this module out of every service but `intendora demo`


def _not_found():
    return Response(
        '{"ok": false, "error": {"rule": "no_such_route", "message": "There is nothing at this address."}}',
        404,
        media_type="application/json",
    )


async def entry(request):
    if request.app.state.demo_var is None:
        return _not_found()
    return Response(status_code=303, headers={"Location": "/"})


async def replay(request):
    if request.app.state.demo_var is None:
        return _not_found()
    return FileResponse(
        demo.DEMO_DIR / "doug-replay.json", media_type="application/json", headers={"Cache-Control": "no-cache"}
    )


ROUTES = [Route("/demo", entry, methods=["GET"]), Route("/demo/replay.json", replay, methods=["GET"])]
