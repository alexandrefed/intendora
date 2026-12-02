# ruff: noqa: F811
"""Slice P4 `phone-list-and-page-module`: the person lists and signs out phones from the computer, and the real page's taps carry the token. Written by the tester; the builder never edits tests/.

the phone sign-in plan, sections 2.2 (revoking), 2.4 (how the page sends the CSRF value) and 3 (a stolen phone cannot lock the owner's other phones out).

Contract these tests pin (the names are the builder's to honour exactly):
  GET  /api/phones           local port only: `{"ok": true, "phones": [{"id", "label", "signed_in_at", "last_used_at"}]}`; dates are ISO text (`YYYY-MM-DD...`); no token, digest or CSRF value
  POST /api/phones/sign-out  local port only: `{"id": "<id>"}` or `{"all": true}` gives `{"ok": true, "signed_out": n}`; an unknown id is 404 `no_such_phone`; neither field is a refusal (422)
                             on the public way both are 403 `this_is_done_on_the_computer` (with a session; no session is the door's 401): declared in no `PHONE_ROUTES`
                             served only when phones are on (a service with phones off answers 404 `no_such_route`, as it always did)
  intendora phones [--demo] [--sign-out ID | --sign-out-all]
                             lines `<id>  <label>  signed in YYYY-MM-DD, last used YYYY-MM-DD`, or `No phone is signed in.`; `--demo` reads `signin-demo-store`, else `signin-store` of INTENDORA_HOME;
                             an unknown id exits 2 and says `no_such_phone`; with the service running (its port is in `<home>/service-port`) it goes through the local API, else it works on the folder
  static/modules/phonedoor_17p.js   wraps `window.fetch` once; on a same-origin request (resolved with `new URL(input, location.href)`) adds `ngrok-skip-browser-warning: 1`, and `Intendora-CSRF`
                             only for a method other than GET and HEAD and only when `<meta name="intendora-csrf">` exists; nothing cross-origin is touched; it mounts nothing; no new script tag in `index.html`

Derived (the plan is silent, so a test would otherwise be a guess; each is said again in the report): listing and signing out from the folder must not need the public address and must not delete a phone
that belongs to another address (the folder is read, never swept: `PhoneSessions` deletes records of another base when it is built, which a command line without `--public-url` must not trigger); a
request with neither `id` nor `all` is refused with 422 and signs nothing out.
"""

import asyncio
import json
import re
import shutil
import subprocess

import pytest
from support_connector_serve import make_store, start_live
from support_onecmd import ROOT, run
from support_record_and_patch import ORIGIN
from support_signin import BASE, HOST, Clock, page_world, phone_world
from test_phone_door import (  # noqa: F401  (the fixtures and helpers of the door's own tests)
    COOKIE,
    DEVICE,
    OTHER_DEVICE,
    RULE_COMPUTER,
    RULE_SIGN_IN,
    Env,
    env,
    error,
    make,
    refused,
    sign_in,
)

from conftest import mod
from intendora.signin import OwnSignin
from intendora.signin.phone import PhoneSessions

DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
LINE = re.compile(r"^([0-9a-f]{8})  (a phone \(.+\))  signed in (\d{4}-\d{2}-\d{2}), last used (\d{4}-\d{2}-\d{2})$")
DAY = 24 * 3600


def local(env, method, path, body=None):
    return env.req(method, path, way="local", body=body, origin=ORIGIN if method == "POST" else None)


# ---------------------------------------------------------------- 1 the API on the local port, each refusal on the public way
def test_1_the_local_port_lists_the_phones_with_their_labels_and_dates_and_nothing_secret(env):
    assert local(env, "GET", "/api/phones").json() == {"ok": True, "phones": []}
    first, second = sign_in(env), sign_in(env, device=OTHER_DEVICE)
    got = local(env, "GET", "/api/phones")
    assert got.status_code == 200 and got.json()["ok"] is True
    phones = got.json()["phones"]
    assert len(phones) == 2 and all(set(p) == {"id", "label", "signed_in_at", "last_used_at"} for p in phones), phones
    assert {p["label"] for p in phones} == {
        "a phone (iPhone, Safari, from 203.0.113.7)",
        "a phone (iPhone, Safari, from 198.51.100.8)",
    }
    assert all(DATE.match(p["signed_in_at"]) and DATE.match(p["last_used_at"]) for p in phones)
    text = got.text
    for secret in (first.token, second.token, env.phones.csrf_for(first.token), first.token.removeprefix("itdo_p_")):
        assert secret not in text, "a secret reached the list"
    assert "digest" not in text.lower() and "sha256" not in text.lower()


