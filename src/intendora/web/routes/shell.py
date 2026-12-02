"""`GET /` (and `GET /app`, which answers the same): the shell of the page, with today's projection embedded so the first paint needs no second request (slice 6a3).

The body of the embedded JSON is exactly what `GET /api/day` answers. The shell is never cached by the browser, because it carries
today's data. No script is inline: the one JSON block is data, every other script has a `src`.
"""

import html
import json
import pathlib

import anyio.to_thread
from starlette.responses import HTMLResponse
from starlette.routing import Route

from intendora.ops.day import parse_date, read_day
from intendora.web.routes.health import is_rehearsal

PHONE_ROUTES = ["/app"]
PHONE_OPERATIONS = []

_SHELL = pathlib.Path(__file__).resolve().parent.parent / "static" / "app.html"


def _json_for_html(body):
    """The JSON text made safe to sit inside a script element: no `</script` and no `<!--` can appear in it."""
    return json.dumps(body, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _csrf_meta(request):
    phone = request.scope.get("state", {}).get("phone")
    token = phone.get("csrf") if isinstance(phone, dict) else getattr(phone, "csrf", None)
    meta = f'<meta name="intendora-csrf" content="{html.escape(str(token), quote=True)}">' if token else ""
    if getattr(
        request.app.state, "demo", False
    ):  # a service that runs the demo says so on the page (the feature `demo_mark`)
        meta += '<meta name="intendora-demo" content="1">'
        grid = getattr(request.app.state, "demo_grid", None)
        meta += f'<meta name="intendora-demo-grid" content="{html.escape(str(grid or ""), quote=True)}">'
    if is_rehearsal(request.app.state.store):  # the feature `rehearsal_mark` says the store is not kept
        meta += '<meta name="intendora-rehearsal" content="1">'
    return meta


async def shell(request):
    from intendora.web.app import _json, who_did_it  # imported late: the app imports this package while it builds

    app = request.app
    try:
        text = request.query_params.get("date")
        the_day = parse_date(text) if text is not None else None
        centre = request.query_params.get("centre")
        actor, via = who_did_it(request.headers)
        clock = app.state.clock
        now = clock() if callable(clock) else clock
        body = await anyio.to_thread.run_sync(
            lambda: read_day(app.state.store, actor=actor, via=via, day=the_day, now=now, centre=centre)
        )
    except Exception as exc:  # a refusal keeps its own words; anything else is the 500 shape
        return _json(exc)
    page = _SHELL.read_text(encoding="utf-8")
    page = page.replace("{{CSRF_META}}", _csrf_meta(request)).replace(
        "{{DAY_JSON}}", _json_for_html({"ok": True, **body})
    )
    page = page.replace("{{LABEL}}", html.escape(getattr(app.state, "label", "Intendora")))
    return HTMLResponse(page, headers={"Cache-Control": "no-cache"})


ROUTES = [Route("/", shell), Route("/app", shell)]
