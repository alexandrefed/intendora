"""The argument parser: every command and its flags, built once."""

import argparse

from intendora import guide_words as words
from intendora.cli.backup import (
    backup_command,
    export_command,
    export_obsidian_command,
    notes_command,
    restore_command,
)
from intendora.cli.connect import connect_command
from intendora.cli.grid import check, done, guide_command, load, reflect_command, tasks_check, today, undo
from intendora.cli.keys import connect_ai_command, phones_command
from intendora.cli.remove import remove_command
from intendora.cli.start import DEFAULT_PORT, demo_command, serve, service_command, start_entry


def build_parser():
    ap = argparse.ArgumentParser(
        prog="intendora",
        usage="intendora [command]",
        description=words.H1,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="command", required=True, metavar="command", help=argparse.SUPPRESS, prog="intendora")
    p = sub.add_parser("check", description="check a grid file; exit 0 valid, 2 not valid")
    p.add_argument("file")
    p.set_defaults(run=check)
    p = sub.add_parser("load", description="check a grid file, then load it into a store")
    p.add_argument("file")
    p.add_argument("--store", required=True, help="the store folder (created when missing)")
    p.add_argument(
        "--retire-missing",
        action="store_true",
        help="end the live nodes and links the store holds and the file does not list (nothing is deleted)",
    )
    p.add_argument("--agent", help="load as this agent (lowercase letters, digits and dashes), as INTENDORA_AGENT does")
    p.add_argument(
        "--as-person",
        action="store_true",
        help="load as the person, on purpose (a Claude session must name an agent or give this)",
    )
    p.set_defaults(run=load)
    p = sub.add_parser("serve", description="serve the read-only page from a store")
    p.add_argument("--store", default="./store")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8771)
    p.add_argument("--label", default="Intendora", help="the page title")
    p.add_argument(
        "--allow-origin",
        action="append",
        default=[],
        help="another origin the service accepts writes from (repeatable)",
    )
    p.add_argument(
        "--allow-host",
        action="append",
        default=[],
        help="another host name the service answers to (repeatable); 127.0.0.1, localhost and --host are always served",
    )
    p.add_argument("--backup-dir", help="where POST /api/backup puts backups (default: `backups` beside the store)")
    p.add_argument(
        "--person-device",
        action="append",
        default=[],
        help="the address of a device that may open the grid through a proxy (repeatable); this machine is always served",
    )
    p.add_argument(
        "--connector-device",
        action="append",
        default=[],
        help="the address of a device that reaches only the connector's eight paths, as the VPS does through Serve (repeatable)",
    )
    p.add_argument(
        "--public-host",
        action="append",
        default=[],
        help="a host name served as the public name: only the connector's eight paths answer under it (repeatable)",
    )
    p.set_defaults(run=serve)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--url", help="the service address (default INTENDORA_URL, then http://127.0.0.1:8771)")
    common.add_argument("--store", help="run in-process on this store folder when nobody holds it")
    common.add_argument("--agent", help="act as this agent, as INTENDORA_AGENT does")
    common.add_argument(
        "--as-person",
        action="store_true",
        help="act as the person, on purpose (a Claude session must name an agent or give this)",
    )
    common.add_argument("--json", action="store_true", help="print the JSON result")
    p = sub.add_parser("today", parents=[common], description="show the day")
    p.add_argument("--date", help="YYYY-MM-DD (default: today)")
    p.set_defaults(run=today)
    p = sub.add_parser("done", parents=[common], description="record a Done")
    p.add_argument("node_id")
    p.add_argument("--time-slot")
    p.add_argument("--yesterday", action="store_true", help="record it for yesterday")
    p.add_argument("--note")
    p.set_defaults(run=done)
    p = sub.add_parser("undo", parents=[common], description="undo an event")
    p.add_argument("event_id")
    p.set_defaults(run=undo)
    p = sub.add_parser(
        "tasks-check",
        parents=[common],
        description="list the tasks in a notes folder that point at an archived or missing goal",
    )
    p.add_argument("--adapter", help="the kind of notes folder (obsidian); needs --path")
    p.add_argument("--path", help="the notes folder")
    p.add_argument(
        "--adapter-file", help="a Python file that defines the class Adapter (your own task store); loaded only now"
    )
    p.set_defaults(run=tasks_check)
    p = sub.add_parser("reflect", parents=[common], description="write the morning lines about yesterday")
    p.add_argument("--sleep")
    p.add_argument("--went-well")
    p.add_argument("--differently")
    p.set_defaults(run=reflect_command)
    p = sub.add_parser("backup", parents=[common], description="copy the store, prove the copy opens, keep the newest")
    p.add_argument("--backup-dir", help="in-process only: where to put it (default: `backups` beside the store)")
    p.add_argument("--keep", type=int, help="how many unlabelled backups to keep (default 30)")
    p.add_argument("--label", help="a name for this backup, such as before-load; labelled backups are never thinned")
    p.set_defaults(run=backup_command)
    p = sub.add_parser(
        "restore", description="put a backup in place of a store nobody holds; the old store is kept beside it"
    )
    p.add_argument("folder", help="the backup folder (holds store/ and restore-check.json)")
    p.add_argument("--store", required=True, help="the store folder to restore into")
    p.add_argument("--json", action="store_true", help="print the JSON result")
    p.set_defaults(run=restore_command)
    p = sub.add_parser("export", parents=[common], description="write everything to one dated JSON file")
    p.add_argument("--out-dir", help="where the file goes (default: `exports` beside --store)")
    p.add_argument("--keep", type=int, default=8, help="how many export files to keep (default 8)")
    p.set_defaults(run=export_command)
    p = sub.add_parser(
        "export-obsidian",
        parents=[common],
        description="write one Markdown note per node, linked, into a folder you name",
    )
    p.add_argument(
        "--out-dir", required=False, help="the folder the notes go in (never inside the store or a repository)"
    )
    p.set_defaults(run=export_obsidian_command)
    p = sub.add_parser(
        "notes",
        parents=[common],
        description="write what the store holds as one Markdown file you can hand to your AI",
    )
    p.add_argument("--out", help="the file to write (default: `exports/intendora-notes-<date>.md` beside --store)")
    p.set_defaults(run=notes_command)
    p = sub.add_parser(
        "guide", parents=[common], description="the setup guide in the store: export it, or change one question's words"
    )
    guide_sub = p.add_subparsers(dest="guide_action", required=True, metavar="action")
    g = guide_sub.add_parser(
        "export", parents=[common], description="write the guide graph as JSON (to --out, else to the screen)"
    )
    g.add_argument("--out", help="the file to write")
    g = guide_sub.add_parser("set", parents=[common], description="change one field of a question or part and say why")
    g.add_argument("question", help="the question id (1.1) or the part id (centre)")
    g.add_argument("field", help="the field: text, why, note, ai_note (a part: title, purpose, label...)")
    g.add_argument("text", help="the new words")
    g.add_argument("--why", required=True, help="why the words change (kept with who and when)")
    p.set_defaults(run=guide_command)
    p = sub.add_parser("connect-ai", parents=[common], description="make a private token for an AI (shown once)")
    p.add_argument("--name", required=True, help="the AI's name, 1 to 40 characters")
    p.add_argument("--read-only", action="store_true", help="the AI may read but not write")
    p.set_defaults(run=connect_ai_command)
    p = sub.add_parser("start", description="start everything: the store, the page and the AI connector (the default)")
    p.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"the port to listen on (default {DEFAULT_PORT}; the next free one if busy)",
    )
    p.add_argument("--no-browser", action="store_true", help="do not open the page in the browser")
    p.add_argument("--demo", action="store_true", help="use a separate demo store holding the demo chart")
    p.add_argument(
        "--remembered",
        action="store_true",
        help="run the route saved in connection.json with no question (what a service runs)",
    )
    p.add_argument(
        "--public-url", help="the https address your tunnel gives, to let cloud AIs sign in with a one-time code"
    )
    p.add_argument(
        "--public-port", type=int, help="the port for the tunnel (default: the first free one after the local port)"
    )
    p.set_defaults(run=start_entry)
    p = sub.add_parser("service", description="the service the questions installed (`service --remove` takes it away)")
    p.add_argument("--remove", action="store_true", required=True, help="stop the service and delete its file")
    p.set_defaults(run=service_command)
    p = sub.add_parser("demo", description="run a copy of a demo grid with its dates moved to today (for a first look)")
    p.add_argument(
        "--grid",
        choices=("build", "doug"),
        default=None,
        help="the grid to show: doug (the default) or build",
    )
    p.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"the port to listen on (default {DEFAULT_PORT}; the next free one if busy)",
    )
    p.add_argument("--no-browser", action="store_true", help="do not open the page in the browser")
    p.add_argument(
        "--play",
        action="store_true",
        help="play Doug with your own AI: serves a copy of Doug's grid in a temporary folder with the AI connector, prints the line that connects your AI, and deletes the copy when you stop",
    )
    p.set_defaults(run=demo_command)
    p = sub.add_parser(
        "remove",
        description="take Intendora and everything it put on this computer away: it says what it found first, and asks",
    )
    p.add_argument(
        "--yes",
        action="store_true",
        help="skip the question when only a demo's copy is there (a grid of your own always needs the word remove)",
    )
    p.add_argument("--dry-run", action="store_true", help="say what would be removed and change nothing")
    p.set_defaults(run=remove_command)
    from intendora import share as share_mod

    share_mod.add_parser(sub)
    p = sub.add_parser("phones", description="list the phones signed in, or sign one out")
    p.add_argument("--demo", action="store_true", help="the demo chart's phones")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--sign-out", metavar="ID", help="sign the phone with this id out")
    group.add_argument("--sign-out-all", action="store_true", help="sign every phone out")
    p.set_defaults(run=phones_command)
    p = sub.add_parser("connect", description="connect an AI app to Intendora (`connect --list` names the apps)")
    p.add_argument(
        "app",
        nargs="?",
        help="claude-code, claude-desktop, cursor, vscode, gemini-cli, chatgpt, claude-web or other-web",
    )
    p.add_argument("--list", action="store_true", help="name the known apps")
    p.add_argument(
        "--check",
        action="store_true",
        help="print what Intendora detects on this computer (apps, Node, Tailscale, ngrok, proxy, service) and change nothing",
    )
    p.add_argument(
        "--to",
        metavar="ADDRESS",
        help="the https address of an Intendora that runs on another machine (run this on your own computer)",
    )
    p.add_argument("--yes", action="store_true", help="answer yes to the question before a write (for a script)")
    p.add_argument(
        "--remove", action="store_true", help="take Intendora's entry out of the app's settings (after a backup)"
    )
    share_mod.add_flags(p)
    p.add_argument(
        "--port", type=int, default=DEFAULT_PORT, help=f"the port the service listens on (default {DEFAULT_PORT})"
    )
    p.set_defaults(run=connect_command)
    return ap
