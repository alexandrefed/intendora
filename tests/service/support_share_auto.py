"""Stubs for the checks of `intendora share` choosing its own tunnel (test_share_picks_tunnel.py).

The folder given as PATH holds only the stubs asked for, so the real `tailscale` and `ngrok` are never reached.
What each stub does is set by `scenario.json` in the same folder (written by `set_scenario`), read on every call.
Every call appends one JSON line {"argv", "pid", "env"} to `<bin>/<name>.calls`.

tailscale
    `status --json`        prints {"BackendState": scenario.ts_state, "Self": {"DNSName": "<name>."}}, exit 0
    `funnel status`        by scenario.funnel:
        "free"        (default) prints "No serve config", exit 0: Funnel is allowed and port 443 is not used
        "busy"        prints the line Funnel prints when it serves something on 443, exit 0
        "on8443"      prints the same for port 8443 only: 443 is free, exit 0
        "notoptedin"  prints "Funnel is not enabled on your tailnet" and the opt-in link, exit 1
    `funnel <port>` (a call without `status`) runs until stopped (then writes `tailscale.stopped`); with
        scenario.funnel == "notoptedin" it prints the same message and link on stderr and exits 1
ngrok
    `config check`         by scenario.ngrok_config:
        "token"   prints "Valid configuration file at <path>" and exit 0; the file holds an authtoken
        "empty"   same message, exit 0; the file holds no authtoken
        "none"    prints an error on stderr, exit 1
    `version`              prints scenario.ngrok_version_text ("ngrok version 3.39.13" by default), exit 0
    `http ...`             started with --log-format=json (as Intendora always does) it prints a JSON line {"msg": "started tunnel", "url"}
                           when it runs, and an error as one JSON line on stdout whose `err` holds the code; scenario.ngrok_mode makes it print one error on stderr and exit 1:
        "badtoken" (ERR_NGROK_105), "account_busy" (ERR_NGROK_108, one agent session at a time on the free plan),
        "domain_online" (ERR_NGROK_334, the domain is online for another tunnel),
        "never_started" (runs, prints one JSON line that is not the started line, and never prints it),
        "token_dead" (ERR_NGROK_107, with scenario.slow_refusal it first prints one JSON line, writes `ngrok.waiting` and waits for a
        file named `gate` before refusing; the refusal comes unless the key it gets equals scenario.good_token; the key is NGROK_AUTHTOKEN,
        else the `authtoken:` line of the config file the scenario names)
"""

import json
import pathlib
import sys

TS_NAME = "mybox.tail1234.ts.net"
FUNNEL_LINK = "https://login.tailscale.com/f/funnel?node=nABC123CNTRL"
# Built at run time from pieces, so nothing in this folder looks like a real key.
CFG_TOKEN = "cfg" + "_" + "-".join(["r8Wn", "Zq3v", "5LbE", "Hc7y"])

COMMON = """#!PY
import json, os, signal, sys, time, pathlib, threading
here = pathlib.Path(__file__).resolve().parent
STARTED, MAX_LIFE = time.time(), 600  # a stub whose parent is gone or that is 10 minutes old ends itself
args = sys.argv[1:]
scn = json.loads((here / "scenario.json").read_text())
if args[:1] in (["version"], ["--version"]):
    print(scn.get("NAME_version_text", "1.0.0")); sys.exit(0)
def config_read():
    # what the file named by --config holds when this call starts (None: no --config, or it cannot be read), and its mode
    given = next((a.split("=", 1)[1] for a in args if a.startswith("--config=")), None)
    if given is None:
        return None, None
    try:
        return pathlib.Path(given).read_text(), oct(os.stat(given).st_mode & 0o777)
    except OSError:
        return None, None
config_text, config_mode = config_read()
with open(here / "NAME.calls", "a") as f:
    f.write(json.dumps({"argv": args, "pid": os.getpid(), "config_text": config_text, "config_mode": config_mode, "env": {k: os.environ.get(k) for k in ("NGROK_AUTHTOKEN",)}}) + "\\n")
def run_until_stopped(first_line):
    def stop(*_):
        (here / "NAME.stopped").write_text("stopped")
        sys.exit(0)
    signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
    print(first_line, flush=True)
    while True:
        time.sleep(0.1)
        if os.getppid() == 1 or time.time() - STARTED > MAX_LIFE:
            sys.exit(0)
"""

