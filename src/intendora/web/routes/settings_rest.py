"""The rest of Settings (slice 10f): what the screen shows, `Back up now`, `Export`, and the weekly review day.

`GET /api/settings/screen` is the choices and the words, decided in `ops/settings_screen.py`. The three computer-only routes work with the
folder the service was started with. Every change of this screen goes through `set_settings` (the one operation a phone reaches).
"""

import json

import anyio
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from intendora.ops import Refused
from intendora.ops.backup import export_all
from intendora.ops.result import HTTP_STATUS, STATUS_FOR_RULE, error_body
from intendora.ops.settings_screen import back_up_now, settings_screen


def _clock(request):
    clock = request.app.state.clock
    return clock() if callable(clock) else clock


def _person_only(request, rule, message):
    caller = request.scope.get("state", {}).get("caller", {})
    if caller.get("actor") == "person":
        return None
    return JSONResponse(error_body(Refused(rule, message)), status_code=403)


def _failed(exc):
    body = error_body(exc)
    return JSONResponse(
        body, status_code=STATUS_FOR_RULE.get(body["error"]["rule"]) or HTTP_STATUS[body["error"]["code"]]
    )


async def screen(request):
    refused = _person_only(
        request, "the_settings_are_for_the_person", "Only the person reads the settings, in Intendora."
    )
    if refused is not None:
        return refused
    state = request.app.state
    out = await anyio.to_thread.run_sync(
        lambda: settings_screen(state.store, backup_dir=state.backup_dir, now=_clock(request))
    )
    return JSONResponse({"ok": True, "screen": out})


async def backup_now(request):
    refused = _person_only(request, "backing_up_from_settings_is_the_persons", "Only you back up from Settings.")
    if refused is not None:
        return refused
    state = request.app.state
    caller = request.scope.get("state", {}).get("caller", {})
    try:
        out = await anyio.to_thread.run_sync(
            lambda: back_up_now(
                state.store, state.backup_dir, now=_clock(request), keep=state.keep, actor=caller.get("actor")
            )
        )
    except Exception as exc:  # a refusal keeps its own words
        return _failed(exc)
    return JSONResponse(out)


async def export_file(request):
    refused = _person_only(request, "exporting_is_for_the_person", "Only the person can export everything.")
    if refused is not None:
        return refused
    state = request.app.state
    now = _clock(request)
    try:
        document = await anyio.to_thread.run_sync(lambda: export_all(state.store, now=now))
    except Exception as exc:
        return _failed(exc)
    name = f"intendora-export-{now:%Y%m%d}.json"
    return Response(
        json.dumps(document, ensure_ascii=False),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


ROUTES = [
    Route("/api/settings/screen", screen),
    Route("/api/settings/backup", backup_now, methods=["POST"]),
    Route("/api/settings/export", export_file),
]

PHONE_ROUTES = ["/api/settings/screen"]  # read-only, person only: the phone sets settings, so it reads their screen
PHONE_OPERATIONS = []  # computer-only until declared
