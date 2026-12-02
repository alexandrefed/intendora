"""The `note_shown` operation, served at `POST /api/ops/note_shown` (step 15n). The door decides who is calling."""

from intendora.ops.shown import note_shown

OPERATIONS = {"note_shown": note_shown}

PHONE_ROUTES = []
PHONE_OPERATIONS = []  # computer-only until declared
