"""A Goal can show a photo in place of its icon, chosen from the colour and icon picker. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_photo_in_square_page.py

Source: the lead's brief (30 Nov): "Use a photo" in the picker; the picture replaces the Goal's icon in its square(s), shown cropped square. The
server half is `POST /api/node/<id>/image` (body = image bytes, Content-Type image/jpeg or image/png; answer: the usual write result with
`result.image` the file name, `events[0]` an `edit_node` event) and `GET /api/image/<name>`; the day's node state carries `image` (name or null)
beside `icon`. The server refuses, and never strips, a JPEG with Exif/XMP/IPTC/comment or a PNG with text (rule a_photo_carries_no_hidden_data),
so the PAGE must re-encode: draw the file on a canvas, cropped square, about 512 px, send `toBlob('image/jpeg', ~0.85)`.

The DOM contract (chosen here, derived, kept minimal; the picker's own contract is in test_goal_colour_icon_picker.py):
  * The picker `[data-picker="colour-icon"]` holds one `button[data-action="use_photo"]`, at least 44 by 44 px, whose text is plain words
    (it contains "photo"), and one `input[type="file"]` (it may be hidden) whose `accept` names `image/jpeg` and `image/png`. Pressing the key
    opens the file chooser (the page may click the input, or use the input's label).
  * Choosing a file sends exactly ONE `POST /api/node/<node_id>/image` with `Content-Type: image/jpeg`, no write to `/api/ops/*`, and a body that
    is a JPEG with no APP1 (Exif, XMP), APP13 (IPTC) or COM segment, square, longest side at most 512 px, under 2 MB. The picture chosen may be a
    JPEG with Exif, or a PNG with a text chunk, and need not be square.
  * After the answer every square of that Goal (`[role="gridcell"][data-node="<id>"]`; a related Goal has two in the overview, never keyed by
    node id alone) paints the photo: an `img` whose `src`, or an element whose computed `background-image`, names `/api/image/<name>` (the name
    in the answer), and no longer paints the Goal's icon svg. It survives a reload (the day state carries `image`).
  * A node whose `image` names a file the server does not have (GET answers 404) keeps its icon and shows no broken image.
  * A refusal of the upload (any status) shows the server's own `error.message` inside the open dialog; nothing is repainted.
  * Cancel in the picker, and a file chooser the person dismisses, send nothing.
"""

import base64
import copy
import json
import re
import struct
import zlib

import pytest
from support_grid_pages import browser_only, chromium, dialogs, tap, wait_until
from support_look import day_of, look_grid, open_page, serve
from support_panel_and_notice_pages import Writes, open_panel_of, press_key
from support_polling import let_the_page_idle

from conftest import ROOT

pytestmark = browser_only

STATIC = ROOT / "src" / "intendora" / "web" / "static"
PICKER = '[role="dialog"] [data-picker="colour-icon"], [role="dialog"][data-picker="colour-icon"]'
OVER = '[data-view="overview"]'
VIEWS = [pytest.param("phone", id="390"), pytest.param("desktop", id="1280")]
GHOST = "g-guests-0123456789ab.jpg"  # a name the store's rules accept, whose file the server does not have
TOO_BIG = "This photo is too large. Choose one under 2 MB."
SIZE = """async ([w, h, kind]) => {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  const g = c.getContext('2d'); g.fillStyle = '#c33'; g.fillRect(0, 0, w, h); g.fillStyle = '#39c'; g.fillRect(w / 4, h / 4, w / 2, h / 2);
  const blob = await new Promise((ok) => c.toBlob(ok, kind));
  const bytes = new Uint8Array(await blob.arrayBuffer()); let s = ''; for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s);
}"""
PAINT = """(id) => [...document.querySelectorAll(`[role="gridcell"][data-node="${id}"]`)].map((el) => {
  const urls = [];
  for (const e of [el, ...el.querySelectorAll('*')]) {
    if (e.tagName === 'IMG') urls.push({url: e.getAttribute('src') || '', broken: e.complete && e.naturalWidth === 0, shown: e.complete && e.naturalWidth > 0});
    const bg = getComputedStyle(e).backgroundImage;
    if (bg && bg !== 'none') urls.push({url: bg, broken: false, shown: true});
  }
  return {cell: el.dataset.cell, urls, svgs: [...el.querySelectorAll('svg')].map((s) => [...s.querySelectorAll('path')].map((p) => p.getAttribute('d')))};
})"""


def icon_paths(name):
    text = (STATIC / "js" / "icons.js").read_text()
    for key, body in re.findall(r"'([a-z0-9-]+)':\s*'(.*?)',?\n", text):
        if key == name:
            return re.findall(r' d="([^"]+)"', body)
    raise AssertionError(f"no icon {name}")


