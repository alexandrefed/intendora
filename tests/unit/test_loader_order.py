"""The three loaders that read a folder of modules keep one explicit order, the one the files were sorted in before they were named by what they do.

`web/routes/__init__.py` (`ROUTE_ORDER`), `mcp/__init__.py` (`TOOL_ORDER`) and `ops/keep.py` (`PART_MODULE_ORDER`) list their modules in order.
Each test pins that list against the folder: every module is listed once, nothing listed is missing, and the order is the one pinned here.
Adding a module means adding it to the list and to the list below, on purpose.
"""

import pathlib

import pytest

from conftest import mod

SRC = pathlib.Path(__file__).resolve().parent.parent.parent / "src" / "intendora"

ROUTES = (
    "edit", "place", "reasons", "settings_rest", "paste", "reviews", "dates", "note_shown", "confirm",
    "ask_square", "chain", "connections", "connector", "deep_dive", "demo_entry", "group_middle", "health",
    "keep", "proposals", "photo", "pwa", "reopen_part", "settings", "setup", "shell", "successors", "service_worker",
    "traceability",
)  # fmt: skip
TOOLS = (
    "day_tools", "node_tools", "history_tools", "rules_tools", "record_tools", "question_tools",
    "proposal_tools", "guide_tools", "setup_tools",
)  # fmt: skip
PARTS = ("look_back_parts", "ring_parts", "block_parts", "routine_parts", "help_part", "centre_part")


def modules(folder, skip=()):
    return sorted(
        p.stem
        for p in (SRC / folder).glob("*.py")
        if p.stem != "__init__" and not p.stem.startswith("_") and p.stem not in skip
    )


@pytest.mark.parametrize(
    ("folder", "pinned", "attr", "where", "skip"),
    [
        ("web/routes", ROUTES, "ROUTE_ORDER", "web.routes", ()),
        ("mcp", TOOLS, "TOOL_ORDER", "mcp", ("auth",)),
        ("ops/keep_sessions", PARTS, "PART_MODULE_ORDER", "ops.keep", ()),
    ],
)
def test_the_loader_lists_every_module_of_its_folder_in_the_pinned_order(folder, pinned, attr, where, skip):
    listed = tuple(getattr(mod(where), attr))
    assert listed == pinned, f"{where}.{attr} is not the pinned order"
    assert sorted(listed) == modules(folder, skip), (
        f"{folder} has a module that {attr} does not list, or lists one that is not there"
    )
    assert len(set(listed)) == len(listed)
