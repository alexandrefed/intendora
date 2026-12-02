"""The AI connected through the connector gets, with each part of the setup, only the method-guide sections for that part. Written by the tester; the builder never edits tests/.

The contract (the lead's, pinned here):
    1. Every part of `sessions-v2.json` that belongs to the first sitting or to a review carries `method: [<heading slug>, ...]`, never a section number.
    2. Every slug names a heading of the guide; an unknown one fails (it is never served as an empty field).
    3. `read_session_script`, called through the connector, returns a top-level `method` for the open part: a list of `{"section": <slug>, "text": <text>}`
       in the order the part names them, each `text` byte for byte the guide's own section (the words live once).
    4. The field stays under 1,500 words per part.   5. `read_method_guide` still returns the whole guide.
    6. `how_to_run` tells the AI where to read a part's method.  7. `method` goes through the connector's one privacy filter like the rest.
    Since the one-step change (tests/service/test_one_step_connector.py) the connector's `read_session_script` no longer pushes `method`: points 3, 4 and 7 are
    read through `read_method_guide` with `session` (the part's id), and 6 says to call it.

Rules these tests fix (derived, because the brief does not spell them out; the builder may not bend them):
    * A heading's slug is its text without the number, cut at the first `:` or `,`, lower-cased, runs of other characters turned into one `-`:
      `## 3. Setting a goal` is `setting-a-goal`; `## 6. Breaking a goal down: milestones and first steps` is `breaking-a-goal-down`;
      `## 4. Looking back and ahead, once the goal has been lived with` is `looking-back-and-ahead`.
    * A section's text is its heading line and every line after it up to (not including) the next `## ` heading, with the whitespace around it stripped.
    * The guide is cut after its frontmatter (as `read_method_guide` does).
    * Parts that must carry `method`: the named ones below, and every part whose `moment` is the first sitting or a weekly or monthly review.
      The morning themes and the trigger parts may carry it; if they do, it is held to the same rules.

The default map the builder may start from (DERIVED, not pinned; the tests check the rules above, not this map):
    centre -> setting-a-goal                    ring -> the-goals-around-the-centre        start -> the-goals-around-the-centre
    block -> breaking-a-goal-down               routine -> the-habits               another-goal -> breaking-a-goal-down
    first-day -> the-habits              help -> who-decides-what
    weekly review parts (cost-and-obstacles, how-possible, routine-after-a-week, ring-check, next-goals, what-waits, two-weeks-in, after-this-goal)
        -> looking-back-and-ahead, ranking-and-what-comes-next
    monthly revision parts (month-choice, ongoing-target) -> looking-back-and-ahead, re-arranging-as-things-move
    The one part that needs two or more sections to show the order is checked in `test_at_least_one_part_names_two_sections_so_order_is_tested`.

Two parts cannot be opened by a bare call in a fresh store (`how-possible` and `ongoing-target` need another part kept first, as the script says), so their
served `method` is not read through the connector here; their map and slugs are still checked from the file.
"""

import json
import re

import pytest
from support_connector_reads import close_world, make_world
from support_setup_drafts_and_tools import SETUP_DONE, set_setting

from conftest import ROOT
from intendora import content, view

CONTENT = ROOT / "src" / "intendora" / "content"
CORE = ("centre", "ring", "start", "block", "routine", "help", "first-day", "another-goal")
REVIEW_MOMENTS = ("first_sitting", "first_weekly_review", "second_weekly_review", "first_monthly_revision")
GOAL = "g-a"
CAP = 1500
SLUG = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
# openable with a bare call once the first sitting is kept, as `read` of the other service tests shows (goal parts take the goal)
OPENABLE = (
    "centre", "ring", "start", "block", "routine", "another-goal", "first-day", "cost-and-obstacles",
    "routine-after-a-week", "ring-check", "next-goals", "what-waits", "two-weeks-in", "help", "after-this-goal", "month-choice",
)  # fmt: skip
GOAL_PARTS = ("block", "routine", "after-this-goal")


# ---------------------------------------------------------------- reading the files, as the rules above say
def heading_slug(heading):
    short = re.split(r"[:,]", re.sub(r"^\d+\.\s*", "", heading), maxsplit=1)[0]
    return re.sub(r"[^a-z0-9]+", "-", short.lower()).strip("-")


def after_frontmatter(text):
    lines = text.split("\n")
    if lines and lines[0] == "---" and "---" in lines[1:]:
        lines = lines[lines.index("---", 1) + 1 :]
    return "\n".join(lines).lstrip("\n")


