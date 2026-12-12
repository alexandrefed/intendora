"""Step c-tokens: `design/tokens.json` holds the look's design values, extracted once, word for word.

Written by the tester; the builder never edits tests/. EXPECTED below is a frozen copy of the values in the look document
(DESIGN.md version 1.3.0) frontmatter: the groups colors, typography, rounded, spacing, relief, motion and components, and the top-level `palette`.
The look document itself is not in this repository, so this test checks the file's own shape and values against that frozen copy.

What the builder must produce: `design/tokens.json` at the repository root, valid JSON, a top-level object with
    "version": "1.3.0", "source": a string naming DESIGN.md, "palette" (the default palette the document names, `ember`), and exactly the seven groups above (no other key),
each group equal to EXPECTED[group]: same keys, same values, same types (numbers stay numbers, strings stay strings, and the
component references such as "{rounded.square}" are kept as written).
"""

import json
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
TOKENS = ROOT / "design" / "tokens.json"
GROUPS = ("colors", "typography", "rounded", "spacing", "relief", "motion", "components")
HEX = re.compile(r"^#[0-9A-F]{6}$")

EXPECTED = json.loads(r"""
{
 "colors": {
  "ember-iu": "#F1453F",
  "ember-i": "#01AAC6",
  "ember-u": "#F7AC4D",
  "ember-n": "#D4DFEB",
  "ember-end": "#3FC168",
  "ember-iu-dark": "#AC0311",
  "ember-i-dark": "#005066",
  "ember-u-dark": "#643900",
  "ember-n-dark": "#29313A",
  "ember-end-dark": "#00853C",
  "sunrise-iu": "#ED4C3A",
  "sunrise-i": "#8A84E4",
  "sunrise-u": "#F0BA59",
  "sunrise-n": "#D4DFEB",
  "sunrise-end": "#4ABBDB",
  "sunrise-iu-dark": "#A70A00",
  "sunrise-i-dark": "#3E3383",
  "sunrise-u-dark": "#916100",
  "sunrise-n-dark": "#29313A",
  "sunrise-end-dark": "#007B96",
  "weight-iu": "#F1453F",
  "weight-i": "#46A0B5",
  "weight-u": "#E38D3D",
  "weight-n": "#AEB9C4",
  "weight-end": "#94F6CC",
  "weight-iu-dark": "#94000C",
  "weight-i-dark": "#003F4B",
  "weight-u-dark": "#643500",
  "weight-n-dark": "#262F38",
  "weight-end-dark": "#00835E",
  "ramp-0": "#D9544B",
  "ramp-1": "#C76A10",
  "ramp-2": "#A87F00",
  "ramp-3": "#838F12",
  "ramp-4": "#2F9F3D",
  "ramp-0-dark": "#B6322D",
  "ramp-1-dark": "#9E5100",
  "ramp-2-dark": "#83640D",
  "ramp-3-dark": "#667002",
  "ramp-4-dark": "#0E7F24",
  "pillar-1": "#2B2F77",
  "pillar-2": "#2A3776",
  "pillar-3": "#293E74",
  "pillar-4": "#274573",
  "pillar-5": "#264C71",
  "pillar-6": "#24526F",
  "pillar-7": "#22596D",
  "pillar-8": "#1F5F6B",
  "pillar-1-dark": "#444C93",
  "pillar-2-dark": "#445492",
  "pillar-3-dark": "#445A90",
  "pillar-4-dark": "#43618F",
  "pillar-5-dark": "#44688D",
  "pillar-6-dark": "#436E8B",
  "pillar-7-dark": "#437589",
  "pillar-8-dark": "#427C87",
  "goal-main": "#D9A90F",
  "goal-main-dark": "#E5B93A",
  "goal-main-text": "#101418",
  "goal-main-text-dark": "#101418",
  "square-neutral": "#D4DFEB",
  "square-neutral-dark": "#29313A",
  "goal-default": "#2B2F77",
  "goal-default-dark": "#444C93",
  "goal-default-text": "#FFFFFF",
  "goal-default-text-dark": "#FFFFFF",
  "square-text": "#101418",
  "square-text-dark": "#FFFFFF",
  "board-wash-start": "#F1E4DA",
  "board-wash-mid": "#E3E6DF",
  "board-wash-end": "#D6E2E4",
  "board-wash-start-dark": "#2A2530",
  "board-wash-mid-dark": "#1E2A30",
  "board-wash-end-dark": "#182A2C",
  "surface-page": "#F6F5F2",
  "surface-page-dark": "#14171A",
  "surface-panel": "#FFFFFF",
  "surface-panel-dark": "#1D2527",
  "surface-subtle": "#ECEFF0",
  "surface-subtle-dark": "#293336",
  "text-primary": "#20292B",
  "text-primary-dark": "#F2F5F4",
  "text-secondary": "#4F5D60",
  "text-secondary-dark": "#B7C4C4",
  "border": "#B5C0C3",
  "border-dark": "#687677",
  "focus-ring": "#1E4F75",
  "focus-ring-dark": "#B3DEFA",
  "notice": "#684D32",
  "notice-dark": "#F6D5AA",
  "square-empty-line": "#6A787B",
  "square-empty-line-dark": "#7A8788",
  "square-resting-line": "#6A787B",
  "square-resting-line-dark": "#7A8788"
 },
 "typography": {
  "display": {
   "fontFamily": "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
   "fontSize": "30px",
   "fontWeight": 680,
   "lineHeight": 1.15,
   "letterSpacing": "-0.02em"
  },
  "title": {
   "fontFamily": "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
   "fontSize": "24px",
   "fontWeight": 680,
   "lineHeight": 1.15,
   "letterSpacing": "-0.02em"
  },
  "heading": {
   "fontFamily": "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
   "fontSize": "18px",
   "fontWeight": 600,
   "lineHeight": 1.45
  },
  "action": {
   "fontFamily": "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
   "fontSize": "16px",
   "fontWeight": 600,
   "lineHeight": 1.2
  },
  "body": {
   "fontFamily": "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
   "fontSize": "16px",
   "fontWeight": 400,
   "lineHeight": 1.45
  },
  "small": {
   "fontFamily": "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
   "fontSize": "14px",
   "fontWeight": 400,
   "lineHeight": 1.45
  },
  "label": {
   "fontFamily": "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
   "fontSize": "12px",
   "fontWeight": 600,
   "lineHeight": 1.2
  },
  "micro": {
   "fontFamily": "system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
   "fontSize": "10px",
   "fontWeight": 500,
   "lineHeight": 1.2
  }
 },
 "rounded": {
  "square": "5px",
  "square-overview": "5px",
  "square-block": "12px",
  "goal-overview": "6px",
  "goal-block": "14px",
  "goal-main-overview": "8px",
  "goal-main-block": "14px",
  "resting-overview": "5px",
  "resting-block": "12px",
  "block-container": "14px",
  "grid-surface": "20px",
  "slab-top": "18px",
  "key-primary": "12px",
  "key-low": "10px",
  "pit": "10px",
  "tile": "10px",
  "sm": "6px",
  "md": "10px",
  "full": "9999px"
 },
 "spacing": {
  "1": "4px",
  "2": "8px",
  "3": "12px",
  "4": "16px",
  "5": "24px",
  "6": "32px",
  "7": "48px",
  "grid-gap": "2px",
  "block-gap": "5px",
  "block-gap-desktop": "14px",
  "key-gap": "7px",
  "page-padding-phone": "10px",
  "page-padding-desktop": "28px",
  "panel-gap": "12px"
 },
 "relief": {
  "goal-off": "5px",
  "goal-on": "3px",
  "goal-down": "0px",
  "action-start": "2px",
  "action-end": "5px",
  "milestone": "1.5px",
  "flush": "0px",
  "side-across-per-down": 0.8,
  "key-primary-side": "4px",
  "key-low-side": "2px",
  "side-darkening-light": 0.17,
  "side-darkening-dark": 0.1
 },
 "motion": {
  "press-feedback": "on pointerdown",
  "square-rise": "280ms",
  "goal-press": "90ms",
  "goal-settle": "240ms",
  "goal-travel": "340ms",
  "sheet-response": "0.32s",
  "sheet-damping-flick": 0.86,
  "sheet-damping-tap": 1.0,
  "square-press": "60ms"
 },
 "components": {
  "square-base": {
   "borderWidth": "1px",
   "rounded": "{rounded.square}",
   "textColor": "{colors.square-text}"
  },
  "square-goal": {
   "borderWidth": "2px",
   "rounded": "{rounded.goal-overview}",
   "backgroundColor": "{colors.goal-default}",
   "textColor": "{colors.goal-default-text}"
  },
  "square-milestone": {
   "borderWidth": "2px",
   "rounded": "{rounded.square}",
   "textColor": "{colors.square-text}"
  },
  "square-action": {
   "rounded": "{rounded.square}",
   "textColor": "{colors.square-text}"
  },
  "square-resting": {
   "borderWidth": "2px",
   "borderStyle": "dashed",
   "rounded": "{rounded.square}",
   "textColor": "{colors.text-secondary}"
  },
  "square-empty": {
   "borderWidth": "1px",
   "borderStyle": "dotted",
   "rounded": "{rounded.square}",
   "textColor": "{colors.text-secondary}"
  },
  "square-agent-waiting": {
   "borderWidth": "1px",
   "rounded": "{rounded.square}",
   "textColor": "{colors.square-text}"
  },
  "focus-ring": {
   "borderWidth": "3px",
   "borderColor": "{colors.focus-ring}"
  },
  "selection-outline": {
   "borderWidth": "2px",
   "borderColor": "{colors.text-primary}"
  },
  "panel": {
   "backgroundColor": "{colors.surface-panel}",
   "rounded": "{rounded.slab-top}",
   "padding": "{spacing.4}",
   "width": "720px"
  },
  "bottom-sheet": {
   "backgroundColor": "{colors.surface-panel}",
   "rounded": "{rounded.slab-top}",
   "padding": "{spacing.4}"
  },
  "key-primary": {
   "minHeight": "56px",
   "rounded": "{rounded.key-primary}",
   "backgroundColor": "{colors.ember-end}",
   "textColor": "{colors.square-text}",
   "typography": "{typography.action}"
  },
  "key-low": {
   "minHeight": "48px",
   "rounded": "{rounded.key-low}",
   "textColor": "{colors.text-primary}",
   "typography": "{typography.action}"
  },
  "panel-action": {
   "minHeight": "44px",
   "rounded": "{rounded.key-low}",
   "textColor": "{colors.text-primary}",
   "typography": "{typography.action}"
  },
  "switch": {
   "width": "56px",
   "height": "36px",
   "rounded": "{rounded.tile}"
  },
  "text-pit": {
   "minHeight": "48px",
   "rounded": "{rounded.pit}",
   "textColor": "{colors.text-primary}",
   "typography": "{typography.body}"
  },
  "undo-notice": {
   "backgroundColor": "{colors.text-primary}",
   "textColor": "{colors.surface-panel}",
   "rounded": "{rounded.key-low}"
  },
  "offline-banner": {
   "backgroundColor": "{colors.surface-subtle}",
   "textColor": "{colors.notice}",
   "borderColor": "{colors.border}"
  },
  "breadcrumb": {
   "textColor": "{colors.text-secondary}",
   "typography": "{typography.small}"
  },
  "minimap": {
   "backgroundColor": "{colors.surface-subtle}",
   "borderColor": "{colors.border}",
   "rounded": "{rounded.sm}"
  },
  "block-arrow": {
   "minHeight": "44px",
   "backgroundColor": "{colors.surface-panel}",
   "borderColor": "{colors.border}",
   "rounded": "{rounded.key-low}"
  },
  "confirmation-sheet": {
   "backgroundColor": "{colors.surface-panel}",
   "rounded": "{rounded.slab-top}",
   "padding": "{spacing.5}"
  },
  "evidence-list": {
   "textColor": "{colors.text-primary}",
   "typography": "{typography.body}"
  },
  "history-list": {
   "textColor": "{colors.text-primary}",
   "typography": "{typography.body}"
  },
  "proposals-row": {
   "backgroundColor": "{colors.surface-subtle}",
   "rounded": "{rounded.key-low}",
   "padding": "{spacing.3}"
  },
  "setup-step": {
   "backgroundColor": "{colors.surface-panel}",
   "rounded": "{rounded.slab-top}",
   "padding": "{spacing.5}"
  },
  "paste-area": {
   "backgroundColor": "{colors.surface-subtle}",
   "rounded": "{rounded.pit}",
   "typography": "{typography.body}"
  },
  "low-capacity-banner": {
   "backgroundColor": "{colors.surface-subtle}",
   "textColor": "{colors.notice}",
   "rounded": "{rounded.key-low}"
  },
  "settings-page": {
   "backgroundColor": "{colors.surface-page}",
   "textColor": "{colors.text-primary}",
   "padding": "{spacing.5}"
  },
  "square-goal-main": {
   "borderWidth": "3px"
  },
  "square-mark-diamond": {
   "borderWidth": "1.5px"
  }
 }
}
""")


