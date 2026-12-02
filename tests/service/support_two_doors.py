"""Slice 2m: the helpers shared by the 2m service tests and the 2m browser tests. Written by the tester; the builder never edits tests/.

The fixes of the second review (2026-11-25, findings 1 to 5), the names the tests expect:
    POST /api/ops/<operation>   every write result carries a top-level `day` ("YYYY-MM-DD"), beside `seq` (the patch keeps its four keys):
                                the day the write ended on (a write that rolls the day reports the new day); a replay carries the day of
                                the first answer. Refusals are unchanged.
    GET  /api/day, /api/node, ...   the caller comes from the request headers exactly as for a POST (`who_did_it`): an agent (and the
                                person on the command line) gets `header.obstacle_plans == []`; the person in the app keeps them.
    mark_ai_list_seen           409 `marking_the_ai_list_seen_happens_in_the_app` unless the person on the web (derived name: the
                                architecture names no id; it follows `acknowledging_happens_in_the_app`)
    set_low_capacity            409 `an_agent_does_not_set_the_low_capacity_day` for any actor `agent:*` (derived name, same reason)
    page.js                     sends `?centre=<id>` on every read and write of any grid but the top sheet; the breadcrumb's length decides nothing.

The grid of the review's probe p11: `ready_grid()` of support_readiness_and_acknowledge plus a second, unpositioned link from the Milestone m-p1 to the centre
Goal (rank 0), so m-p1 has two parents and its breadcrumb is two long (['g-centre', 'm-p1']) although it is a grid of its own.
"""

import copy
import re

from support_readiness_and_acknowledge import AGENT, CLI, LOADED_AT, ready_grid  # noqa: F401  (re-exported)
from support_record_and_patch import ORIGIN, new_key  # noqa: F401  (re-exported)

from conftest import mod

DAY_FORM = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def p11_grid():
    data = ready_grid()
    data["links"].append(
        {"type": "SUPPORTS", "from": "m-p1", "to": "g-centre", "reason": "m-p1 also helps the centre", "rank": 0}
    )
    return data


def browser_grid():
    """The p11 grid with a Habit `h-top` straight on the centre Goal's own block (position 5, in place of the Milestone m-ai and its
    Step), so the top sheet holds a Done button: the twin of a write that sends no `centre`."""
    data = p11_grid()
    drop = {"m-ai", "s-ai"}
    data["nodes"] = [n for n in data["nodes"] if n["id"] not in drop]
    data["links"] = [x for x in data["links"] if x.get("from") not in drop and x.get("to") not in drop]
    data["nodes"].append(
        {"id": "h-top", "type": "Habit", "title": "h-top", "minimum": "One minute.", "daily_target": 1, "mode": "count",
         "time_slots": [], "schedule": {"kind": "daily"}, "important": False, "urgent": False, "owner": "person"}
    )  # fmt: skip
    data["links"].append(
        {
            "type": "SUPPORTS",
            "from": "h-top",
            "to": "g-centre",
            "reason": "h-top helps the centre",
            "position": 5,
            "rank": 5,
        }
    )
    return copy.deepcopy(data)


def open_grid(path, data):
    s = mod("store").open_store(str(path))
    mod("loader").load_grid(s, data, now=LOADED_AT)
    return s


def done_with_centre(c, node_id, centre=None, headers=None, k=None):
    """POST record_event Done as the person in the app (an Origin) by default, with `?centre=` when given."""
    sent = {"Origin": ORIGIN} if headers is None else headers
    return c.post(
        "/api/ops/record_event",
        json={"kind": "done", "node_id": node_id, "idempotency_key": k or new_key()},
        headers=sent,
        params={"centre": centre} if centre else None,
    )
