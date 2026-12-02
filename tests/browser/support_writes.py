"""What counts as a write of the person's, in one place. Written by the tester; the builder never edits tests/.

Not a test file. The page sends `note_shown` on its own when it paints a strip, a banner or a list (AD-21: a note that something was shown, not a write by the person), so a helper that
counts or lists "the writes the page sent" must not count it. A test that asserts `note_shown` itself reads it by name (`posts("note_shown")`), never through this predicate.

    is_persons_write(method, url_or_path)   True for a POST to `/api/ops/<operation>` whose operation is not `note_shown`
    persons_writes(requests)                the Playwright requests among `requests` that pass it
"""

from urllib.parse import urlsplit

NOTE = "note_shown"


def is_persons_write(method, url_or_path):
    path = urlsplit(url_or_path).path
    if method != "POST" or not path.startswith("/api/ops/"):
        return False
    return path.removeprefix("/api/ops/") != NOTE


def persons_writes(requests):
    return [r for r in requests if is_persons_write(r.method, r.url)]