def test_1_a_phone_that_was_used_later_says_so(env):
    first = sign_in(env)
    env.world.clock.advance(3 * DAY)
    second = sign_in(env, device=OTHER_DEVICE)
    assert env.req("GET", "/api/day", cookie=second.cookie).status_code == 200
    env.world.clock.advance(2 * DAY)  # the first phone is used 5 days after its sign-in: its renewal moves last_used_at
    assert env.req("GET", "/api/day", cookie=first.cookie).status_code == 200
    rows = {p["label"]: p for p in local(env, "GET", "/api/phones").json()["phones"]}
    one = rows["a phone (iPhone, Safari, from 203.0.113.7)"]
    assert one["last_used_at"][:10] != one["signed_in_at"][:10], one


def test_1_signing_out_one_phone_by_id_signs_that_phone_out_and_leaves_the_others(env):
    a, b = sign_in(env), sign_in(env, device=OTHER_DEVICE)
    ids = {p["label"]: p["id"] for p in local(env, "GET", "/api/phones").json()["phones"]}
    gone = ids["a phone (iPhone, Safari, from 203.0.113.7)"]
    r = local(env, "POST", "/api/phones/sign-out", {"id": gone})
    assert r.status_code == 200 and r.json() == {"ok": True, "signed_out": 1}, r.text
    refused(env.req("GET", "/api/day", cookie=a.cookie), 401, RULE_SIGN_IN)
    assert env.req("GET", "/api/day", cookie=b.cookie).status_code == 200, "another phone was signed out too"
    assert len(local(env, "GET", "/api/phones").json()["phones"]) == 1


def test_1_an_unknown_id_is_404_and_signs_nobody_out(env):
    a = sign_in(env)
    r = local(env, "POST", "/api/phones/sign-out", {"id": "deadbeef"})
    refused(r, 404, "no_such_phone")
    assert env.req("GET", "/api/day", cookie=a.cookie).status_code == 200
    again = local(env, "POST", "/api/phones/sign-out", {"id": "deadbeef"})
    assert again.status_code == 404


def test_1_all_signs_every_phone_out_and_says_how_many_and_nothing_to_sign_out_is_zero(env):
    sessions = [sign_in(env, device=f"203.0.113.{n}") for n in range(3)]
    r = local(env, "POST", "/api/phones/sign-out", {"all": True})
    assert r.status_code == 200 and r.json() == {"ok": True, "signed_out": 3}, r.text
    for s in sessions:
        refused(env.req("GET", "/api/day", cookie=s.cookie), 401, RULE_SIGN_IN)
    empty = local(env, "POST", "/api/phones/sign-out", {"all": True})
    assert empty.status_code == 200 and empty.json() == {"ok": True, "signed_out": 0}


@pytest.mark.parametrize("body", [{}, {"all": False}, {"id": ""}, {"id": 7}])
def test_1_a_request_that_names_nothing_signs_nobody_out(env, body):
    a = sign_in(env)
    r = local(env, "POST", "/api/phones/sign-out", body)
    assert r.status_code in (404, 422), (body, r.status_code)
    assert env.req("GET", "/api/day", cookie=a.cookie).status_code == 200


def test_1_on_the_public_way_the_list_and_the_sign_out_are_the_computers(env):
    a, b = sign_in(env), sign_in(env, device=OTHER_DEVICE)
    token = env.phones.csrf_for(a.token)
    refused(env.req("GET", "/api/phones", cookie=a.cookie), 403, RULE_COMPUTER)
    for body in ({"id": "deadbeef"}, {"all": True}):
        refused(
            env.req("POST", "/api/phones/sign-out", cookie=a.cookie, origin=BASE, csrf=token, body=body),
            403,
            RULE_COMPUTER,
        )
    assert env.req("GET", "/api/day", cookie=b.cookie).status_code == 200, "a phone signed another out"
    assert env.req("GET", "/api/day", cookie=a.cookie).status_code == 200
    refused(
        env.req("GET", "/api/phones"), 401, RULE_SIGN_IN
    )  # no session: the door's own answer, before the list is looked at
    assert len(local(env, "GET", "/api/phones").json()["phones"]) == 2  # the twin: this computer sees both


