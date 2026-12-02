"""The one error shape every door returns (architecture 8.1), and the two tables that map it to HTTP and to exit codes."""

import re

import relate

from intendora.ops import OpError
from intendora.ops.events import NothingMatched

HTTP_STATUS = {
    "invalid": 422, "refused": 409, "not_found": 404, "conflict": 409, "unavailable": 503, "internal": 500,
}  # fmt: skip
EXIT = {
    "invalid": 2, "refused": 2, "conflict": 2, "not_found": 3, "unreachable": 4, "locked": 5, "internal": 1,
}  # fmt: skip

# A few refusals of the request itself keep their own status inside the one error shape.
STATUS_FOR_RULE = {
    "this_host_is_not_served": 421, "the_request_body_is_too_large": 413,
    "this_device_cannot_open_this_grid": 403, "a_write_names_its_door": 403,
    "a_private_token_works_only_on_your_network": 403, "only_the_person_writes_a_pause": 403,
    "only_the_person_sets_a_photo": 403,
}  # fmt: skip

_CONSTRAINT = re.compile(r"`([a-z0-9_]+)`")


def _body(code, rule, message, field="", fix="", detail=None):
    body = {
        "ok": False,
        "error": {
            "code": code, "rule": rule, "message": message, "field": field, "fix": fix, "nothing_written": True,
        },
    }  # fmt: skip
    if detail is not None:
        body["error"]["detail"] = detail
    return body


def error_body(exc):
    """`{"ok": false, "error": {code, rule, message, field, fix, nothing_written}}` for any exception.

    A refusal keeps its own words. A database constraint becomes `refused` under the constraint's own name. Anything
    unexpected is `internal`, in words that do not blame the person and do not reveal how the program works inside.
    """
    if isinstance(exc, OpError):
        return _body(exc.code, exc.rule, exc.message, exc.path, exc.fix, getattr(exc, "detail", None))
    if isinstance(exc, NothingMatched):
        return _body("refused", "nothing_matched", str(exc) or "What this needed was not found.")
    if isinstance(exc, relate.IntegrityError):
        found = _CONSTRAINT.search(str(exc))
        rule = found.group(1) if found else "the_database_refused_this"
        return _body("refused", rule, f"The store refused this change ({rule.replace('_', ' ')}). Nothing was written.")
    return _body("internal", "something_went_wrong", "Something went wrong inside Intendora. Nothing was written.")
