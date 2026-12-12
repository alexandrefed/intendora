"""Without systemd the start path says the app stops with the session and shows how to keep it running (tmux, nohup); the README says the same."""

import pathlib
import re

import pytest
from support_guide import squash
from support_service import reach_connected, service_world

README = pathlib.Path(__file__).resolve().parent.parent.parent / "README.md"
STOPS = "Intendora will stop when this session ends"
TMUX = "tmux new -s intendora intendora start"
NOHUP = "nohup intendora start > intendora.log 2>&1 &"


@pytest.mark.parametrize("systemctl_found", [True, False], ids=["systemctl fails", "no systemctl at all"])
def test_without_systemd_the_guide_says_it_stops_with_the_session_and_shows_tmux_and_nohup(tmp_path, systemctl_found):
    with service_world(tmp_path, systemctl=systemctl_found, sysd_env=1) as w:
        t = w.terminal_on("linux")
        reach_connected(t)
        t.asked(STOPS)
        t.asked(TMUX)
        t.asked(NOHUP)
        t.interrupt()


def test_with_systemd_the_guide_does_not_say_it(tmp_path):
    with service_world(tmp_path) as w:
        t = w.terminal_on("linux")
        reach_connected(t)
        t.asked("Keep Intendora running on this server")
        assert STOPS not in squash(t.text)
        t.interrupt()


def test_the_readme_server_section_names_the_systemd_condition_and_the_fallback():
    text = README.read_text()
    # The owner's layout of 12 Dec: the server paragraph sits in its own toggle, "Intendora on a server".
    head = text.index("<b>Intendora on a server</b>")
    line = text[head : text.index("</details>", head)]
    assert re.search(r"When systemd is there, they also offer to install Intendora as a service", line)
    assert "Without systemd" in line
    assert "tmux" in line and "nohup" in line