def test_1_the_two_routes_are_declared_for_no_phone(env):  # noqa: ARG001
    reach = mod("web.phone_reach")
    routes, _ops = reach.collect("intendora.web.routes")
    assert not [r for r in (*routes, *reach.APP_PHONE_ROUTES) if r.startswith("/api/phones")]


def test_1_with_phones_off_the_two_routes_do_not_exist(tmp_path):
    store = make_store(tmp_path / "off")
    try:
        world = page_world(store, tmp_path / "w", person_devices=(), connector_devices=())
        from support_signin import page_client

        with page_client(world, base_url="http://127.0.0.1:48021") as c:
            for method, path in (("GET", "/api/phones"), ("POST", "/api/phones/sign-out")):
                r = c.request(
                    method,
                    path,
                    json={"all": True} if method == "POST" else None,
                    headers={"Origin": ORIGIN} if method == "POST" else {},
                )
                assert (r.status_code, r.json()["error"]["rule"]) == (404, "no_such_route"), (path, r.status_code)
            assert c.get("/api/day").status_code == 200  # twin
    finally:
        store.close()


# ---------------------------------------------------------------- 2 the command line, against a service that runs and against one that does not
def codes_in(lines):
    return re.findall(r": ([A-Z0-9]{4}-[A-Z0-9]{4}) \(works", "\n".join(lines))


def folder_phones(home, name="signin-store", base="https://pair.example.org", n=1, clock=None):
    """Sign `n` phones in on the folder the way `start --public-url` leaves it. Returns `(PhoneSessions, [token])`."""
    lines = []
    settings = OwnSignin(base_url=base, state_dir=home / name, show=lines.append, clock=clock or Clock())
    phones = PhoneSessions(settings)
    tokens = []
    for i in range(n):
        key = f"pair-DO-NOT-LEAK-{i}"
        assert phones.start(key, f"203.0.113.{7 + i}", IPHONE)[0] == "shown"
        code = (
            re.search(r": ([A-Z0-9]{4}-[A-Z0-9]{4}) \(works", "\n".join(lines)).group(1)
            if i == 0
            else re.findall(r": ([A-Z0-9]{4}-[A-Z0-9]{4}) \(works", "\n".join(lines))[-1]
        )
        status, _left, token = asyncio.run(phones.check(key, code))
        assert status == "ok", status
        tokens.append(token)
    return phones, tokens


def listed(done):
    return [LINE.match(line) for line in done.stdout.splitlines() if line.strip()]


def test_2_stopped_the_command_lists_the_phones_of_the_folder_one_line_each(tmp_path):
    _phones, tokens = folder_phones(tmp_path, n=2)
    done = run(tmp_path, "phones")
    assert done.returncode == 0, done.stderr
    lines = listed(done)
    assert len(lines) == 2 and all(lines), done.stdout
    assert {m.group(2) for m in lines} == {
        "a phone (iPhone, Safari, from 203.0.113.7)",
        "a phone (iPhone, Safari, from 203.0.113.8)",
    }
    assert not any(token in done.stdout + done.stderr for token in tokens)


def test_2_stopped_with_no_phone_it_says_so(tmp_path):
    done = run(tmp_path, "phones")
    assert done.returncode == 0 and done.stdout.strip() == "No phone is signed in.", (
        done.returncode,
        done.stdout,
        done.stderr,
    )


def test_2_the_demo_flag_reads_the_demo_folder_and_the_plain_command_does_not(tmp_path):
    folder_phones(tmp_path, name="signin-demo-store")
    assert run(tmp_path, "phones").stdout.strip() == "No phone is signed in."
    demo = run(tmp_path, "phones", "--demo")
    assert demo.returncode == 0 and len(listed(demo)) == 1 and listed(demo)[0], demo.stdout


