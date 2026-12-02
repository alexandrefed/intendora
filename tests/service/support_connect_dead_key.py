"""Helpers shared by the dead-ngrok-key checks: a world whose ngrok key is dead, in ngrok's own file or in Intendora's share.json."""

import json

from support_guide import NEW_KEY, OLD_KEY, word
from support_share import DOMAIN, TOKEN

CONFIG = {
    "v3": 'version: "3"\nagent:\n  authtoken: {key}\n  log: stdout\n  region: eu\n',
    "v2": 'version: "2"\nauthtoken: {key}\nregion: eu\nlog: stdout\n',
}


def config_file(w):
    return w.tmp / "ngrok-config" / "ngrok.yml"


def dead_account(w, version="v3", good_token=NEW_KEY, mode=0o640, ngrok_mode="token_dead", slow_refusal=False):
    """ngrok's own config holds OLD_KEY (dead), the domain is already known to Intendora, Tailscale is not ready."""
    w.scenario(
        ts_state="Stopped",
        ngrok_config="token",
        ngrok_mode=ngrok_mode,
        good_token=good_token,
        slow_refusal=slow_refusal,
    )
    path = config_file(w)
    path.write_text(CONFIG[version].format(key=OLD_KEY))
    path.chmod(mode)
    (w.data / "share.json").write_text(json.dumps({"ngrok_domain": DOMAIN}))
    return path


def saved_setup(w):
    """Intendora's own share.json holds a key and the domain; ngrok's scenario is left to the test."""
    path = w.data / "share.json"
    path.write_text(json.dumps({"ngrok_authtoken": TOKEN, "ngrok_domain": DOMAIN}))
    path.chmod(0o600)


def dead_saved_setup(w, good_token=NEW_KEY, ngrok_mode="token_dead"):
    """Intendora's own share.json holds TOKEN (dead) and the domain."""
    w.scenario(ts_state="Stopped", ngrok_mode=ngrok_mode, good_token=good_token)
    path = w.data / "share.json"
    path.write_text(json.dumps({"ngrok_authtoken": TOKEN, "ngrok_domain": DOMAIN}))
    path.chmod(0o600)
    return path


def walk_to_the_prompt(t):
    """K1, K2, then the hidden prompt K3, in that order; the terminal is hidden when the prompt is up."""
    t.asked(word("K1"))
    t.asked(word("K2"))
    t.asked(word("K3"))
    assert t.wait_for_echo_off(), "the new key would be echoed"
