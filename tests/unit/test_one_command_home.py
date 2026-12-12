"""One command runs everything: where the data lives, what the package carries, what the README says first."""

import importlib
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
PKG = ROOT / "src" / "intendora"


def data_home():
    return importlib.import_module("intendora.home").data_home()


def test_intendora_home_names_the_place(monkeypatch, tmp_path):
    monkeypatch.setenv("INTENDORA_HOME", str(tmp_path / "mine"))
    assert pathlib.Path(data_home()) == tmp_path / "mine"


def test_macos_default_is_application_support(monkeypatch, tmp_path):
    monkeypatch.delenv("INTENDORA_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(sys, "platform", "darwin")
    assert pathlib.Path(data_home()) == tmp_path / "Library" / "Application Support" / "Intendora"


def test_linux_default_follows_xdg_data_home_else_local_share(monkeypatch, tmp_path):
    monkeypatch.delenv("INTENDORA_HOME", raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert pathlib.Path(data_home()) == tmp_path / "xdg" / "intendora"
    monkeypatch.delenv("XDG_DATA_HOME")
    assert pathlib.Path(data_home()) == tmp_path / ".local" / "share" / "intendora"


def test_windows_default_is_appdata(monkeypatch, tmp_path):
    monkeypatch.delenv("INTENDORA_HOME", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    assert pathlib.Path(data_home()) == pathlib.Path(str(tmp_path / "Roaming")) / "Intendora"


def test_intendora_home_wins_over_the_platform_default(monkeypatch, tmp_path):
    # must-allow twin of the defaults: the variable still beats every platform
    for platform in ("darwin", "linux", "win32"):
        monkeypatch.setattr(sys, "platform", platform)
        monkeypatch.setenv("INTENDORA_HOME", str(tmp_path / "x"))
        assert pathlib.Path(data_home()) == tmp_path / "x"


def test_the_demo_grid_start_demo_serves_is_doug_grid():
    # REWRITTEN (step 8 fix): the grid is `demo/doug-grid.json` (one source); the Doug test fixture is the same file.
    import json

    served = json.loads((ROOT / "demo" / "doug-grid.json").read_text("utf-8"))
    fixture = json.loads((ROOT / "tests" / "fixtures" / "doug-grid.json").read_text("utf-8"))
    assert {n["id"] for n in served["nodes"]} == {n["id"] for n in fixture["nodes"]}
    assert not (PKG / "demo" / "doug-grid.json").exists()  # must-refuse: no second, older copy inside the package


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not installed")
def test_the_built_wheel_carries_what_start_demo_needs_the_page_files_and_the_content(tmp_path):
    done = subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(tmp_path)], cwd=ROOT, capture_output=True, text=True, timeout=180
    )
    assert done.returncode == 0, done.stderr
    wheel = next(tmp_path.glob("intendora-*.whl"))
    names = set(zipfile.ZipFile(wheel).namelist())
    # REWRITTEN (step 8 fix): `start --demo` makes its copy from the committed Doug store and reads the grid file's settings, so
    # the wheel must carry both, wherever it puts them (the old packaged grid file is gone).
    assert any(n.endswith("store-doug/manifest.json") for n in names), "the wheel has no Doug demo store"
    assert any(n.endswith("doug-grid.json") for n in names), "the wheel has no Doug grid file"
    wanted = [
        p.relative_to(PKG.parent).as_posix()
        for sub in ("web/static", "content")
        for p in (PKG / sub).rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    ]
    assert wanted, "the source tree has nothing to compare against"
    missing = [w for w in wanted if w not in names]
    assert missing == [], missing[:10]
    assert "intendora/home.py" in names


FOUR_HEADINGS = ["Use case", "How it uses Relate", "Setup and run", "Where the data lives"]


def _section(title):
    text = (ROOT / "README.md").read_text()
    heads = list(re.finditer(r"^## (.+)$", text, re.M))
    assert heads, "the README has no sections"
    for i, h in enumerate(heads):
        if h.group(1).strip() == title:
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            return text[h.end() : end]
    raise AssertionError(f"the README has no '## {title}' section")


def test_the_readme_opens_with_a_pointer_to_try_it_and_then_the_four_headings_in_order():
    # REWRITTEN (README rebuilt on the owner's choices): the "For judges" block above the first heading is gone; the testing path is the
    # "Try it" section near the bottom, and the opening points to it in one line.
    text = (ROOT / "README.md").read_text()
    heads = [m.group(1).strip() for m in re.finditer(r"^## (.+)$", text, re.M)]
    # The owner's order: the organisers' "Use case" first, then the person's journey ("How you get there"), then the organisers' other three in their order.
    assert heads[:2] == [FOUR_HEADINGS[0], "How you get there"], heads[:2]
    assert heads[2:5] == FOUR_HEADINGS[1:], heads[2:5]
    opening = text[: text.index("## ")]
    assert "(#try-it)" in opening, "the opening must point to the Try it section"
    assert "uvx intendora demo" in opening, "the opening must carry the no-key demo command"
    assert "Try it" in heads, "the README has no Try it section"
    assert "uv run intendora demo" in _section("Try it"), "the no-key demo is not in the Try it section"
    assert "**For judges**" not in text, "the For judges block moved into Try it"


def test_setup_and_run_holds_the_steps_in_order():
    body = _section("Setup and run")
    marks = [
        "--demo",  # the no-key demo comes first
        "curl -LsSf https://astral.sh/uv/install.sh | sh",
        "astral.sh/uv/install.ps1",
        "archive/refs/tags/v",  # changed: the manual route is the GitHub archive, no PyPI name
        "intendora connect claude-code",
    ]
    at = []
    for m in marks:
        i = body.find(m, at[-1] + 1 if at else 0)
        assert i >= 0, f"{m!r} is missing or out of order in Setup and run"
        at.append(i)
    assert "powershell" in body.lower()
    assert "once published" not in body.lower()  # changed
    assert "uvx --from . intendora" in body or "uv run intendora" in body  # the form that works from a local copy today
