"""Fix slice fix-ai-1: the world the connector tests of this slice share. Written by the tester; the builder never edits tests/.

`make(...)` gives a store, one or more private-token connections and the real app serving `/mcp` on a free port. It holds no assertion.
"""

from dataclasses import dataclass

import pytest
from support_connector_serve import connect, live_app
from support_setup_drafts_and_tools import blank_store, loaded_store


@dataclass
class World:
    store: object
    live: object
    token: str
    connection_id: str

    def another(self, name):
        """A second private-token connection on the same store: `(token, connection id)`."""
        return connect(self.store, name=name)


@pytest.fixture
def world(tmp_path):
    made = []

    def make(blank=False):
        path = tmp_path / f"store-{len(made)}"
        store = blank_store(path) if blank else loaded_store(path)
        token, connection_id = connect(store, name="Walker")
        live = live_app(store)
        made.append((live, store))
        return World(store, live, token, connection_id)

    yield make
    for live, store in reversed(made):
        live.stop()
        store.close()
