"""Brief 6, tester first: `intendora.web.app.create_app` (complexity 48 before the split), characterised at its entry point.

`create_app(store, **options)` builds the whole service: its routes, its doors (the Host, the device, the public route, the phone's session, the write door, the privacy filter of what an AI reads, the body
limit, the security headers) and what it keeps in `app.state`. Each case builds the app over the day grid (`support_record_and_patch.open_loaded`) with the options the case is about, makes ONE request through
a `TestClient` (the request or the build is the case; the setup before it is part of the case), and records the answer: the status, the headers the doors set, the body (the refusal's whole shape; for a read,
its keys and top-level values, so that what the split must keep is the app's wiring and not the day's contents), and what `create_app` kept in `app.state`. The answers are compared with the answers RECORDED from
the code before the split (`EXPECTED`, written by `characterise_record.py`, never typed). Every refusal sits beside the success it is the twin of (a Host that is served beside one that is not, a device that is
admitted beside one that is not, an origin that is this app's beside a foreign one), so an app that refuses everything, or allows everything, fails. The split may not change one answer.
"""

import json
import re
import sys
import textwrap
from itertools import count

import pytest
from starlette.testclient import TestClient
from support_characterise import normalise
from support_record_and_patch import CLOCK_MON, ORIGIN, open_loaded
from support_signin import Clock

from conftest import mod
from intendora.ops import OpError
from intendora.signin import OwnSignin

PEER_LOCAL = ("127.0.0.1", 50000)
PEER_FAR = ("198.51.100.20", 50000)
PAIR = "https://pair.example.org"
KEEP = (
    "content-type",
    "content-security-policy",
    "x-content-type-options",
    "referrer-policy",
    "location",
    "x-frame-options",
    "cache-control",
    "www-authenticate",
)
UNREACHED = {}
_copies = count()


def opened(tmp_path):
    return open_loaded(tmp_path / "s")


def state_of(app):
    s = app.state
    return {
        "allowed_origins": list(s.allowed_origins),
        "keep": s.keep,
        "label": s.label,
        "demo": s.demo,
        "demo_grid": s.demo_grid,
        "own_signin": s.own_signin,
        "phones": s.phones is not None,
        "public_address": s.public_address,
        "backup_dir": None if s.backup_dir is None else "<dir>",
        "start_checks": len(s.start_checks),
        "clock": "none" if s.clock is None else "callable" if callable(s.clock) else "value",
    }


def summarise(response):
    """The status, the doors' headers and the body: an error whole, an operation's result whole, a read as its keys and its top-level scalars."""
    kept = {k: response.headers[k] for k in KEEP if k in response.headers}
    kind = response.headers.get("content-type", "")
    if kind.startswith("application/json"):
        data = response.json()
        if isinstance(data, dict) and "error" not in data and "/api/ops/" not in str(response.url):
            data = {
                "keys": sorted(data),
                **{k: v for k, v in data.items() if isinstance(v, (str, int, bool)) or v is None},
            }
        body = normalise(
            json.loads(re.sub(r"[^\"]*/backups/", "<dir>/backups/", json.dumps(data)))
        )  # where the test's folder is, is not an answer
    else:
        body = response.text[:400]
    return {"status": response.status_code, "headers": kept, "body": body}


CASES = {}


def case(fn):
    CASES[fn.__name__] = fn
    return fn


def build(tmp_path, **kw):
    """`(app, client)` over a loaded store; Monday 10:00 Paris is the clock unless the case says otherwise; this app serves `testserver` and the page's origin."""
    store = opened(tmp_path)
    kw.setdefault("clock", CLOCK_MON)
    kw.setdefault("allowed_hosts", ["testserver"])
    kw.setdefault("allowed_origins", [ORIGIN])
    app = mod("web.app").create_app(store, **kw)
    peer = kw.pop("peer", PEER_LOCAL)
    return app, TestClient(app, client=peer, follow_redirects=False)


def one(tmp_path, method, path, build_kw=None, peer=PEER_LOCAL, **request):
    """Build the app, make one request, and answer with its summary and the app's state."""
    app, _ = build(tmp_path, **(build_kw or {}))
    client = TestClient(app, client=peer, follow_redirects=False)
    try:
        out = summarise(client.request(method, path, **request))
    finally:
        client.close()
        app.state.store.close()
    out["state"] = state_of(app)
    return out


def door(**headers):
    return {"headers": headers}


# ---------------------------------------------------------------- the build refuses
@case
def refused_phones_without_the_own_sign_in(tmp_path):
    store = opened(tmp_path)
    try:
        mod("web.app").create_app(store, phones=True)
    except OpError as exc:
        return {"refused": {"code": exc.code, "rule": exc.rule, "path": exc.path}}
    finally:
        store.close()
    return {"built": True}


@case
def built_with_the_own_sign_in_and_phones(tmp_path):
    clock = Clock()
    signin = OwnSignin(base_url=PAIR, state_dir=tmp_path / "signin", show=lambda _line: None, clock=clock)
    app, client = build(tmp_path, own_signin=signin, phones=True)
    out = {"built": True, "state": state_of(app), "origins": sorted(app.state.allowed_origins)}
    client.close()
    app.state.store.close()
    return out


# ---------------------------------------------------------------- the routes of the app, as the page asks for them
@case
def the_day_is_read(tmp_path):
    return one(tmp_path, "GET", "/api/day")


@case
def the_day_is_read_with_a_clock_that_is_a_value(tmp_path):
    from support_record_and_patch import NOW_TUE

    return one(tmp_path, "GET", "/api/day", build_kw={"clock": NOW_TUE})


@case
def the_caller_is_read_with_no_clock_given(tmp_path):
    return one(tmp_path, "GET", "/api/caller", build_kw={"clock": None})


@case
def refused_a_day_with_a_bad_date(tmp_path):
    return one(tmp_path, "GET", "/api/day?date=tomorrow")


@case
def refused_a_day_for_a_centre_that_does_not_exist(tmp_path):
    return one(tmp_path, "GET", "/api/day?centre=g-nowhere")


@case
def a_node_is_read(tmp_path):
    return one(tmp_path, "GET", "/api/node/h-daily")


@case
def refused_a_node_that_does_not_exist(tmp_path):
    return one(tmp_path, "GET", "/api/node/h-nowhere")


@case
def the_grid_is_read(tmp_path):
    return one(tmp_path, "GET", "/api/grid")


@case
def a_grid_is_read_for_a_goal(tmp_path):
    return one(tmp_path, "GET", "/api/grid/g-a")


@case
def refused_a_grid_for_a_node_that_does_not_exist(tmp_path):
    return one(tmp_path, "GET", "/api/grid/g-nowhere")


@case
def the_agent_work_is_read(tmp_path):
    return one(tmp_path, "GET", "/api/agent_work")


