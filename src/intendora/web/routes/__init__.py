"""One file per route family: the routes, operations and start checks of every sibling module are gathered here.

Two slices must never edit the same file, so a slice ADDS `web/routes/<family>_<slice>.py` and never edits this one or
`web/app.py`. A module may declare:

- `ROUTES`: a list of Starlette `Route` objects;
- `OPERATIONS`: a dict from an operation name to its function, served at `POST /api/ops/<name>`;
- `START_CHECKS`: a list of functions that take nothing and return problem lines; any line stops `intendora serve`.

Every sibling `*.py` whose name does not start with an underscore is imported in file-name order. A path with a method, or an
operation name, that is already declared (by another module or by `web/app.py`, named `app`) refuses with a rule id that names
both declarers. Nothing here decides the door: `WriteDoor` in `web/app.py` sees every request, so a module never carries
its own copy of the checks and never works out `actor` or `via` (it reads `request.scope["state"]["caller"]`).
"""

import importlib
import pathlib

from intendora.ops import Invalid


def _methods(route):
    return sorted(m for m in (getattr(route, "methods", None) or ()) if m != "HEAD")  # HEAD comes with GET


def gather(taken_routes=None, taken_operations=None):
    """`(routes, operations, start_checks)` of every module of this package, in file-name order.

    `taken_routes` maps `(METHOD, path)` and `taken_operations` maps a name to who declared it already (`"app"`); both are
    left as they were. `routes` and `start_checks` are plain lists, `operations` a dict from a name to its function.
    """
    routes, operations, checks = [], {}, []
    route_owner = dict(taken_routes or {})
    operation_owner = dict(taken_operations or {})
    stems = sorted({p.stem for folder in __path__ for p in pathlib.Path(folder).glob("*.py")} - {"__init__"})
    for stem in stems:
        if stem.startswith("_"):
            continue
        module = importlib.import_module(f".{stem}", __name__)
        for route in getattr(module, "ROUTES", ()):
            for method in _methods(route):
                key = (method, getattr(route, "path", None))
                if key in route_owner:
                    raise Invalid(
                        "a_route_is_declared_once",
                        f"{method} {key[1]} is declared in {route_owner[key]} and in {stem}.",
                        "ROUTES",
                    )
                route_owner[key] = stem
            routes.append(route)
        for name, function in getattr(module, "OPERATIONS", {}).items():
            if name in operation_owner:
                raise Invalid(
                    "an_operation_is_declared_once",
                    f"The operation {name} is declared in {operation_owner[name]} and in {stem}.",
                    "OPERATIONS",
                )
            operation_owner[name] = stem
            operations[name] = function
        checks.extend(getattr(module, "START_CHECKS", ()))
    return routes, operations, checks
