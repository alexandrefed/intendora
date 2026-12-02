"""The `reopen_session` operation, served at `POST /api/ops/reopen_session`: a kept part of the setup becomes drafts again (node reopen-part)."""

from intendora.ops.reopen import reopen_session

OPERATIONS = {"reopen_session": reopen_session}
PHONE_ROUTES = []
PHONE_OPERATIONS = []  # computer-only: reopening a kept part of the setup is done on the computer