PALETTE = (
    "ember"  # the document's top-level `palette` (frontmatter 1.3.0): the default palette until Settings changes it
)


def load():
    return json.loads(TOKENS.read_text(encoding="utf-8"))


def test_the_frozen_copy_is_itself_sound():
    # A check that cannot refuse is worthless: the frozen copy must hold all seven groups and real colours.
    assert tuple(EXPECTED) == GROUPS
    assert len(EXPECTED["colors"]) == 94
    assert PALETTE == "ember" and {"square-empty-line", "square-resting-line-dark"} <= set(EXPECTED["colors"])
    assert all(HEX.match(v) for v in EXPECTED["colors"].values())
    assert EXPECTED["relief"]["side-across-per-down"] == 0.8


def test_the_file_exists_and_is_valid_json():
    assert TOKENS.is_file(), "design/tokens.json is missing"
    assert isinstance(load(), dict)


def test_version_and_source():
    data = load()
    assert data["version"] == "1.3.0"
    assert isinstance(data["source"], str) and "DESIGN.md" in data["source"]


def test_no_key_the_look_document_lacks_and_none_missing():
    data = load()
    assert set(data) == {"version", "source", "palette", *GROUPS}


def test_the_default_palette_is_the_documents():
    assert load()["palette"] == PALETTE


