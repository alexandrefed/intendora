"""Step 5d2: a fake task store and a reference adapter file, shared by test_tasks_check_task_store.py. Written by the tester; the builder never edits tests/.

The owner's own task-store adapter lives in the private root (`adapters/task_store.py` there), never in `app/`, so the tests cannot load it. They load an adapter FILE by path, the way
`tasks-check --adapter-file <path>` does, and they stand a synthetic task store in front of it (a small HTTP server on a free port in a thread, invented data, never the real store).
Two adapter files are tried by the contract tests: the reference one below, written from architecture Appendix C B12, and, only when the variable INTENDORA_TASK_STORE_ADAPTER names a file, that file
(the owner's, run against the SYNTHETIC store: it reads no private data from the test).

The contract of a file adapter (derived from B12 and from `intendora.adapters`; the spec names no entry point): the file defines a class `Adapter` that takes no argument, reads `MEMORY_BASE_URL` and
`MEMORY_TOKEN` from the environment, and has the calls of ObsidianAdapter: `refs()` (every open task's reference, sorted), `goal_of(ref)` (`(goal_ref, goal_reason)` or None), `tasks_for(goal_id)` and
`exists(ref)`. A task reference is `um:<task id>`; the link is stored on the task as `metadata.goal_ref` and `metadata.goal_reason`. Calls are read-only HTTP GETs: `GET /v1/tasks/<id>` (200 the task, 404
none) and `GET /v1/tasks/?next_cursor=<c>` (`{"items": [...], "total": n, "next_cursor": <c or null>}`, page and offset ignored). `exists` is true on 200, false on 404 and RAISES on anything else, so the
check reports blind (B12).
"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

PRIVATE_ENV = "INTENDORA_TASK_STORE_ADAPTER"
TOKEN = (
    "tok" + "_" + "-".join(["st0re", "Qx9m", "7LbP"])
)  # made at run time from pieces: nothing here looks like a real key

TASKS = [
    {"id": "t-open", "status": "open", "metadata": {"goal_ref": "g-a", "goal_reason": "It moves the first goal."}},
    {
        "id": "t-arch",
        "status": "open",
        "metadata": {"goal_ref": "g-g", "goal_reason": "Points at a goal that was archived."},
    },
    {"id": "t-missing", "status": "open", "metadata": {"goal_ref": "g-nosuch", "goal_reason": "Points at nothing."}},
    {"id": "t-nogoal", "status": "open", "metadata": {}},
]

REFERENCE = """
import json
import os
import urllib.error
import urllib.request

PREFIX = "um:"


def _get(path):
    request = urllib.request.Request(
        os.environ["MEMORY_BASE_URL"].rstrip("/") + path,
        headers={"Authorization": "Bearer " + os.environ["MEMORY_TOKEN"]},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None


class Adapter:
    def refs(self):
        out, cursor = [], None
        while True:
            status, body = _get("/v1/tasks/" + (f"?next_cursor={cursor}" if cursor else ""))
            if status != 200:
                raise RuntimeError(f"the task store answered {status}")
            out += [PREFIX + t["id"] for t in body["items"]]
            cursor = body.get("next_cursor")
            if not cursor:
                return sorted(out)

    def exists(self, ref):
        status, _ = _get("/v1/tasks/" + ref[len(PREFIX):])
        if status == 200:
            return True
        if status == 404:
            return False
        raise RuntimeError(f"the task store answered {status}")

    def goal_of(self, ref):
        status, body = _get("/v1/tasks/" + ref[len(PREFIX):])
        if status == 404:
            return None
        if status != 200:
            raise RuntimeError(f"the task store answered {status}")
        meta = body.get("metadata") or {}
        goal = meta.get("goal_ref")
        return (goal, meta.get("goal_reason") or "") if goal else None

    def tasks_for(self, goal_id):
        return [r for r in self.refs() if (self.goal_of(r) or (None,))[0] == goal_id]
"""


class FakeTaskStore:
    """The synthetic task store: serves TASKS, two to a page, records every request, and answers 500 for the paths in `fail`."""

    def __init__(self, tasks=TASKS, fail=()):
        self.tasks, self.fail, self.requests = list(tasks), set(fail), []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _answer(self, method):
                parts = urlsplit(self.path)
                outer.requests.append(
                    {
                        "method": method,
                        "path": parts.path,
                        "query": parts.query,
                        "auth": self.headers.get("Authorization"),
                    }
                )
                if method != "GET":
                    return self._send(405, {"error": "this store is read-only here"})
                if parts.path in outer.fail:
                    return self._send(500, {"error": "boom"})
                if parts.path.rstrip("/") == "/v1/tasks":
                    start = int(
                        (parse_qs(parts.query).get("next_cursor") or ["0"])[0]
                    )  # page and offset are ignored, as the real API does
                    page = outer.tasks[start : start + 2]
                    more = start + 2 < len(outer.tasks)
                    return self._send(
                        200, {"items": page, "total": len(outer.tasks), "next_cursor": str(start + 2) if more else None}
                    )
                if parts.path.startswith("/v1/tasks/"):
                    found = [t for t in outer.tasks if t["id"] == parts.path[len("/v1/tasks/") :]]
                    return self._send(200, found[0]) if found else self._send(404, {"error": "no such task"})
                return self._send(404, {"error": "no such path"})

            def _send(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self._answer("GET")

            def do_POST(self):
                self._answer("POST")

            def do_PUT(self):
                self._answer("PUT")

            def do_PATCH(self):
                self._answer("PATCH")

            def do_DELETE(self):
                self._answer("DELETE")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=10)

    def methods(self):
        return sorted({r["method"] for r in self.requests})


def adapter_files(tmp_path):
    """The adapter files the contract tests are run with: (id, path) pairs."""
    reference = tmp_path / "reference_task_store.py"
    reference.write_text(REFERENCE, encoding="utf-8")
    found = [("reference", reference)]
    private = os.environ.get(PRIVATE_ENV)
    if private:
        found.append(("private-file", __import__("pathlib").Path(private)))
    return found