def test_2_listing_never_deletes_what_it_cannot_tell_the_address_of(tmp_path):
    phones, tokens = folder_phones(tmp_path, n=1)
    run(tmp_path, "phones")
    run(tmp_path, "phones")
    assert asyncio.run(phones.verify(tokens[0])) is not None, "the command line swept a phone away"


def test_2_stopped_sign_out_by_id_and_sign_out_all_work_on_the_folder(tmp_path):
    phones, tokens = folder_phones(tmp_path, n=3)
    ids = [m.group(1) for m in listed(run(tmp_path, "phones"))]
    assert len(ids) == 3
    one = run(tmp_path, "phones", "--sign-out", ids[0])
    assert one.returncode == 0, one.stderr
    assert len(listed(run(tmp_path, "phones"))) == 2
    alive = [asyncio.run(phones.verify(t)) is not None for t in tokens]
    assert sorted(alive) == [False, True, True], alive
    everything = run(tmp_path, "phones", "--sign-out-all")
    assert everything.returncode == 0, everything.stderr
    assert run(tmp_path, "phones").stdout.strip() == "No phone is signed in."
    assert not any(asyncio.run(phones.verify(t)) for t in tokens)


def test_2_an_unknown_id_exits_2_names_the_rule_and_signs_nobody_out(tmp_path):
    phones, tokens = folder_phones(tmp_path, n=1)
    done = run(tmp_path, "phones", "--sign-out", "deadbeef")
    assert done.returncode == 2 and "no_such_phone" in done.stdout + done.stderr, (
        done.returncode,
        done.stdout,
        done.stderr,
    )
    assert asyncio.run(phones.verify(tokens[0])) is not None
    both = run(tmp_path, "phones", "--sign-out", "deadbeef", "--sign-out-all")
    assert both.returncode == 2, "the two options exclude each other"


@pytest.fixture
def running(tmp_path):
    """A live service on a free port whose phone sessions live in a folder the command line would NOT read by itself: the command can only reach them through the local API."""
    store = make_store(tmp_path / "store")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    world = phone_world(store, elsewhere)
    live = start_live(world.app)
    home = tmp_path / "home"
    home.mkdir()
    (home / "service-port").write_text(live.url.rsplit(":", 1)[1])
    yield world, live, home
    live.stop()
    store.close()


def live_sign_in(world, device="203.0.113.7"):
    """A phone signed in on the running service's own keeper, as the page's sign-in does; returns its token."""
    lines = world.lines
    assert world.app.state.phones.start(f"pair-{device}-DO-NOT-LEAK", device, IPHONE)[0] == "shown"
    code = codes_in(lines)[-1]
    status, _left, token = asyncio.run(world.app.state.phones.check(f"pair-{device}-DO-NOT-LEAK", code))
    assert status == "ok"
    return token


def public_day(live, token):
    import httpx2 as httpx

    return httpx.get(
        live.url + "/api/day",
        headers={"Host": HOST, "X-Forwarded-For": "203.0.113.7", "Cookie": f"{COOKIE}={token}"},
        timeout=20,
    )


def test_2_running_the_command_goes_through_the_local_api(running):
    world, live, home = running
    live_sign_in(world)
    assert not list((home).glob("signin-store/**/*")), (
        "the folder the command line reads by itself holds nothing: only the service knows the phone"
    )
    done = run(home, "phones")
    assert done.returncode == 0, done.stderr
    lines = listed(done)
    assert len(lines) == 1 and lines[0], done.stdout


def test_3_after_sign_out_all_through_the_running_service_the_phones_next_read_is_401(running):
    world, live, home = running
    token = live_sign_in(world)
    other = live_sign_in(world, "198.51.100.8")
    assert public_day(live, token).status_code == 200 and public_day(live, other).status_code == 200  # twin: before
    done = run(home, "phones", "--sign-out-all")
    assert done.returncode == 0, (done.stdout, done.stderr)
    for t in (token, other):
        r = public_day(live, t)
        assert r.status_code == 401 and r.json()["error"]["rule"] == RULE_SIGN_IN, r.text[:200]
        assert r.headers.get("clear-site-data") == '"cache", "storage"'


