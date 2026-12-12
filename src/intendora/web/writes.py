"""The routes that write: the operations the page and the command line post, and the backup."""

import json

import anyio.to_thread
from starlette.responses import JSONResponse

from intendora.ops import Invalid, NotFound, Unavailable
from intendora.ops.acknowledge import OPERATIONS as ACK_OPERATIONS
from intendora.ops.backup import backup
from intendora.ops.habit_offer import OPERATIONS as HABIT_OFFER_OPERATIONS
from intendora.ops.low_capacity import set_low_capacity
from intendora.ops.proposals import decide_proposal
from intendora.ops.record import OPERATIONS as RECORD_OPERATIONS
from intendora.ops.reflect import save_pause, save_reflection
from intendora.ops.settings import mark_ai_list_seen, set_settings
from intendora.web.answers import _json

OPERATIONS = {
    **RECORD_OPERATIONS, **ACK_OPERATIONS, **HABIT_OFFER_OPERATIONS, "set_settings": set_settings, "save_reflection": save_reflection, "save_pause": save_pause,
    "mark_ai_list_seen": mark_ai_list_seen, "set_low_capacity": set_low_capacity,
    "decide_proposal": decide_proposal,
}  # fmt: skip


class WriteHandlers:
    """The write routes of `Handlers` (it supplies `store`, `operations`, `app` and `now()`)."""

    async def operation(self, request):
        name = request.path_params["operation"]
        commits_before = self.store.commits
        try:
            run_it = self.operations.get(name)
            if run_it is None:
                raise NotFound("no_such_operation", f"There is no operation '{name}'.")
            try:
                body = await request.json()
            except ValueError:
                body = None
            if not isinstance(body, dict):
                raise Invalid("a_body_is_a_json_object", "The body must be a JSON object.")
            caller = request.scope["state"]["caller"]  # worked out once by WriteDoor
            actor, via = caller["actor"], caller["via"]
            now = self.now()
            centre = request.query_params.get("centre")  # a query parameter only, never a body field
            result = await anyio.to_thread.run_sync(
                lambda: run_it(self.store, body, actor=actor, via=via, now=now, centre=centre)
            )
        except Exception as exc:  # a refusal keeps its own words; anything else is the 500 shape
            return _json(exc, committed=self.store.commits != commits_before)
        return JSONResponse(result)

    async def make_backup(self, request):
        try:
            if self.app.state.backup_dir is None:
                raise Unavailable("backups_are_not_configured", "This service was started without a backup folder.")
            raw = await request.body()
            body = json.loads(raw) if raw.strip() else {}
            if not isinstance(body, dict):
                raise Invalid("a_body_is_a_json_object", "The body must be a JSON object.")
            unknown = sorted(set(body) - {"label", "keep"})
            if unknown:
                raise Invalid("a_backup_takes_only_label_and_keep", f"Unknown field '{unknown[0]}'.", unknown[0])
            keep_now = body.get("keep", self.app.state.keep)
            now, label_now, dest = self.now(), body.get("label"), self.app.state.backup_dir
            result = await anyio.to_thread.run_sync(
                lambda: backup(self.store, dest, keep=keep_now, label=label_now, now=now)
            )
        except ValueError:
            return _json(Invalid("a_body_is_a_json_object", "The body must be a JSON object."))
        except Exception as exc:
            return _json(exc)
        return JSONResponse(result)