@case
def the_reflections_are_read(tmp_path):
    return one(tmp_path, "GET", "/api/reflections?from=2026-12-01&to=2026-12-07")


@case
def the_caller_is_the_person_in_the_app(tmp_path):
    return one(tmp_path, "GET", "/api/caller")


@case
def the_caller_is_the_person_on_the_command_line(tmp_path):
    return one(tmp_path, "GET", "/api/caller", **door(**{"Intendora-Client": "cli"}))


@case
def the_caller_is_an_agent(tmp_path):
    return one(tmp_path, "GET", "/api/caller", **door(**{"Intendora-Agent": "replay"}))


@case
def refused_a_browser_that_claims_the_command_line(tmp_path):
    return one(tmp_path, "GET", "/api/caller", **door(Origin=ORIGIN, **{"Intendora-Client": "cli"}))


@case
def refused_a_browser_that_claims_to_be_an_agent(tmp_path):
    return one(tmp_path, "GET", "/api/caller", **door(Origin=ORIGIN, **{"Intendora-Agent": "replay"}))


@case
def refused_a_client_that_is_not_the_command_line(tmp_path):
    return one(tmp_path, "GET", "/api/caller", **door(**{"Intendora-Client": "script"}))


@case
def refused_an_agent_with_a_bad_name(tmp_path):
    return one(tmp_path, "GET", "/api/caller", **door(**{"Intendora-Agent": "Bad Name"}))


@case
def the_export_is_given_to_the_person(tmp_path):
    return one(tmp_path, "GET", "/api/export")


@case
def refused_the_export_to_an_agent(tmp_path):
    return one(tmp_path, "GET", "/api/export", **door(**{"Intendora-Agent": "replay"}))


@case
def refused_a_route_that_is_not_there(tmp_path):
    return one(tmp_path, "GET", "/api/nothing-here")


@case
def refused_a_method_the_route_does_not_take(tmp_path):
    return one(tmp_path, "DELETE", "/api/day", **door(Origin=ORIGIN))


# ---------------------------------------------------------------- the operations
def op(tmp_path, body=None, name="record_event", origin=ORIGIN, build_kw=None, headers=None, **request):
    sent = {} if origin is None else {"Origin": origin}
    sent.update(headers or {})
    payload = {"kind": "done", "node_id": "h-daily", "idempotency_key": "k-1"} if body is None else body
    return one(tmp_path, "POST", f"/api/ops/{name}", build_kw=build_kw, json=payload, headers=sent, **request)


@case
def an_operation_by_the_page(tmp_path):
    return op(tmp_path)


@case
def an_operation_by_the_command_line(tmp_path):
    return op(tmp_path, origin=None, headers={"Intendora-Client": "cli"})


@case
def an_operation_by_an_agent(tmp_path):
    return op(tmp_path, origin=None, headers={"Intendora-Agent": "replay"})


@case
def refused_an_operation_that_names_no_door(tmp_path):
    return op(tmp_path, origin=None)


@case
def refused_an_operation_from_another_origin(tmp_path):
    return op(tmp_path, origin="https://evil.example.net")


@case
def refused_an_operation_that_is_not_there(tmp_path):
    return op(tmp_path, name="no_such_operation")


@case
def refused_an_operation_with_a_body_that_is_not_an_object(tmp_path):
    return op(tmp_path, body=["done"])


@case
def refused_an_operation_with_a_body_that_is_not_json(tmp_path):
    app, _ = build(tmp_path)
    client = TestClient(app, client=PEER_LOCAL, follow_redirects=False)
    out = summarise(
        client.post(
            "/api/ops/record_event", content="{not json", headers={"Origin": ORIGIN, "Content-Type": "application/json"}
        )
    )
    client.close()
    app.state.store.close()
    return out


@case
def refused_an_operation_the_node_of_which_does_not_exist(tmp_path):
    return op(tmp_path, body={"kind": "done", "node_id": "h-nowhere", "idempotency_key": "k-2"})


@case
def an_operation_for_a_named_centre(tmp_path):
    return op(tmp_path, params={"centre": "g-a"})


@case
def refused_an_operation_with_a_body_over_the_limit(tmp_path):
    return op(tmp_path, body={"kind": "done", "node_id": "h-daily", "idempotency_key": "k-3", "note": "x" * 70000})


@case
def an_operation_with_a_body_at_the_limit_is_read(tmp_path):
    return op(tmp_path, body={"kind": "done", "node_id": "h-daily", "idempotency_key": "k-4", "note": "x" * 100})


@case
def refused_an_ai_token_on_the_page_door(tmp_path):
    return one(tmp_path, "GET", "/api/day", **door(Authorization="Bearer not-a-real-token"))


# ---------------------------------------------------------------- the backup
@case
def refused_a_backup_when_no_folder_is_set(tmp_path):
    return one(tmp_path, "POST", "/api/backup", json={}, headers={"Origin": ORIGIN})


@case
def a_backup_is_made_in_the_folder(tmp_path):
    return one(
        tmp_path,
        "POST",
        "/api/backup",
        build_kw={"backup_dir": tmp_path / "backups"},
        json={"label": "before"},
        headers={"Origin": ORIGIN},
    )


@case
def a_backup_keeps_the_number_the_caller_names(tmp_path):
    return one(
        tmp_path,
        "POST",
        "/api/backup",
        build_kw={"backup_dir": tmp_path / "backups", "keep": 2},
        json={"keep": 1},
        headers={"Origin": ORIGIN},
    )


@case
def a_backup_with_no_body(tmp_path):
    return one(
        tmp_path, "POST", "/api/backup", build_kw={"backup_dir": tmp_path / "backups"}, headers={"Origin": ORIGIN}
    )


@case
def refused_a_backup_with_a_field_it_does_not_take(tmp_path):
    return one(
        tmp_path,
        "POST",
        "/api/backup",
        build_kw={"backup_dir": tmp_path / "backups"},
        json={"colour": "red"},
        headers={"Origin": ORIGIN},
    )


@case
def refused_a_backup_with_a_body_that_is_a_list(tmp_path):
    return one(
        tmp_path,
        "POST",
        "/api/backup",
        build_kw={"backup_dir": tmp_path / "backups"},
        json=["a"],
        headers={"Origin": ORIGIN},
    )


@case
def refused_a_backup_with_a_body_that_is_not_json(tmp_path):
    return one(
        tmp_path,
        "POST",
        "/api/backup",
        build_kw={"backup_dir": tmp_path / "backups"},
        content="{no",
        headers={"Origin": ORIGIN},
    )


@case
def refused_a_backup_from_another_origin(tmp_path):
    return one(
        tmp_path,
        "POST",
        "/api/backup",
        build_kw={"backup_dir": tmp_path / "backups"},
        json={},
        headers={"Origin": "https://evil.example.net"},
    )


