"""The routes the app answers itself, over one store, as one object built from the read, write and file groups."""

from contextlib import asynccontextmanager

import anyio.to_thread
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from intendora.ops.roll import roll_day
from intendora.web.assets import _STATIC, AssetHandlers
from intendora.web.reads import ReadHandlers
from intendora.web.writes import WriteHandlers


class Handlers(ReadHandlers, WriteHandlers, AssetHandlers):
    """The routes the app answers itself, over one store. `app`, `connector` and `operations` are set once the app is built."""

    def __init__(self, store, callers, app_features_dir):
        self.store = store
        self.callers = callers
        self.app_features_dir = app_features_dir
        self.app = None
        self.connector = None
        self.operations = None

    def now(self):
        clock = self.app.state.clock
        return clock() if callable(clock) else clock

    @asynccontextmanager
    async def lifespan(self, _app):
        # the day rolls when the service starts
        await anyio.to_thread.run_sync(lambda: roll_day(self.store, now=self.now()))
        async with self.connector.lifespan(self.connector):  # the connector's own, entered after the day roll
            yield

    def routes(self):
        """The routes the app itself answers, before the optional pages and the connector."""
        return [
            Route("/api/backup", self.make_backup, methods=["POST"]),
            Route("/api/export", self.export),
            Route("/api/day", self.day),
            Route("/api/caller", self.caller),
            Route("/api/agent_work", self.agent_work),
            Route("/api/ops/{operation}", self.operation, methods=["POST"]),
            Route("/api/reflections", self.reflections),
            Route("/api/node/{node_id}", self.node),
            Route("/api/grid", self.grid),
            Route("/api/grid/{node_id}", self.grid),
            Route("/app-features.js", self.app_features_js),
            Route("/app-features.css", self.app_features_css),
            Route("/favicon.ico", self.favicon),
            Mount("/static", StaticFiles(directory=str(_STATIC)), name="static"),
        ]
