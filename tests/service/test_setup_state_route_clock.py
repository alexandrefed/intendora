"""`GET /api/setup/state` reads NEEDS on the app's clock, the one the AI's `read_setup` and every other route use (walker check 7: a date-gated question, such as the look-back, was seen by the AI and missed by the page)."""

import datetime

from starlette.testclient import TestClient
from support_store import blank_store

from conftest import mod
from intendora.ops import setup_needs

WHEN = datetime.datetime(2027, 3, 1, 9, 0, tzinfo=datetime.UTC)


def test_the_state_route_reads_needs_on_the_apps_clock(tmp_path, monkeypatch):
    seen = []
    real = setup_needs.read
    monkeypatch.setattr(setup_needs, "read", lambda *a, **kw: seen.append(kw.get("now")) or real(*a, **kw))
    store = blank_store(tmp_path / "s")
    try:
        app = mod("web.app").create_app(store, allowed_origins=["http://testserver"], clock=lambda: WHEN)
        assert TestClient(app).get("/api/setup/state").status_code == 200
        assert seen == [WHEN], seen
    finally:
        store.close()
