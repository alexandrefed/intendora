"""Shared helpers for the one-command checks: start `intendora` in a child process, read what it says, stop it."""

import os
import pathlib
import re
import signal
import socket
import subprocess
import sys
import threading
import time

import httpx2 as httpx

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
PAGE_LINE = re.compile(r"http://127\.0\.0\.1:(\d+)/(?=\s|$)")
MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}},
}


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def child_env(home, **more):
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "INTENDORA_AGENT", "BROWSER")}
    env.update(
        INTENDORA_HOME=str(home),
        HOME=str(home),
        PYTHONPATH=str(ROOT / "src"),
        PYTHONUNBUFFERED="1",
        BROWSER="/usr/bin/false",
    )
    env.update(more)
    return env


def command(*args):
    return [sys.executable, "-m", "intendora.cli", *args]


def run(home, *args, timeout=20, **env):
    """A short command: returns the finished process (text output)."""
    return subprocess.run(
        command(*args), env=child_env(home, **env), capture_output=True, text=True, timeout=timeout, cwd=ROOT
    )


class Running:
    """`intendora ...` running in a child process; `.lines` fills as it prints."""

    def __init__(self, home, *args, **env):
        self.proc = subprocess.Popen(
            command(*args),
            env=child_env(home, **env),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            cwd=ROOT,
        )
        self.lines = []
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            self.lines.append(line.rstrip("\n"))

    @property
    def text(self):
        return "\n".join(self.lines)

    def wait_for_page(self, timeout=15):
        """The port the page address line names, once the service answers on it."""
        end = time.time() + timeout
        while time.time() < end:
            m = PAGE_LINE.search(self.text)
            if m:
                port = int(m.group(1))
                try:
                    if httpx.get(f"http://127.0.0.1:{port}/api/health", timeout=2).status_code == 200:
                        return port
                except httpx.HTTPError:
                    pass
            if self.proc.poll() is not None:
                raise AssertionError(f"it stopped (exit {self.proc.returncode}) before serving:\n{self.text}")
            time.sleep(0.1)
        raise AssertionError(f"nothing was served within {timeout} s:\n{self.text}")

    def interrupt(self, timeout=10):
        self.proc.send_signal(signal.SIGINT)
        return self.proc.wait(timeout=timeout)

    def kill(self):
        if self.proc.poll() is None:  # only the process this object started
            self.proc.kill()
            self.proc.wait(timeout=10)


def mcp_status(port, token=None):
    headers = dict(MCP_HEADERS)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return httpx.post(f"http://127.0.0.1:{port}/mcp", json=INIT, headers=headers, timeout=5).status_code
