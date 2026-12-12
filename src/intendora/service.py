"""Intendora as a service that starts again after a logout and a restart: a systemd user unit on Linux, a LaunchAgent on macOS.

The service runs `intendora start --remembered` (the route saved in connection.json), so it has no start path of its own. Nothing here runs
with sudo, every external command is an argument list, and a file is written through a temporary file and `os.replace`. The platform and
the user name are read when a function runs, never when the module is imported.
"""

import getpass
import os
import pathlib
import plistlib
import shutil
import subprocess
import sys
import time

from intendora import __version__, appconfig, client, seams
from intendora import guide_words as words
from intendora import home as home_mod

LABEL = "org.intendora"
UNIT_NAME = "intendora"
DESCRIPTION = "Intendora (set up by `intendora`; remove it with `intendora service --remove`)"
LOG_FILE = "intendora.log"
HEALTH_WAIT = 20.0
HEALTH_STEP = 0.25
REMOVED, NONE, NOT_OURS = "removed", "none", "not-ours"
SYSTEMD, LAUNCHD = "systemd", "launchd"
FILE_MODE = 0o644
PRIVATE_MODE = 0o600
UMASK = 0o077


def _home():
    return pathlib.Path(os.path.expanduser("~"))


def unit_path():
    return _home() / ".config" / "systemd" / "user" / f"{UNIT_NAME}.service"


def plist_path():
    return _home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def unit_text(program, data_home=None):
    """The systemd user unit; `data_home` is INTENDORA_HOME when it was set during the guide, else None (no Environment line)."""
    environment = [f"Environment=INTENDORA_HOME={data_home}"] if data_home else []
    lines = [
        "[Unit]",
        f"Description={DESCRIPTION}",
        "StartLimitIntervalSec=60",
        "",
        "[Service]",
        "Type=simple",
        f"ExecStart={program} start --remembered",
        *environment,
        f"UMask={UMASK:04o}",
        "Restart=on-failure",
        "RestartSec=5",
        "MemoryHigh=768M",
        "MemoryMax=1G",
        "NoNewPrivileges=yes",
        "",
        "[Install]",
        "WantedBy=default.target",
        "",
    ]
    return "\n".join(lines)


def plist_text(program, data_home, home_was_set=False):
    """The LaunchAgent as a property list; the log goes in `data_home`, and INTENDORA_HOME is carried only when it was set."""
    log = str(pathlib.Path(data_home) / LOG_FILE)
    doc = {
        "Label": LABEL,
        "ProgramArguments": [str(program), "start", "--remembered"],
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "StandardOutPath": log,
        "StandardErrorPath": log,
        "Umask": UMASK,
    }
    if home_was_set:
        doc["EnvironmentVariables"] = {"INTENDORA_HOME": str(data_home)}
    return plistlib.dumps(doc)


def _run(argv):
    """(exit code, stdout, stderr) of a command; a command that is not there is exit 127."""
    try:
        done = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    except OSError:
        return 127, "", ""
    return done.returncode, done.stdout, done.stderr


def _first_line(*texts):
    return next((line.strip() for text in texts for line in text.splitlines() if line.strip()), "")


def manager_found():
    """True when this session can install a service: launchd on a Mac, a user systemd on Linux (not there after su or in a container)."""
    return sys.platform == "darwin" or _run(["systemctl", "--user", "show-environment"])[0] == 0


def _from_uv_cache():
    """True when this Python lives under uv's cache (run with `uvx`): that copy goes away, so a service needs an installed program."""
    code, out, _ = _run(["uv", "cache", "dir"])
    if code != 0 or not out.strip():
        return False
    return pathlib.Path(sys.prefix).resolve().is_relative_to(pathlib.Path(out.strip()).resolve())


def find_program():
    """(the program path a service runs, None), or (None, the line to say) when there is none or it could not be installed."""
    if not _from_uv_cache():
        found = shutil.which("intendora")
        return (found, None) if found else (None, words.SERVICE_NO_PROGRAM)
    code, out, err = _run(["uv", "tool", "install", "--upgrade", f"intendora=={__version__}"])
    kept = _home() / ".local" / "bin" / "intendora"
    if code == 0 and kept.is_file():
        return str(kept), None
    reason = _first_line(err, out) or f"uv exited with {code}"
    return None, words.SERVICE_INSTALL_FAILED.format(reason=reason)


def health_wait():
    return seams.service_health_wait(HEALTH_WAIT)


def _answers(port):
    try:
        status, body = client.request(f"http://127.0.0.1:{port}", "GET", "/api/health")
    except client.NotAnswering:
        return False
    return status == 200 and bool(body.get("ok"))


def _healthy(port, seconds):
    """True once /api/health answers ok on `port`, asked every HEALTH_STEP seconds for at most `seconds`."""
    end = time.monotonic() + seconds
    while not _answers(port):
        if time.monotonic() >= end:
            return False
        time.sleep(HEALTH_STEP)
    return True


