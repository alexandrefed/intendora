"""The demo fix (step 8, Story 6.2 as changed 28 Nov): the squares show colour on opening. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_demo_colour_on_opening.py

Fixture: a real `intendora demo --grid <name> --no-browser` child process whose clock is faked (`support_demo_clock.Clocked`),
in a fresh temporary folder. The check is on what a person sees: the face colour of a counted square (a Habit or a Step) that
the day read says has a level above 0 differs from the face colour of a square of the same priority and state at level 0,
at 390 wide (touch) and at 1280 wide. The Suggested next square keeps the start colour: its face equals a same-priority,
same-state square at level 0 when there is one.
"""

import os
import pathlib
import sys

import pytest

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

VIEWPORTS = {"phone": (390, 844), "desktop": (1280, 800)}
FAKE = {"build": "2030-03-15T15:00:00+01:00", "doug": "2030-03-15T20:00:00+00:00"}


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture(scope="module", params=["build", "doug"])
def served(request, tmp_path_factory):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "service"))
    from support_demo_clock import Clocked

    tmp = tmp_path_factory.mktemp(f"fix8-{request.param}")
    r = Clocked(
        tmp / "home", FAKE[request.param], "demo", "--no-browser", "--grid", request.param,
        INTENDORA_DEMO_VAR=str(tmp / "var"),
    )  # fmt: skip
    port = r.wait_for_page()
    yield request.param, f"http://127.0.0.1:{port}"
    r.kill()


def faces(browser, base, viewport):
    """{node id: face colour} of every square on the page at /app, the day read's nodes by id, and page errors."""
    import httpx2 as httpx

    w, h = VIEWPORTS[viewport]
    context = browser.new_context(viewport={"width": w, "height": h}, has_touch=viewport == "phone")
    page = context.new_page()
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    try:
        page.goto(base + "/app", wait_until="load")
        page.locator("[data-cell][data-node]").first.wait_for(timeout=8000)
        got = page.evaluate(
            "() => { const out = {}; for (const el of document.querySelectorAll('[data-cell][data-node]')) {"
            " out[el.getAttribute('data-node')] = getComputedStyle(el).backgroundColor; } return out; }"
        )
    finally:
        context.close()
    day = httpx.get(base + "/api/day").json()
    return got, {n["node_id"]: n for n in day["nodes"]}, problems


@pytest.fixture(scope="module")
def plain(served, tmp_path_factory):
    """The same grid loaded plainly into a person's store (no morning Dones), served on the same fake clock."""
    from support_demo_clock import Clocked
    from support_onecmd import run

    grid, _base = served
    tmp = tmp_path_factory.mktemp(f"fix8-plain-{grid}")
    root = pathlib.Path(__file__).resolve().parent.parent.parent
    done = run(
        tmp / "home",
        "load",
        str(root / "demo" / f"{grid}-grid.json"),
        "--store",
        str(tmp / "home" / "store"),
        "--as-person",
    )
    assert done.returncode == 0, done.stdout + done.stderr
    r = Clocked(tmp / "home", FAKE[grid], "start", "--no-browser")
    port = r.wait_for_page()
    yield f"http://127.0.0.1:{port}"
    r.kill()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_square_with_a_morning_done_looks_different_from_the_same_square_in_a_plain_load_and_the_suggested_next_does_not(
    browser, served, plain, viewport
):
    # the same square in two states: in the demo copy (morning Dones) and in a plain load of the same grid (none), same viewport
    grid, base = served
    face, nodes, problems = faces(browser, base, viewport)
    plain_face, plain_nodes, plain_problems = faces(browser, plain, viewport)
    counted = {i: n for i, n in nodes.items() if n["type"] in ("habit", "step") and i in face and i in plain_face}
    if grid == "doug":
        # Doug's one counted Habit is kept open for the judge; what is lit on opening is his Milestone (1 of 3), counted through its Steps
        assert any(n["type"] == "milestone" and n["level"] > 0 for n in nodes.values()), (
            "doug: nothing is lit on opening"
        )
        assert problems == [] and plain_problems == []
        return
    lit = [n for n in counted.values() if n["level"] > 0 and n["state"] not in ("resting", "parked")]
    assert lit, f"{grid} at {viewport}: no counted square has a level above 0, so nothing is coloured"
    assert all(plain_nodes[n["node_id"]]["level"] == 0 for n in lit), (
        "the plain load already shows colour: nothing to compare"
    )
    for n in lit:
        assert face[n["node_id"]] != plain_face[n["node_id"]], (n["node_id"], face[n["node_id"]])
    for s in (n for n in counted.values() if n["suggested_next"]):  # must-allow: the judge's first Done is still theirs
        assert s["level"] == 0
        assert face[s["node_id"]] == plain_face[s["node_id"]], s["node_id"]
    assert problems == [] and plain_problems == []