@case
def refused_a_backup_that_names_no_door(tmp_path):
    return one(tmp_path, "POST", "/api/backup", build_kw={"backup_dir": tmp_path / "backups"}, json={})


# ---------------------------------------------------------------- the page's modules and features, from the folders the app is given
def folder_with(tmp_path, name, files):
    folder = tmp_path / name
    folder.mkdir()
    for fname, text in files.items():
        (folder / fname).write_text(text, encoding="utf-8")
    return folder


@case
def the_app_features_script_comes_from_the_folder_given(tmp_path):
    folder = folder_with(tmp_path, "feat", {"two.js": "//2", "one.js": "//1", "_skip.js": "//s", "one.css": "a{}"})
    return one(tmp_path, "GET", "/app-features.js", build_kw={"app_features_dir": folder})


@case
def the_app_features_styles_come_from_the_folder_given(tmp_path):
    folder = folder_with(tmp_path, "feat", {"two.css": "b{}", "one.css": "a{}", "_skip.css": "s{}", "one.js": "//1"})
    return one(tmp_path, "GET", "/app-features.css", build_kw={"app_features_dir": folder})


@case
def a_static_file_that_is_not_there(tmp_path):
    return one(tmp_path, "GET", "/static/not-a-file.js")


# ---------------------------------------------------------------- the Host
@case
def refused_a_host_the_app_does_not_serve(tmp_path):
    return one(tmp_path, "GET", "/api/day", **door(Host="evil.example.net"))


@case
def a_host_named_in_the_allowed_hosts_is_served(tmp_path):
    return one(
        tmp_path,
        "GET",
        "/api/day",
        build_kw={"allowed_hosts": ["testserver", "chart.example.org"]},
        **door(Host="chart.example.org"),
    )


@case
def a_host_of_an_allowed_origin_is_served(tmp_path):
    return one(
        tmp_path,
        "GET",
        "/api/day",
        build_kw={"allowed_origins": ["https://chart.example.org"]},
        **door(Host="chart.example.org"),
    )


@case
def a_host_is_read_in_lower_case_and_without_its_port(tmp_path):
    return one(
        tmp_path,
        "GET",
        "/api/day",
        build_kw={"allowed_hosts": ["Chart.Example.org"]},
        **door(Host="CHART.example.org:8771"),
    )


@case
def a_loopback_host_is_served(tmp_path):
    return one(tmp_path, "GET", "/api/day", **door(Host="127.0.0.1:8771"))


# ---------------------------------------------------------------- the device
@case
def a_far_device_is_served_when_no_gate_is_on(tmp_path):
    return one(tmp_path, "GET", "/api/day", peer=PEER_FAR)


@case
def refused_a_far_device_when_the_gate_is_on(tmp_path):
    return one(tmp_path, "GET", "/api/day", build_kw={"person_devices": ()}, peer=PEER_FAR)


@case
def a_listed_device_is_served_when_the_gate_is_on(tmp_path):
    return one(tmp_path, "GET", "/api/day", build_kw={"person_devices": ("198.51.100.20",)}, peer=PEER_FAR)


@case
def a_local_peer_is_served_when_the_gate_is_on(tmp_path):
    return one(tmp_path, "GET", "/api/day", build_kw={"person_devices": ()})


@case
def a_device_named_by_the_proxy_is_judged_by_its_forwarded_address(tmp_path):
    return one(
        tmp_path,
        "GET",
        "/api/day",
        build_kw={"person_devices": ("198.51.100.20",)},
        **door(**{"X-Forwarded-For": "198.51.100.20"}),
    )


@case
def refused_a_device_named_by_the_proxy_that_is_not_listed(tmp_path):
    return one(
        tmp_path,
        "GET",
        "/api/day",
        build_kw={"person_devices": ("198.51.100.20",)},
        **door(**{"X-Forwarded-For": "203.0.113.5"}),
    )


@case
def a_connector_device_reaches_the_connector_only(tmp_path):
    return one(tmp_path, "GET", "/mcp", build_kw={"connector_devices": ("198.51.100.20",)}, peer=PEER_FAR)


@case
def refused_a_connector_device_on_a_page_path(tmp_path):
    return one(tmp_path, "GET", "/api/day", build_kw={"connector_devices": ("198.51.100.20",)}, peer=PEER_FAR)


# ---------------------------------------------------------------- the public route
def public_signin(tmp_path):
    return OwnSignin(base_url=PAIR, state_dir=tmp_path / "signin", show=lambda _line: None, clock=Clock())


@case
def a_public_host_answers_the_connector_paths(tmp_path):
    return one(
        tmp_path, "GET", "/mcp", build_kw={"public_hosts": ("pair.example.org",)}, **door(Host="pair.example.org")
    )


@case
def refused_a_page_path_on_a_public_host(tmp_path):
    return one(
        tmp_path, "GET", "/api/day", build_kw={"public_hosts": ("pair.example.org",)}, **door(Host="pair.example.org")
    )


@case
def refused_a_private_token_on_the_public_route(tmp_path):
    app, _ = build(tmp_path, public_hosts=("pair.example.org",))
    token = mod("ops.connections").connect_ai(
        app.state.store, {"name": "ChatGPT"}, actor="person", via="web", now=CLOCK_MON()
    )["result"]["token"]
    client = TestClient(app, client=PEER_LOCAL, follow_redirects=False)
    out = summarise(client.get("/mcp", headers={"Host": "pair.example.org", "Authorization": f"Bearer {token}"}))
    client.close()
    app.state.store.close()
    return out


@case
def refused_an_unknown_token_on_the_public_route(tmp_path):
    return one(
        tmp_path,
        "GET",
        "/mcp",
        build_kw={"public_hosts": ("pair.example.org",)},
        **door(Host="pair.example.org", Authorization="Bearer a-token"),
    )


@case
def the_own_sign_in_makes_its_host_public(tmp_path):
    return one(
        tmp_path, "GET", "/api/day", build_kw={"own_signin": public_signin(tmp_path)}, **door(Host="pair.example.org")
    )


@case
def the_own_sign_in_answers_its_metadata_on_its_host(tmp_path):
    return one(
        tmp_path,
        "GET",
        "/.well-known/oauth-authorization-server",
        build_kw={"own_signin": public_signin(tmp_path)},
        **door(Host="pair.example.org"),
    )


@case
def the_own_sign_in_leaves_the_page_to_this_machine(tmp_path):
    return one(tmp_path, "GET", "/api/day", build_kw={"own_signin": public_signin(tmp_path)})


@case
def the_public_address_is_kept_with_the_public_port(tmp_path):
    return one(tmp_path, "GET", "/api/caller", build_kw={"own_signin": public_signin(tmp_path), "public_port": 8772})


