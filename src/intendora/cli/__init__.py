"""The `intendora` command. A door: it parses arguments, calls the operations and turns the outcome into an exit code.

Exit codes (architecture 8.1): 0 done; 2 the file or the request is refused; 5 the store is held by another process.

The commands live in the modules beside this one, by group: `grid` (the grid and its day), `backup`, `start` (serving, the service, the demo), `connect`
and `keys` (the AIs and the phones), `common` (what they share). The names other code and the tests reach through `intendora.cli` are re-exported here.
"""

import sys

import relate

from intendora import guide_words as words
from intendora.cli.backup import (
    backup_command,
    export_command,
    export_obsidian_command,
    notes_command,
    restore_command,
)
from intendora.cli.common import (
    EXIT_CHECK_FAILED,
    EXIT_LOCKED,
    EXIT_REFUSED,
    HELD_TEXT,
    _actor,
    _agent_or_stop,
    _fail,
    _not_answering,
    _open_for_commands,
    _print_problems,
    _Read,
    _read_valid,
    _report,
    _run_command,
    _show,
    _through_the_service,
)
from intendora.cli.connect import (
    ALL_APPS,
    APP_NAMES,
    MCP_REMOTE,
    WEB_APPS,
    _add_to_claude_code,
    _app_file,
    _app_file_line,
    _app_snippet,
    _claude,
    _claude_code_add,
    _claude_code_line,
    _connect_app_file,
    _connect_claude_code,
    _connect_local,
    _connect_to,
    _consent_to_write,
    _decline,
    _declined_claude_code,
    _desktop_entry,
    _earlier_connections,
    _find_node,
    _hint,
    _interactive,
    _is_of_app,
    _make_token,
    _NewConnection,
    _not_plain_json,
    _on_the_windows_side,
    _print_block,
    _print_claude_line,
    _print_windows,
    _refuse,
    _remote_snippet,
    _RemoteConnection,
    _revoke_connections,
    _say_changed,
    _service_url,
    _tell_unrevoked,
    _to_app_file,
    _to_checks,
    _to_claude_code,
    _to_print_only,
    _write_app_file,
    connect_command,
)
from intendora.cli.grid import (
    _goal_state,
    check,
    done,
    guide_command,
    load,
    reflect_command,
    tasks_check,
    today,
    undo,
)
from intendora.cli.keys import (
    _phone_line,
    connect_ai_command,
    phones_command,
)
from intendora.cli.parser import build_parser
from intendora.cli.remove import remove_command
from intendora.cli.start import (
    DEFAULT_PORT,
    PORT_TRIES,
    SERVICE_PORT_FILE,
    _first_free_port,
    _hold_free_port,
    _hold_port,
    _public_base,
    _running_service,
    demo_command,
    serve,
    service_command,
    start_command,
    start_entry,
)
from intendora.schema import StoreTooNew
from intendora.store import StoreLocked

__all__ = [
    "ALL_APPS",
    "APP_NAMES",
    "DEFAULT_PORT",
    "EXIT_CHECK_FAILED",
    "EXIT_LOCKED",
    "EXIT_REFUSED",
    "HELD_TEXT",
    "MCP_REMOTE",
    "PORT_TRIES",
    "SERVICE_PORT_FILE",
    "WEB_APPS",
    "_NewConnection",
    "_Read",
    "_RemoteConnection",
    "_actor",
    "_add_to_claude_code",
    "_agent_or_stop",
    "_app_file",
    "_app_file_line",
    "_app_snippet",
    "_claude",
    "_claude_code_add",
    "_claude_code_line",
    "_connect_app_file",
    "_connect_claude_code",
    "_connect_local",
    "_connect_to",
    "_consent_to_write",
    "_decline",
    "_declined_claude_code",
    "_desktop_entry",
    "_earlier_connections",
    "_fail",
    "_find_node",
    "_first_free_port",
    "_goal_state",
    "_hint",
    "_hold_free_port",
    "_hold_port",
    "_interactive",
    "_is_of_app",
    "_make_token",
    "_not_answering",
    "_not_plain_json",
    "_on_the_windows_side",
    "_open_for_commands",
    "_phone_line",
    "_print_block",
    "_print_claude_line",
    "_print_problems",
    "_print_windows",
    "_public_base",
    "_read_valid",
    "_refuse",
    "_remote_snippet",
    "_report",
    "_revoke_connections",
    "_run_command",
    "_running_service",
    "_say_changed",
    "_service_url",
    "_show",
    "_tell_unrevoked",
    "_through_the_service",
    "_to_app_file",
    "_to_checks",
    "_to_claude_code",
    "_to_print_only",
    "_write_app_file",
    "backup_command",
    "check",
    "connect_ai_command",
    "connect_command",
    "demo_command",
    "done",
    "export_command",
    "export_obsidian_command",
    "guide_command",
    "load",
    "notes_command",
    "phones_command",
    "reflect_command",
    "remove_command",
    "restore_command",
    "serve",
    "service_command",
    "start_command",
    "start_entry",
    "tasks_check",
    "today",
    "undo",
    "main",
    "run",
]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv and _interactive():  # a bare `intendora` on a terminal: the guide, or the remembered start
        from intendora import guide

        return guide.run()
    if not argv or argv[0].startswith("-") and argv[0] not in ("-h", "--help"):
        argv = ["start", *argv]  # no command: start
    ap = build_parser()
    args = ap.parse_args(argv)
    try:
        return args.run(args)
    except KeyboardInterrupt:
        print(f"\n{words.STOPPED}", file=sys.stderr)
        return 130
    except StoreLocked:
        print("The store is held by another process. Stop the service first.", file=sys.stderr)
        return EXIT_LOCKED
    except (relate.Error, OSError, StoreTooNew) as e:
        print(f"Cannot use the store: {e}", file=sys.stderr)
        return EXIT_REFUSED


def run():
    """The console entry point: exit with main's code."""
    sys.exit(main())
