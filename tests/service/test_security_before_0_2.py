"""Two findings of the security review of 1 Dec (the security review) fixed before 0.2.0. Written by the lead;

(3) A path with a `.` or `..` segment, however it is spelled, is never one of the paths that answer with no session. (2b) An export and a
photo are written readable by their owner only (0600), from the moment the file exists, whatever the umask.
"""

import os
import stat

import pytest
from support_record_and_patch import open_loaded

from conftest import mod

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xd2\xcf \xff\xd9"


@pytest.mark.parametrize(
    "path",
    [
        "/static/icons/../app.html",
        "/static/icons/./x.png",
        "/static/icons/a/../../sw.js",
        "/static/icons/%2e%2e/app.html",
        "/static/icons/.%2E/app.html",
    ],
)
def test_a_dot_segment_is_never_sessionless(path):
    assert mod("web.phone_reach").is_sessionless("GET", path) is False  # must-match


def test_the_open_paths_stay_open():
    reach = mod("web.phone_reach")
    assert reach.is_sessionless("GET", "/static/icons/icon-192.png") and reach.is_sessionless("GET", "/sw.js")
    assert reach.is_sessionless("POST", "/signin") and not reach.is_sessionless("GET", "/static/page.js")


@pytest.fixture
def loose_umask():
    old = os.umask(0o022)
    yield
    os.umask(old)


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


@pytest.mark.usefixtures("loose_umask")
def test_an_export_is_written_0600(tmp_path):
    out = mod("ops.backup").write_export({"format": "x"}, tmp_path / "exports")
    assert mode(out["path"]) == 0o600  # must-match


@pytest.mark.usefixtures("loose_umask")
def test_a_photo_is_written_0600(tmp_path):
    store = open_loaded(tmp_path / "s")
    try:
        name = mod("ops.photo").set_node_image(store, "g-a", JPEG, "image/jpeg", actor="person", via="web")["result"][
            "image"
        ]
        assert mode(mod("ops.photo").images_dir(store) / name) == 0o600
    finally:
        store.close()
