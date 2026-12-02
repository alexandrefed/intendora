"""The owner's condition, proved: one line installs and runs Intendora on a machine with no Python and no uv.

Skipped unless Docker is there and INTENDORA_INSTALLER_IT=1 is set (it downloads packages and takes minutes).
"""

import os
import pathlib
import shutil
import subprocess
import time
import uuid

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent

pytestmark = pytest.mark.skipif(
    not shutil.which("docker") or os.environ.get("INTENDORA_INSTALLER_IT") != "1",
    reason="needs Docker and INTENDORA_INSTALLER_IT=1",
)


def sh(name, script, timeout=600):
    return subprocess.run(["docker", "exec", name, "sh", "-c", script], capture_output=True, text=True, timeout=timeout)


def test_a_clean_debian_with_only_curl_gets_a_running_intendora_from_install_sh():
    name = "intendora-it-" + uuid.uuid4().hex[:8]
    subprocess.run(
        ["docker", "run", "-d", "--name", name, "-v", f"{ROOT}:/repo:ro", "debian:stable-slim", "sleep", "infinity"],
        check=True,
        capture_output=True,
    )
    try:
        assert sh(name, "apt-get update -qq && apt-get install -y -qq curl ca-certificates").returncode == 0
        assert sh(name, "! command -v python3 && ! command -v uv").returncode == 0, "the machine is not clean"
        copy = sh(name, "mkdir /work && cd /repo && tar --exclude=.venv --exclude=.git -cf - . | tar -xf - -C /work")
        assert copy.returncode == 0, copy.stderr
        launch = sh(
            name,
            "cd /root && INTENDORA_SOURCE=/work nohup sh /repo/install.sh --no-browser > /tmp/install.log 2>&1 &",
        )
        assert launch.returncode == 0, launch.stderr
        deadline = time.time() + 120
        body = ""
        while time.time() < deadline:
            got = sh(name, "curl -s http://127.0.0.1:8771/api/health", timeout=30)
            if got.returncode == 0 and '"ok"' in got.stdout.replace(" ", ""):
                body = got.stdout
                break
            time.sleep(3)
        log = sh(name, "cat /tmp/install.log").stdout
        assert '"ok":true' in body.replace(" ", ""), f"no health answer in 120 s; installer log:\n{log[-2000:]}"
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
