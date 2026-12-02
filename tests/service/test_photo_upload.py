"""A photo can replace a square's icon (night plan I, server half). Written by the lead.

The page re-encodes the picture on a canvas (which drops its hidden data: place, camera, time) and sends the bytes; the server keeps only a plain
JPEG or PNG under 2 MB with no metadata block, in a folder beside the store, names it by the node and its content, and records the name on the
node as `image` in an ordinary edit event (so History shows it and Reverse undoes it). The person's own app only: same origin, never an AI.
No image bytes reach the export or the AI's read: only the name.
"""

import json

import pytest
from support_record_and_patch import CLOCK_MON, ORIGIN, day_body, good, new_key, nodes_of, open_loaded, post

# the smallest well-formed files: start, a JFIF header (or PNG's header chunk), end
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xd2\xcf \xff\xd9"
EXIF_JPEG = b"\xff\xd8\xff\xe1\x00\x16Exif\x00\x00MM\x00*\x00\x00\x00\x08\x00\x00\x00\x00\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xd2\xcf \xff\xd9"
PNG = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)
TEXT_PNG = PNG[:33] + b"\x00\x00\x00\x07tEXtGPS:1,2\x00\x00\x00\x00" + PNG[33:]


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def upload(page, node_id, data, kind="image/jpeg", origin=ORIGIN, **headers):
    sent = {"Content-Type": kind, **({"Origin": origin} if origin else {}), **headers}
    return page.post(f"/api/node/{node_id}/image", content=data, headers=sent)


def test_a_photo_is_kept_and_named_on_the_node_and_served_back(page, store):
    r = upload(page, "g-a", JPEG)
    assert r.status_code == 200, r.text  # must-match
    name = r.json()["result"]["image"]
    assert name.startswith("g-a-") and name.endswith(".jpg")
    assert nodes_of(day_body(store))["g-a"]["image"] == name
    served = page.get(f"/api/image/{name}")
    assert served.status_code == 200 and served.content == JPEG and served.headers["content-type"] == "image/jpeg"


def test_a_png_is_kept_too(page):
    r = upload(page, "g-a", PNG, kind="image/png")
    assert r.status_code == 200, r.text and r.json()["result"]["image"].endswith(".png")


@pytest.mark.parametrize(
    ("data", "kind"),
    [
        (EXIF_JPEG, "image/jpeg"),
        (TEXT_PNG, "image/png"),
        (b"<svg onload=alert(1)>", "image/svg+xml"),
        (b"GIF89a....", "image/gif"),
        (JPEG[:-2], "image/jpeg"),
    ],
    ids=["jpeg-with-exif", "png-with-text", "svg", "gif", "jpeg-cut-short"],
)
def test_anything_but_a_plain_jpeg_or_png_is_refused_and_nothing_is_kept(page, store, data, kind):
    r = upload(page, "g-a", data, kind=kind)
    assert r.status_code in (400, 415, 422), (r.status_code, r.text)
    assert nodes_of(day_body(store))["g-a"].get("image") is None


def test_a_photo_over_two_megabytes_is_refused(page):
    big = JPEG[:-2] + b"\x00" * 2_100_000 + b"\xff\xd9"
    assert upload(page, "g-a", big).status_code in (400, 413, 422)


def test_a_photo_from_another_site_is_refused(page, store):
    assert upload(page, "g-a", JPEG, origin="https://evil.example.org").status_code == 403
    assert nodes_of(day_body(store))["g-a"].get("image") is None


def test_an_ai_cannot_set_a_photo(page, store):
    r = upload(page, "g-a", JPEG, origin=None, **{"intendora-agent": "walker"})
    assert r.status_code in (401, 403), (r.status_code, r.text)
    assert nodes_of(day_body(store))["g-a"].get("image") is None


def test_an_unknown_square_or_a_bad_name_is_refused(page):
    assert upload(page, "g-nope", JPEG).status_code == 404
    assert page.get("/api/image/../../etc/passwd").status_code in (400, 404)
    assert page.get("/api/image/g-a-000000000000.jpg").status_code == 404


def test_the_change_is_an_edit_that_reverse_undoes(page, store):
    first = upload(page, "g-a", JPEG).json()
    event_id = first["events"][0]["id"]
    good(post(page, "reverse_event", {"event_id": event_id, "idempotency_key": new_key()}))
    assert nodes_of(day_body(store))["g-a"].get("image") is None


def test_the_export_carries_the_name_and_never_the_bytes(page):
    upload(page, "g-a", JPEG)
    exported = page.get("/api/export")
    if exported.status_code == 404:
        pytest.skip("no export route here")
    text = exported.text
    assert "g-a-" in text and "JFIF" not in text and "/9j/" not in text  # the name, never the picture (raw or base64)
    json.loads(text) if exported.headers.get("content-type", "").startswith("application/json") else None
