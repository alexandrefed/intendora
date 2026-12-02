"""`GET /sw.js`: the service worker that keeps the last grid for a phone with no signal. Sessionless, always revalidated.

The file is served from here, not as a plain static file, so that it carries the version of the static files it caches and their
list: when any of them changes, the worker's own text changes, and the browser installs the new one.
"""

import hashlib
import json
from importlib import resources

from starlette.responses import Response
from starlette.routing import Route

PHONE_ROUTES = ["/sw.js"]
PHONE_OPERATIONS = []

_STATIC = resources.files("intendora.web") / "static"


def _static_files():
    found = []

    def walk(folder, prefix):
        for entry in sorted(folder.iterdir(), key=lambda e: e.name):
            if entry.is_dir():
                if entry.name != "__pycache__":
                    walk(entry, f"{prefix}{entry.name}/")
            elif entry.name not in ("sw.js", "README.md") and not entry.name.endswith(".map"):
                found.append((f"/static/{prefix}{entry.name}", entry.read_bytes()))

    walk(_STATIC, "")
    # The two answers that join the page's features: built from the files under static/features, so the version below covers them.
    return [("/app-features.js", b""), ("/app-features.css", b""), *found]


def _worker():
    files = _static_files()
    digest = hashlib.sha256()
    source = (_STATIC / "sw.js").read_bytes()
    for path, body in [("/static/sw.js", source), *files]:
        digest.update(path.encode() + b"\0" + hashlib.sha256(body).digest())
    text = source.decode("utf-8")
    text = text.replace("__STATIC_VERSION__", digest.hexdigest()[:16])
    return text.replace("__STATIC_FILES__", json.dumps([path for path, _ in files])).encode("utf-8")


_BODY = _worker()


async def worker(request):  # noqa: ARG001
    return Response(
        _BODY,
        media_type="text/javascript",
        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
    )


ROUTES = [Route("/sw.js", worker, methods=["GET"])]
