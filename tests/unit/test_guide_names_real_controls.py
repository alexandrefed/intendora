"""R16: the guide and the script name only controls the page has.

A person is sent by the AI to a key by its name. A key the page no longer draws sends them nowhere (round 2, Rhea: "The first day" / `Do this now`).
Two checks: a control the guide names as a place to press exists in the page's own files, and a control the page lost is named nowhere in the content.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "src" / "intendora"
CONTENT = [ROOT / "content" / "guide.md", ROOT / "content" / "sessions.json", ROOT / "content" / "connector.md"]
PAGE = [p for p in (ROOT / "web" / "static").rglob("*") if p.suffix in {".js", ".html"}]
# Keys the guide sends a person to, by name, and where the page draws each one.
NAMED_AND_DRAWN = ["Setup questions", "Break this pillar down", "Keep", "Make this the main goal", "Not yet known"]
DRAWN_AS = {}
# Keys the page no longer has: the part list's start key, the old Keep label.
GONE = ["Do this now", "Keep these answers"]


def test_every_control_the_guide_names_is_on_the_page():
    page = "\n".join(p.read_text() for p in PAGE)
    named = "\n".join(p.read_text() for p in CONTENT if p.exists())
    missing = [c for c in NAMED_AND_DRAWN if f"`{c}`" in named and f'"{DRAWN_AS.get(c, c)}"' not in page]
    assert not missing, f"the guide names keys the page does not draw: {missing}"


def test_no_control_the_page_lost_is_named_in_the_content():
    named = {p.name: p.read_text() for p in CONTENT if p.exists()}
    found = [(c, name) for c in GONE for name, text in named.items() if c in text]
    assert not found, f"content still names a key that is gone: {found}"
