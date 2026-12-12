"""Doug's demo holds the time he can give each day, so Settings does not say Not set on a demo built as finished.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_demo_time_is_set.py -q -p no:cacheprovider
"""

import json
import shutil
from pathlib import Path

from conftest import mod

DEMO = Path(__file__).resolve().parents[2] / "demo"


def test_the_doug_grid_and_its_store_hold_the_same_time(tmp_path):
    assert json.loads((DEMO / "doug-grid.json").read_text("utf-8"))["settings"]["daily_time"] == "01:00"
    shutil.copytree(DEMO / "store-doug", tmp_path / "store")  # a copy: a demo store is never opened in place
    store = mod("store").open_store(str(tmp_path / "store"))
    try:
        rows = store.query("MATCH (s:Settings {key: 'settings'}) RETURN s.daily_time AS t")
        assert rows[0]["t"] == "01:00"
    finally:
        store.close()
