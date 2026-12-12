"""`remove`: take Intendora and everything it put on this computer away (the work is in `intendora.remove`)."""

import os
import sys

from intendora import appconfig
from intendora import remove as remove_mod
from intendora.cli.common import EXIT_LOCKED, EXIT_REFUSED

OWN_GRID = (
    "Your data folder holds {why}. Taking it away cannot be undone. To keep it first, run: "
    'intendora export --out-dir "{home}" (an exports folder inside the data folder is deleted with it).'
)


UNREADABLE = (
    "The store in {store} could not be opened: Intendora may be running and holding it, or it may be damaged. Nothing was removed. "
    "Stop Intendora (Control-C where it runs) and run `intendora remove` again. "
    "If it is damaged and you want it gone, that folder is yours to delete by hand."
)


def _refuse(text):
    print(text, file=sys.stderr)
    return EXIT_REFUSED


def _agreed(r, args):
    """None when the person agreed, else the exit code. A grid of your own needs the typed word, whatever --yes says."""
    if r.own_grid == remove_mod.UNREADABLE:
        print(f"\n{UNREADABLE.format(store=r.folder / 'store')}")
        return EXIT_LOCKED
    if r.own_grid:
        print(f"\n{OWN_GRID.format(why=r.own_grid, home=os.path.expanduser('~'))}")
        prompt = f"Type {remove_mod.STOP_WORD} to go on; anything else stops: "
    elif args.yes:
        return None
    else:
        prompt = "\nRemove all of this? [y/N] "
    try:
        answer = appconfig.read_line(prompt).strip()
    except EOFError:
        needed = f"type {remove_mod.STOP_WORD} at a terminal" if r.own_grid else "add --yes"
        return _refuse(f"No answer could be read, so nothing was removed. To go on, {needed}.")
    if r.own_grid:
        return (
            None
            if answer == remove_mod.STOP_WORD
            else _refuse(f"That was not the word {remove_mod.STOP_WORD}, so nothing was removed.")
        )
    if answer.lower() in ("y", "yes"):
        return None
    print("Nothing was removed.")
    return 0


def _finish(r, out):
    """Say what was done and what is left; the exit code."""
    if out.removed:
        print("\nRemoved:")
        for line in out.removed:
            print(f"  - {line}")
    left = [*out.failed, *r.by_hand]
    if left:
        print("\nNot removed, and the line that finishes each:")
        for what, line in left:
            print(f"  - {what}: {line}")
    for what, line in out.notes:
        print(f"\nOne more thing, if you want it: {what}. To undo that, run: {line}")
    if out.held:
        return EXIT_LOCKED
    return EXIT_REFUSED if left else 0


def _package_lines():
    how, lines = remove_mod._package()
    print("\nWhat stays, and how to take it away if you want:")
    for sentence in remove_mod.leftovers(how):
        print(f"  - {sentence}")
    print("\nOne thing is left that Intendora cannot do while it runs: drop the program that was downloaded.")
    for line in lines:
        print(line if how == "source" else f"  {line}")


def remove_command(args):
    """`remove [--yes] [--dry-run]`: print what was found, ask, do it, then say how to drop the downloaded program."""
    r = remove_mod.look()
    if r.refusal:
        return _refuse(r.refusal)
    remove_mod.show(r, print)
    code = 0
    if not r.quiet():
        if args.dry_run:
            print("\nDry run: nothing was changed.")
        else:
            refused = _agreed(r, args) if not r.nothing() else None
            if refused is not None:
                return refused
            code = _finish(r, remove_mod.execute(r)) if not r.nothing() else 0
    _package_lines()
    return code
