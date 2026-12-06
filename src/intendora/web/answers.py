"""How a request is answered and who made it: the one error shape every refusal has, and the caller read from the headers."""

from starlette.responses import JSONResponse

from intendora import model
from intendora.ops import Invalid, NotFound
from intendora.ops.result import HTTP_STATUS, STATUS_FOR_RULE, error_body


def _json(exc, status=None, committed=False, read=False):
    body = error_body(exc, committed=committed, read_only=read)
    return JSONResponse(
        body, status_code=status or STATUS_FOR_RULE.get(body["error"]["rule"]) or HTTP_STATUS[body["error"]["code"]]
    )


def who_did_it(headers):
    """(actor, via) for a write from its headers. A header can only lower trust: none gives the person on the web."""
    origin = headers.get("origin")
    client, agent = headers.get("intendora-client"), headers.get("intendora-agent")
    if client is None and agent is None:
        return "person", "web"
    if origin is not None:
        raise Invalid(
            "a_browser_cannot_claim_the_command_line",
            "A request from a page cannot name the command line or an agent.",
            "Intendora-Agent" if agent is not None else "Intendora-Client",
        )
    if client is not None and client != "cli":
        raise Invalid("a_client_is_cli", "Intendora-Client is 'cli' or absent.", "Intendora-Client")
    if agent is None:
        return "person", "cli"
    if not model.AGENT_NAME_FORM.match(agent):
        raise Invalid(
            "an_agent_name_is_lowercase_letters_digits_and_dashes",
            f"'{agent}' is not a usable agent name: lowercase letters, digits and dashes.",
            "Intendora-Agent",
        )
    return f"agent:{agent}", "cli"


def _no_such_route(_request, exc):
    if exc.status_code == 404:
        return _json(NotFound("no_such_route", "There is nothing at this address."), 404)
    return _json(
        Invalid("that_method_is_not_allowed_here", "This address does not take that kind of request."), exc.status_code
    )


def _unexpected(_request, exc):
    return _json(exc)  # the 500 shape; the words do not say what failed
