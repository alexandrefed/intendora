"""Node 17a: he installs Intendora on his phone's home screen. Written by the tester; the builder never edits tests/.

Pins the installable half of the page (the offline half, the service worker, is the next node and is NOT tested here).

What the builder must implement (names are pinned; everything else is the builder's):
    design/brand/icon.svg                          a copy of the public brand master icon (1024 by 1024 viewBox, no text, no image, no outside link);
                                                   the dark, mono and tab variants may sit beside it
    scripts/gen_icons.py                           `python scripts/gen_icons.py --out DIR` writes four PNGs into DIR from design/brand/icon.svg:
                                                       icon-192.png (192x192), icon-512.png (512x512),
                                                       icon-maskable-512.png (512x512, opaque, full bleed), apple-touch-icon.png (180x180, opaque)
                                                   with no `--out` it writes into src/intendora/web/static/icons. Same input, same bytes, every run.
                                                   Its module docstring names the renderer; the renderer is a pinned (`==`) dependency of the dev group
                                                   (resvg-py or cairosvg), so uv.lock holds it.
    src/intendora/web/static/icons/*.png           the four files above, committed, byte for byte what the script writes
    src/intendora/web/routes/<any>.py              a route module (name it pwa_17a) whose ROUTES hold GET /manifest.webmanifest, answering
                                                   application/manifest+json, no cookie, and which declares PHONE_ROUTES (holding
                                                   "/manifest.webmanifest" and "/static/icons", or a pattern under it) and PHONE_OPERATIONS (empty: it writes nothing)
    src/intendora/web/static/index.html            in the head: <link rel="manifest" href="/manifest.webmanifest" crossorigin="use-credentials">,
                                                   <meta name="theme-color" content="<the manifest's theme_color>">,
                                                   <link rel="apple-touch-icon" href="/static/icons/apple-touch-icon.png">
Derived (the plan is silent): theme_color and background_color are colours of design/tokens.json, not typed hex; the maskable icon is its own
file with purpose exactly "maskable" (not "any maskable"); PNGs are 8-bit RGB or RGBA with no text or time chunks (nothing about the machine
that drew them); the manifest answers the same for every store label, so it carries nothing about the person's grid.
"""

import functools
import importlib
import json
import pkgutil
import re
import struct
import subprocess
import sys
import zlib
from html.parser import HTMLParser

import pytest
from support_record_and_patch import CLOCK_MON

from conftest import ROOT

STATIC = ROOT / "src" / "intendora" / "web" / "static"
ICONS = STATIC / "icons"
BRAND = ROOT / "design" / "brand"
GEN = ROOT / "scripts" / "gen_icons.py"
PNG_FILES = {
    "icon-192.png": (192, 192),
    "icon-512.png": (512, 512),
    "icon-maskable-512.png": (512, 512),
    "apple-touch-icon.png": (180, 180),
}
OPAQUE = ("icon-maskable-512.png", "apple-touch-icon.png")
FORBIDDEN = ("mu" + "tora", "user" + "-one", "sur" + "sora")
TEXT_CHUNKS = {b"tEXt", b"iTXt", b"zTXt", b"eXIf", b"tIME"}
PRIVATE_LABEL = "Quiet Private Chart"


