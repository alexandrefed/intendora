"""Slice r-split: helpers shared by test_routes_registry_rsplit.py and test_page_modules_rsplit.py. Written by the tester; the builder never edits tests/.

`route_app` copies the real routes package (src/intendora/web/routes) into a temporary folder under another package name,
adds the given module files, imports the copy, and builds `create_app(store, routes_package=<copy name>)` over it: nothing is
ever written into src/. A refusal may be raised when the copy is imported (a duplicate inside the package) or by `create_app`
(a duplicate against web/app.py), so both happen inside `route_app`, and a test wraps the whole call.
"""

import importlib
import importlib.util
import shutil
import sys
from itertools import count

from conftest import ROOT

REAL_ROUTES = ROOT / "src" / "intendora" / "web" / "routes"
_ids = count()

ECHO = """
from starlette.responses import JSONResponse
from starlette.routing import Route

CALLS = []


async def echo(request):
    CALLS.append(request.method)
    return JSONResponse(dict(request.scope["state"]["caller"]))


ROUTES = [Route("/api/test/echo", echo, methods=["GET", "POST", "PUT", "DELETE"])]
"""


def route_module(path, methods=("GET",), operations=None, start_checks=None):
    """The text of a throwaway route module: one route at `path` that counts its calls and returns the caller."""
    text = ECHO.replace('"/api/test/echo"', repr(path)).replace('["GET", "POST", "PUT", "DELETE"]', repr(list(methods)))
    if operations:
        text += "\n\n" + "\n".join(
            [
                "def _op(store, body, *, actor, via, now, centre=None):",
                "    CALLS.append('op')",
                "    return {'ok': True, 'result': {'actor': actor, 'via': via}}",
                "",
                "",
                f"OPERATIONS = {{name: _op for name in {list(operations)!r}}}",
            ]
        )
    if start_checks is not None:
        text += f"\n\nSTART_CHECKS = {start_checks}\n"
    return text


def calls(name, module="echo_rsplit"):
    """How many times the copy's module `module` ran a route or an operation."""
    return len(sys.modules[f"{name}.{module}"].CALLS)


def route_app_factory(tmp_path, client):
    """The body of the `route_app` fixture (each test file declares the fixture itself and delegates here)."""
    loaded = []

    def make(store, files, **kw):
        assert REAL_ROUTES.is_dir(), f"{REAL_ROUTES} does not exist yet (r-split creates it)"
        name = f"rcopy_{next(_ids)}"
        folder = tmp_path / name
        shutil.copytree(REAL_ROUTES, folder, ignore=shutil.ignore_patterns("__pycache__"))
        for fname, text in files.items():
            (folder / fname).write_text(text, encoding="utf-8")
        spec = importlib.util.spec_from_file_location(
            name, folder / "__init__.py", submodule_search_locations=[str(folder)]
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        loaded.append(name)
        spec.loader.exec_module(module)
        return client(store, routes_package=name, **kw), name

    yield make
    for key in list(sys.modules):
        if any(key == n or key.startswith(n + ".") for n in loaded):
            del sys.modules[key]


def refusal_text(exc):
    """Everything a raised refusal says: its repr, its rule and its message."""
    return " ".join([repr(exc), str(exc), str(getattr(exc, "rule", "")), str(getattr(exc, "message", ""))])
