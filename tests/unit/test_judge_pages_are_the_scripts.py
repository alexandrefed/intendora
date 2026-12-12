"""The two standalone judge pages (docs/setup-replay.html, docs/graph-underneath.html) are what the build script writes now, say what the packaged script says, and ask for nothing outside the file."""

import importlib.util
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
PAGES = [ROOT / "docs" / "setup-replay.html", ROOT / "docs" / "graph-underneath.html"]


def build_module():
    spec = importlib.util.spec_from_file_location("build_judge_pages", ROOT / "scripts" / "build_judge_pages.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_pages_are_what_the_build_writes_now():
    pages = build_module().build()
    assert PAGES[0].read_text(encoding="utf-8") == pages["replay"], (
        "docs/setup-replay.html is stale: run uv run python scripts/build_judge_pages.py"
    )
    assert PAGES[1].read_text(encoding="utf-8") == pages["graph"], (
        "docs/graph-underneath.html is stale: run uv run python scripts/build_judge_pages.py"
    )


def test_every_question_on_the_replay_is_a_question_of_the_script():
    text = PAGES[0].read_text(encoding="utf-8")
    start = text.index("const DATA = ") + len("const DATA = ")
    data, _ = json.JSONDecoder().raw_decode(text[start:])
    doc = json.loads((ROOT / "src" / "intendora" / "content" / "sessions.json").read_text(encoding="utf-8"))
    wordings = [
        q.get("text")
        for part in doc["sessions"]
        for q in part["questions"] + [x for b in (part.get("branches") or []) for x in b["questions"]]
    ]
    wordings = [w for w in wordings if w]
    pattern = [re.compile("^" + re.sub(r"\\\[[^\]]*\\\]", ".+", re.escape(w)) + "$") for w in wordings]
    asked = [s["ai"] for s in data["steps"] if s["ai"]]
    assert len(asked) >= 9
    for line in asked:
        assert any(p.match(line) or p.match(line.split(": ", 1)[-1]) for p in pattern), (
            f"not a question of the script: {line}"
        )


def test_the_pages_make_no_outside_request_and_name_no_one():
    for page in PAGES:
        text = page.read_text(encoding="utf-8")
        assert not re.search(r"""(?:src|href|action)\s*=\s*["']https?:""", text), page.name
        assert not re.search(r"""url\(\s*["']?https?:""", text), page.name
        assert not re.search(r"@import|fetch\(|XMLHttpRequest|<script[^>]+src=|<link[^>]+href=", text), page.name


def test_the_readme_links_both_pages():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for page in PAGES:
        assert f"(docs/{page.name})" in readme
