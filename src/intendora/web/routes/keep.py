"""The `keep_session` operation, served at `POST /api/ops/keep_session` (slice 12b). The door decides who is calling; Keep refuses anyone but the person on the page."""

from intendora.ops.keep import keep_session

OPERATIONS = {"keep_session": keep_session}

PHONE_ROUTES = []
PHONE_OPERATIONS = ["keep_session"]
