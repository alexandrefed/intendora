"""What a signed-in phone may reach through the public port (plan 2.3). Fail closed: a path or an operation that nobody declared is
the computer's.

The app's own routes are declared here; every route module declares its own `PHONE_ROUTES` (Starlette path templates) and
`PHONE_OPERATIONS` (operation names), possibly empty, and `collect` reads them without touching `routes.gather`.
"""

import importlib
import pathlib
import pkgutil
from urllib.parse import unquote

# (path, methods, a prefix?) : the paths that answer with no session. A look-alike (`/sw.js.map`, `/static/icons-x`) is not open.
SESSIONLESS = (
    ("/signin", ("GET", "HEAD", "POST"), False),
    ("/manifest.webmanifest", ("GET", "HEAD"), False),
    ("/sw.js", ("GET", "HEAD"), False),
    ("/static/icons/", ("GET", "HEAD"), True),
)
APP_PHONE_ROUTES = (
    "/",
    "/app-features.js",
    "/app-features.css",
    "/static/{path:path}",
    "/api/day",
    "/api/grid",
    "/api/grid/{node_id}",
    "/api/node/{node_id}",
    "/api/agent_work",
    "/api/reflections",
    "/api/ops/{operation}",
    "/signout",
)
APP_PHONE_OPERATIONS = (
    "record_event",
    "reverse_event",
    "mark_delivered",
    "acknowledge",
    "answer_habit_offer",
    "set_settings",
    "save_reflection",
    "save_pause",
    "mark_ai_list_seen",
    "set_low_capacity",
)


def _has_dot_segment(path):
    """A `.` or `..` segment, however it is spelled (`%2e%2e`, `.%2E`, decoded twice over): never an open path (security review of 1 Dec,
    finding 3: `/static/icons/%2e%2e/app.html` answered on the public port with no session)."""
    seen = path
    for _ in range(3):
        if any(part in (".", "..") for part in seen.split("/")):
            return True
        decoded = unquote(seen)
        if decoded == seen:
            return False
        seen = decoded
    return True


def is_sessionless(method, path):
    if _has_dot_segment(path):
        return False
    for open_path, methods, prefix in SESSIONLESS:
        if method in methods and (path.startswith(open_path) if prefix else path == open_path):
            return True
    return False


def collect(routes_package):
    """`(route templates, operation names)` that the modules of `routes_package` declare for a phone."""
    package = importlib.import_module(routes_package)
    stems = sorted({m.name for folder in package.__path__ for m in pkgutil.iter_modules([str(pathlib.Path(folder))])})
    routes, operations = set(), set()
    for stem in stems:
        if stem.startswith("_"):
            continue
        module = importlib.import_module(f".{stem}", package.__name__)
        routes.update(getattr(module, "PHONE_ROUTES", ()))
        operations.update(getattr(module, "PHONE_OPERATIONS", ()))
    return sorted(routes), sorted(operations)
