"""`install.sh` on a 32-bit ARM machine (persona run 10, the last item of the install list).

`install.sh` already refuses `armv7l` before it fetches uv. What is wrong is the line after the refusal: the fallback (`manual_route`) sends
the person to a hand install that fails the same way, because the database the program is built on ships no 32-bit ARM build. A refusal here
names the machine kind and what works instead, and does not print the hand-install route. Each refusal has its allowed twin: a 64-bit ARM
Linux machine still goes through, and a machine kind that is unknown elsewhere still gets the manual route (the older checks pin that too).
"""

import re

from test_install_sh import Rig, archive, release_constant


def refusal(tmp_path, machine="armv7l"):
    rig = Rig(tmp_path)
    rig.uname("Linux", machine)
    proc = rig.run()
    return rig, proc, proc.stdout + proc.stderr


def test_armv7l_stops_before_uv_with_a_line_naming_32_bit_arm_and_a_64_bit_system(tmp_path):
    """Red today: the refusal says "does not support Linux on armv7l" (a kernel word), not 32-bit ARM, and names no system that works."""
    rig, proc, said = refusal(tmp_path)
    assert proc.returncode != 0, said
    assert re.search(r"32-bit ARM", said), said
    assert re.search(r"64-bit", said), said
    assert rig.fetched() == [] and rig.uv_calls_plain() == [], "it went on to fetch or run uv"
    assert not (rig.home / ".local").exists(), "something was installed"


def test_armv7l_does_not_print_the_hand_install_route_that_fails_the_same_way(tmp_path):
    """Red today: the refusal ends with "You can still install it by hand: ... uv tool install ... archive/refs/tags/v0.2.2.tar.gz"."""
    _rig, _proc, said = refusal(tmp_path)
    assert "uv tool install" not in said and "archive/refs/tags/v" not in said, said
    assert "install it by hand" not in said.lower(), said


def test_a_64_bit_arm_linux_machine_still_goes_through(tmp_path):
    """The allowed twin (passes today): aarch64 is not 32-bit ARM and installs as before."""
    rig = Rig(tmp_path)
    rig.uname("Linux", "aarch64")
    rig.uv_on_path()
    proc = rig.run()
    assert proc.returncode == 0, proc.stderr
    assert any(f" tool install {archive(release_constant())}" in line for line in rig.uv_calls_plain())


def test_an_unknown_machine_kind_still_gets_the_manual_route(tmp_path):
    """The allowed twin (passes today): only 32-bit ARM loses the hand-install line; mips keeps it."""
    _rig, proc, said = refusal(tmp_path, machine="mips")
    assert proc.returncode != 0 and "uv tool install" in said and "archive/refs/tags/v" in said, said
