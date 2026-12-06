"""`POST /api/ops/confirm_achieved`: the door serves every operation of `OPERATIONS` at `/api/ops/<name>`."""

from intendora.ops.confirm import OPERATIONS  # the gatherer reads this name

__all__ = ["OPERATIONS"]

PHONE_ROUTES = []
PHONE_OPERATIONS = []  # computer-only until declared
