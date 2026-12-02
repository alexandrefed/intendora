"""Operations: the functions that write, shared by every door (the loader now, the web, the CLI and the MCP later).

Every operation takes a `ctx` (actor, via, the clock) and runs inside the transaction its caller opened.
A refusal is one of five errors, all with the same arguments; `intendora.ops.result.error_body` turns any of them
into the one error shape every door returns (architecture 8.1).
"""


class OpError(Exception):
    """Base of the five refusals: `rule` is a plain-English id, `path` names the field, `fix` says what to do."""

    code = "refused"

    def __init__(self, rule, message, path="", fix="", detail=None):
        super().__init__(f"{rule}: {message}")
        self.rule = rule
        self.message = message
        self.path = path
        self.fix = fix
        self.detail = detail  # optional structured help for the page, e.g. the choices of a refusal


class Refused(OpError):  # noqa: N818
    """A rule of the layer refused the write. Nothing was written."""

    code = "refused"


class Invalid(OpError):  # noqa: N818
    """The input is not well formed."""

    code = "invalid"


class NotFound(OpError):  # noqa: N818
    """What the input names does not exist."""

    code = "not_found"


class Conflict(OpError):  # noqa: N818
    """Something changed elsewhere since the caller looked."""

    code = "conflict"


class Unavailable(OpError):  # noqa: N818
    """The store is locked, missing or too old."""

    code = "unavailable"
