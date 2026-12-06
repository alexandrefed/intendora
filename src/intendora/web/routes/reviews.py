"""The `finish_review` operation, served at `POST /api/ops/finish_review`. The door decides who is calling."""

from intendora.ops.reviews import OPERATIONS  # the gatherer reads this name

__all__ = ["OPERATIONS"]

PHONE_ROUTES = []
PHONE_OPERATIONS = ["finish_review"]  # one Done on the day's reviews is the same kind of tap a phone already records
