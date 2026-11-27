"""The look-back parts and the later parts that write on the centre (slice 12b; per-question mappings in `_mappings_5apos.py`)."""

from ._mappings_5apos import build_for

PARTS = ("morning-1", "morning-2", "morning-3", "cost-and-obstacles", "how-possible", "two-weeks-in")
SESSIONS = {part: build_for(part) for part in PARTS}
