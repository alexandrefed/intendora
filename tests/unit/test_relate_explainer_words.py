"""The Relate explainer shows Doug's own words and the app's own question: every title and reason on the page is the one in his grid file, and the page makes no outside request."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "scripts" / "readme_explainers" / "how-it-uses-relate.src.html"
PAGE = ROOT / "docs" / "how-it-uses-relate.html"


def text_of(html):
    """The visible words of a page: tags gone, entities read back, white space collapsed."""
    body = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S)
    plain = re.sub(r"<[^>]+>", " ", body).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    return re.sub(r"\s+", " ", plain)


def grid():
    doc = json.loads((ROOT / "demo" / "doug-grid.json").read_text(encoding="utf-8"))
    return {n["id"]: n for n in doc["nodes"]}, {(link["from"], link["to"]): link["reason"] for link in doc["links"]}


SHOWN_NODES = [
    "ship-my-estimate-checker",
    "live-and-taking-payments",
    "sane-hours",
    "checkout-works-on-the",
    "paste-the-stripe-checkout",
    "laptop-shut-at-7",
]
SHOWN_LINKS = [
    ("live-and-taking-payments", "ship-my-estimate-checker"),
    ("sane-hours", "ship-my-estimate-checker"),
    ("checkout-works-on-the", "live-and-taking-payments"),
    ("paste-the-stripe-checkout", "checkout-works-on-the"),
    ("laptop-shut-at-7", "sane-hours"),
]


def test_the_titles_and_reasons_are_dougs():
    nodes, reasons = grid()
    for page in (SOURCE, PAGE):
        words = text_of(page.read_text(encoding="utf-8"))
        for node_id in SHOWN_NODES:
            assert nodes[node_id]["title"] in words, (page.name, node_id)
        for link in SHOWN_LINKS:
            assert f"“{reasons[link]}”" in words, (page.name, link)


def test_the_question_is_the_apps_own():
    queries = (ROOT / "src" / "intendora" / "queries" / "__init__.py").read_text(encoding="utf-8")
    assert "MATCH (e:Event)-[:ON]->(x:Node) WHERE e.day = $day AND " in queries
    assert 'EFFECTIVE = "NOT EXISTS { MATCH (e)<-[:REVERSES]-(:Event) }"' in queries
    shown = text_of(PAGE.read_text(encoding="utf-8"))
    assert (
        "MATCH (e:Event)-[:ON]->(x:Node) WHERE e.day = $day AND NOT EXISTS { MATCH (e)<-[:REVERSES]-(:Event) }" in shown
    )


def test_the_page_is_one_self_contained_file():
    html = PAGE.read_text(encoding="utf-8")
    assert not re.findall(r"""(?:src|href)=["']https?://""", html)
    assert "fonts.googleapis" not in html and "fonts.gstatic" not in html
    assert set(re.findall(r"https?://[a-z0-9.-]+", html)) <= {"http://www.w3.org"}
