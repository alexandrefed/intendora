"""`python -m intendora.restore_check <store folder>`: open a store folder read-only and print its counts as JSON.

Exit 0 on success; on any failure one line on stderr and exit 2. A read-only open changes no file and creates nothing.
"""

import json
import sys


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: python -m intendora.restore_check <store folder>", file=sys.stderr)  # noqa: T201
        return 2
    try:
        from intendora.ops.backup import counts
        from intendora.store import open_store

        store = open_store(args[0], read_only=True)
        try:
            print(json.dumps(counts(store.query), sort_keys=True))  # noqa: T201
        finally:
            store.close()
    except Exception as e:  # one line, never a traceback
        why = " ".join(str(e).split()) or type(e).__name__
        print(f"cannot open this folder as a store: {why}", file=sys.stderr)  # noqa: T201
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
