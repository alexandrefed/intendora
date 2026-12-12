"""`intendora demo --play`: Doug's grid on a copy in a temporary folder, served with the AI connector; one printed line connects an AI; the copy is deleted on Control-C and the committed store is never touched.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_demo_play.py -q -p no:cacheprovider
"""

import json
import os
import pathlib
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def digest(folder):
    return sorted((str(p.relative_to(folder)), p.stat().st_size) for p in folder.rglob("*") if p.is_file())


def test_play_serves_a_copy_prints_the_line_and_deletes_the_copy(tmp_path):
    committed = digest(ROOT / "demo" / "store-doug")
    port = free_port()
    child = subprocess.Popen(
        [str(pathlib.Path(sys.executable).parent / "intendora"), "demo", "--play", "--no-browser", "--port", str(port)],
        cwd=tmp_path,
        env={**os.environ, "INTENDORA_HOME": str(tmp_path / "judges-own-home")},  # must stay unused
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    lines = []
    try:
        deadline = time.time() + 40
        while time.time() < deadline and not any("The graph, as it is now" in x for x in lines):
            lines.append(child.stdout.readline())
        out = "".join(lines)
        token = re.search(r"Bearer (itd_[A-Za-z0-9_-]+)", out)
        copy = re.search(r"a fresh copy in (\S+)", out)
        assert token and copy, out
        assert f"http://127.0.0.1:{port}/mcp" in out and "/api/graph" in out
        store = pathlib.Path(copy.group(1))
        assert store.is_dir() and "intendora-play-" in str(store)
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/mcp",
            data=json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {},
                        "clientInfo": {"name": "t", "version": "1"},
                    },
                }
            ).encode(),
            headers={
                "Authorization": f"Bearer {token.group(1)}",
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
        assert urllib.request.urlopen(request, timeout=20).status == 200
        page = urllib.request.urlopen(f"http://127.0.0.1:{port}/app", timeout=20).read().decode()
        assert 'name="intendora-demo" content="1"' in page  # the demo mark survives
    finally:
        child.send_signal(signal.SIGINT)
        child.wait(timeout=30)
    assert not store.parent.exists(), "the temporary folder is deleted at the end"
    assert not (tmp_path / "judges-own-home").exists(), "the judge's own data folder is never used"
    assert digest(ROOT / "demo" / "store-doug") == committed, "the committed store is untouched"
