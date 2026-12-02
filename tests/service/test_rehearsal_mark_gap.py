"""Gap of the shell swap, service half: the shell says when the rehearsal store is the one served.
Written by the tester; the builder never edits tests/.

The old plain page read `/api/health` and wrote `Rehearsal store: nothing here is kept for you.` at its top (condition 2 of the
rehearsal's safety: the person must know nothing in it is kept). The shell paints with no data call at load, so the server says it
in the page itself, the way it says `intendora-demo`: `<meta name="intendora-rehearsal" content="1">` in `GET /app`, present exactly
when `/api/health` says `rehearsal` is true (a store whose folder name starts with `store-rehearsal`), and nowhere else.
The rule lives once, on the server; the page only reads the meta.
"""

import re

import pytest
from starlette.testclient import TestClient
from support_record_and_patch import CLOCK_MON, LOADED_AT

from conftest import mod

META = re.compile(r'<meta\s+name="intendora-rehearsal"\s+content="1"\s*/?>')
ANY_META = re.compile(r"intendora-rehearsal")


def client_for(tmp_path, grid, folder, **app):
    store = mod("store").open_store(str(tmp_path / folder))
    mod("loader").load_grid(store, grid, now=LOADED_AT)
    return store, TestClient(mod("web.app").create_app(store, clock=CLOCK_MON, **app), base_url="http://localhost")


@pytest.mark.parametrize(
    "folder,rehearsal",
    [("store-rehearsal", True), ("store-rehearsal-2", True), ("store", False), ("my-store-rehearsal", False)],
)
def test_the_shell_carries_the_rehearsal_meta_exactly_when_the_health_read_says_rehearsal(
    tmp_path, demo, folder, rehearsal
):
    store, client = client_for(tmp_path, demo, folder)
    try:
        with client:
            page = client.get("/app")
            assert page.status_code == 200
            health = client.get("/api/health").json()
            assert health["rehearsal"] is rehearsal  # the premise of the pair: the two answers are about the same store
            found = META.findall(page.text)
            assert len(found) == (1 if rehearsal else 0), (folder, len(found), ANY_META.findall(page.text))
            if not rehearsal:
                assert not ANY_META.search(page.text), "a store that is not the rehearsal one carries the meta"
    finally:
        store.close()


def test_the_meta_sits_in_the_head_and_the_page_still_has_its_two_script_tags(tmp_path, demo):
    store, client = client_for(tmp_path, demo, "store-rehearsal")
    try:
        with client:
            text = client.get("/app").text
            head = text.split("</head>")[0]
            assert META.search(head), "the rehearsal meta is not in the head"
            assert text.count("<script") == 2
    finally:
        store.close()


def test_the_rehearsal_meta_and_the_demo_meta_are_independent(tmp_path, demo):
    store, client = client_for(tmp_path, demo, "store", demo=True)
    try:
        with client:
            text = client.get("/app").text
            assert 'name="intendora-demo"' in text and not ANY_META.search(text)  # must-refuse: demo is not rehearsal
    finally:
        store.close()


def test_the_health_flag_and_the_shell_meta_both_come_from_the_one_rule_is_rehearsal(tmp_path, demo):
    """The rule lives once, as `is_rehearsal(store)` in the health route's module; the health read and the shell's meta agree with it."""
    from intendora.web.routes.health import is_rehearsal

    for folder, expected in (("store-rehearsal", True), ("store", False)):
        sub = tmp_path / folder
        sub.mkdir()
        store, client = client_for(sub, demo, folder)
        try:
            with client:
                rule = is_rehearsal(store)
                assert rule is expected, (folder, rule)
                assert client.get("/api/health").json()["rehearsal"] is rule
                assert bool(META.search(client.get("/app").text)) is rule
        finally:
            store.close()
