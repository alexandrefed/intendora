"""Slice 12c, the service half: the Keep screen on the plain page, as files, and the doors it reads. Written by the tester; the builder never edits tests/.

Pins acceptance checks 31, 33 (the screen), 38, 70, 88, 90, 96, 117 and 126 only as far as files and doors can: the screen itself is
tests/browser/test_keep_browser_12c.py.

What the builder must implement (only these two files; index.html, page.js and page.css stay as they are):
    src/intendora/web/static/modules/keep_12c.js    a page module: mounts <div id="setup-line"> and <section id="keep" hidden> inside #modules, adds its
                                                    stylesheet with a <link>, reads GET /api/health, /api/day, /api/connections and
                                                    /api/setup/script, runs POST /api/ops/keep_session (a dry run first, then the Keep), save_draft and
                                                    open_session, with an idempotency_key in each write's body, and repaints through `intendora:refetch`
    src/intendora/web/static/modules/keep_12c.css   its own styles, among them the class that takes the grid's place; every button at least 44 px high and wide
Derived (the plan is silent): the module builds text with the DOM (no HTML from an answer, which is the person's or an AI's words), carries no style or
handler in markup, keeps nothing in storage, and holds NO question text: every question's words come from the served script, so a change of the script
(version 2.0 is on its way) cannot leave a stale sentence in the page.
"""

import re

import pytest
from support_2d import CLOCK_MON, ORIGIN
from support_5c import SCRIPT, QUESTION
from support_12b import ai_store
from support_keepv2 import entries, save_entries

from conftest import ROOT

STATIC = ROOT / "src" / "intendora" / "web" / "static"
MODULE = STATIC / "modules" / "keep_12c.js"
STYLE = STATIC / "modules" / "keep_12c.css"
WEB, AGENT = {"Origin": ORIGIN}, {"Intendora-Agent": "helper"}
SHELL_FILES = ("index.html", "page.js", "page.css")
OWN_WORDS = (
    "keep_12c",
    "setup-line",
    "Continue your setup",
    "Keep these answers",
    "Use these words",
    "Rehearsal store",
    "/api/setup/script",
    "keep_session",
)


@pytest.fixture
def store(tmp_path):
    s, _who = ai_store(tmp_path / "s", "Replay Helper")
    save_entries(s, entries("centre"), {}, _who)  # the first part's drafts; 1.4b is the page's and is not saved
    yield s
    s.close()


def source():
    assert MODULE.is_file(), f"{MODULE} does not exist yet"
    return MODULE.read_text(encoding="utf-8")


# ---------------------------------------------------------------- the module is loaded by the page
def test_the_page_modules_file_imports_the_keep_module(client, store):
    r = client(store, clock=CLOCK_MON).get("/page-modules.js")
    assert r.status_code == 200 and "text/javascript" in r.headers["content-type"], r.text
    assert '"/static/modules/keep_12c.js"' in r.text or "'/static/modules/keep_12c.js'" in r.text, r.text


def test_the_module_and_its_stylesheet_are_served_as_the_right_kinds_of_file(client, store):
    c = client(store, clock=CLOCK_MON)
    js, css = c.get("/static/modules/keep_12c.js"), c.get("/static/modules/keep_12c.css")
    assert js.status_code == 200 and "javascript" in js.headers["content-type"], (js.status_code, js.headers)
    assert css.status_code == 200 and "text/css" in css.headers["content-type"], (css.status_code, css.headers)
    assert (
        c.get("/static/modules/keep_12z.js").status_code == 404
    )  # must-refuse twin: a file that is not there is not served


def test_the_module_adds_its_stylesheet_with_a_link_and_names_what_it_reads_and_writes():
    js = source()
    assert "keep_12c.css" in js and re.search(r"""createElement\(\s*['"]link['"]""", js), (
        "the stylesheet is added with a <link>"
    )
    for name in (
        "/api/health",
        "/api/day",
        "/api/connections",
        "/api/setup/script",
        "keep_session",
        "save_draft",
        "open_session",
        "idempotency_key",
        "dry_run",
        "time_zone",
        "intendora:refetch",
        "setup-line",
        "use_suggestion",
        "version",
    ):
        assert name in js, name
    assert "Intl.DateTimeFormat().resolvedOptions().timeZone" in js, (
        "the time zone is the browser's own, as the plan writes it"
    )
    assert re.search(r"""['"]modules['"]""", js), "mounts inside #modules"
    assert re.search(r"""['"]keep['"]""", js), "mounts <section id=keep>"


