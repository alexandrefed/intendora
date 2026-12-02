"""Guard: every environment the share and guide test helpers build names a Tailscale app binary that does not exist.

Why: on a Mac with the real Tailscale app, the one read of Tailscale falls back to the app's own command (plan section 1b), so a test
that starts `intendora share` or `connect` with an environment that does not set INTENDORA_TAILSCALE_APP_BINARY can start the owner's real
Funnel. The two builders are `share_env` (support_share.py; every share and connect test goes through it) and the world of
support_guide_first_run.py. A value a test passes itself is kept (the fallback tests of test_guide_tailscale_fallback.py rely on that).
"""

import pathlib
import sys

VARIABLE = "INTENDORA_TAILSCALE_APP_BINARY"
SERVICE = pathlib.Path(__file__).resolve().parent.parent / "service"


def helpers():
    if str(SERVICE) not in sys.path:
        sys.path.insert(0, str(SERVICE))


def test_share_env_names_an_app_binary_that_does_not_exist(tmp_path):
    helpers()
    from support_share import share_env

    value = share_env(tmp_path, tmp_path / "bin").get(VARIABLE)
    assert value, "share_env leaves the real Tailscale app reachable"
    assert not pathlib.Path(value).exists()


def test_share_env_keeps_a_value_the_test_passes_and_ignores_one_in_the_callers_environment(tmp_path, monkeypatch):
    helpers()
    from support_share import share_env

    monkeypatch.setenv(VARIABLE, "/Applications/Tailscale.app/Contents/MacOS/Tailscale")
    assert share_env(tmp_path, tmp_path / "bin")[VARIABLE] != "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
    assert share_env(tmp_path, tmp_path / "bin", **{VARIABLE: "/stub/app"})[VARIABLE] == "/stub/app"


def test_the_guided_world_names_an_app_binary_that_does_not_exist(tmp_path):
    helpers()
    from support_guide_first_run import guided

    with guided(tmp_path) as w:
        assert not pathlib.Path(w.env()[VARIABLE]).exists()
        assert w.env(**{VARIABLE: "/stub/app"})[VARIABLE] == "/stub/app"
