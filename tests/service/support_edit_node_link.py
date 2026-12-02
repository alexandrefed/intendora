"""Step 10a1: helpers for test_edit_node_link.py. Written by the tester; the builder never edits tests/.

The door: `POST /api/ops/edit_node` and `POST /api/ops/edit_link` on `create_app(store, allowed_origins=[ORIGIN], clock=)`, the page's Origin
header (the person, via web), a JSON body, the write result of architecture 8.1 (support_record_and_patch.good) or the one error shape (support_record_and_patch.bad).

Names the tests expect the builder to implement (architecture 8.2 rows `create_node, edit_node, archive_node` and `link, edit_link, ...`; Story 9.1;
the brief gives the operations and their meaning in words, the field names are the tester's, "derived"):
    edit_node  {node_id, version, fields: {<property>: <value>, ...}, idempotency_key}
        version  the node's `seq` exactly as `read_day` returns it in the node's state (the greatest `seq` of any event on that node): the
                 "version read". It is required: a body without it is invalid (422). A version that is no longer the node's current one
                 is refused with HTTP 409, error code `conflict`, rule `the_node_changed_since_it_was_read`, nothing written.
        fields   the properties to change. Editable: title, test_of_done, owner, important, urgent, floor, floor_date, stretch, target_date
                 (a Milestone's and a Goal's), ongoing (Goal), colour and icon (Goal only), Habit minimum, daily_target, mode, time_slots, when_where,
                 month_result, schedule_* (the file's `schedule` object is not used here). `id`, `type` and anything unknown are refused.
        one call that changes several fields writes ONE `changed` event (op `edit_node`) ON the node, with `before_json` and `after_json`
        holding the old and the new values; a call that changes nothing writes nothing.
    edit_link  {link_id, reason, idempotency_key}: the SUPPORTS, REQUIRES or BLOCKS link by its id.
        The new words are stored with `reason_source: person`; one `changed` event (op `edit_link`) ON the child node (the link's `from`)
        with `link_id`, `before_json {reason, reason_source}` and `after_json {reason, reason_source: "person"}`.
        An empty or blank reason is refused: rule `a_reason_cannot_be_empty`.
    Rule ids that come from the existing code or the architecture are pinned exactly: a_node_type_never_changes, a_reason_cannot_be_empty,
    a_goal_needs_a_test_of_done_or_ongoing, the_centre_is_never_ongoing, a_colour_is_a_hex_value, no_such_node; `no_such_link` (404) is the tester's sibling of no_such_node and is pinned too. Ids that are the tester's own
    invention are not pinned: those tests check the code (invalid or refused), `nothing_written` and that nothing changed.
"""

import copy

from support_record_and_patch import (  # noqa: F401  (post and new_key are re-exported to the test file)
    LOADED_AT,
    ORIGIN,
    new_key,
    post,
)

from conftest import mod, roll_grid


def edit(c, node_id, version, fields, key=None, origin=ORIGIN):
    body = {"node_id": node_id, "fields": fields, "idempotency_key": key or new_key()}
    if version is not None:
        body["version"] = version
    return post(c, "edit_node", body, origin)


def edit_link(c, link_id, reason, key=None, origin=ORIGIN):
    return post(c, "edit_link", {"link_id": link_id, "reason": reason, "idempotency_key": key or new_key()}, origin)


def open_roll(path):
    """The roll grid (a Milestone `m-roll` under the centre, Europe/Paris), loaded at LOADED_AT."""
    s = mod("store").open_store(str(path))
    mod("loader").load_grid(s, copy.deepcopy(roll_grid()), now=LOADED_AT)
    return s


def version_of(store, node_id, day=None, now=None):
    """The `seq` of the node's square, as the page reads it (read_day)."""
    from support_record_and_patch import MON, NOW_MON, day_body, nodes_of

    return nodes_of(day_body(store, day or MON, now or NOW_MON))[node_id]["seq"]


def node_props(store, node_id):
    rows = store.query("MATCH (n:Node {id:$id}) RETURN properties(n) AS p", {"id": node_id})
    assert len(rows) == 1, node_id
    return rows[0]["p"]


def events_on(store, node_id, kind="changed"):
    rows = store.query(
        "MATCH (e:Event)-[:ON]->(:Node {id:$id}) WHERE e.kind = $kind RETURN e.kind AS kind, e.op AS op, e.actor AS actor, e.via AS via, "
        "e.seq AS seq, e.before_json AS before_json, e.after_json AS after_json, e.link_id AS link_id ORDER BY e.seq",
        {"id": node_id, "kind": kind},
    )
    return list(rows)


def link_between(store, child, parent, kind="SUPPORTS"):
    rows = store.query(
        f"MATCH (:Node {{id:$c}})-[r:{kind}]->(:Node {{id:$p}}) RETURN properties(r) AS p ORDER BY r.id",
        {"c": child, "p": parent},
    )
    assert len(rows) == 1, (child, parent, rows)
    return rows[0]["p"]


def refused_somehow(response, codes=("invalid", "refused")):
    """A refusal whose exact rule id is the tester's invention: the one error shape, a code from `codes`, nothing written. Returns the error."""
    body = response.json()
    assert response.status_code in (409, 422), (response.status_code, response.text)
    assert body["ok"] is False and "patch" not in body, body
    err = body["error"]
    assert err["code"] in codes and err["nothing_written"] is True, err
    assert err["rule"] and err["message"], err
    return err


def conflict(response, rule):
    """A stale save: HTTP 409 with error code `conflict` (not `refused`; architecture 8.1), the rule id, nothing written. Returns the error."""
    assert response.status_code == 409, (response.status_code, response.text)
    body = response.json()
    assert body["ok"] is False and "patch" not in body, body
    err = body["error"]
    assert err["code"] == "conflict" and err["rule"] == rule and err["nothing_written"] is True, err
    return err
