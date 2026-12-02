"""The console entry point: check the database library first, then run the command line."""

import importlib.metadata
import sys


def run():
    """Exit 2 unless relate-db is installed at the version this program is built for; then run the command line."""
    from intendora.model import RELATE_DB_VERSION

    try:
        found = importlib.metadata.version("relate-db")
    except importlib.metadata.PackageNotFoundError:
        found = None
    if found != RELATE_DB_VERSION:
        code = "relate_db_" + RELATE_DB_VERSION.replace(".", "_") + "_is_needed"
        needed = f"{code}: relate-db {RELATE_DB_VERSION} is needed"
        said = f"{needed} and is not installed." if found is None else f"{needed}; this environment has {found}."
        print(f"{said} Run uv sync.", file=sys.stderr)  # noqa: T201
        sys.exit(2)
    from intendora import cli

    cli.run()
