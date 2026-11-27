"""finish-public slice: the README, facts only (no wording is pinned beyond the commands and names a person types)."""

import pathlib
import re
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
README = ROOT / "README.md"
RELEASE = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
ARCHIVE_FORM = f"archive/refs/tags/v{RELEASE}.tar.gz"
RAW = "https://raw.githubusercontent.com/alexandrefed/intendora/main/"


def text():
    return README.read_text(encoding="utf-8")


def first_screen():
    t = text()
    heads = list(re.finditer(r"^## ", t, re.M))
    assert len(heads) >= 2, "the README needs at least two `## ` headings"
    return t[: heads[1].start()]


def test_nothing_says_the_package_is_not_published_yet():
    t = text().lower()
    assert "once published" not in t and "(coming)" not in t and "until the package is on pypi" not in t


def test_no_command_installs_the_bare_package_name_from_an_index():
    t = text()
    assert not re.search(r"uv tool install intendora(?![\w@ /.-])", t), "bare `uv tool install intendora`"
    assert not re.search(r"uv tool install intendora\s*[`\n]", t)
    assert "pip install intendora" not in t
    for m in re.finditer(r"uvx intendora", t):
        assert "--from" in t[max(0, m.start() - 20) : m.end() + 120] or False, "uvx intendora without --from a GitHub archive"
    for m in re.finditer(r"uvx\b[^\n`]*\bintendora\b", t):
        line = m.group(0)
        assert "--from" in line and ("github.com/alexandrefed/intendora/archive" in line or "." in line.split("--from")[1].split()[0]), line


def test_the_first_screen_has_both_one_line_installers():
    s = first_screen()
    assert RAW + "install.sh" in s and RAW + "install.ps1" in s


def test_the_first_screen_has_connect_share_and_the_one_message():
    s = first_screen()
    assert "intendora connect" in s
    assert "intendora share" in s
    assert "Set up my Intendora" in s


def test_the_manual_route_uses_the_archive_of_the_current_release():
    t = text()
    assert ARCHIVE_FORM in t, f"no manual route with {ARCHIVE_FORM}"
    for m in re.finditer(r"archive/refs/tags/v([\w.\-]+?)\.tar\.gz", t):
        assert m.group(1) == RELEASE, f"a manual route names release {m.group(1)}, the package is {RELEASE}"
    assert re.search(r"intendora @ https://github\.com/alexandrefed/intendora/archive/refs/tags/v", t)


def test_a_reference_or_commands_heading_follows_the_first_screen():
    t = text()
    after = t[len(first_screen()) :]
    heads = re.findall(r"^## (.+)$", after, re.M)
    assert any(re.search(r"Reference|Commands", h) for h in heads), heads


def test_the_first_screen_is_not_the_technical_part():
    s = first_screen()
    for technical in ("intendora-grid/1", "--allow-host", "INTENDORA_OAUTH_STATE_DIR", "--person-device"):
        assert technical not in s, technical