def test_3_by_id_through_the_running_service_leaves_the_other_phone_signed_in(running):
    world, live, home = running
    token, other = live_sign_in(world), live_sign_in(world, "198.51.100.8")
    ids = {m.group(2): m.group(1) for m in listed(run(home, "phones"))}
    gone = (
        ids["a phone (a device, a browser, from 203.0.113.7)"]
        if "a phone (a device, a browser, from 203.0.113.7)" in ids
        else next(iter(ids.values()))
    )
    assert run(home, "phones", "--sign-out", gone).returncode == 0
    states = sorted([public_day(live, token).status_code, public_day(live, other).status_code])
    assert states == [200, 401], states
    unknown = run(home, "phones", "--sign-out", "deadbeef")
    assert unknown.returncode == 2 and "no_such_phone" in unknown.stdout + unknown.stderr


# ---------------------------------------------------------------- 4 the page module
STATIC = ROOT / "src" / "intendora" / "web" / "static"
MODULE = STATIC / "js" / "phonedoor_17p.js"


def test_4_the_module_exists_and_the_shell_keeps_its_two_script_tags():
    assert MODULE.is_file(), "static/js/phonedoor_17p.js is missing"
    shell = (STATIC / "app.html").read_text(encoding="utf-8")
    assert shell.count("<script") == 2, "the shell is pinned to exactly two script tags"
    assert "intendora-csrf" not in shell and "phonedoor" not in shell, (
        "the token comes from the server and the module from main.js, not from the shell's own text"
    )


def test_4_the_module_is_the_first_import_of_the_shells_main_script():
    lines = (STATIC / "js" / "main.js").read_text(encoding="utf-8").splitlines()
    first = next((line for line in lines if line.startswith("import ")), None)
    assert first == 'import "./phonedoor_17p.js";', (
        f"the first import of main.js is {first!r}: the module must wrap fetch first"
    )


def test_4_the_module_is_served_to_a_signed_in_phone(env):
    s = sign_in(env)
    r = env.req("GET", "/static/js/phonedoor_17p.js", cookie=s.cookie)
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    assert "Intendora-CSRF" in r.text and "ngrok-skip-browser-warning" in r.text and "intendora-csrf" in r.text


HARNESS = r"""
const vm = require('vm'), fs = require('fs');
const [file, scenario] = process.argv.slice(1);
const seen = [];
const sentinel = {ok: true, from: 'original'};
const touched = [];
const metaValue = scenario === 'no-meta' ? null : 'DO-NOT-LEAK-csrf-value';
const documentStub = new Proxy({}, {get(_t, prop) {
  if (prop === 'querySelector' || prop === 'querySelectorAll' || prop === 'getElementsByName' || prop === 'head') {
    if (prop === 'head') return {querySelector: sel => documentStub.querySelector(sel)};
    return sel => {
      const wanted = /intendora-csrf/.test(String(sel)) && metaValue !== null;
      const node = wanted ? {getAttribute: n => (n === 'content' ? metaValue : null), content: metaValue, name: 'intendora-csrf'} : null;
      return prop === 'querySelector' ? node : (node ? [node] : []);
    };
  }
  touched.push(String(prop));
  return undefined;
}});
const win = {
  fetch: (input, init) => { seen.push({input, init}); return Promise.resolve(sentinel); },
  location: {href: 'https://pair.example.org/some/page', origin: 'https://pair.example.org'},
  document: documentStub,
  Headers, URL, Request,
};
win.window = win; win.self = win; win.globalThis = win;
const context = vm.createContext(win);
vm.runInContext(fs.readFileSync(file, 'utf8'), context, {filename: file});
const wrapped = win.fetch;
const headerOf = call => {
  const h = new Headers(call.input instanceof Request ? call.input.headers : undefined);
  if (call.init && call.init.headers) for (const [k, v] of new Headers(call.init.headers)) h.set(k, v);
  const out = {};
  for (const [k, v] of h) out[k.toLowerCase()] = v;
  return out;
};
(async () => {
  const results = [];
  const attempt = async (name, input, init) => {
    const before = seen.length;
    const r = await win.fetch(input, init);
    results.push({name, calls: seen.length - before, passed: r === sentinel, headers: seen.length > before ? headerOf(seen[seen.length - 1]) : null});
  };
  const post = {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'};
  await attempt('same-origin POST, relative', '/api/ops/record_event', post);
  await attempt('same-origin POST, absolute', 'https://pair.example.org/api/ops/record_event', post);
  await attempt('same-origin POST, URL object', new URL('/api/ops/record_event', 'https://pair.example.org/'), post);
  await attempt('same-origin POST, Request object', new Request('https://pair.example.org/api/ops/record_event', post));
  await attempt('same-origin POST, relative without dot-dot', 'api/ops/record_event', post);
  await attempt('same-origin PUT', '/api/x', {method: 'PUT'});
  await attempt('same-origin DELETE', '/api/x', {method: 'DELETE'});
  await attempt('same-origin lower-case post', '/api/x', {method: 'post'});
  await attempt('same-origin GET', '/api/day');
  await attempt('same-origin explicit GET', '/api/day', {method: 'GET'});
  await attempt('same-origin HEAD', '/api/day', {method: 'HEAD'});
  await attempt('other host POST', 'https://other.example.org/api/ops/record_event', post);
  await attempt('other port POST', 'https://pair.example.org:8443/api/ops/record_event', post);
  await attempt('other scheme POST', 'http://pair.example.org/api/ops/record_event', post);
  await attempt('other host GET', 'https://other.example.org/x');
  await attempt('protocol-relative other host POST', '//other.example.org/api/x', post);
  const twice = win.fetch === wrapped;
  console.log(JSON.stringify({results, touched, twice, replaced: wrapped !== undefined}));
})();
"""