def _private_log(folder):
    """The log is where sign-in codes appear, so it is created here for the owner alone (launchd would make it with the default mode)."""
    home_mod.private_data_folder(folder)
    log = folder / LOG_FILE
    os.close(os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, PRIVATE_MODE))
    log.chmod(PRIVATE_MODE)


def linger_on(user):
    """True or False for the user's Linger, None when loginctl does not say."""
    _, shown, _ = _run(["loginctl", "show-user", user, "-p", "Linger"])
    return {"yes": True, "no": False}.get(shown.strip().split("=")[-1])


def _linger(user, say):
    """Make the unit start at boot before anyone logs in: only when Linger is off, never with sudo; a refusal says what an administrator runs."""
    if linger_on(user):
        return
    if _run(["loginctl", "enable-linger"])[0] != 0:
        say(words.LINGER_REFUSED.format(user=user))


def _start_linux(program, data_home, home_was_set):
    path = unit_path()
    appconfig.write_atomic(path, unit_text(program, str(data_home) if home_was_set else None).encode(), FILE_MODE)
    for argv in (["systemctl", "--user", "daemon-reload"], ["systemctl", "--user", "enable", "--now", UNIT_NAME]):
        if _run(argv)[0] != 0:
            return path, False
    return path, True


def _start_mac(program, data_home, home_was_set):
    path = plist_path()
    _private_log(data_home)
    appconfig.write_atomic(path, plist_text(program, data_home, home_was_set), FILE_MODE)
    return path, _run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(path)])[0] == 0


def install(program, port, say):
    """Write the unit or the plist, start it, wait for /api/health, say what to know. Returns (kind, the file, whether it answers)."""
    data_home = home_mod.data_home()
    mac = sys.platform == "darwin"
    start = _start_mac if mac else _start_linux
    path, started = start(program, data_home, bool(os.environ.get("INTENDORA_HOME")))
    log = words.LOG_COMMAND_MAC.format(log=data_home / LOG_FILE) if mac else words.LOG_COMMAND_LINUX
    seconds = health_wait()
    if not (started and _healthy(port, seconds)):
        say(words.SERVICE_FAILED.format(seconds=f"{seconds:g}", log=log))
        return (LAUNCHD if mac else SYSTEMD), path, False
    if mac:
        say(words.SERVICE_DONE_MAC)
        say(words.SERVICE_LOG_MAC.format(log=data_home / LOG_FILE))
        return LAUNCHD, path, True
    say(words.SERVICE_DONE_LINUX)
    _linger(getpass.getuser(), say)
    say(words.SERVICE_HOWTO_LINUX)
    return SYSTEMD, path, True


def _ours_unit(path):
    try:
        return f"Description={DESCRIPTION}" in path.read_text("utf-8").splitlines()
    except (OSError, ValueError):
        return False


def _ours_plist(path):
    try:
        return plistlib.loads(path.read_bytes()).get("Label") == LABEL
    except (OSError, ValueError, AttributeError, plistlib.InvalidFileException):
        return False


def find():
    """(kind, the file, ours, the data folder it was written for) of the unit or plist at its place, or None when there is none (or on another system)."""
    mac = sys.platform == "darwin"
    if not mac and sys.platform != "linux":
        return None
    path, ours = (plist_path(), _ours_plist) if mac else (unit_path(), _ours_unit)
    if not path.is_file():
        return None
    if not ours(path):
        return (LAUNCHD if mac else SYSTEMD), path, False, None
    return (LAUNCHD if mac else SYSTEMD), path, True, _written_for(path, mac)


def _written_for(path, mac):
    """The data folder a unit or plist of ours runs for: INTENDORA_HOME when it carries one, else the platform's default."""
    try:
        if mac:
            named = plistlib.loads(path.read_bytes()).get("EnvironmentVariables", {}).get("INTENDORA_HOME")
        else:
            prefix = "Environment=INTENDORA_HOME="
            named = next(
                (line[len(prefix) :] for line in path.read_text("utf-8").splitlines() if line.startswith(prefix)), None
            )
    except (OSError, ValueError, AttributeError, plistlib.InvalidFileException):
        named = None
    return pathlib.Path(named) if named else home_mod.default_data_home()


def remove(say):
    """`service --remove`: stop and delete the unit or plist that Intendora wrote, nothing else. Returns REMOVED, NONE or NOT_OURS."""
    mac = sys.platform == "darwin"
    if not mac and sys.platform != "linux":
        say(words.SERVICE_NONE)
        return NONE
    path, ours = (plist_path(), _ours_plist) if mac else (unit_path(), _ours_unit)
    if not path.is_file():
        say(words.SERVICE_NONE)
        return NONE
    if not ours(path):
        say(words.SERVICE_NOT_OURS.format(path=path))
        return NOT_OURS
    _run(
        ["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"]
        if mac
        else ["systemctl", "--user", "disable", "--now", UNIT_NAME]
    )
    path.unlink()
    say(words.SERVICE_REMOVED.format(folder=home_mod.data_home()))
    return REMOVED
