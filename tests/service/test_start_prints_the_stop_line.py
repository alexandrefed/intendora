"""`intendora start` tells the person how to stop it, in the exact words (replaces the source-text check of the same line in tests/unit/test_stop_key_wording.py;
`intendora share` prints it too, pinned by test_share_prints_phone_path.py). The check runs the real command and reads what it prints."""

import pytest
from support_onecmd import Running, free_port

STOP_LINE = "Press Control-C to stop (the Control key, also on a Mac)."


@pytest.fixture
def started():
    runs = []

    def start(home, *args, **env):
        r = Running(home, *args, **env)
        runs.append(r)
        return r

    yield start
    for r in runs:
        r.kill()


def test_start_prints_the_exact_stop_line_once(tmp_path, started):
    r = started(tmp_path, "start", "--no-browser", "--port", str(free_port()))
    r.wait_for_page()
    assert r.lines.count(STOP_LINE) == 1, r.text