def drive(scenario):
    if shutil.which("node") is None:
        pytest.skip("node is not installed here")
    done = subprocess.run(["node", "-e", HARNESS, str(MODULE), scenario], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, (done.stdout, done.stderr)
    return json.loads(done.stdout)


def by_name(out):
    return {r["name"]: r for r in out["results"]}


def test_4_every_same_origin_request_other_than_get_and_head_carries_the_csrf_value_and_the_ngrok_header():
    out = by_name(drive("meta"))
    for name in (
        "same-origin POST, relative",
        "same-origin POST, absolute",
        "same-origin POST, URL object",
        "same-origin POST, Request object",
        "same-origin POST, relative without dot-dot",
        "same-origin PUT",
        "same-origin DELETE",
        "same-origin lower-case post",
    ):
        r = out[name]
        assert r["calls"] == 1 and r["passed"], (name, r)
        assert r["headers"]["intendora-csrf"] == "DO-NOT-LEAK-csrf-value", (name, r["headers"])
        assert r["headers"]["ngrok-skip-browser-warning"] == "1", (name, r["headers"])
    assert out["same-origin POST, relative"]["headers"]["content-type"] == "application/json", (
        "the caller's own headers must survive"
    )


def test_4_twin_a_read_gets_the_ngrok_header_and_never_the_csrf_value():
    out = by_name(drive("meta"))
    for name in ("same-origin GET", "same-origin explicit GET", "same-origin HEAD"):
        r = out[name]
        assert r["calls"] == 1 and r["passed"] and r["headers"]["ngrok-skip-browser-warning"] == "1", (name, r)
        assert "intendora-csrf" not in r["headers"], (name, r["headers"])


def test_4_nothing_cross_origin_is_touched_not_another_host_port_or_scheme():
    out = by_name(drive("meta"))
    for name in (
        "other host POST",
        "other port POST",
        "other scheme POST",
        "other host GET",
        "protocol-relative other host POST",
    ):
        r = out[name]
        assert r["calls"] == 1 and r["passed"], (name, r)
        assert "intendora-csrf" not in r["headers"] and "ngrok-skip-browser-warning" not in r["headers"], (
            name,
            r["headers"],
        )


def test_4_without_the_meta_a_write_carries_no_csrf_value_and_still_the_ngrok_header():
    out = by_name(drive("no-meta"))
    r = out["same-origin POST, relative"]
    assert (
        r["calls"] == 1 and "intendora-csrf" not in r["headers"] and r["headers"]["ngrok-skip-browser-warning"] == "1"
    ), r
    assert "intendora-csrf" not in out["same-origin PUT"]["headers"]


def test_4_the_module_wraps_once_calls_the_original_once_and_mounts_nothing():
    out = drive("meta")
    assert all(r["calls"] == 1 for r in out["results"]), "the original fetch must be called exactly once per call"
    assert out["touched"] == [], f"the module reached for the page: {out['touched']}"
