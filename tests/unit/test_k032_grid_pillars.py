"""GR32: a grid file has no `ongoing`; a lasting pillar (a goal that is not the centre, not set aside for later and not marked `lasting: false`, GR37) has no test of done or date; the centre still needs its test of done. The demo grids carry each pillar's old line as a Milestone under it."""

import copy
import json
import subprocess

import pytest

from conftest import ROOT, mod

BASE = "6a33b919"
RULE = "a_pillar_has_no_test_of_done"
HAS_BASE = (
    subprocess.run(["git", "cat-file", "-e", f"{BASE}^{{commit}}"], cwd=ROOT, capture_output=True).returncode == 0
)  # the public repository's history starts at a release: the old line is read from the private history only


def rules(data):
    return {p["rule"] for p in mod("gridfile").validate(data)}


def node(data, node_id):
    return next(n for n in data["nodes"] if n["id"] == node_id)


@pytest.fixture
def build():
    return json.loads((ROOT / "demo" / "build-grid.json").read_text())


def test_both_demo_grids_validate():
    for name in ("build-grid.json", "doug-grid.json"):
        assert mod("gridfile").validate(json.loads((ROOT / "demo" / name).read_text())) == [], name


def test_a_grid_file_with_ongoing_is_refused(build):
    data = copy.deepcopy(build)
    node(data, "g-plan")["ongoing"] = True
    assert "an_unknown_key_is_refused" in rules(data)


def test_a_pillar_with_a_test_of_done_or_a_date_is_refused_and_one_set_aside_may_keep_its_line(build):
    for key, value in (("test_of_done", "I can say when."), ("target_date", "2027-01-31")):
        data = copy.deepcopy(build)
        node(data, "g-plan")[key] = value
        assert RULE in rules(data), key
    later = copy.deepcopy(build)
    node(later, "g-plan").update(role="later", test_of_done="I can say when.")
    assert RULE not in rules(later)


def test_the_centre_still_needs_its_test_of_done(build):
    data = copy.deepcopy(build)
    del node(data, "g-released")["test_of_done"]
    assert "the_centre_needs_a_test_of_done" in rules(data)


@pytest.mark.skipif(not HAS_BASE, reason="the commit that held the old lines is in the private history only")
def test_every_pillar_of_the_build_grid_holds_its_old_line_as_a_milestone_under_it(build):
    old = json.loads(
        subprocess.run(
            ["git", "show", f"{BASE}:demo/build-grid.json"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout
    )
    lines = {n["id"]: n["test_of_done"] for n in old["nodes"] if n["type"] == "Goal" and not n.get("centre")}
    assert len(lines) == 8
    for pillar, line in lines.items():
        under = [
            node(build, k["from"])
            for k in build["links"]
            if k["type"] == "SUPPORTS" and k["to"] == pillar and node(build, k["from"])["type"] == "Milestone"
        ]
        assert [m["test_of_done"] for m in under if m["test_of_done"] == line], pillar
        assert "test_of_done" not in node(build, pillar) and "target_date" not in node(build, pillar)