# ---------------------------------------------------------------- the phone's page
def phone_app(tmp_path, lines):
    signin = OwnSignin(base_url=PAIR, state_dir=tmp_path / "signin", show=lines.append, clock=Clock())
    return build(tmp_path, own_signin=signin, phones=True)


def phone_headers(**more):
    return {"Host": "pair.example.org", "X-Forwarded-For": "203.0.113.7", "User-Agent": "iPhone Safari", **more}


@case
def the_phone_page_is_served_on_the_public_host(tmp_path):
    app, client = phone_app(tmp_path, [])
    out = summarise(client.get("/signin", headers=phone_headers()))
    out["body"] = out["body"][:120]
    client.close()
    app.state.store.close()
    return out


@case
def refused_the_page_to_a_phone_with_no_session(tmp_path):
    app, client = phone_app(tmp_path, [])
    out = summarise(client.get("/api/day", headers=phone_headers()))
    client.close()
    app.state.store.close()
    return out


@case
def the_page_is_served_to_a_phone_that_has_signed_in(tmp_path):
    lines = []
    app, client = phone_app(tmp_path, lines)
    base = phone_headers()
    first = client.get("/signin", headers=base)
    csrf = first.text.split('name="csrf_token" value="')[1].split('"')[0]
    pair = first.headers["set-cookie"].split(";")[0]
    client.cookies.clear()
    asked = client.post(
        "/signin", data={"csrf_token": csrf, "action": "start"}, headers={**base, "Origin": PAIR, "Cookie": pair}
    )
    csrf = asked.text.split('name="csrf_token" value="')[1].split('"')[0]
    pair = asked.headers["set-cookie"].split(";")[0]
    code = [line.split(": ")[1].split(" ")[0] for line in lines if line.startswith("Sign-in code for")][-1]
    client.cookies.clear()
    done = client.post(
        "/signin",
        data={"csrf_token": csrf, "action": "code", "code": code},
        headers={**base, "Origin": PAIR, "Cookie": pair},
    )
    session = [h for h in done.headers.get_list("set-cookie") if h.startswith("__Host-intendora-phone=")][0].split(";")[
        0
    ]
    client.cookies.clear()
    out = summarise(client.get("/api/day", headers={**base, "Cookie": session}))
    client.close()
    app.state.store.close()
    return out


@case
def refused_an_operation_the_phone_may_not_reach(tmp_path):
    app, client = phone_app(tmp_path, [])
    out = summarise(client.post("/api/ops/set_settings", json={}, headers={**phone_headers(), "Origin": PAIR}))
    client.close()
    app.state.store.close()
    return out


# ---------------------------------------------------------------- the demo
@case
def the_demo_app_answers_the_demo_route_itself(tmp_path):
    return one(tmp_path, "GET", "/demo", build_kw={"demo": True})


@case
def an_app_that_is_no_demo_has_no_demo_route(tmp_path):
    return one(tmp_path, "GET", "/demo")


@case
def the_demo_names_its_grid(tmp_path):
    return one(tmp_path, "GET", "/api/caller", build_kw={"demo": "doug"})


# ---------------------------------------------------------------- a routes package of its own
def routes_package(tmp_path, files):
    name = f"croutes_{next(_copies)}"
    folder = tmp_path / name
    folder.mkdir()
    (folder / "__init__.py").write_text((shutil_real_init()), encoding="utf-8")
    for fname, text in files.items():
        (folder / fname).write_text(textwrap.dedent(text), encoding="utf-8")
    sys.path.insert(0, str(tmp_path))
    return name


def shutil_real_init():
    from conftest import ROOT

    return (ROOT / "src" / "intendora" / "web" / "routes" / "__init__.py").read_text(encoding="utf-8")


def forget(tmp_path, name):
    sys.path[:] = [p for p in sys.path if p != str(tmp_path)]
    for key in list(sys.modules):
        if key == name or key.startswith(name + "."):
            del sys.modules[key]


HELLO = """
from starlette.responses import JSONResponse
from starlette.routing import Route


async def hello(request):
    return JSONResponse({"hello": request.scope["state"]["caller"]})


def shout(store, body, *, actor, via, now=None, centre=None):
    return {"ok": True, "result": {"actor": actor, "via": via}}


ROUTES = [Route("/api/hello", hello, methods=["GET"])]
OPERATIONS = {"shout": shout}
START_CHECKS = [lambda: []]
"""


@case
def a_route_of_the_package_given_is_served(tmp_path):
    name = routes_package(tmp_path, {"hello.py": HELLO})
    try:
        return one(tmp_path, "GET", "/api/hello", build_kw={"routes_package": name})
    finally:
        forget(tmp_path, name)


@case
def an_operation_of_the_package_given_is_served(tmp_path):
    name = routes_package(tmp_path, {"hello.py": HELLO})
    try:
        return op(tmp_path, body={"idempotency_key": "k"}, name="shout", build_kw={"routes_package": name})
    finally:
        forget(tmp_path, name)


@case
def the_start_checks_of_the_package_given_are_kept(tmp_path):
    name = routes_package(tmp_path, {"hello.py": HELLO})
    try:
        return one(tmp_path, "GET", "/api/caller", build_kw={"routes_package": name})
    finally:
        forget(tmp_path, name)


@case
def refused_a_package_whose_route_is_the_apps_own(tmp_path):
    name = routes_package(tmp_path, {"clash.py": HELLO.replace('"/api/hello"', '"/api/day"')})
    store = opened(tmp_path)
    try:
        mod("web.app").create_app(store, routes_package=name)
    except OpError as exc:
        return {"refused": {"code": exc.code, "rule": exc.rule, "path": exc.path}}
    finally:
        store.close()
        forget(tmp_path, name)
    return {"built": True}


@case
def refused_a_package_whose_operation_is_the_apps_own(tmp_path):
    name = routes_package(tmp_path, {"clash.py": HELLO.replace('"shout"', '"record_event"')})
    store = opened(tmp_path)
    try:
        mod("web.app").create_app(store, routes_package=name)
    except OpError as exc:
        return {"refused": {"code": exc.code, "rule": exc.rule, "path": exc.path}}
    finally:
        store.close()
        forget(tmp_path, name)
    return {"built": True}


# ---------------------------------------------------------------- the headers every answer carries, and the day that rolls at the start
@case
def every_answer_carries_the_security_headers(tmp_path):
    return one(tmp_path, "GET", "/api/nothing-here")


@case
def the_day_rolls_when_the_service_starts(tmp_path):
    app, _ = build(tmp_path)
    with TestClient(app, client=PEER_LOCAL, follow_redirects=False) as client:
        out = summarise(client.get("/api/day"))
    app.state.store.close()
    return out


def run(name, tmp_path):
    out = CASES[name](tmp_path)
    return normalise(json.loads(json.dumps(out, default=str)))


