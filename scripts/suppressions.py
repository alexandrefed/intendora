"""Ratchet: the lint findings silenced line by line (brief 5, 30 Nov) may only go down.

Usage: suppressions.py [<app dir>]   (default: the app this script sits in)

Counts the lines carrying `noqa` in the app's live Python (src/, tests/, scripts/) and `biome-ignore` in its page code
(src/intendora/web/static), the existing findings brief 5 silenced (a fixture import's `noqa: F401` or `F811` is not counted) so that only new code meets the rules. Exit 1 when a
count is above its limit in suppressions.json; when it is below, it says to lower the limit (a fix of an old finding).
"""

import json
import re
import sys
from pathlib import Path

LIMITS = Path(__file__).with_name("suppressions.json")
KINDS = {
    "noqa": (re.compile(r"noqa", re.I), ("src", "tests", "scripts"), ".py"),
    "biome_ignore": (re.compile(r"biome-ignore"), ("src/intendora/web/static",), (".js", ".css", ".html")),
}


# sharing pytest fixtures by import is how this suite works: `noqa: F401` (imported, used by name) and `F811` (redefined by a parameter)
# alone on a line are that pattern, not a silenced finding, so they are not counted
FIXTURE_ONLY = re.compile(r"noqa:\s*(F401|F811)(\s*,\s*(F401|F811))*\b(?!\s*,)", re.I)


def count(app, pattern, roots, suffixes):
    n = 0
    for root in roots:
        for p in sorted((Path(app) / root).rglob("*")):
            if (
                p.is_file()
                and p != Path(__file__).resolve()
                and p.suffix in (suffixes if isinstance(suffixes, tuple) else (suffixes,))
            ):
                n += sum(
                    1
                    for line in p.read_text(errors="replace").splitlines()
                    if pattern.search(line) and not FIXTURE_ONLY.search(line)
                )
    return n


def main(argv):
    if len(argv) > 1:
        print("usage: suppressions.py [<app dir>]")
        return 2
    app = argv[0] if argv else str(Path(__file__).resolve().parents[1])
    limits = json.loads(LIMITS.read_text())
    bad = 0
    for kind, (pattern, roots, suffixes) in KINDS.items():
        n, limit = count(app, pattern, roots, suffixes), limits[kind]
        if n > limit:
            print(
                f"suppressions: {kind} {n} above limit {limit}: new code silences a finding instead of meeting the rule"
            )
            bad = 1
        elif n < limit:
            print(f"suppressions: {kind} {n} (limit {limit}); lower the limit to {n}")
        else:
            print(f"suppressions: {kind} {n} (limit {limit}) ok")
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