# ---------------------------------------------------------------- helpers
def png_chunks(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    pos, chunks = 8, []
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        kind = data[pos + 4 : pos + 8]
        chunks.append((kind, data[pos + 8 : pos + 8 + length]))
        pos += 12 + length
    return chunks


def png_size(data):
    chunks = png_chunks(data)
    assert chunks[0][0] == b"IHDR", "the first chunk is not IHDR"
    width, height, depth, colour = struct.unpack(">IIBB", chunks[0][1][:10])
    return width, height, depth, colour


@functools.cache
def decode(data):
    """(width, height, rows of pixel tuples) of an 8-bit RGB or RGBA PNG, using the standard library only."""
    width, height, depth, colour = png_size(data)
    assert depth == 8 and colour in (2, 6), f"8-bit RGB or RGBA expected, got depth {depth} colour type {colour}"
    bpp = 3 if colour == 2 else 4
    raw = zlib.decompress(b"".join(body for kind, body in png_chunks(data) if kind == b"IDAT"))
    stride = width * bpp
    assert len(raw) == height * (stride + 1), "the pixel data has the wrong length"
    rows, prev = [], bytearray(stride)
    for y in range(height):
        start = y * (stride + 1)
        kind, line = raw[start], bytearray(raw[start + 1 : start + 1 + stride])
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if kind == 1:
                line[i] = (line[i] + a) & 255
            elif kind == 2:
                line[i] = (line[i] + b) & 255
            elif kind == 3:
                line[i] = (line[i] + ((a + b) >> 1)) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append([tuple(line[x * bpp : (x + 1) * bpp]) for x in range(width)])
        prev = line
    return width, height, rows


def alphas(pixels):
    return {p[3] for p in pixels if len(p) == 4}


class Head(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        if tag in ("link", "meta"):
            self.tags.append((tag, dict(attrs)))


def head_of(html):
    parser = Head()
    parser.feed(html)
    return parser.tags


def links(tags, rel):
    return [a for t, a in tags if t == "link" and a.get("rel", "").lower().split() == rel.split()]


def theme_colours(tags):
    return [a.get("content") for t, a in tags if t == "meta" and a.get("name") == "theme-color"]


def token_colours():
    return {v.upper() for v in json.loads((ROOT / "design" / "tokens.json").read_text())["colors"].values()}


def route_modules():
    package = importlib.import_module("intendora.web.routes")
    for info in pkgutil.iter_modules(package.__path__):
        if not info.name.startswith("_"):
            yield importlib.import_module(f"intendora.web.routes.{info.name}")


def manifest_module():
    for module in route_modules():
        if any(getattr(r, "path", None) == "/manifest.webmanifest" for r in getattr(module, "ROUTES", [])):
            return module
    return None


@pytest.fixture
def store(tmp_path):
    from support_record_and_patch import open_loaded

    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def web(client, store):
    return client(store, clock=CLOCK_MON, label=PRIVATE_LABEL)


@pytest.fixture
def manifest(web):
    r = web.get("/manifest.webmanifest")
    assert r.status_code == 200, (r.status_code, r.text[:300])
    return json.loads(r.text)


# ---------------------------------------------------------------- the manifest
def test_the_manifest_is_served_as_a_manifest_with_no_cookie(web):
    r = web.get("/manifest.webmanifest")
    assert r.status_code == 200, (r.status_code, r.text[:300])
    assert r.headers["content-type"].split(";")[0].strip() == "application/manifest+json", r.headers
    assert "set-cookie" not in r.headers, "the manifest is sessionless: it sets nothing"
    assert isinstance(json.loads(r.text), dict)


def test_the_manifest_is_read_only_and_a_file_that_is_not_there_is_not_served(web):
    assert web.get("/manifest.webmanifest").status_code == 200  # must-allow twin of the refusals below
    assert web.post("/manifest.webmanifest", headers={"Origin": "http://testserver"}).status_code in (403, 405)
    assert web.get("/manifest.json").status_code == 404
    assert web.get("/static/icons/not-there.png").status_code == 404


def test_the_manifest_names_the_app_and_opens_the_whole_page_standalone(manifest):
    assert manifest["name"] == "Intendora"
    assert 0 < len(manifest["short_name"]) <= 12, manifest["short_name"]
    assert manifest["start_url"] == "/" and manifest["scope"] == "/"
    assert manifest["display"] == "standalone"


def test_the_manifest_colours_come_from_the_tokens_not_from_typed_hex(manifest):
    allowed = token_colours()
    assert allowed, "design/tokens.json holds no colours"
    for key in ("theme_color", "background_color"):
        value = manifest[key]
        assert re.fullmatch(r"#[0-9A-Fa-f]{6}", value), (key, value)
        assert value.upper() in allowed, f"{key} {value} is not a colour of design/tokens.json"


def test_the_manifest_lists_192_512_and_a_maskable_icon_that_are_real_pngs_of_those_sizes(web, manifest):
    icons = manifest["icons"]
    declared = {i["sizes"] for i in icons if i.get("purpose", "any") == "any"}
    assert {"192x192", "512x512"} <= declared, icons
    maskable = [i for i in icons if i.get("purpose") == "maskable"]
    assert maskable, f"one icon must have the purpose exactly 'maskable': {icons}"
    for icon in icons:
        if (
            icon.get("purpose") == "monochrome"
        ):  # Story 12.1 names icon-mono.svg: the monochrome icon may be an SVG; the install sizes stay real PNGs
            assert icon["type"] == "image/svg+xml" and icon["src"].startswith("/static/icons/"), icon
            r = web.get(icon["src"])
            assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml"), (icon, r.status_code)
            continue
        assert icon["type"] == "image/png" and icon["src"].startswith("/static/icons/"), icon
        r = web.get(icon["src"])
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/png"), (icon, r.status_code)
        width, height, depth, _ = png_size(r.content)
        assert f"{width}x{height}" == icon["sizes"], (icon, width, height)


def test_the_manifest_and_the_icons_carry_nothing_about_the_person_or_the_machine(web, manifest, tmp_path):
    text = web.get("/manifest.webmanifest").text
    for private in (PRIVATE_LABEL, str(tmp_path), "/Users", "@"):
        assert private not in text, f"the manifest holds {private!r}"
    assert manifest["name"] == "Intendora", "the name does not follow the store's label"
    for icon in manifest["icons"]:
        data = web.get(icon["src"]).content
        if icon.get("type") != "image/svg+xml":  # an SVG has no PNG chunks; its bytes are still checked below
            assert not TEXT_CHUNKS & {kind for kind, _ in png_chunks(data)}, f"{icon['src']} holds a text or time chunk"
        assert PRIVATE_LABEL.encode() not in data and str(tmp_path).encode() not in data
    for word in FORBIDDEN:
        assert word not in text.lower()


def test_the_manifest_is_the_same_whatever_the_store_is_called(client, store):
    first = client(store, clock=CLOCK_MON, label="One").get("/manifest.webmanifest").text
    second = client(store, clock=CLOCK_MON, label="Two").get("/manifest.webmanifest").text
    assert first == second and json.loads(first)["name"] == "Intendora"


def test_a_host_the_service_does_not_serve_does_not_get_the_manifest(web):
    assert web.get("/manifest.webmanifest").status_code == 200  # must-allow twin
    assert web.get("/manifest.webmanifest", headers={"Host": "elsewhere.example"}).status_code == 421


# ---------------------------------------------------------------- the page links them
def test_the_page_links_the_manifest_with_credentials_and_the_theme_colour(web, manifest):
    r = web.get("/")
    assert r.status_code == 200, r.status_code
    tags = head_of(r.text)
    found = links(tags, "manifest")
    assert len(found) == 1, tags
    assert found[0]["href"] == "/manifest.webmanifest"
    assert found[0].get("crossorigin") == "use-credentials", "a phone fetches the manifest with its cookie"
    assert manifest["theme_color"] in theme_colours(tags), (manifest["theme_color"], theme_colours(tags))


def test_the_page_links_a_180_apple_touch_icon_that_is_a_real_opaque_png(web):
    tags = head_of(web.get("/").text)
    found = links(tags, "apple-touch-icon")
    assert found, "no apple-touch-icon link"
    r = web.get(found[0]["href"])
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/png"), (found[0], r.status_code)
    width, height, rows = decode(r.content)
    assert (width, height) == (180, 180)
    assert alphas([p for row in rows for p in row]) <= {255}, "iOS paints a transparent corner black"


def test_the_app_page_links_them_too_when_there_is_one(web):
    r = web.get("/app")
    if r.status_code == 404:
        pytest.skip("there is no /app page yet: the only page is /, covered above")
    tags = head_of(r.text)
    assert links(tags, "manifest") and links(tags, "apple-touch-icon"), tags
    assert links(tags, "manifest")[0].get("crossorigin") == "use-credentials"


def test_the_shell_file_holds_the_same_links():
    tags = head_of((STATIC / "app.html").read_text(encoding="utf-8"))
    assert links(tags, "manifest") and links(tags, "apple-touch-icon") and theme_colours(tags), tags


# ---------------------------------------------------------------- the icons as files
def test_the_four_icons_are_committed_at_their_sizes_and_are_pictures_not_blanks():
    for name, size in PNG_FILES.items():
        path = ICONS / name
        assert path.is_file(), f"{path} does not exist yet"
        width, height, rows = decode(path.read_bytes())
        assert (width, height) == size, (name, width, height)
        pixels = [p for row in rows for p in row]
        assert len(set(pixels)) > 20, f"{name} is a flat colour"
        assert rows[height // 2][width // 2] != rows[0][0], f"{name} has nothing in the middle"
        if name in OPAQUE:
            assert alphas(pixels) <= {255}, f"{name} must be opaque"


def test_the_brand_master_is_a_public_standalone_svg():
    svg = BRAND / "icon.svg"
    assert svg.is_file(), f"{svg} does not exist yet"
    text = svg.read_text(encoding="utf-8")
    assert text.lstrip().startswith(("<svg", "<?xml")) and 'viewBox="0 0 1024 1024"' in text
    assert "<text" not in text and "<image" not in text
    assert not re.search(r"""(?:href|src)\s*=\s*["'](?:https?:)?//""", text), "an outside reference"
    assert not [w for w in FORBIDDEN if w in text.lower()]


def test_the_icons_are_what_the_script_draws_from_the_master_byte_for_byte(tmp_path):
    assert GEN.is_file(), f"{GEN} does not exist yet"
    doc = GEN.read_text(encoding="utf-8")
    renderer = re.search(r"resvg[-_]py|cairosvg", doc)
    assert renderer, "the script's text must name its renderer (resvg-py or cairosvg)"
    pyproject = (ROOT / "pyproject.toml").read_text()
    dev = re.search(r"^dev\s*=\s*\[(.*?)\]", pyproject, re.S | re.M).group(1)
    pin = re.search(r"""["'](resvg-py|cairosvg)==\d[^"']*["']""", dev)
    assert pin, f"the dev group must pin the renderer with ==: {dev}"
    assert pin.group(1) in (ROOT / "uv.lock").read_text(), "uv.lock does not hold the renderer"
    module = "resvg_py" if pin.group(1) == "resvg-py" else "cairosvg"
    pytest.importorskip(module, reason=f"the pinned renderer {pin.group(1)} is not installed in this environment")
    out_a, out_b = tmp_path / "a", tmp_path / "b"
    for out in (out_a, out_b):
        done = subprocess.run(
            [sys.executable, str(GEN), "--out", str(out)], cwd=tmp_path, capture_output=True, text=True, timeout=120
        )
        assert done.returncode == 0, (done.returncode, done.stdout[-500:], done.stderr[-800:])
    assert sorted(p.name for p in out_a.iterdir()) == sorted(PNG_FILES), sorted(p.name for p in out_a.iterdir())
    for name in PNG_FILES:
        assert (out_a / name).read_bytes() == (out_b / name).read_bytes(), f"{name} differs between two runs"
        assert (out_a / name).read_bytes() == (ICONS / name).read_bytes(), f"{name} is not what the script draws"


# ---------------------------------------------------------------- the phone contract
def test_the_manifest_module_declares_what_a_phone_may_reach():
    module = manifest_module()
    assert module is not None, "no module of intendora.web.routes has a ROUTES entry for /manifest.webmanifest"
    routes = tuple(getattr(module, "PHONE_ROUTES", ()))
    assert "/manifest.webmanifest" in routes, routes
    assert any(r == "/static/icons" or r.startswith("/static/icons/") for r in routes), routes
    assert all(isinstance(r, str) and r.startswith("/") for r in routes), routes
    assert hasattr(module, "PHONE_OPERATIONS"), "every route module declares PHONE_OPERATIONS, even an empty one"
    assert not set(module.PHONE_OPERATIONS), "this module writes nothing, so no operation is open to a phone"
    assert not set(getattr(module, "OPERATIONS", {})), "this module adds no operation"
