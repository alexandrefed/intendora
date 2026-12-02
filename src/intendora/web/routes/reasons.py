"""The `keep_reason` operation, served at `POST /api/ops/keep_reason` (step 10c). The door decides who is calling."""

from intendora.ops.links import keep_reason

OPERATIONS = {"keep_reason": keep_reason}
PHONE_ROUTES = []
PHONE_OPERATIONS = []  # computer-only: keeping a reason is done on the computer
