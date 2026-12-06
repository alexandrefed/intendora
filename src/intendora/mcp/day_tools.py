"""The two read tools of the connector: `read_day` and `read_settings`.

Both only read: no event, no sequence number. The result passes through the wrapper's one privacy filter like every other tool.
"""

from intendora.mcp import Tool
from intendora.ops import day as day_ops
from intendora.ops import settings as settings_ops

_READ_ONLY = {"readOnlyHint": True, "openWorldHint": False}


def read_day(store, caller, date=None, centre=None, now=None):
    """Read one day's grid: the 81 cells, the nodes in them and the header, as the page shows them. Leave the date out for today; name a Goal or Milestone as `centre` to read its grid."""
    return day_ops.read_day(store, actor=caller["actor"], via=caller["via"], day=date, now=now, centre=centre)


def read_settings(store, caller):
    """Read the settings the person can see on the page, such as the time zone and the start of the day. No secret and no connection token is ever in it."""
    del caller  # unused: the signature is fixed by its callers
    return settings_ops.read_settings(store)


TOOLS = [
    Tool(
        name="read_day",
        run=read_day,
        title="Read a day's grid",
        writes=False,
        annotations=_READ_ONLY,
        parameters={
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "The day, written YYYY-MM-DD. Leave it out for today."},
                "centre": {
                    "type": "string",
                    "description": "The id of a Goal or Milestone to centre the grid on. Leave it out for the centre Goal.",
                },
            },
        },
    ),
    Tool(
        name="read_settings",
        run=read_settings,
        title="Read the settings",
        writes=False,
        annotations=_READ_ONLY,
    ),
]
