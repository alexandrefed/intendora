"""Build-graph node c-demo-grids: the two public demo grids live in the app under `demo/`. Written by the tester.

Files the builder creates (repo root, architecture section 15): `demo/build-grid.json`, `demo/ohtani-grid.json`.
Left alone on purpose: `tests/fixtures/*`. (`src/intendora/demo/ohtani-grid.json` was removed in the step 8 fix: `start --demo` serves a copy of `demo/store-ohtani`.)

Derived choices:
- Ohtani links carry `suggested:system`: the source file's own note says the titles come from the public chart and
  the reasons are illustrations added for the demo, "not his words", so they are neither `person` nor `not_yet_known`.
- STEP_OF links have no `reason_source` key in the model, so only SUPPORTS / REQUIRES / BLOCKS are required to carry one.
"""

import json
import pathlib
import re
import subprocess
import sys

import pytest
from test_no_forbidden_words import FORBIDDEN, PRIVATE_PATTERNS

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
DEMO = ROOT / "demo"
BUILD_FILE = DEMO / "build-grid.json"
OHTANI_FILE = DEMO / "ohtani-grid.json"
PACKAGED_OHTANI = ROOT / "src" / "intendora" / "demo" / "ohtani-grid.json"
REASONED = ("SUPPORTS", "REQUIRES", "BLOCKS")
# Internal names and places that must not reach a public file. Assembled so this file does not hold them whole.
INTERNAL = {
    "an internal agent name": re.compile("jim" + "my", re.IGNORECASE),
    "the owner's name": re.compile("alexan" + "dre", re.IGNORECASE),
    "a planning path": re.compile(r"\.plan" + r"ning|_bm" + r"ad|/Us" + r"ers/", re.IGNORECASE),
    "the mentor agent": re.compile("mar" + "cus", re.IGNORECASE),
}


def load(path):
    return json.loads(path.read_text("utf-8"))


def run_check(path):
    return subprocess.run(
        [sys.executable, "-m", "intendora.cli", "check", str(path)], capture_output=True, text=True, cwd=ROOT
    )


FINISH_LINE = "The finish line this pillar was given."


def wrong_sources(data, wanted):
    """(index, type, source) of every reasoned link whose reason_source is not `wanted`."""
    return [
        (i, link["type"], link.get("reason_source"))
        for i, link in enumerate(data["links"])
        if link["type"] in REASONED and link.get("reason_source") != wanted and link.get("reason") != FINISH_LINE
    ]  # fmt: skip  (GR32: a pillar's old line, kept as a Milestone by the update)


def hits(text):
    found = [w for w in FORBIDDEN if w in text.lower()]
    found += [what for what, pattern in {**PRIVATE_PATTERNS, **INTERNAL}.items() if pattern.search(text)]
    return found


# ---------------------------------------------------------------- the helpers themselves (must-refuse beside must-allow)
def test_the_source_check_names_a_link_with_another_source_and_lets_the_right_one_pass():
    good = {"links": [{"type": "SUPPORTS", "reason_source": "x"}, {"type": "STEP_OF"}]}
    bad = {"links": [{"type": "SUPPORTS", "reason_source": "x"}, {"type": "REQUIRES"},
                     {"type": "BLOCKS", "reason_source": "person"}]}  # fmt: skip
    assert wrong_sources(good, "x") == []
    assert wrong_sources(bad, "x") == [(1, "REQUIRES", None), (2, "BLOCKS", "person")]


def test_the_private_scan_flags_each_kind_and_passes_plain_words():
    assert hits("Estimates for " + "jim" + "my to correct") == ["an internal agent name"]
    assert hits("see " + ".plan" + "ning/STATE.md") == ["a planning path"]
    assert hits("A person marks one square done on a phone-sized screen.") == []


