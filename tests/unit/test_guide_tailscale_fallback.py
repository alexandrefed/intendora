"""Slice 2 (plan section 1b, "One read of Tailscale"): which program the one read of Tailscale runs.

In-process. The environment variable INTENDORA_TAILSCALE_APP_BINARY names the app's command and wins over the module constant (the tests set it, so the real app on this Mac is never reached). The name the tests expect: `intendora.share.read_tailscale()` makes the one `tailscale status --json` call (its answer is not
pinned here; the engine's use of it is checked through the real command in tests/service/test_guide_tailscale_read.py), and
`intendora.share.tunnels.TAILSCALE_APP_BINARY`, the one module constant that holds the Mac app's own command. `shutil.which("tailscale")` wins when it
finds something; on macOS, when it finds nothing, the app's binary is run with `TAILSCALE_BE_CLI=1` in its environment; on other platforms
the app's binary is never tried. A stub program that records its argv and that variable stands for each.
"""

import json
import sys

import pytest

STATUS = {
    "BackendState": "Running",
    "Self": {"DNSName": "mybox.tail1234.ts.net.", "CapMap": {"funnel": None, "https": None}},
    "CertDomains": ["mybox.tail1234.ts.net"],
}


def make_stub(path, record):
    path.write_text(
        "#!" + sys.executable + "\n"
        "import json, os, sys\n"
        f"open({str(record)!r}, 'a').write(json.dumps({{'argv': sys.argv[1:], 'be_cli': os.environ.get('TAILSCALE_BE_CLI')}}) + '\\n')\n"
        f"print({json.dumps(STATUS)!r})\n"
    )
    path.chmod(0o755)
    return path


def recorded(record):
    return [json.loads(line) for line in record.read_text().splitlines()] if record.exists() else []


@pytest.fixture
def world(tmp_path, monkeypatch):
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))

    class World:
        pass

    w = World()
    w.empty = empty
    w.app_record, w.path_record = tmp_path / "app.calls", tmp_path / "path.calls"
    w.app_binary = make_stub(tmp_path / "Tailscale", w.app_record)

    def point_the_app_at_the_stub():
        monkeypatch.setenv("INTENDORA_TAILSCALE_APP_BINARY", str(w.app_binary))

    w.point = point_the_app_at_the_stub
    w.platform = lambda name: monkeypatch.setattr(sys, "platform", name)
    w.on_path = lambda: make_stub(empty / "tailscale", w.path_record)
    return w


def read():
    from intendora import share

    return share.read_tailscale()


def test_on_a_mac_with_no_tailscale_on_the_path_the_apps_own_binary_is_run_with_be_cli_set(world):
    world.platform("darwin")
    world.point()
    read()
    assert recorded(world.app_record) == [{"argv": ["status", "--json"], "be_cli": "1"}]


def test_on_linux_the_apps_binary_is_never_tried(world):
    world.platform("linux")
    world.point()
    read()  # no tailscale anywhere: it answers "not there" and does not fail
    assert recorded(world.app_record) == []


def test_a_tailscale_on_the_path_wins_over_the_apps_binary_on_a_mac(world):
    world.platform("darwin")
    world.point()
    world.on_path()
    read()
    assert recorded(world.path_record) == [{"argv": ["status", "--json"], "be_cli": None}]
    assert recorded(world.app_record) == [], "the app's binary was run although `tailscale` was on the path"


def test_on_a_mac_with_neither_it_answers_not_there_without_failing(world, tmp_path, monkeypatch):

    world.platform("darwin")
    monkeypatch.setenv("INTENDORA_TAILSCALE_APP_BINARY", str(tmp_path / "no-such-app"))
    read()


def test_the_variable_wins_over_the_module_constant(world, monkeypatch, tmp_path):
    from intendora.share import tunnels as share

    other_record = tmp_path / "constant.calls"
    other = make_stub(tmp_path / "TailscaleConstant", other_record)
    monkeypatch.setattr(share, "TAILSCALE_APP_BINARY", str(other))  # the constant exists, and names another program
    world.platform("darwin")
    world.point()  # the variable names the stub of this world
    read()
    assert recorded(world.app_record) == [{"argv": ["status", "--json"], "be_cli": "1"}]
    assert recorded(other_record) == [], "the module constant was used although the variable was set"
