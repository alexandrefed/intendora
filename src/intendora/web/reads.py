"""The routes that only read: the grid, the day, a node, what the agents are doing, the reflections, the caller and the export."""

import anyio.to_thread
from starlette.responses import JSONResponse

from intendora.ops import Refused
from intendora.ops.agent_work import read_agent_work
from intendora.ops.backup import export_all
from intendora.ops.day import parse_date, read_day
from intendora.ops.node_read import read_node
from intendora.ops.page_grid import page_grid
from intendora.ops.reflect import read_reflections
from intendora.web.answers import _json, who_did_it


class ReadHandlers:
    """The read routes of `Handlers` (it supplies `store`, `callers` and `now()`)."""

    async def grid(self, request):
        node_id = request.path_params.get("node_id")
        try:
            body = await anyio.to_thread.run_sync(page_grid, self.store, node_id, self.now())
        # a not-found keeps its words; anything else is a logged 500, and the next request is still answered
        except Exception as exc:
            return _json(exc, read=True)
        return JSONResponse(body)

    async def day(self, request):
        try:
            text = request.query_params.get("date")
            the_day = parse_date(text) if text is not None else None
            centre = request.query_params.get("centre")  # absent is the default; present and empty is refused
            # the caller as for a write: obstacle plans go to the person in the app only
            actor, via = who_did_it(request.headers)
            body = await anyio.to_thread.run_sync(
                lambda: read_day(self.store, actor=actor, via=via, day=the_day, now=self.now(), centre=centre)
            )
        except Exception as exc:  # a refusal keeps its own words; anything else is the 500 shape
            return _json(exc, read=True)
        return JSONResponse({"ok": True, **body})

    async def agent_work(self, _request):
        try:
            body = await anyio.to_thread.run_sync(lambda: read_agent_work(self.store, now=self.now()))
        except Exception as exc:
            return _json(exc, read=True)
        return JSONResponse({"ok": True, **body})

    async def node(self, request):
        try:
            actor, via = who_did_it(request.headers)  # as for the day: obstacle plans go to the person in the app only
            found = await anyio.to_thread.run_sync(
                lambda: read_node(self.store, request.path_params["node_id"], actor=actor, via=via, now=self.now())
            )
        except Exception as exc:
            return _json(exc, read=True)
        return JSONResponse({"ok": True, **found})

    async def caller(self, request):
        device, through_proxy = self.callers.device_of(request.scope)
        try:
            actor, via = who_did_it(request.headers)
        except Exception as exc:
            return _json(exc, read=True)
        return JSONResponse({"ok": True, "device": device, "through_proxy": through_proxy, "actor": actor, "via": via})

    async def reflections(self, request):
        try:
            found = await anyio.to_thread.run_sync(
                lambda: read_reflections(self.store, request.query_params.get("from"), request.query_params.get("to"))
            )
        except Exception as exc:
            return _json(exc, read=True)
        return JSONResponse({"ok": True, "reflections": found})

    async def export(self, request):
        try:
            actor, _via = who_did_it(request.headers)
            if actor.startswith("agent:"):
                return _json(
                    Refused(
                        "exporting_is_for_the_person",
                        "Only the person can export everything.",
                    ),
                    403,
                )
            body = await anyio.to_thread.run_sync(lambda: export_all(self.store, now=self.now()))
        except Exception as exc:
            return _json(exc, read=True)
        return JSONResponse({"ok": True, **body})
