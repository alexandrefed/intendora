"""The command line's HTTP client (architecture 8.1, AD-16): the standard library only, one request, JSON in and out.

It sends `Intendora-Client: cli`, and `Intendora-Agent: <name>` when an agent runs the command, and never an `Origin`.
"""

import json
import urllib.error
import urllib.request

DEFAULT_URL = "http://127.0.0.1:8771"
TIMEOUT = 30


class NotAnswering(Exception):  # noqa: N818
    """Nothing answered at the service address."""


def request(url, method, path, body=None, agent=None):
    """`(status, parsed JSON body)` of one request; raises NotAnswering when nothing is listening."""
    headers = {"Intendora-Client": "cli", "Accept": "application/json"}
    if agent:
        headers["Intendora-Agent"] = agent
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url.rstrip("/") + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:  # a refusal: the body is the error shape
        try:
            return e.code, json.loads(e.read())
        except ValueError:
            return e.code, {
                "ok": False,
                "error": {"code": "internal", "rule": "something_went_wrong", "message": str(e)},
            }
    except (urllib.error.URLError, OSError) as e:
        raise NotAnswering(str(getattr(e, "reason", e))) from e