@pytest.mark.parametrize("group", GROUPS)
def test_each_group_equals_the_look_document(group):
    data = load()
    assert group in data, group + " is missing"
    got, want = data[group], EXPECTED[group]
    assert set(got) == set(want), {"missing": sorted(set(want) - set(got)), "extra": sorted(set(got) - set(want))}
    wrong = {k: (got[k], want[k]) for k in want if got[k] != want[k] or type(got[k]) is not type(want[k])}
    assert not wrong, wrong


def test_every_colour_is_a_six_digit_hex_value():
    colors = load()["colors"]
    bad = {k: v for k, v in colors.items() if not (isinstance(v, str) and HEX.match(v))}
    assert not bad, bad


def test_numbers_stay_numbers():
    data = load()
    assert data["relief"]["side-across-per-down"] == 0.8 and isinstance(data["relief"]["side-across-per-down"], float)
    assert data["typography"]["display"]["fontWeight"] == 680 and isinstance(
        data["typography"]["display"]["fontWeight"], int
    )
    assert data["typography"]["body"]["lineHeight"] == 1.45
    assert data["spacing"]["1"] == "4px"


def test_component_references_are_kept_as_written():
    comps = load()["components"]
    assert comps["panel"]["backgroundColor"] == "{colors.surface-panel}"
    assert comps["key-primary"]["typography"] == "{typography.action}"
    assert comps["square-resting"]["borderStyle"] == "dashed"