def record_all():
    import pathlib
    import tempfile

    out = {}
    for name in CASES:
        with tempfile.TemporaryDirectory() as d:
            out[name] = run(name, pathlib.Path(d))
    return out


def rules_of_the_function():
    return set()  # `create_app` is checked by the statuses and rules of the answers it gives


# BEGIN RECORDED
EXPECTED = {
    "refused_phones_without_the_own_sign_in": {
        "refused": {"code": "invalid", "rule": "phones_need_the_own_sign_in", "path": "phones"}
    },
    "built_with_the_own_sign_in_and_phones": {
        "built": True,
        "state": {
            "allowed_origins": ["http://testserver", "https://pair.example.org"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": True,
            "phones": True,
            "public_address": "https://pair.example.org/mcp",
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
        "origins": ["http://testserver", "https://pair.example.org"],
    },
    "the_day_is_read": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors "
            "'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": [
                "cells",
                "day",
                "generated_at",
                "header",
                "next_day_start_at",
                "nodes",
                "ok",
                "pillars_ready",
                "seq",
            ],
            "ok": True,
            "day": "2026-12-07",
            "seq": 48,
            "generated_at": "2026-12-07T10:00:00+01:00",
            "next_day_start_at": "2026-12-08T04:00:00+01:00",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_day_is_read_with_a_clock_that_is_a_value": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": [
                "cells",
                "day",
                "generated_at",
                "header",
                "next_day_start_at",
                "nodes",
                "ok",
                "pillars_ready",
                "seq",
            ],
            "ok": True,
            "day": "2026-12-08",
            "seq": 48,
            "generated_at": "2026-12-08T10:00:00+01:00",
            "next_day_start_at": "2026-12-09T04:00:00+01:00",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "value",
        },
    },
    "the_caller_is_read_with_no_clock_given": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": ["actor", "device", "ok", "through_proxy", "via"],
            "ok": True,
            "device": "127.0.0.1",
            "through_proxy": False,
            "actor": "person",
            "via": "web",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "none",
        },
    },
    "refused_a_day_with_a_bad_date": {
        "status": 422,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "invalid",
                "rule": "a_date_is_year_month_day",
                "message": "A date is written YYYY-MM-DD, for example 2026-12-07.",
                "field": "date",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_day_for_a_centre_that_does_not_exist": {
        "status": 404,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "not_found",
                "rule": "no_such_node",
                "message": "There is no node 'g-nowhere' to centre the grid on.",
                "field": "centre",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_node_is_read": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors "
            "'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": [
                "carried_from",
                "chain",
                "chain_parent",
                "left_grid",
                "links",
                "node",
                "offers_add_successor",
                "offers_change_successor",
                "ok",
                "research",
                "successors",
                "titles",
                "waiting",
            ],
            "ok": True,
            "offers_add_successor": False,
            "offers_change_successor": False,
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_node_that_does_not_exist": {
        "status": 404,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "not_found",
                "rule": "no_such_node",
                "message": "There is no node 'h-nowhere'.",
                "field": "node_id",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_grid_is_read": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors "
            "'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {"keys": ["blocks", "breadcrumb", "centre", "parent_id"], "parent_id": None},
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_grid_is_read_for_a_goal": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {"keys": ["blocks", "breadcrumb", "centre", "parent_id"], "parent_id": "g-centre"},
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_grid_for_a_node_that_does_not_exist": {
        "status": 404,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "not_found",
                "rule": "no_such_node",
                "message": "There is no node 'g-nowhere'.",
                "field": "node_id",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_agent_work_is_read": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {"keys": ["empty_reason", "items", "ok"], "ok": True, "empty_reason": "nothing_waiting"},
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_reflections_are_read": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {"keys": ["ok", "reflections"], "ok": True},
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_caller_is_the_person_in_the_app": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": ["actor", "device", "ok", "through_proxy", "via"],
            "ok": True,
            "device": "127.0.0.1",
            "through_proxy": False,
            "actor": "person",
            "via": "web",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_caller_is_the_person_on_the_command_line": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": ["actor", "device", "ok", "through_proxy", "via"],
            "ok": True,
            "device": "127.0.0.1",
            "through_proxy": False,
            "actor": "person",
            "via": "cli",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_caller_is_an_agent": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": ["actor", "device", "ok", "through_proxy", "via"],
            "ok": True,
            "device": "127.0.0.1",
            "through_proxy": False,
            "actor": "agent:replay",
            "via": "cli",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_browser_that_claims_the_command_line": {
        "status": 422,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "invalid",
                "rule": "a_browser_cannot_claim_the_command_line",
                "message": "A request from a page cannot name the command line or an agent.",
                "field": "Intendora-Client",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_browser_that_claims_to_be_an_agent": {
        "status": 422,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "invalid",
                "rule": "a_browser_cannot_claim_the_command_line",
                "message": "A request from a page cannot name the command line or an agent.",
                "field": "Intendora-Agent",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_client_that_is_not_the_command_line": {
        "status": 422,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "invalid",
                "rule": "a_client_is_cli",
                "message": "Intendora-Client is 'cli' or absent.",
                "field": "Intendora-Client",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_an_agent_with_a_bad_name": {
        "status": 422,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "invalid",
                "rule": "an_agent_name_is_lowercase_letters_digits_and_dashes",
                "message": "'Bad Name' is not a usable agent name: lowercase letters, digits and dashes.",
                "field": "Intendora-Agent",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_export_is_given_to_the_person": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": [
                "events",
                "exported_at",
                "format",
                "links",
                "nodes",
                "obstacles",
                "ok",
                "proposals",
                "seq",
                "settings",
            ],
            "ok": True,
            "format": "intendora-export/1",
            "exported_at": "2026-12-07T09:00:00+00:00",
            "seq": 48,
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_the_export_to_an_agent": {
        "status": 403,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "refused",
                "rule": "exporting_is_for_the_person",
                "message": "Only the person can export everything.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_route_that_is_not_there": {
        "status": 404,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "not_found",
                "rule": "no_such_route",
                "message": "There is nothing at this address.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_method_the_route_does_not_take": {
        "status": 405,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "invalid",
                "rule": "that_method_is_not_allowed_here",
                "message": "This address does not take that kind of request.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "an_operation_by_the_page": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": True,
            "result": {
                "replayed": False,
                "event_id": "<id1>",
                "node_id": "h-daily",
                "reward": {
                    "line": "The first one. Everything on this grid started as a sentence you wrote.",
                    "line_id": "spec_first_done",
                    "milestone": None,
                    "day_line": None,
                },
            },
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-daily",
                        "type": "habit",
                        "state": "active",
                        "title": "h-daily",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "i",
                        "target": 1,
                        "done_today": 1,
                        "level": 1.0,
                        "badge": "1/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "undo", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": "<id1>",
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "h-daily, Habit, 1 of 1 today",
                        "day_order": 3,
                    }
                ],
                "cells": [],
                "header": {"what_mattered_done": True},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "an_operation_by_the_command_line": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "h-daily"},
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-daily",
                        "type": "habit",
                        "state": "active",
                        "title": "h-daily",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "i",
                        "target": 1,
                        "done_today": 1,
                        "level": 1.0,
                        "badge": "1/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "undo", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": "<id1>",
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "h-daily, Habit, 1 of 1 today",
                        "day_order": 3,
                    }
                ],
                "cells": [],
                "header": {},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "an_operation_by_an_agent": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": True,
            "result": {"replayed": False, "event_id": "<id1>", "node_id": "h-daily"},
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-daily",
                        "type": "habit",
                        "state": "active",
                        "title": "h-daily",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "i",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": True,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["acknowledge", "done", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": "<id1>",
                        "seq": 49,
                        "label": "h-daily, Habit, 0 of 1 today",
                        "day_order": 3,
                    }
                ],
                "cells": [],
                "header": {"agent_work_waiting": 1},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_an_operation_that_names_no_door": {
        "status": 403,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "refused",
                "rule": "a_write_names_its_door",
                "message": "A write must say which door it came through: the page, the command line or an agent.",
                "field": "Origin",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_an_operation_from_another_origin": {
        "status": 403,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "refused",
                "rule": "a_write_must_come_from_this_app",
                "message": "This write did not come from this app, so it was refused.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_an_operation_that_is_not_there": {
        "status": 404,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "not_found",
                "rule": "no_such_operation",
                "message": "There is no operation 'no_such_operation'.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_an_operation_with_a_body_that_is_not_an_object": {
        "status": 422,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors "
            "'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "invalid",
                "rule": "a_body_is_a_json_object",
                "message": "The body must be a JSON object.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_an_operation_with_a_body_that_is_not_json": {
        "status": 422,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "invalid",
                "rule": "a_body_is_a_json_object",
                "message": "The body must be a JSON object.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
    },
    "refused_an_operation_the_node_of_which_does_not_exist": {
        "status": 404,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors "
            "'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "not_found",
                "rule": "no_such_node",
                "message": "There is no node 'h-nowhere'.",
                "field": "node_id",
                "fix": "Call `read_grid` to find the id of the square, then send the call again with it.",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "an_operation_for_a_named_centre": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": True,
            "result": {
                "replayed": False,
                "event_id": "<id1>",
                "node_id": "h-daily",
                "reward": {
                    "line": "The first one. Everything on this grid started as a sentence you wrote.",
                    "line_id": "spec_first_done",
                    "milestone": None,
                    "day_line": None,
                },
            },
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-daily",
                        "type": "habit",
                        "state": "active",
                        "title": "h-daily",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "i",
                        "target": 1,
                        "done_today": 1,
                        "level": 1.0,
                        "badge": "1/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "undo", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": "<id1>",
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "h-daily, Habit, 1 of 1 today",
                        "day_order": 3,
                    }
                ],
                "cells": [],
                "header": {"what_mattered_done": True},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_an_operation_with_a_body_over_the_limit": {
        "status": 413,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "invalid",
                "rule": "the_request_body_is_too_large",
                "message": "A request body is at most 65536 bytes.",
                "field": "body",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "an_operation_with_a_body_at_the_limit_is_read": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": True,
            "result": {
                "replayed": False,
                "event_id": "<id1>",
                "node_id": "h-daily",
                "reward": {
                    "line": "The first one. Everything on this grid started as a sentence you wrote.",
                    "line_id": "spec_first_done",
                    "milestone": None,
                    "day_line": None,
                },
            },
            "events": [{"id": "<id1>", "seq": 49, "kind": "done"}],
            "undo": {"operation": "reverse_event", "event_id": "<id1>"},
            "patch": {
                "base_seq": 48,
                "nodes": [
                    {
                        "node_id": "h-daily",
                        "type": "habit",
                        "state": "active",
                        "title": "h-daily",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "i",
                        "target": 1,
                        "done_today": 1,
                        "level": 1.0,
                        "badge": "1/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "undo", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": "<id1>",
                        "ack_event_id": None,
                        "seq": 49,
                        "label": "h-daily, Habit, 1 of 1 today",
                        "day_order": 3,
                    }
                ],
                "cells": [],
                "header": {"what_mattered_done": True},
            },
            "seq": 49,
            "day": "2026-12-07",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_an_ai_token_on_the_page_door": {
        "status": 403,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "refused",
                "rule": "an_ai_token_does_not_open_the_page_door",
                "message": "An AI's token does not open the page. An AI reaches Intendora through its own connection.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_backup_when_no_folder_is_set": {
        "status": 503,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "unavailable",
                "rule": "backups_are_not_configured",
                "message": "This service was started without a backup folder.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_backup_is_made_in_the_folder": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {"keys": ["counts", "ok", "path"], "ok": True, "path": "<dir>/backups/20261207T090000Z-before"},
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": "<dir>",
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_backup_keeps_the_number_the_caller_names": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {"keys": ["counts", "ok", "path"], "ok": True, "path": "<dir>/backups/20261207T090000Z"},
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 2,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": "<dir>",
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_backup_with_no_body": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {"keys": ["counts", "ok", "path"], "ok": True, "path": "<dir>/backups/20261207T090000Z"},
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": "<dir>",
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_backup_with_a_field_it_does_not_take": {
        "status": 422,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "invalid",
                "rule": "a_backup_takes_only_label_and_keep",
                "message": "Unknown field 'colour'.",
                "field": "colour",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": "<dir>",
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_backup_with_a_body_that_is_a_list": {
        "status": 422,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "invalid",
                "rule": "a_body_is_a_json_object",
                "message": "The body must be a JSON object.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": "<dir>",
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_backup_with_a_body_that_is_not_json": {
        "status": 422,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "invalid",
                "rule": "a_body_is_a_json_object",
                "message": "The body must be a JSON object.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": "<dir>",
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_backup_from_another_origin": {
        "status": 403,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "refused",
                "rule": "a_write_must_come_from_this_app",
                "message": "This write did not come from this app, so it was refused.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": "<dir>",
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_backup_that_names_no_door": {
        "status": 403,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "refused",
                "rule": "a_write_names_its_door",
                "message": "A write must say which door it came through: the page, the command line or an agent.",
                "field": "Origin",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": "<dir>",
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_app_features_script_comes_from_the_folder_given": {
        "status": 200,
        "headers": {
            "content-type": "text/javascript; charset=utf-8",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors "
            "'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": 'import * as f0 from "/static/features/one.js";\n'
        'import * as f1 from "/static/features/two.js";\n'
        "\n"
        "export async function mountAll(app) {\n"
        "  await f0.mount(app);\n"
        "  await f1.mount(app);\n"
        "}\n",
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_app_features_styles_come_from_the_folder_given": {
        "status": 200,
        "headers": {
            "content-type": "text/css; charset=utf-8",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": "/* one.css */\na{}\n/* two.css */\nb{}\n",
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_static_file_that_is_not_there": {
        "status": 404,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "not_found",
                "rule": "no_such_route",
                "message": "There is nothing at this address.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_host_the_app_does_not_serve": {
        "status": 421,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "invalid",
                "rule": "this_host_is_not_served",
                "message": "This service does not answer to that host name.",
                "field": "Host",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_host_named_in_the_allowed_hosts_is_served": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": [
                "cells",
                "day",
                "generated_at",
                "header",
                "next_day_start_at",
                "nodes",
                "ok",
                "pillars_ready",
                "seq",
            ],
            "ok": True,
            "day": "2026-12-07",
            "seq": 48,
            "generated_at": "2026-12-07T10:00:00+01:00",
            "next_day_start_at": "2026-12-08T04:00:00+01:00",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_host_of_an_allowed_origin_is_served": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": [
                "cells",
                "day",
                "generated_at",
                "header",
                "next_day_start_at",
                "nodes",
                "ok",
                "pillars_ready",
                "seq",
            ],
            "ok": True,
            "day": "2026-12-07",
            "seq": 48,
            "generated_at": "2026-12-07T10:00:00+01:00",
            "next_day_start_at": "2026-12-08T04:00:00+01:00",
        },
        "state": {
            "allowed_origins": ["https://chart.example.org"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_host_is_read_in_lower_case_and_without_its_port": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": [
                "cells",
                "day",
                "generated_at",
                "header",
                "next_day_start_at",
                "nodes",
                "ok",
                "pillars_ready",
                "seq",
            ],
            "ok": True,
            "day": "2026-12-07",
            "seq": 48,
            "generated_at": "2026-12-07T10:00:00+01:00",
            "next_day_start_at": "2026-12-08T04:00:00+01:00",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_loopback_host_is_served": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": [
                "cells",
                "day",
                "generated_at",
                "header",
                "next_day_start_at",
                "nodes",
                "ok",
                "pillars_ready",
                "seq",
            ],
            "ok": True,
            "day": "2026-12-07",
            "seq": 48,
            "generated_at": "2026-12-07T10:00:00+01:00",
            "next_day_start_at": "2026-12-08T04:00:00+01:00",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_far_device_is_served_when_no_gate_is_on": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": [
                "cells",
                "day",
                "generated_at",
                "header",
                "next_day_start_at",
                "nodes",
                "ok",
                "pillars_ready",
                "seq",
            ],
            "ok": True,
            "day": "2026-12-07",
            "seq": 48,
            "generated_at": "2026-12-07T10:00:00+01:00",
            "next_day_start_at": "2026-12-08T04:00:00+01:00",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_far_device_when_the_gate_is_on": {
        "status": 403,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "refused",
                "rule": "this_device_cannot_open_this_grid",
                "message": "This device (198.51.100.20) cannot open this grid.",
                "field": "device",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_listed_device_is_served_when_the_gate_is_on": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": [
                "cells",
                "day",
                "generated_at",
                "header",
                "next_day_start_at",
                "nodes",
                "ok",
                "pillars_ready",
                "seq",
            ],
            "ok": True,
            "day": "2026-12-07",
            "seq": 48,
            "generated_at": "2026-12-07T10:00:00+01:00",
            "next_day_start_at": "2026-12-08T04:00:00+01:00",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_local_peer_is_served_when_the_gate_is_on": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": [
                "cells",
                "day",
                "generated_at",
                "header",
                "next_day_start_at",
                "nodes",
                "ok",
                "pillars_ready",
                "seq",
            ],
            "ok": True,
            "day": "2026-12-07",
            "seq": 48,
            "generated_at": "2026-12-07T10:00:00+01:00",
            "next_day_start_at": "2026-12-08T04:00:00+01:00",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_device_named_by_the_proxy_is_judged_by_its_forwarded_address": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri "
            "'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": [
                "cells",
                "day",
                "generated_at",
                "header",
                "next_day_start_at",
                "nodes",
                "ok",
                "pillars_ready",
                "seq",
            ],
            "ok": True,
            "day": "2026-12-07",
            "seq": 48,
            "generated_at": "2026-12-07T10:00:00+01:00",
            "next_day_start_at": "2026-12-08T04:00:00+01:00",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_device_named_by_the_proxy_that_is_not_listed": {
        "status": 403,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors "
            "'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "refused",
                "rule": "this_device_cannot_open_this_grid",
                "message": "This device (203.0.113.5) cannot open this grid.",
                "field": "device",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_connector_device_reaches_the_connector_only": {
        "status": 401,
        "headers": {"x-content-type-options": "nosniff", "referrer-policy": "<id1>", "www-authenticate": "Bearer"},
        "body": "",
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_connector_device_on_a_page_path": {
        "status": 404,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "not_found",
                "rule": "no_such_route",
                "message": "There is nothing at this address.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_public_host_answers_the_connector_paths": {
        "status": 401,
        "headers": {"x-content-type-options": "nosniff", "referrer-policy": "<id1>", "www-authenticate": "Bearer"},
        "body": "",
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_page_path_on_a_public_host": {
        "status": 404,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "not_found",
                "rule": "no_such_route",
                "message": "There is nothing at this address.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_private_token_on_the_public_route": {
        "status": 403,
        "headers": {
            "content-type": "application/json",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "refused",
                "rule": "a_private_token_works_only_on_your_network",
                "message": "A private token works only on your network. From elsewhere, sign in with GitHub.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
    },
    "refused_an_unknown_token_on_the_public_route": {
        "status": 401,
        "headers": {
            "content-type": "application/json",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
            "www-authenticate": 'Bearer error="invalid_token", '
            'error_description="Authentication failed. The provided '
            "bearer token is invalid, expired, or no longer "
            "recognized by the server. To resolve: clear "
            "authentication tokens in your MCP client and reconnect. "
            "Your client should automatically <id2> and obtain new "
            'tokens."',
        },
        "body": {
            "error": "invalid_token",
            "error_description": "Authentication failed. The provided bearer token is "
            "invalid, expired, or no longer recognized by the server. "
            "To resolve: clear authentication tokens in your MCP "
            "client and reconnect. Your client should automatically "
            "<id1> and obtain new tokens.",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_own_sign_in_makes_its_host_public": {
        "status": 404,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "not_found",
                "rule": "no_such_route",
                "message": "There is nothing at this address.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": True,
            "phones": False,
            "public_address": "https://pair.example.org/mcp",
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_own_sign_in_answers_its_metadata_on_its_host": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
            "cache-control": "public, max-age=3600",
        },
        "body": {
            "keys": [
                "authorization_endpoint",
                "code_challenge_methods_supported",
                "grant_types_supported",
                "issuer",
                "registration_endpoint",
                "response_types_supported",
                "scopes_supported",
                "token_endpoint",
                "token_endpoint_auth_methods_supported",
            ],
            "issuer": "https://pair.example.org/",
            "authorization_endpoint": "https://pair.example.org/authorize",
            "token_endpoint": "https://pair.example.org/token",
            "registration_endpoint": "https://pair.example.org/register",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": True,
            "phones": False,
            "public_address": "https://pair.example.org/mcp",
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_own_sign_in_leaves_the_page_to_this_machine": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": [
                "cells",
                "day",
                "generated_at",
                "header",
                "next_day_start_at",
                "nodes",
                "ok",
                "pillars_ready",
                "seq",
            ],
            "ok": True,
            "day": "2026-12-07",
            "seq": 48,
            "generated_at": "2026-12-07T10:00:00+01:00",
            "next_day_start_at": "2026-12-08T04:00:00+01:00",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": True,
            "phones": False,
            "public_address": "https://pair.example.org/mcp",
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_public_address_is_kept_with_the_public_port": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": ["actor", "device", "ok", "through_proxy", "via"],
            "ok": True,
            "device": "127.0.0.1",
            "through_proxy": False,
            "actor": "person",
            "via": "web",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": True,
            "phones": False,
            "public_address": "https://pair.example.org/mcp",
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_phone_page_is_served_on_the_public_host": {
        "status": 200,
        "headers": {
            "content-type": "text/html; charset=utf-8",
            "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; "
            "base-uri 'none'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "same-origin",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
        },
        "body": '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-sca',
    },
    "refused_the_page_to_a_phone_with_no_session": {
        "status": 401,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "refused",
                "rule": "sign_in_on_this_phone",
                "message": "Sign in on this phone first: open the page and type the "
                "code Intendora shows on your computer.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
    },
    "the_page_is_served_to_a_phone_that_has_signed_in": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
        },
        "body": {
            "keys": [
                "cells",
                "day",
                "generated_at",
                "header",
                "next_day_start_at",
                "nodes",
                "ok",
                "pillars_ready",
                "seq",
            ],
            "ok": True,
            "day": "2026-12-07",
            "seq": 48,
            "generated_at": "2026-12-07T10:00:00+01:00",
            "next_day_start_at": "2026-12-08T04:00:00+01:00",
        },
    },
    "refused_an_operation_the_phone_may_not_reach": {
        "status": 401,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "refused",
                "rule": "sign_in_on_this_phone",
                "message": "Sign in on this phone first: open the page and type the "
                "code Intendora shows on your computer.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
    },
    "the_demo_app_answers_the_demo_route_itself": {
        "status": 404,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {"ok": False, "error": {"rule": "no_such_route", "message": "There is nothing at this address."}},
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": True,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "an_app_that_is_no_demo_has_no_demo_route": {
        "status": 404,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "not_found",
                "rule": "no_such_route",
                "message": "There is nothing at this address.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_demo_names_its_grid": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": ["actor", "device", "ok", "through_proxy", "via"],
            "ok": True,
            "device": "127.0.0.1",
            "through_proxy": False,
            "actor": "person",
            "via": "web",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": True,
            "demo_grid": "doug",
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "a_route_of_the_package_given_is_served": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {"keys": ["hello"]},
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "an_operation_of_the_package_given_is_served": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {"ok": True, "result": {"actor": "person", "via": "web"}},
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_start_checks_of_the_package_given_are_kept": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": ["actor", "device", "ok", "through_proxy", "via"],
            "ok": True,
            "device": "127.0.0.1",
            "through_proxy": False,
            "actor": "person",
            "via": "web",
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "refused_a_package_whose_route_is_the_apps_own": {
        "refused": {"code": "invalid", "rule": "a_route_is_declared_once", "path": "ROUTES"}
    },
    "refused_a_package_whose_operation_is_the_apps_own": {
        "refused": {"code": "invalid", "rule": "an_operation_is_declared_once", "path": "OPERATIONS"}
    },
    "every_answer_carries_the_security_headers": {
        "status": 404,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "ok": False,
            "error": {
                "code": "not_found",
                "rule": "no_such_route",
                "message": "There is nothing at this address.",
                "field": "",
                "fix": "",
                "nothing_written": True,
            },
        },
        "state": {
            "allowed_origins": ["http://testserver"],
            "keep": 30,
            "label": "Intendora",
            "demo": False,
            "demo_grid": None,
            "own_signin": False,
            "phones": False,
            "public_address": None,
            "backup_dir": None,
            "start_checks": 1,
            "clock": "callable",
        },
    },
    "the_day_rolls_when_the_service_starts": {
        "status": 200,
        "headers": {
            "content-type": "application/json",
            "content-security-policy": "default-src 'self'; base-uri 'none'; form-action "
            "'self'; frame-ancestors 'none'",
            "x-content-type-options": "nosniff",
            "referrer-policy": "<id1>",
        },
        "body": {
            "keys": [
                "cells",
                "day",
                "generated_at",
                "header",
                "next_day_start_at",
                "nodes",
                "ok",
                "pillars_ready",
                "seq",
            ],
            "ok": True,
            "day": "2026-12-07",
            "seq": 48,
            "generated_at": "2026-12-07T10:00:00+01:00",
            "next_day_start_at": "2026-12-08T04:00:00+01:00",
        },
    },
}

RULES = []
# END RECORDED


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_answer_is_the_one_recorded(name, tmp_path):
    assert name in EXPECTED, "record the answers: uv run python tests/service/characterise_record.py create_app"
    assert run(name, tmp_path) == EXPECTED[name]


def test_every_case_is_recorded_and_no_other():
    assert set(EXPECTED) == set(CASES)


def test_the_cases_hold_both_refusals_and_successes():
    statuses = [a["status"] for a in EXPECTED.values() if "status" in a]
    assert sum(1 for s in statuses if s in (200, 201)) >= 20, statuses
    assert sum(1 for s in statuses if s in (403, 404, 405, 409, 422, 503)) >= 25, statuses
    assert sum(1 for a in EXPECTED.values() if "refused" in a) >= 3
    assert {200, 403, 404, 422}.issubset(set(statuses)), sorted(set(statuses))
    assert EXPECTED["the_day_is_read"]["status"] == 200 and EXPECTED["refused_a_day_with_a_bad_date"]["status"] == 422
    assert EXPECTED["a_listed_device_is_served_when_the_gate_is_on"]["status"] == 200
    assert EXPECTED["refused_a_far_device_when_the_gate_is_on"]["status"] == 403
