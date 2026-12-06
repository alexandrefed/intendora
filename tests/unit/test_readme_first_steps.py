"""The README's first steps for a person who has never opened a terminal (persona runs 02, 07, 08, 10; the checks are text checks).

The section read is "Setup and run" (the no-key demo first, then the AI route). The words looked for are plain ones (a program name, a place, a system), so the owner can reword around
them. The allowed twin pins that the first command and the one-line installers stay where the older checks put them.
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
README = ROOT / "README.md"
UVX_LINE = "`uvx intendora`"  # backticked so `uvx intendora demo` is not mistaken for it
DEMO_LINE = "uv run intendora demo"
SH_LINE = "curl -LsSf https://intendora.sursora.com/install.sh | sh"


def start_here():
    m = re.search(r"^## Setup and run\n(.*?)(?=^## )", README.read_text(), re.M | re.S)
    assert m, "no 'Setup and run' section"
    return m.group(1)


def outside_folds(text):
    return re.sub(r"<details.*?</details>", "", text, flags=re.S)


def test_the_readme_says_how_to_open_a_terminal_on_windows(tmp_path):
    """Red today (run 02): the section says "In a terminal" and never how to open one."""
    section = start_here()
    assert re.search(
        r"Windows[^\n]{0,160}(Start menu|Start button|press the Windows key)[^\n]{0,120}(PowerShell|Terminal)", section
    ) or re.search(
        r"(PowerShell|Terminal)[^\n]{0,120}Windows[^\n]{0,80}(Start menu|Start button|Windows key)", section
    ), "no line on opening PowerShell or Terminal on Windows"


def test_the_readme_says_how_to_open_a_terminal_on_macos():
    """Red today (run 02): same, for the Mac (Spotlight, or Applications then Utilities)."""
    section = start_here()
    assert re.search(r"(macOS|Mac)[^\n]{0,200}(Spotlight|Command[- ]Space|Utilities)", section) or re.search(
        r"(Spotlight|Command[- ]Space|Utilities)[^\n]{0,200}Terminal", section
    ), "no line on opening Terminal on a Mac"


def test_a_linux_server_line_sits_under_the_uvx_line_and_gives_the_curl_installer():
    """Red today (run 08): `uvx: command not found` on a fresh server and the README's next line does not say the server one."""
    section = start_here()
    at = section.find(UVX_LINE)
    assert at >= 0
    paragraphs = [p for p in re.split(r"\n\s*\n", section) if SH_LINE in p and re.search(r"server", p, re.IGNORECASE)]
    assert paragraphs, "no paragraph that names a Linux server and the curl installer"
    server_at = section.find(paragraphs[0])
    assert at < server_at < section.find("irm https://intendora.sursora.com/install.ps1"), (
        "the server line is not under `uvx intendora`"
    )
    assert re.search(r"Linux", paragraphs[0])


def test_the_readme_lists_the_supported_systems():
    """Red today (run 10): nowhere does the README say which systems it runs on."""
    section = start_here()
    found = re.search(r"Supported[^\n]*", section)
    assert found, "no 'Supported' line in Setup and run"
    line = found.group(0)
    assert "macOS" in line and "Linux" in line and "Windows" in line and "64-bit" in line, line


def test_the_chatgpt_free_line_stands_beside_the_ai_list_and_not_in_a_fold():
    """Red today (run 07): "ChatGPT Free ... do not accept connectors" is only in a folded paragraph, found after a detour."""
    visible = outside_folds(start_here())
    paragraphs = [p for p in re.split(r"\n\s*\n", visible) if re.search(r"ChatGPT Free", p)]
    assert paragraphs, "the ChatGPT Free line is not outside the folds of Setup and run"
    assert re.search(r"connector", paragraphs[0], re.IGNORECASE), paragraphs[0]


def test_the_first_command_and_the_one_line_installers_are_still_there():
    """The allowed twin (passes today): the additions leave the first command and both installers in the section."""
    section = start_here()
    assert re.search(r"`([^`]+)`", section).group(1) == DEMO_LINE  # the no-key demo first
    assert UVX_LINE in section
    assert SH_LINE in section and "irm https://intendora.sursora.com/install.ps1 | iex" in section