def test_the_module_says_the_words_the_plan_quotes():
    js = source()
    for words in (
        "Continue your setup",
        "Keep these answers",
        "Use these words",
        "Keep this one",
        "Edit",
        "Suggested by ",
        "through ",
        "Kept.",
        "Rehearsal store: nothing here is kept for you.",
        "Tap a square to open it, then tap what you want to do.",
        "This stays a draft until it has ",
    ):
        assert words in js, words


def test_the_module_holds_no_question_text_of_the_script():
    """Derived: question texts come only from `read_session_script`. Every sentence of 20 characters or more the served script asks is absent."""
    js = source()
    texts = [q["text"] for q in QUESTION.values() if q.get("text") and len(q["text"]) >= 20]
    assert len(texts) > 40, "the script gives the test something to look for"
    typed = [t for t in texts if t in js]
    assert typed == [], f"question text typed into the page: {typed[:3]}"
    assert SCRIPT["version"], "the script is the packaged one"


def test_the_module_names_no_part_and_no_session_number():
    """Derived: the script groups its parts as it likes (1.5 had numbers, 2.0 has part ids): the page follows the header's data, never a typed id."""
    js = source()
    typed = re.findall(
        r"""['"](ring|start|block|routine|first-day|another-goal|morning-[123]|ring-check|next-goals)['"]""", js
    )
    assert typed == [], f"a part id typed into the page: {typed}"
    numbered = re.findall(r"""[=!]==?\s*['"]?[1-8]['"]?\s*[)&|;]""", js)
    assert numbered == [], f"a session number typed into the page: {numbered}"


# ---------------------------------------------------------------- derived: no inline code, no HTML from an answer, no stored answers
FORBIDDEN_IN_THE_MODULE = (
    (
        r"""\.innerHTML|\.outerHTML|insertAdjacentHTML|document\.write""",
        "HTML built from text (an answer is not trusted)",
    ),
    (r"""\beval\s*\(|new\s+Function\b""", "code built from text"),
    (r"""setAttribute\(\s*['"](style|on[a-z]+)['"]""", "an inline style or handler"),
    (r"""\.style\b|cssText""", "an inline style"),
    (r"""<\s*(script|style)\b|javascript:""", "inline code in a string"),
    (r"""\bon(click|change|input|submit)\s*=\s*['"]""", "a handler in markup"),
    (r"""localStorage|sessionStorage|indexedDB|document\.cookie""", "an answer kept anywhere but the store"),
)


@pytest.mark.parametrize("pattern,why", FORBIDDEN_IN_THE_MODULE, ids=[w for _p, w in FORBIDDEN_IN_THE_MODULE])
def test_the_module_has_none_of_the_forbidden_forms(pattern, why):
    js = source()
    assert re.search(r"textContent|createTextNode", js), (
        "the module writes text through the DOM: its own twin of the ban"
    )
    assert not re.search(pattern, js), why


def test_the_stylesheet_asks_for_buttons_of_at_least_44_px_and_has_the_class_that_takes_the_grids_place():
    assert STYLE.is_file(), f"{STYLE} does not exist yet"
    css = STYLE.read_text(encoding="utf-8")
    assert re.search(r"min-height\s*:\s*44px", css) and re.search(r"min-width\s*:\s*44px", css), css
    assert re.search(r"display\s*:\s*none", css), "a class that hides the grid while the setup line stands in its place"
    assert "@import" not in css and "url(http" not in css  # nothing fetched from elsewhere


# ---------------------------------------------------------------- the shell is unchanged and the page's own files do not know this module
def test_the_three_page_files_do_not_hold_the_module_s_words():
    for name in SHELL_FILES:
        text = (STATIC / name).read_text(encoding="utf-8")
        for words in OWN_WORDS:
            assert words not in text, f"{name} must not hold {words!r}: a page part has its own file"