NEUTRAL = icon_paths(
    "compass"
)  # a pillar with no icon of its own paints this; only the main goal paints the target (see test_goal_colour_icon_picker)


# ------------------------------------------------------------------------------------------------ the pictures a person might choose


def canvas_bytes(page, w, h, kind):
    return base64.b64decode(page.evaluate(SIZE, [w, h, kind]))


def jpeg_with_exif(page, w=800, h=400):
    """A real, decodable 800x400 JPEG with an Exif APP1 block (GPS-looking text) right after the start marker."""
    data = canvas_bytes(page, w, h, "image/jpeg")
    assert data[:2] == b"\xff\xd8"
    payload = b"Exif\x00\x00MM\x00*GPS 48.85N 2.35E secret"
    return data[:2] + b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload + data[2:]


def png_with_text(page, w=300, h=600):
    """A real PNG with a tEXt chunk (a place) after its header chunk."""
    data = canvas_bytes(page, w, h, "image/png")
    body = b"Location\x00Paris"
    chunk = struct.pack(">I", len(body)) + b"tEXt" + body + struct.pack(">I", zlib.crc32(b"tEXt" + body))
    return data[:33] + chunk + data[33:]


def jpeg_segments(data):
    """(marker list before the scan, (width, height)) of a JPEG; fails with what it is when it is not one."""
    assert data[:2] == b"\xff\xd8", f"not a JPEG: {data[:12]!r}"
    markers, size, i = [], None, 2
    while i + 4 <= len(data):
        assert data[i] == 0xFF, f"bad JPEG at {i}"
        marker = data[i + 1]
        markers.append(marker)
        if marker == 0xDA:
            break
        length = struct.unpack(">H", data[i + 2 : i + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2):
            height, width = struct.unpack(">HH", data[i + 5 : i + 9])
            size = (width, height)
        i += 2 + length
    return markers, size


# ------------------------------------------------------------------------------------------------ fixtures


def fixture_grid(image=None):
    data = copy.deepcopy(look_grid())
    if image:
        for node in data["nodes"]:
            if node["id"] == "g-guests":
                node["image"] = image
    return data


@pytest.fixture
def base_url(tmp_path_factory):
    with serve(tmp_path_factory.mktemp("photo"), fixture_grid()) as url:
        yield url


@pytest.fixture
def ghost_url(tmp_path_factory):
    with serve(tmp_path_factory.mktemp("ghost"), fixture_grid(GHOST)) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


@pytest.fixture
def opened(browser, base_url):
    contexts = []

    def open_(viewport, url=None):
        context, page = open_page(browser, url or base_url, viewport, "light")
        contexts.append(context)
        return page, viewport == "phone"

    yield open_
    for context in contexts:
        context.close()


class Uploads:
    """Every POST to /api/node/<id>/image the page makes (url, content-type, bytes) and every GET of /api/image/<name> with its status."""

    def __init__(self, page):
        self.posts, self.gets = [], []
        page.on("request", self._request)
        page.on("response", self._response)

    def _request(self, request):
        if request.method == "POST" and re.search(r"/api/node/[^/]+/image$", request.url.split("?")[0]):
            self.posts.append((request.url, request.headers.get("content-type"), request.post_data_buffer))

    def _response(self, response):
        if "/api/image/" in response.url and response.request.method == "GET":
            self.gets.append((response.url, response.status))


# ------------------------------------------------------------------------------------------------ helpers


def painted(page, node_id):
    return page.evaluate(PAINT, node_id)


def has_photo(square, name=None):
    return any("/api/image/" in u["url"] and (name is None or name in u["url"]) for u in square["urls"])


def shows_icon(square, paths=NEUTRAL):
    return paths in square["svgs"]


def goal_panel(page, node_id, phone):
    open_panel_of(page, f'{OVER} [data-node="{node_id}"]', phone)


def open_picker(page, node_id, phone):
    goal_panel(page, node_id, phone)
    press_key(page, "colour_icon", phone)
    assert wait_until(lambda: page.locator(PICKER).count() == 1 and page.locator(PICKER).first.is_visible()), (
        "no picker opened"
    )
    return page.locator(PICKER)


def use_photo_key(picker):
    key = picker.locator('button[data-action="use_photo"]')
    assert key.count() == 1, f"the picker has {key.count()} `Use a photo` keys"
    return key


def close_everything(page):
    for _ in range(4):
        if dialogs(page) == 0:
            return
        page.keyboard.press("Escape")
        wait_until(lambda: dialogs(page) == 0, 1.0)
    assert dialogs(page) == 0


def overview(page, phone):
    from support_edit_and_reason_pages import back_to_overview

    close_everything(page)
    back_to_overview(page, phone)


def choose(page, picker, phone, data, name, kind):
    """Press the key, give the chooser the file; return nothing (the caller waits for what it expects)."""
    with page.expect_file_chooser() as chooser:
        tap(page, use_photo_key(picker).first, phone)
    chooser.value.set_files({"name": name, "mimeType": kind, "buffer": data})


def squares_all_show_the_photo(page, node_id, name, seconds=5.0):
    def ok():
        squares = painted(page, node_id)
        return bool(squares) and all(has_photo(s, name) and not shows_icon(s) for s in squares)

    assert wait_until(ok, seconds), f"{node_id}'s squares do not all show the photo {name}: {painted(page, node_id)}"
    return painted(page, node_id)


# ------------------------------------------------------------------------------------------------ the key


@pytest.mark.parametrize("viewport", VIEWS)
def test_the_picker_offers_use_a_photo_with_a_jpeg_and_png_file_input(opened, viewport):
    page, phone = opened(viewport)
    picker = open_picker(page, "g-meals", phone)
    key = use_photo_key(picker)
    assert "photo" in key.first.inner_text().lower(), key.first.inner_text()
    box = key.first.bounding_box()
    assert box["width"] >= 44 and box["height"] >= 44, f"the key is {box['width']:.0f}x{box['height']:.0f}"
    files = picker.locator('input[type="file"]')
    assert files.count() == 1, f"{files.count()} file inputs"
    accept = (files.first.get_attribute("accept") or "").lower()
    assert "image/jpeg" in accept and "image/png" in accept, accept
    assert "gif" not in accept and "svg" not in accept, accept
    # must-allow beside it: the colours and icons are still offered
    assert picker.locator("button[data-colour]").count() == 9 and picker.locator("button[data-icon]").count() == 85


def test_a_goals_panel_still_has_no_photo_key_outside_the_picker(opened):
    """The key lives in the picker, not in the panel's rows (and a non-Goal's panel has neither)."""
    page, phone = opened("desktop")
    goal_panel(page, "g-meals", phone)
    assert page.locator('[role="dialog"] button[data-action="use_photo"]:visible').count() == 0
    close_everything(page)
    overview(page, phone)
    goal_panel(page, "q-knife", phone)
    assert page.locator('[role="dialog"] button[data-action="use_photo"]').count() == 0


# ------------------------------------------------------------------------------------------------ choosing a picture


@pytest.mark.parametrize("viewport", VIEWS)
@pytest.mark.parametrize("source", ["jpeg-with-exif", "png-with-text"])
def test_a_photo_is_sent_once_as_a_clean_square_jpeg_and_both_squares_show_it(opened, base_url, viewport, source):
    page, phone = opened(viewport)
    uploads, writes = Uploads(page), Writes(page)
    data = jpeg_with_exif(page) if source == "jpeg-with-exif" else png_with_text(page)
    mime = "image/jpeg" if source == "jpeg-with-exif" else "image/png"
    assert (b"Exif" in data) or (b"tEXt" in data), "the test's own picture carries no hidden data"
    picker = open_picker(page, "g-pantry", phone)
    before = painted(page, "g-pantry")
    assert before and all(shows_icon(s) and not has_photo(s) for s in before), "must-allow: the icon is shown before"
    with page.expect_response(lambda r: "/image" in r.url and r.request.method == "POST", timeout=8000) as info:
        choose(page, picker, phone, data, "holiday.jpg" if mime == "image/jpeg" else "holiday.png", mime)
    answer = info.value
    assert answer.status == 200, answer.text()
    name = answer.json()["result"]["image"]
    let_the_page_idle(page)

    assert len(uploads.posts) == 1, f"expected ONE upload, the page sent {len(uploads.posts)}"
    url, content_type, body = uploads.posts[0]
    assert re.search(r"/api/node/g-pantry/image$", url.split("?")[0]), url
    assert content_type == "image/jpeg", content_type
    assert writes.items == [], f"the page also wrote through the ops door: {[op for op, _ in writes.items]}"
    assert len(body) < 2_000_000
    markers, size = jpeg_segments(body)
    assert not {0xE1, 0xED, 0xFE} & set(markers), (
        f"the picture still carries a hidden block: {[hex(m) for m in markers]}"
    )
    assert b"Exif" not in body and b"GPS" not in body and b"tEXt" not in body and b"Paris" not in body
    assert size and size[0] == size[1], f"not square: {size}"
    assert 0 < size[0] <= 512, f"too large: {size}"

    squares_all_show_the_photo(page, "g-pantry", name)
    overview(page, phone)
    shown = squares_all_show_the_photo(page, "g-pantry", name)
    assert len(shown) == 2, f"g-pantry should have its two squares in the overview: {shown}"
    server = next(n for n in day_of(base_url)["nodes"] if n["node_id"] == "g-pantry")
    assert server["image"] == name, "the server did not keep it"

    # it survives a reload, and the picture really loads
    page.reload()
    assert wait_until(lambda: page.locator('[role="gridcell"]').count() >= 81, 15), "the page did not come back"
    shown = squares_all_show_the_photo(page, "g-pantry", name)
    assert wait_until(lambda: all(any(u["shown"] for u in s["urls"]) for s in painted(page, "g-pantry")), 5.0), (
        f"the photo does not load: {painted(page, 'g-pantry')}"
    )
    assert not any(u["broken"] for s in shown for u in s["urls"])
    # must-allow twin: another Goal, never given a photo, keeps its icon
    others = painted(page, "g-meals")
    assert others and all(shows_icon(s) and not has_photo(s) for s in others), "g-meals lost its icon"


# ------------------------------------------------------------------------------------------------ sending nothing


@pytest.mark.parametrize("viewport", VIEWS)
@pytest.mark.parametrize("how", ["cancel", "chooser-dismissed"])
def test_cancel_and_a_dismissed_chooser_send_nothing(opened, viewport, how):
    page, phone = opened(viewport)
    uploads, writes = Uploads(page), Writes(page)
    picker = open_picker(page, "g-meals", phone)
    before = painted(page, "g-meals")
    if how == "chooser-dismissed":
        with page.expect_file_chooser(timeout=4000):
            tap(page, use_photo_key(picker).first, phone)  # the person opens it, then walks away without choosing
    else:
        assert use_photo_key(picker).count() == 1, "must-allow: the key is there to be left alone"
    tap(page, picker.locator('button[data-action="cancel_colour_icon"]').first, phone)
    assert wait_until(lambda: page.locator(PICKER).count() == 0 or not page.locator(PICKER).first.is_visible()), (
        "the picker stayed open after Cancel"
    )
    let_the_page_idle(page)
    assert uploads.posts == [] and writes.items == [], (uploads.posts, writes.items)
    assert painted(page, "g-meals") == before


# ------------------------------------------------------------------------------------------------ a refusal


@pytest.mark.parametrize("viewport", VIEWS)
def test_a_refusal_is_shown_in_the_servers_words_and_nothing_is_repainted(opened, viewport):
    page, phone = opened(viewport)
    uploads = Uploads(page)
    refusal = {
        "ok": False,
        "error": {
            "code": "invalid",
            "rule": "a_photo_is_at_most_two_megabytes",
            "message": TOO_BIG,
            "field": "image",
            "fix": None,
            "nothing_written": True,
        },
    }
    page.route(
        "**/api/node/*/image",
        lambda route: route.fulfill(status=422, content_type="application/json", body=json.dumps(refusal)),
    )
    picker = open_picker(page, "g-pantry", phone)
    before = painted(page, "g-pantry")
    choose(page, picker, phone, jpeg_with_exif(page), "big.jpg", "image/jpeg")
    assert wait_until(lambda: TOO_BIG in page.locator('[role="dialog"]').first.inner_text(), 5.0), (
        "the server's words were not shown: " + page.locator('[role="dialog"]').first.inner_text()[:200]
    )
    let_the_page_idle(page)
    assert len(uploads.posts) == 1, f"expected ONE upload attempt, the page sent {len(uploads.posts)}"
    assert dialogs(page) >= 1, "the dialog closed on a refusal"
    assert painted(page, "g-pantry") == before
    assert not any(has_photo(s) for s in painted(page, "g-pantry"))


# ------------------------------------------------------------------------------------------------ must-allow: as today


@pytest.mark.parametrize("viewport", VIEWS)
def test_a_goal_without_an_image_keeps_its_icon_and_a_missing_file_falls_back_to_it(opened, ghost_url, viewport):
    page, _ = opened(viewport, ghost_url)
    node = next(n for n in day_of(ghost_url)["nodes"] if n["node_id"] == "g-guests")
    assert node["image"] == GHOST, "the fixture did not carry the image name"
    uploads = Uploads(page)
    page.reload()
    assert wait_until(lambda: page.locator('[role="gridcell"]').count() >= 81, 15)
    let_the_page_idle(page)
    squares = painted(page, "g-guests")
    assert squares, "g-guests is not on the page"
    for s in squares:
        assert shows_icon(s), f"the Goal whose photo file is missing lost its icon: {s}"
        assert not any(u["broken"] for u in s["urls"]), f"a broken image is shown: {s['urls']}"
        assert not has_photo(s) or all(u["shown"] for u in s["urls"] if "/api/image/" in u["url"]), s
    assert all(status == 404 for url, status in uploads.gets if GHOST in url), uploads.gets
    plain = painted(page, "g-meals")
    assert plain and all(shows_icon(s) and not has_photo(s) for s in plain), "a Goal with image null lost its icon"
