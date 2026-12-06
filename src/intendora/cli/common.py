"""What every command shares: the exit codes, the way a command opens the store or goes through the running service, and how it reports."""

import json
import os
import sys

from intendora import client, gridfile, model, schema
from intendora.ops.result import EXIT, error_body
from intendora.store import StoreLocked, open_store

EXIT_REFUSED = 2


EXIT_LOCKED = 5


def _print_problems(path, problems):
    print(
        f"{path}: the file is not valid ({len(problems)} problem{'s' if len(problems) != 1 else ''})", file=sys.stderr
    )
    for p in problems:
        print(f"  {p['path'] or '(file)'}  {p['rule']}  {p['message']}", file=sys.stderr)


def _read_valid(path):
    """The parsed file, or None after printing why it is refused."""
    try:
        data = gridfile.load_json(path)
    except OSError as e:
        print(f"{path}: cannot read the file ({e.strerror or e})", file=sys.stderr)
        return None
    except gridfile.GridFileInvalid as e:
        _print_problems(path, e.problems)
        return None
    problems = gridfile.validate(data)
    if problems:
        _print_problems(path, problems)
        return None
    return data


def _actor(args, guarded=True):
    """Who acts: the person, or the agent named by `--agent` or INTENDORA_AGENT. Returns (actor, None) or (None, error).

    A Claude session (CLAUDECODE set and not empty) must name its agent, or say with `--as-person` that the words are the
    person's own. `guarded=False` leaves that rule out (a command that writes none of his data).
    """
    name = args.agent if args.agent is not None else os.environ.get("INTENDORA_AGENT") or None
    as_person = getattr(args, "as_person", False)
    if as_person and name is not None:
        return None, (
            "as_person_and_an_agent_cannot_both_be_given: --as-person says the words are the person's own, "
            "and an agent name says they are the agent's. Give one."
        )
    if name is None:
        if guarded and not as_person and os.environ.get("CLAUDECODE"):
            return None, (
                "a_claude_session_names_its_agent: this command acts on the person's data, and a Claude session "
                "must say which agent it is. Add --agent <name> (or set INTENDORA_AGENT), or --as-person if these "
                "are the person's own words."
            )
        return "person", None
    if not model.AGENT_NAME_FORM.match(name):
        return None, f"an_agent_name_is_lowercase_letters_digits_and_dashes: '{name}' is not a usable agent name."
    return f"agent:{name}", None


# ---------------------------------------------------------------- the day-to-day commands (AD-16)
def _report(body):
    """Print a refusal as `rule: message` on stderr and return its exit code."""
    err = body["error"]
    text = f"{err['rule']}: {err['message']}"
    if err.get("fix"):
        text += f" {err['fix']}"
    print(text, file=sys.stderr)
    return EXIT.get(err["code"], EXIT["internal"])


def _not_answering(url, why):
    print(
        f"the_service_is_not_answering: nothing answered at {url} ({why}). Start it with `intendora serve`, "
        "or name a store folder with --store.",
        file=sys.stderr,
    )
    return EXIT["unreachable"]


def _open_for_commands(args):
    """The store opened in-process when --store names one nobody holds, else None (go through the service)."""
    if not args.store:
        return None
    try:
        store = open_store(args.store)
    except StoreLocked:
        return None
    try:
        schema.ensure(store)
    except BaseException:
        store.close()
        raise
    return store


def _run_command(args, actor, operation, body=None, read_path=None):
    """Run one command in-process or through the service. Returns (exit code, the success body or None)."""
    store = _open_for_commands(args)
    try:
        if store is not None:
            try:
                if read_path is not None:
                    return 0, {"ok": True, **read_path(store)}
                return 0, operation(store, body, actor=actor, via="cli")
            except Exception as exc:
                return _report(error_body(exc)), None
        url = args.url or os.environ.get("INTENDORA_URL") or client.DEFAULT_URL
        agent = actor.split(":", 1)[1] if actor.startswith("agent:") else None
        try:
            if read_path is not None:
                status, out = client.request(url, "GET", read_path.url_path, agent=agent)
            else:
                status, out = client.request(url, "POST", "/api/ops/" + operation.__name__, body, agent=agent)
        except client.NotAnswering as e:
            return _not_answering(url, e), None
        return (0, out) if out.get("ok") else (_report(out), None)
    finally:
        if store is not None:
            store.close()


class _Read:
    """A read that works in-process (called with the store) and through the service (its URL path)."""

    def __init__(self, fn, url_path):
        self.fn, self.url_path = fn, url_path

    def __call__(self, store):
        return self.fn(store)


def _agent_or_stop(args, guarded=True):
    actor, bad_name = _actor(args, guarded)
    if bad_name:
        print(bad_name, file=sys.stderr)
    return actor


def _show(args, body, line):
    print(json.dumps(body, default=str) if args.json else line)
    return 0


# ---------------------------------------------------------------- tasks-check (FR-40, Story 4.6)
EXIT_CHECK_FAILED = 1


# ---------------------------------------------------------------- backup, restore and export (AD-14, FR-39)
HELD_TEXT = "The service is using this store. Stop it first, then run this again."


def _fail(body):
    """Print a refusal and return its exit code; a service that is up but cannot do it is a refusal (2), not a crash."""
    code = _report(body)
    return EXIT_REFUSED if body["error"]["code"] == "unavailable" else code


def _through_the_service(args, actor, method, path, body=None):
    """(exit code, parsed body) of one request to the running service."""
    url = args.url or os.environ.get("INTENDORA_URL") or client.DEFAULT_URL
    agent = actor.split(":", 1)[1] if actor.startswith("agent:") else None
    try:
        status, out = client.request(url, method, path, body, agent=agent)
    except client.NotAnswering as e:
        return _not_answering(url, e), None
    return (0, out) if out.get("ok") else (_fail(out), None)
