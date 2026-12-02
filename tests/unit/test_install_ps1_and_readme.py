"""The Windows installer (`install.ps1`, checked as text) and the README's first section."""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
PS1 = ROOT / "install.ps1"
README = ROOT / "README.md"
UVX_LINE = "uvx intendora"  # changed 1 Dec (owner, 28 Nov): uvx first, for anyone who has uv
SH_LINE = "curl -LsSf https://intendora.sursora.com/install.sh | sh"
PS_LINE = 'powershell -ExecutionPolicy ByPass -c "irm https://intendora.sursora.com/install.ps1 | iex"'


def ps1():
    assert PS1.exists(), "install.ps1 is not at the repository root"
    return PS1.read_text()


def test_it_needs_no_administrator_rights():
    t = ps1()
    assert not re.search(r"RunAsAdministrator|-Verb\s+RunAs|IsInRole\(.*Administrator", t, re.I)


def test_uvs_powershell_installer_comes_from_astral_pinned_to_a_version():
    t = ps1()
    assert re.search(r"https://astral\.sh/uv/\d+\.\d+\.\d+/install\.ps1", t)
    assert not re.search(r"https://astral\.sh/uv/install\.ps1", t)


def test_it_installs_a_tool_and_calls_uv_by_full_path_after_installing_it():
    t = ps1()
    assert "uv tool install" in t or re.search(r"tool\W+install", t)
    assert re.search(r"\.local\\bin\\uv(\.exe)?", t)


def test_the_install_is_an_upgrade_so_the_same_line_updates_an_existing_install():
    assert re.search(r"tool\s+install\s+--upgrade\b", ps1()), "install.ps1 must call `uv tool install --upgrade`"


def test_it_stops_on_the_first_error():
    assert re.search(r"\$ErrorActionPreference\s*=\s*['\"]Stop['\"]", ps1())


def test_it_refuses_arm64_windows_plainly():
    t = ps1()
    assert "ARM64" in t
    arm = [line for line in t.splitlines() if "ARM64" in line]
    assert arm
    assert re.search(r"ARM64[\s\S]{0,400}(throw|exit|Write-Error)", t), "ARM64 is named but never refused"
    assert not re.search(r"x86_64-pc-windows-msvc-arm", t)


def start_here():
    text = README.read_text()
    m = re.search(r"^## Start here\n(.*?)(?=^## )", text, re.M | re.S)
    assert m, "no 'Start here' section"
    return m.group(1)


def test_the_first_command_of_the_readme_is_the_one_line_installer():
    section = start_here()
    first_code = re.search(r"`([^`]+)`", section).group(1)
    assert first_code == UVX_LINE, first_code  # changed 1 Dec: uvx first, then the one-line installer
    assert section.find(UVX_LINE) < section.find(SH_LINE) < section.find(PS_LINE)
    assert re.search(r"a few questions", section, re.I), "Start here does not say it asks a few questions"


def test_the_section_gives_both_one_liners_a_read_it_first_line_and_the_manual_route_in_order():
    s = start_here()
    for needle in (SH_LINE, PS_LINE):
        assert needle in s, needle
    # Plan 7 (1 Dec): the fold's summary reads "Like to read the script first, or do it by hand?"
    read_first = re.search(r"read (it|the script) first", s.lower())
    assert read_first, "no 'read it first' / 'read the script first' line"
    assert "once published" not in s.lower()  # changed: the repository is public, no waiting
    manual = s.find("archive/refs/tags/v")  # changed: the manual route installs the GitHub archive, not the bare name
    assert manual != -1
    assert s.find(SH_LINE) < s.find(PS_LINE) < manual
    assert read_first.start() < manual
    # Plan 7: the manual route sits inside a fold, so the section's first screen stays short
    folds = re.findall(r"<details[^>]*>.*?</details>", s, re.S)
    assert any("archive/refs/tags/v" in f for f in folds), "the manual archive route is not inside a <details> fold"


def test_the_one_liners_point_at_the_repositorys_own_scripts_and_not_astrals():
    s = start_here()
    assert "install.sh | sh" in s and "intendora.sursora.com/install.sh" in s
    assert s.find("intendora.sursora.com/install") != -1
    assert s.find("intendora.sursora.com/install") < (s.find("astral.sh") if "astral.sh" in s else len(s))


# ---------------------------------------------------------------- install from GitHub, not PyPI (finish-public slice)


def test_install_ps1_holds_one_release_constant_equal_to_the_package_version():
    import tomllib

    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    found = re.findall(r'^\$IntendoraRelease = "([^"]+)"', ps1(), re.M)
    assert found == [version], found


def test_install_ps1_builds_the_archive_target_from_the_release_or_the_version_variable():
    t = ps1()
    assert "https://github.com/alexandrefed/intendora/archive/refs/tags/v" in t
    assert ".tar.gz" in t
    assert re.search(r"intendora @ https://github\.com/alexandrefed/intendora/archive/refs/tags/v\$", t)
    assert "$env:INTENDORA_VERSION" in t and "$IntendoraRelease" in t
    assert "$env:INTENDORA_SOURCE" in t  # still overrides everything


def test_install_ps1_never_installs_the_bare_package_name():
    t = ps1()
    code = "\n".join(ln for ln in t.splitlines() if not ln.strip().startswith("#"))
    assert "intendora==" not in code
    assert not re.search(r"\$package\s*=\s*['\"]intendora['\"]", code)
    assert not re.search(r"uv tool install intendora(\s|$|['\"])", t)
