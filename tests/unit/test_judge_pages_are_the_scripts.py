"""The standalone judge page (docs/graph-underneath.html) is what the build script writes now and asks for nothing outside the file."""

import importlib.util
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
PAGES = [ROOT / "docs" / "graph-underneath.html"]


def build_module():
    spec = importlib.util.spec_from_file_location("build_judge_pages", ROOT / "scripts" / "build_judge_pages.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_page_is_what_the_build_writes_now():
    pages = build_module().build()
    assert PAGES[0].read_text(encoding="utf-8") == pages["graph"], (
        "docs/graph-underneath.html is stale: run uv run python scripts/build_judge_pages.py"
    )


def test_the_page_makes_no_outside_request():
    for page in PAGES:
        text = page.read_text(encoding="utf-8")
        assert not re.search(r"""(?:src|href|action)\s*=\s*["']https?:""", text), page.name
        assert not re.search(r"""url\(\s*["']?https?:""", text), page.name
        assert not re.search(r"@import|fetch\(|XMLHttpRequest|<script[^>]+src=|<link[^>]+href=", text), page.name


def test_the_readme_links_the_page():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for page in PAGES:
        assert f"(docs/{page.name})" in readme
