"""`intendora connect <web AI>` (and its old name `intendora share`): start Intendora in its own sign-in mode and a tunnel to it, and watch both.

With no flag, connect picks the tunnel itself: the ngrok setup Intendora remembers, else the person's Tailscale Funnel,
else the ngrok account already on this computer, else the first run of ngrok. `--ngrok` and `--tailscale` force one.
Both tunnels are driven as child processes. The ngrok token reaches ngrok through its environment only: never a
command line, never Intendora's environment, never the terminal."""

import argparse

from intendora import guide_words as words
from intendora.share.address import address_answers, run_own_domain
from intendora.share.base import ACTIVE, CHANGES, HOST_NAME, SAY_NGROK_BUSY, WebHooks, note_change, say_changes, tell
from intendora.share.saved import setup_path
from intendora.share.tunnels import (
    funnel_ready,
    ngrok_found,
    ngrok_settled,
    read_tailscale,
    remembered_domain_on_account,
    remembered_setup,
    run_ngrok,
    run_tailscale,
    tailscale_blocker,
)


def reset():
    try:
        setup_path().unlink()
        tell("Forgot the saved ngrok setup.")
    except FileNotFoundError:
        tell("No ngrok setup was saved.")
    return 0


def _route(args):
    if getattr(args, "private", False):
        return run_tailscale(True, args.app, "serve")
    if args.tailscale:
        return run_tailscale(True, args.app)
    if args.ngrok or remembered_setup() or remembered_domain_on_account():
        return run_ngrok(args)
    chosen = run_tailscale(False, args.app)
    return run_ngrok(args, auto=True) if chosen is None else chosen


def connect_web(args):
    """`connect chatgpt` (also claude-web, other-web): the address, the AI's steps, the sign-in code, in one terminal."""
    CHANGES.clear()
    if args.reset:
        return reset()
    code = _route(args)
    if ACTIVE.hooks is None or not ACTIVE.hooks.changes_said:
        say_changes()
    return code


def run_web(app, hooks, tunnel=None):
    """The guide's way into the engine, with its hooks; returns the exit code.

    With no `tunnel` it is `connect <app>` with no flag. "funnel", "ngrok" and "serve" (Tailscale for the person's own devices only) force that one.
    """
    args = argparse.Namespace(
        app=app,
        tailscale=tunnel == "funnel",
        ngrok=tunnel == "ngrok",
        private=tunnel == "serve",
        reset=False,
        save=False,
    )
    ACTIVE.hooks = hooks
    try:
        return connect_web(args)
    finally:
        ACTIVE.hooks = None


def share_command(args):
    """The old name of `connect chatgpt`: says it was renamed, then does the same."""
    tell(words.SHARE_RENAMED, err=True)
    args.app = "chatgpt"
    return connect_web(args)


def add_flags(parser):
    """The tunnel flags, shared by `connect` and the hidden `share`."""
    parser.add_argument("--reset", action="store_true", help="forget the saved ngrok setup and stop")
    parser.add_argument("--save", action="store_true", help="keep the ngrok setup given by the environment")
    way = parser.add_mutually_exclusive_group()
    way.add_argument("--tailscale", action="store_true", help="use Tailscale Funnel (no other way is tried)")
    way.add_argument("--ngrok", action="store_true", help="use ngrok (no other way is tried)")


def add_parser(sub):
    """`share`, kept as a hidden name for `connect chatgpt`."""
    p = sub.add_parser("share")  # no `help`: argparse then leaves it out of the list of commands
    add_flags(p)
    p.set_defaults(run=share_command)
    return p


# The commands are what `cli` calls; the rest is read from here by the guide and the checks, as it was before the split.
__all__ = [
    "CHANGES",
    "HOST_NAME",
    "SAY_NGROK_BUSY",
    "WebHooks",
    "add_flags",
    "add_parser",
    "address_answers",
    "connect_web",
    "funnel_ready",
    "ngrok_found",
    "ngrok_settled",
    "note_change",
    "read_tailscale",
    "run_own_domain",
    "run_web",
    "share_command",
    "tailscale_blocker",
]