# ---------------------------------------------------------------- the files are there and valid
@pytest.mark.parametrize("path", [BUILD_FILE, OHTANI_FILE], ids=["build", "ohtani"])
def test_the_file_exists_and_intendora_check_accepts_it_with_exit_0(path):
    assert path.is_file(), f"{path.relative_to(ROOT)} is missing"
    done = run_check(path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "valid" in done.stdout


def test_check_still_refuses_a_broken_copy_so_the_exit_0_above_means_something(tmp_path):
    assert BUILD_FILE.is_file(), "demo/build-grid.json is missing"
    data = load(BUILD_FILE)
    data["links"][0]["reason_source"] = "somebody"
    broken = tmp_path / "broken.json"
    broken.write_text(json.dumps(data))
    assert run_check(broken).returncode == 2


# ---------------------------------------------------------------- the build grid
def test_every_reasoned_build_grid_link_is_marked_as_the_orchestrators():
    data = load(BUILD_FILE)
    reasoned = [link for link in data["links"] if link["type"] in REASONED]
    assert len(reasoned) >= 20, "the build grid holds its links (22 SUPPORTS in the draft)"
    assert wrong_sources(data, "suggested:agent:orchestrator") == []


def test_the_build_grid_keeps_its_one_centre_and_its_step_links():
    data = load(BUILD_FILE)
    assert [n["id"] for n in data["nodes"] if n.get("centre")] == ["g-released"]
    assert len(data["nodes"]) >= 30
    assert sum(link["type"] == "STEP_OF" for link in data["links"]) >= 3  # must-allow: they need no reason_source


# ---------------------------------------------------------------- the Ohtani grid
def test_the_ohtani_centre_goal_is_his_public_one():
    data = load(OHTANI_FILE)
    centres = [n for n in data["nodes"] if n.get("centre")]
    assert len(centres) == 1 and centres[0]["type"] == "Goal"
    title = centres[0]["title"].lower()
    assert "8" in title and ("team" in title or "draft" in title), title
    assert len(data["nodes"]) >= 76


def test_every_ohtani_link_says_its_reason_is_the_systems_illustration_not_his_words():
    data = load(OHTANI_FILE)
    assert len([link for link in data["links"] if link["type"] in REASONED]) >= 74
    assert wrong_sources(data, "suggested:system") == []  # refuses 'person' and a missing source alike


def test_the_ohtani_grid_file_and_the_committed_ohtani_store_that_start_demo_serves_hold_the_same_chart():
    # REWRITTEN (step 8 fix): `start --demo` no longer loads a packaged copy. It serves a copy of `demo/store-ohtani`, so the grid
    # file and that store must hold the same chart (a third, drifting copy would be a finding again).
    from intendora.store import open_store

    ours = load(OHTANI_FILE)
    s = open_store(str(DEMO / "store-ohtani"), read_only=True)
    try:
        ids = sorted(r["i"] for r in s.query("MATCH (n:Node) RETURN n.id AS i"))
        links = sorted(
            (r["a"], r["b"], r["t"])
            for r in s.query(
                "MATCH (a:Node)-[r:SUPPORTS|REQUIRES|BLOCKS]->(b:Node) RETURN a.id AS a, b.id AS b, type(r) AS t"
            )
        )
    finally:
        s.close()
    assert ids == sorted(n["id"] for n in ours["nodes"])
    assert links == sorted((x["from"], x["to"], x["type"]) for x in ours["links"] if x["type"] in REASONED)


def test_start_demo_can_still_find_its_grid_where_the_copy_path_reads_it():
    # REWRITTEN (step 8 fix): must-allow, --demo finds its grid and its store where the copy path reads them (demo/), and there is
    # no packaged third copy any more (must-refuse: one source, review finding 3)
    from intendora import demo as demo_mod

    assert (demo_mod.ROOT / "demo" / "ohtani-grid.json").is_file()
    assert (demo_mod.ROOT / "demo" / "store-ohtani" / "manifest.json").is_file()
    assert run_check(OHTANI_FILE).returncode == 0
    assert not PACKAGED_OHTANI.exists(), "a packaged copy of the Ohtani grid is back"


# ---------------------------------------------------------------- nothing private in a public file
@pytest.mark.parametrize("path", [BUILD_FILE, OHTANI_FILE], ids=["build", "ohtani"])
def test_the_file_holds_no_forbidden_word_private_address_machine_task_or_internal_name(path):
    assert path.is_file(), f"{path.relative_to(ROOT)} is missing"
    assert hits(path.read_text("utf-8")) == []
