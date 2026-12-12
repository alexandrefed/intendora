"""The computer's own page address: `addresses.here`, known when the service is served on this computer."""

import pytest
from support_record_and_patch import open_loaded

from conftest import mod
from intendora.ops import Invalid


def test_a_store_no_app_has_served_has_no_address_here(tmp_path):
    store = mod("store").open_store(str(tmp_path / "s"))
    try:
        assert mod("addresses").of(store)["here"] is None
        assert mod("addresses").build(store)["here"] is None
    finally:
        store.close()


@pytest.mark.parametrize(
    "host, shown",
    [("127.0.0.1", "127.0.0.1"), ("localhost", "127.0.0.1"), ("::1", "127.0.0.1"), ("100.64.0.9", "100.64.0.9")],
)
def test_serve_tells_the_store_the_address_it_serves_the_page_on(tmp_path, monkeypatch, host, shown):
    """`serve` sets the address before it listens; a start check that refuses stops it there, so nothing is served and the store can be read."""
    web = mod("web.app")
    seen = []
    real = web.create_app

    def building(store, **options):
        app = real(store, **options)
        app.state.start_checks = (*app.state.start_checks, lambda: ["stop before listening"])
        seen.append(store)
        return app

    monkeypatch.setattr(web, "create_app", building)
    path = tmp_path / "s"
    open_loaded(path).close()
    with pytest.raises(Invalid):
        web.serve(str(path), host=host, port=8791, announce=False)
    assert seen[0].addresses["here"] == f"http://{shown}:8791"