def guide_sections(text):
    """{slug: section text} in the guide's order."""
    lines = after_frontmatter(text).split("\n")
    starts = [i for i, line in enumerate(lines) if line.startswith("## ")]
    out = {}
    for a, b in zip(starts, [*starts[1:], len(lines)], strict=True):
        out[heading_slug(lines[a][3:])] = "\n".join(lines[a:b]).strip()
    return out


def unknown_slugs(parts, known):
    """[(part id, slug)] for every named slug that is not a heading of the guide, or is not a plain slug."""
    return [(p["id"], s) for p in parts for s in p.get("method", []) if s not in known or not SLUG.match(s)]


def too_long(parts, sections, cap=CAP):
    """[(part id, words)] for every part whose named sections hold `cap` words or more."""
    sums = {p["id"]: sum(len(sections[s].split()) for s in p.get("method", []) if s in sections) for p in parts}
    return [(pid, n) for pid, n in sums.items() if n >= cap]


def file_parts():
    return json.loads((CONTENT / "sessions-v2.json").read_text(encoding="utf-8"))["sessions"]


def must_carry(parts):
    return [p for p in parts if p["id"] in CORE or p.get("moment") in REVIEW_MOMENTS]


SECTIONS = guide_sections((CONTENT / "guide-v2.md").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- the checkers themselves (so a check that refuses everything, or nothing, cannot pass)
def test_the_slug_rule_gives_the_names_the_brief_uses():
    assert list(SECTIONS) == [
        "who-decides-what", "the-setup", "setting-a-goal", "looking-back-and-ahead", "the-goals-around-the-centre",
        "breaking-a-goal-down", "splitting-a-live-goal", "the-habits", "ranking-and-what-comes-next",
        "re-arranging-as-things-move", "what-an-agent-does-with-this-guide",
    ]  # fmt: skip
    assert all(text.startswith("## ") and len(text.split()) > 50 for text in SECTIONS.values())


def test_the_checkers_refuse_what_they_should_and_allow_what_they_should():
    good = [{"id": "x", "method": ["setting-a-goal", "the-habits"]}]
    assert unknown_slugs(good, SECTIONS) == []
    for bad in ("setting-a-goal-extra", "3", "section-3", "Setting-a-goal", ""):
        assert unknown_slugs([{"id": "x", "method": [bad]}], SECTIONS) == [("x", bad)], bad
    assert too_long(good, SECTIONS) == []
    huge = {"a": "word " * 900, "b": "word " * 700}
    assert too_long([{"id": "x", "method": ["a", "b"]}], huge) == [("x", 1600)]
    assert too_long([{"id": "x", "method": ["a"]}], huge) == []


# ---------------------------------------------------------------- 1 and 2: the map in the file
def test_every_first_sitting_and_review_part_names_at_least_one_section():
    parts = file_parts()
    needed = must_carry(parts)
    ids = {p["id"] for p in needed}
    assert set(CORE) <= ids, "a named part is missing from the file"
    assert any(p["moment"] == "first_weekly_review" for p in needed) and any(
        p["moment"] == "first_monthly_revision" for p in needed
    )
    empty = [p["id"] for p in needed if not (isinstance(p.get("method"), list) and p["method"])]
    assert empty == [], f"parts with no `method`: {empty}"


def test_a_method_is_a_list_of_distinct_plain_slugs_never_a_number():
    for p in file_parts():
        if "method" not in p:
            continue
        m = p["method"]
        assert isinstance(m, list) and all(isinstance(s, str) for s in m), (p["id"], m)
        assert len(set(m)) == len(m), f"{p['id']} names a section twice: {m}"
        assert not any(re.match(r"^\d|^section|^s\d", s) for s in m), f"{p['id']} names a section by number: {m}"


def test_every_named_slug_is_a_heading_of_the_guide():
    parts = file_parts()
    assert any("method" in p for p in parts), "no part carries `method` yet"
    assert unknown_slugs(parts, SECTIONS) == []


def test_a_slug_the_guide_does_not_have_is_caught_not_served_empty():
    parts = [{"id": "centre", "method": ["no-such-section", "setting-a-goal"]}]
    assert unknown_slugs(parts, SECTIONS) == [("centre", "no-such-section")], "the check cannot fail"


def test_the_guide_and_the_sessions_served_are_the_files_that_carry_the_map():
    assert (CONTENT / "sessions.json").read_bytes() == (CONTENT / "sessions-v2.json").read_bytes()
    assert content.guide_text() == (CONTENT / "guide-v2.md").read_text(encoding="utf-8")
    assert [p["id"] for p in content.load_script()["sessions"]] == [p["id"] for p in file_parts()]
    assert [p.get("method") for p in content.load_script()["sessions"]] == [p.get("method") for p in file_parts()]


def test_at_least_one_part_names_two_sections_so_order_is_tested():
    assert any(len(p.get("method", [])) >= 2 for p in file_parts())


# ---------------------------------------------------------------- 4: the size
def test_no_part_names_a_year_of_reading_the_field_stays_under_1500_words():
    assert any("method" in p for p in file_parts()), "no part carries `method` yet"
    assert too_long(file_parts(), SECTIONS) == []


# ---------------------------------------------------------------- 3, 4, 7: served through the real connector
@pytest.fixture
def world(tmp_path):
    w = make_world(tmp_path)
    set_setting(w.store, "setup_kept", SETUP_DONE)
    yield w
    close_world(w)


def served(w, part):
    """Since the connector serves one step at a time, a part's sections are one call away: `read_method_guide` with the part (test_one_step_connector.py)."""
    return w.call("read_method_guide", {"session": part["id"]})


@pytest.mark.parametrize("part_id", OPENABLE)
def test_the_open_part_serves_its_sections_word_for_word_in_the_order_named(world, part_id):
    part = next(p for p in file_parts() if p["id"] == part_id)
    assert part.get("method"), f"{part_id} names no section in the file"
    out = served(world, part)
    method = out["method"]
    assert [m["section"] for m in method] == part["method"], "not the sections the part names, in its order"
    assert [m["text"] for m in method] == [SECTIONS[s] for s in part["method"]], (
        "not the guide's own words, byte for byte"
    )
    assert sum(len(m["text"].split()) for m in method) < CAP


def test_the_open_parts_cover_every_part_that_must_carry_a_method():
    must = {p["id"] for p in must_carry(file_parts())}
    assert must - set(OPENABLE) == {"how-possible", "ongoing-target"}, (
        "an openable part is missing from this file's list"
    )


def test_the_next_part_with_no_session_named_has_its_method_one_call_away(world):
    out = world.call("read_session_script", {})
    assert "method" not in out, "the step pushes the part's method again"
    part = next(p for p in file_parts() if p["id"] == out["position"]["session"])
    assert [m["section"] for m in world.call("read_method_guide", {"session": part["id"]})["method"]] == part["method"]


def test_method_passes_through_the_privacy_filter_like_the_rest(world, tmp_path):
    part = next(p for p in file_parts() if p["id"] == "centre")
    on = served(world, part)["method"]
    assert on and all(set(m) == {"section", "text"} for m in on), (
        "method holds a section and its words, nothing about the person"
    )
    private = content.private_questions(content.load_script())
    assert view.ai_filter({"method": on}, False, private) == {"method": on}, (
        "the privacy filter would change it: it holds person data"
    )
    other = make_world(tmp_path, reads_why=False, name="private")
    try:
        set_setting(other.store, "setup_kept", SETUP_DONE)
        assert served(other, part)["method"] == on, "the switch off hides the guide's words"
        assert other.call("read_session_script", {"session": "centre"})["ai_reads_why"] is False
    finally:
        close_world(other)


# ---------------------------------------------------------------- 5: the whole guide, unchanged
def test_read_method_guide_still_returns_the_whole_guide(world):
    text = world.call("read_method_guide")["guide"]
    assert text == after_frontmatter(content.guide_text())
    assert [h for h in re.findall(r"^## .*$", text, re.M)] == [
        h for h in re.findall(r"^## .*$", content.guide_text(), re.M)
    ]
    assert len(re.findall(r"^## ", text, re.M)) == 11
    assert all(s in text for s in SECTIONS.values()), "a section of the guide is not in what the tool returns"


# ---------------------------------------------------------------- 6: the instructions say to follow it
def sentences_with(text, word):
    return [s for s in re.split(r"(?<=[.!?])\s+|\n+", text) if word in s]


def test_how_to_run_tells_the_ai_where_to_read_a_parts_method(world):
    for text in (content.connector_text(), (CONTENT / "connector-v2.md").read_text(encoding="utf-8")):
        mine = sentences_with(text, "`read_method_guide`")
        assert mine, "the connector instructions never name `read_method_guide`"
    served_text = world.call("read_session_script", {"session": "centre"})["how_to_run"]
    assert "`read_method_guide`" in served_text
    assert served_text == content.connector_text()
