"""Shared helpers for the demo fix checks: a demo or start command run in a child process whose CLOCK is faked.

The child starts as a bootstrap script (this file run as a program). Before the application is imported it
  * sets the machine's time zone to America/Los_Angeles (so the machine's date can differ from a grid's own zone),
  * moves the machine's clock so that it reads FAKE_NOW (an ISO instant with an offset) at start and keeps running,
  * replaces `intendora.day.now_in`, the one function that reads the service clock, with the same shifted clock,
and then runs `intendora.cli.main(args)`. No application code is edited: the application is not told about the fake.
"""

import datetime
import os
import pathlib
import subprocess
import sys
import threading
import time

from support_onecmd import ROOT, Running, child_env

SELF = pathlib.Path(__file__).resolve()
MACHINE_ZONE = "America/Los_Angeles"


class Clocked(Running):
    """`intendora <args>` in a child process whose clock reads `fake_now` when it starts, then runs on."""

    def __init__(self, home, fake_now, *args, **env):
        self.fake_now = datetime.datetime.fromisoformat(fake_now)
        self.started_real = time.time()
        env.setdefault("TZ", MACHINE_ZONE)
        self.proc = subprocess.Popen(
            [sys.executable, str(SELF), fake_now, *args],
            env=child_env(home, **env),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            cwd=ROOT,
        )
        self.lines = []
        threading.Thread(target=self._read, daemon=True).start()

    def now(self):
        """What the child's clock reads right now (an aware datetime)."""
        return self.fake_now + datetime.timedelta(seconds=time.time() - self.started_real)


def _bootstrap(fake_now, args):
    import zoneinfo

    os.environ.setdefault("TZ", MACHINE_ZONE)
    time.tzset()
    start = datetime.datetime.fromisoformat(fake_now)
    real_time = time.time
    offset = start.timestamp() - real_time()
    time.time = lambda: real_time() + offset
    from intendora import day

    def fake_now_in(time_zone):
        return datetime.datetime.fromtimestamp(real_time() + offset, zoneinfo.ZoneInfo(time_zone))

    day.now_in = fake_now_in
    from intendora import cli

    sys.exit(cli.main(list(args)))


if __name__ == "__main__":
    _bootstrap(sys.argv[1], sys.argv[2:])