def test_the_shell_is_still_free_of_inline_code_with_the_modules_container(client, store):
    html = client(store, clock=CLOCK_MON).get("/").text
    assert len(re.findall(r"""\bid\s*=\s*["']modules["']""", html)) == 1, html
    assert re.findall(r"<script\b[^>]*>(.*?)</script\s*>", html, flags=re.I | re.S) == ["", ""]
    assert not re.search(r"<style\b|<[^>]*\sstyle\s*=|<[^>]*\son[a-z]+\s*=", html, flags=re.I)
    assert 'id="setup-line"' not in html and 'id="keep"' not in html  # the module mounts them, never the shell


# ---------------------------------------------------------------- the doors the screen reads and writes (these hold today and must go on holding)
def test_the_day_header_names_the_session_waiting_for_keep(client, store):
    c = client(store, clock=CLOCK_MON, allowed_origins=[ORIGIN])
    setup = c.get("/api/day", headers=WEB).json()["header"]["setup"]
    assert setup["complete"] is False and setup["next_session"] == "centre", setup
    waiting = [w for w in setup["drafts_waiting"] if w["session"] == "centre"]
    assert waiting and waiting[0]["scope"] == "centre" and waiting[0]["count"] > 0, setup
    assert setup["label"], setup


def test_the_person_reads_the_script_with_its_drafts_and_placeholders(client, store):
    c = client(store, clock=CLOCK_MON, allowed_origins=[ORIGIN])
    out = c.get("/api/setup/script?session=centre&scope=centre", headers=WEB).json()
    assert out["ok"] is True and out["questions"] and out["drafts"], out.keys()
    assert out["placeholders"].get("date"), out["placeholders"]
    assert {d["question"] for d in out["drafts"]} >= {"1.1", "1.4a"}
    assert any(str(d["written_via"]).startswith("ai:") for d in out["drafts"]), (
        "the drafts say which AI they came through"
    )


def test_the_person_may_try_a_keep_as_a_dry_run_and_an_agent_may_not(client, store):
    c = client(store, clock=CLOCK_MON, allowed_origins=[ORIGIN])
    body = {
        "session": "centre",
        "scope": "centre",
        "lines": [],
        "time_zone": "Europe/London",
        "dry_run": True,
        "idempotency_key": "k-1",
    }
    ok = c.post("/api/ops/keep_session", json=body, headers=WEB)
    assert ok.status_code == 200 and ok.json()["result"]["kept"] is False, ok.text
    waits = ok.json()["result"]["waiting_in_app"]
    assert (
        [w["question"] for w in waits] == ["1.4b"]
        and waits[0]["kind"] == "check"
        and waits[0]["key"] == "centre|1.4b|0"
    ), waits
    refused = c.post("/api/ops/keep_session", json={**body, "idempotency_key": "k-2"}, headers=AGENT)
    assert refused.status_code >= 400 and refused.json()["ok"] is False, refused.text
    # nothing was written by either: the store has no Settings yet
    assert store.query("MATCH (s:Settings) RETURN count(s) AS n")[0]["n"] == 0


def test_the_connections_list_names_the_ais_the_screen_shows(client, store):
    c = client(store, clock=CLOCK_MON, allowed_origins=[ORIGIN])
    listed = c.get("/api/connections", headers=WEB).json()["connections"]
    assert [x["name"] for x in listed] == ["Replay Helper"], listed
    assert listed[0]["id"].startswith("c-")


def test_the_health_read_says_which_store_is_served(client, tmp_path):
    rehearsal, plain = ai_store(tmp_path / "store-rehearsal-a")[0], ai_store(tmp_path / "store")[0]
    c1, c2 = client(rehearsal, clock=CLOCK_MON), client(plain, clock=CLOCK_MON)
    assert c1.get("/api/health").json()["rehearsal"] is True
    assert c2.get("/api/health").json()["rehearsal"] is False  # must-refuse twin: a store named `store` is no rehearsal
    rehearsal.close()
    plain.close()