NGROK_BODY = """
JSON = "--log-format=json" in args


def refuse(code, text):
    # what ngrok does when started with --log=stdout --log-format=json: one JSON line carrying the code in `err`; otherwise plain text on stderr
    if JSON:
        print(json.dumps({"lvl": "eror", "msg": "command failed", "err": code + ": " + text}), flush=True)
    else:
        print(code + ": " + text, file=sys.stderr, flush=True)
    sys.exit(1)


if args[:2] == ["config", "check"]:
    if scn["ngrok_config"] == "none":
        print("ERROR: the configuration file does not exist", file=sys.stderr); sys.exit(1)
    print("Valid configuration file at " + scn["ngrok_config_path"]); sys.exit(0)
if scn["ngrok_mode"] == "account_busy":
    refuse("ERR_NGROK_108", "Your account is limited to 1 simultaneous ngrok agent session.")
if scn["ngrok_mode"] == "domain_online":
    refuse("ERR_NGROK_334", "The endpoint is already online.")
if scn["ngrok_mode"] == "badtoken":
    refuse("ERR_NGROK_105", "The authtoken you specified does not look like a proper ngrok authtoken.")
if scn["ngrok_mode"] == "token_dead":
    import re
    # like ngrok 3: the authtoken of the config file in use (--config, else the default one) wins over NGROK_AUTHTOKEN
    given = next((a.split("=", 1)[1] for a in args if a.startswith("--config=")), None)
    try:
        found = re.search(r"^\\s*authtoken\\s*:\\s*(\\S+)", pathlib.Path(given or scn["ngrok_config_path"]).read_text(), re.MULTILINE)
    except OSError:
        found = None
    key = found.group(1) if found else os.environ.get("NGROK_AUTHTOKEN")
    if key != scn.get("good_token"):
        if scn.get("slow_refusal"):
            # a refusal that needs a round trip: one other line, then nothing until the test opens the gate
            print(json.dumps({"lvl": "info", "msg": "starting web service"}), flush=True)
            (here / "ngrok.waiting").write_text("waiting")
            while not (here / "gate").exists():
                threading.Event().wait(0.05)
                if os.getppid() == 1 or time.time() - STARTED > MAX_LIFE:
                    sys.exit(0)
        refuse("ERR_NGROK_107", "The authtoken you specified is properly formed, but it is invalid.")
url = next((a.split("=", 1)[1] for a in args if a.startswith("--url=")), "")
if scn["ngrok_mode"] == "never_started":
    # runs, but never says the tunnel started: the address must not be announced on a timer
    run_until_stopped(json.dumps({"lvl": "info", "msg": "starting web service"}))
started = json.dumps({"lvl": "info", "msg": "started tunnel", "url": "https://" + url.replace("https://", "")})
run_until_stopped(started if JSON else "Session Status online")
"""

TAILSCALE_BODY = """
if args[:1] == ["status"]:
    print(json.dumps({"BackendState": scn["ts_state"], "Self": {"DNSName": scn["ts_name"] + "."}})); sys.exit(0)
if args[:1] == ["funnel"]:
    mode = scn["funnel"]
    off = "Funnel is not enabled on your tailnet.\\nTo enable, visit:\\n\\n         " + scn["funnel_link"]
    if "status" in args:
        if mode == "notoptedin":
            print(off, flush=True); sys.exit(1)
        if mode == "busy":
            print("https://" + scn["ts_name"] + " (Funnel on)\\n|-- / proxy http://127.0.0.1:3000"); sys.exit(0)
        if mode == "on8443":
            print("https://" + scn["ts_name"] + ":8443 (Funnel on)\\n|-- / proxy http://127.0.0.1:3000"); sys.exit(0)
        print("No serve config"); sys.exit(0)
    if mode == "notoptedin":
        print(off, file=sys.stderr, flush=True); sys.exit(1)
    run_until_stopped("Available on the internet")
sys.exit(0)
"""


def _source(name, body):
    return (COMMON + body).replace("PY", sys.executable, 1).replace("NAME", name)


def make_auto_bin(tmp_path, ngrok=True, tailscale=True):
    """The folder that is the child's whole PATH, with the stubs asked for; the default scenario is written too."""
    folder = tmp_path / "bin"
    folder.mkdir(exist_ok=True)
    for name, wanted, body in (("ngrok", ngrok, NGROK_BODY), ("tailscale", tailscale, TAILSCALE_BODY)):
        if wanted:
            path = folder / name
            path.write_text(_source(name, body))
            path.chmod(0o755)
    set_scenario(folder, tmp_path)
    return folder


def set_scenario(
    folder,
    tmp_path,
    ts_state="Running",
    funnel="free",
    ngrok_config="none",
    ngrok_mode="run",
    good_token=None,
    slow_refusal=False,
    ngrok_version="3.39.13",
):
    """Write the scenario; when ngrok has a config, write its file too (with or without an authtoken)."""
    cfg_dir = tmp_path / "ngrok-config"
    cfg_dir.mkdir(exist_ok=True)
    cfg = cfg_dir / "ngrok.yml"
    if ngrok_config == "token":
        cfg.write_text(f'version: "3"\nagent:\n  authtoken: {CFG_TOKEN}\n')
    elif ngrok_config == "empty":
        cfg.write_text('version: "3"\nagent:\n  log: stdout\n')
    scenario = {
        "ts_state": ts_state,
        "ts_name": TS_NAME,
        "funnel": funnel,
        "funnel_link": FUNNEL_LINK,
        "ngrok_config": ngrok_config,
        "ngrok_config_path": str(cfg),
        "ngrok_mode": ngrok_mode,
        "good_token": good_token,
        "slow_refusal": slow_refusal,
        "ngrok_version_text": f"ngrok version {ngrok_version}",
    }
    pathlib.Path(folder, "scenario.json").write_text(json.dumps(scenario))


__all__ = ["CFG_TOKEN", "FUNNEL_LINK", "TS_NAME", "make_auto_bin", "set_scenario"]
