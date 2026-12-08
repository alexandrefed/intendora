"""`GET /` (and `GET /app`, which answers the same): the shell of the page, with today's projection embedded so the first paint needs no second request.

The body of the embedded JSON is exactly what `GET /api/day` answers. The shell is never cached by the browser, because it carries
today's data. No script is inline: the one JSON block is data, every other script has a `src`.
"""

import html
import json
import pathlib

import anyio.to_thread
from starlette.responses import HTMLResponse
from starlette.routing import Route

from intendora import view
from intendora.ops import chain
from intendora.ops.day import parse_date, read_day
from intendora.web.routes.health import is_rehearsal

PHONE_ROUTES = ["/app"]
PHONE_OPERATIONS = []

_SHELL = pathlib.Path(__file__).resolve().parent.parent / "static" / "app.html"


def _json_for_html(body):
    """The JSON text made safe to sit inside a script element: no `</script` and no `<!--` can appear in it."""
    return json.dumps(body, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _why_of(store, body):
    """The way up to the main goal for each of today's counted squares, compact: `{node id: {centre: {id, title}, path: [hop, ...]}}`.

    The page's tray and its why-column draw from this, so they ask the service for nothing (the page makes no request of its own): a hop is
    `{to, title, reason, reason_source}` and the path is the first the Why chain gives. A square with no way up is left out.
    """
    placed = {c["node_id"] for c in body.get("cells", []) if c.get("node_id")}
    out = {}
    for n in body.get("nodes", []):
        counted = n["type"] in view.COUNTED and n["target"] > 0 and n["state"] not in ("parked", "resting")
        if n["node_id"] not in placed or not counted:
            continue
        try:
            got = chain.goal_chain(store, n["node_id"])
        except Exception:  # a square whose chain cannot be read shows no chain; the day still opens
            continue
        if got.get("paths"):
            out[n["node_id"]] = {
                "centre": {"id": got["centre"]["id"], "title": got["centre"]["title"]},
                "path": [
                    {k: hop.get(k) for k in ("to", "title", "reason", "reason_source")} for hop in got["paths"][0]
                ],
            }
    return out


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
    from intendora.web.answers import _json, who_did_it  # imported late: the app imports this package while it builds

    app = request.app
    try:
        text = request.query_params.get("date")
        the_day = parse_date(text) if text is not None else None
        centre = request.query_params.get("centre")
        actor, via = who_did_it(request.headers)
        clock = app.state.clock
        now = clock() if callable(clock) else clock

        def read():
            body = read_day(app.state.store, actor=actor, via=via, day=the_day, now=now, centre=centre)
            return body, ({} if centre else _why_of(app.state.store, body))

        body, why = await anyio.to_thread.run_sync(read)
    except Exception as exc:  # a refusal keeps its own words; anything else is the 500 shape
        return _json(exc)
    page = _SHELL.read_text(encoding="utf-8")
    page = (
        page.replace("{{CSRF_META}}", _csrf_meta(request))
        .replace("{{DAY_JSON}}", _json_for_html({"ok": True, **body}))
        .replace("{{WHY_ATTR}}", html.escape(json.dumps(why, ensure_ascii=False), quote=True))
    )
    page = page.replace("{{LABEL}}", html.escape(getattr(app.state, "label", "Intendora")))
    return HTMLResponse(page, headers={"Cache-Control": "no-cache"})


ROUTES = [Route("/", shell), Route("/app", shell)]
