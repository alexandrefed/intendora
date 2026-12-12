"""Slice 3 of the guided first run: `intendora --help`, the README's Setup and run, and the installers' last step.

Plan sections 6 and 7. Wording is pinned only where a person types or looks for it: command names, the group names "Start here:"
and "Every day:", the one message, the two installer lines. A check that refused everything cannot pass: each must-refuse has a
must-allow beside it (a command that stays listed, a fold that must exist, an installer branch that must still run `start`).
"""

import os
import pathlib
import re
import select
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
README = ROOT / "README.md"
INSTALL_SH = ROOT / "install.sh"
INSTALL_PS1 = ROOT / "install.ps1"
UVX_LINE = "uvx intendora"
SH_LINE = "curl -LsSf https://intendora.sursora.com/install.sh | sh"
PS_LINE = 'powershell -ExecutionPolicy ByPass -c "irm https://intendora.sursora.com/install.ps1 | iex"'

# `service` lands with slice 4b; slice 3 must not depend on it being registered.
LATER = {"service"}


# ----------------------------------------------------------------------------------------------------------- the help text


def intendora(tmp_path, *args):
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "INTENDORA_AGENT", "BROWSER")}
    env.update(
        INTENDORA_HOME=str(tmp_path / "home"),
        HOME=str(tmp_path),
        PYTHONPATH=str(ROOT / "src"),
        INTENDORA_TAILSCALE_APP_BINARY=str(tmp_path / "no-such-tailscale"),  # the real app is never reached
    )
    return subprocess.run(
        [sys.executable, "-m", "intendora.cli", *args], env=env, capture_output=True, text=True, timeout=60, cwd=ROOT
    )


@pytest.fixture
def help_text(tmp_path):
    proc = intendora(tmp_path, "--help")
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def group(text, name):
    """The lines between `<name>:` and the next group heading (a line that ends in a colon at column 0) or the end."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == f"{name}:")
    body = []
    for line in lines[start + 1 :]:
        if re.match(r"^\S.*:$", line):
            break
        body.append(line)
    return "\n".join(body)


def command_words(text):
    """Every command a help line names: `intendora <word>` with one space, and the `a / b` or `a | b` lists after it."""
    words = []
    for m in re.finditer(r"intendora ([a-z][a-z-]*(?:\s*[/|]\s*[a-z][a-z-]*)*)", text):
        words += [w for w in re.split(r"\s*[/|]\s*", m.group(1)) if w]
    return words


def registered(tmp_path):
    """Every registered subcommand, hidden ones included, as argparse itself lists them in its "invalid choice" refusal."""
    proc = intendora(tmp_path, "no-such-command-zz")
    assert proc.returncode == 2, proc.stderr
    m = re.search(r"choose from (.*)\)", proc.stderr)
    assert m, proc.stderr
    return [w.strip().strip("'") for w in m.group(1).split(",")]


def test_the_parsers_helpers_read_what_they_should():
    """Guards the checks below: a parser that found no words would make every 'not listed' pass."""
    sample = "Start here:\n  intendora            the first time\n  intendora connect    connect\nEvery day:\n  intendora done / undo   x\n"
    assert command_words(sample) == ["connect", "done", "undo"]
    assert "connect" in group(sample, "Start here") and "done" not in group(sample, "Start here")


def test_the_help_opens_on_start_here_before_every_day(help_text):
    assert "usage: intendora [command]" in help_text
    assert "Start here:" in help_text and "Every day:" in help_text
    assert help_text.index("Start here:") < help_text.index("Every day:")
    assert "positional arguments" not in help_text, "the help is still argparse's auto-generated command list"


def test_start_here_names_connect_and_demo_and_the_bare_command(help_text):
    first = group(help_text, "Start here")
    assert re.search(r"^\s*intendora\s{2,}\S", first, re.M), "the bare `intendora` line is missing from Start here"
    assert "intendora connect" in first and "intendora demo" in first


def test_start_here_names_the_service_removal_line(help_text):
    first = group(help_text, "Start here")
    assert re.search(r"intendora service --remove\s+stop the service the questions installed", first), first


def test_the_word_share_is_nowhere_in_the_help(help_text):
    assert not re.search(r"\bshare\b", help_text, re.I), "the help still names share"


def test_the_listed_commands_are_the_registered_ones_except_share(help_text, tmp_path):
    """Must-refuse: nothing registered goes unlisted (share excepted). Must-allow: share is still registered, so this is not empty."""
    names = registered(tmp_path)
    assert "share" in names and "connect" in names and len(names) > 10, names
    listed = set(command_words(help_text))
    missing = [n for n in names if n != "share" and n not in listed and n not in LATER]
    assert missing == [], f"registered but not in the help text: {missing}"


def test_every_command_word_in_the_help_parses_with_help_and_exits_zero(help_text, tmp_path):
    names = set(registered(tmp_path))
    words = sorted(set(command_words(help_text)))
    assert {"connect", "demo", "start", "today"} <= set(words), words
    for word in words:
        if word in LATER and word not in names:
            continue  # slice 4b registers it; the next test pins that the skip is only for that
        proc = intendora(tmp_path, word, "--help")
        assert proc.returncode == 0, (word, proc.stderr)
        assert "usage:" in proc.stdout, word


def test_service_is_skipped_above_only_while_it_is_not_registered(help_text, tmp_path):
    if "service" in registered(tmp_path):
        assert intendora(tmp_path, "service", "--help").returncode == 0
    else:
        assert "intendora service --remove" in help_text  # still promised by the help, registered by slice 4b


@pytest.mark.parametrize(
    "command, words",
    [
        ("today", "show the day"),
        ("done", "record a Done"),
        ("backup", "copy the store"),
        ("connect", "connect an AI app"),
    ],
)
def test_each_commands_own_help_keeps_its_description(tmp_path, command, words):
    """The hint of plan 6: dropping `help=` from add_parser must not empty `intendora <command> --help`."""
    proc = intendora(tmp_path, command, "--help")
    assert proc.returncode == 0 and words in " ".join(proc.stdout.split()), proc.stdout


# --------------------------------------------------------------------------------------------------------- README Setup and run


def readme():
    return README.read_text(encoding="utf-8")


def start_here():
    m = re.search(r"^## Setup and run\n(.*?)(?=^## )", readme(), re.M | re.S)
    assert m, "no 'Setup and run' section"
    return m.group(1)


def test_the_first_code_span_is_the_no_key_demo_then_uvx_and_the_two_installers_follow():
    s = start_here()
    assert re.search(r"`([^`]+)`", s).group(1) == "uv run intendora demo"
    assert s.find("`" + UVX_LINE + "`") < s.find(SH_LINE) < s.find(PS_LINE)


def test_the_ai_route_says_it_asks_a_few_questions_before_any_fold():
    s = start_here()
    before_folds = s.split("<details", 1)[0]
    assert re.search(r"asks you a few questions", before_folds, re.I), before_folds
    assert "Set up my Intendora" in s


def test_the_manual_archive_route_sits_inside_a_fold_and_the_first_screen_does_not_carry_it():
    s = start_here()
    folds = re.findall(r"<details[^>]*>.*?</details>", s, re.S)
    assert len(folds) >= 2, "Setup and run needs folds: the script/manual route, and one per place the AI runs"
    assert any("archive/refs/tags/v" in f for f in folds)
    assert "archive/refs/tags/v" not in re.sub(r"<details[^>]*>.*?</details>", "", s, flags=re.S)
    # "What it does for each AI app" is now one fold per place the AI runs; the local apps' fold carries the per-app commands.
    assert any("an ai app on your computer" in f.lower() and "intendora connect claude-code" in f for f in folds)


def test_intendora_share_appears_nowhere_in_the_readme():
    assert not re.search(r"\bintendora share\b", readme())
    assert not re.search(r"uv run intendora share", readme())


def test_the_demo_line_stays_in_setup_and_run():
    assert "uvx intendora demo" in start_here()


# ------------------------------------------------------------------------------------------------------------ the installers


def tail_lines(path):
    return [line.strip() for line in path.read_text().splitlines() if line.strip() and not line.strip().startswith("#")]


def test_install_ps1_runs_the_program_with_no_start_argument():
    code = "\n".join(tail_lines(INSTALL_PS1))
    assert re.search(r"&\s*\$exe\s*(\}|$)", code, re.M) or re.search(r"&\s*\$exe\s*\}", code), code
    assert not re.search(r"&\s*\$exe\s+start", code), "install.ps1 still runs `intendora start`"
    assert not re.search(r"tool run intendora\s+start", code)
    assert "Test-Path $exe" in code and "tool run intendora" in code, "the uv tool run fallback must stay"


def test_install_ps1_closing_line_is_next_time_run_intendora():
    code = "\n".join(tail_lines(INSTALL_PS1))
    assert "Starting Intendora. Next time, run: intendora" in code
    assert "To start it later, run: intendora start" not in code


def test_install_sh_closing_line_is_next_time_run_intendora():
    code = "\n".join(tail_lines(INSTALL_SH))
    assert "Starting Intendora. Next time, run: intendora" in code
    assert "To start it later, run: intendora start" not in code


def stubbed_rig(tmp_path):
    """The install.sh rig of test_install_sh.py, with a uv whose installed `intendora` logs its arguments and whether stdin is a tty."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "install_sh_rig_for_start_here", ROOT / "tests" / "unit" / "test_install_sh.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rig_class = module.Rig

    rig = rig_class(tmp_path)
    stub = (
        "#!/bin/sh\n"
        'printf \'uv[%s] %s\\n\' "$0" "$*" >> "$STUB_LOG"\n'
        'case "$*" in\n'
        '  "tool install"*)\n'
        '    mkdir -p "$HOME/.local/bin"\n'
        "    cat > \"$HOME/.local/bin/intendora\" <<'EOS'\n"
        "#!/bin/sh\n"
        "if [ -t 0 ]; then t=yes; else t=no; fi\n"
        'printf \'intendora args=[%s] stdin_tty=%s\\n\' "$*" "$t" >> "$STUB_LOG"\n'
        "EOS\n"
        '    chmod +x "$HOME/.local/bin/intendora"\n'
        "    ;;\n"
        "esac\n"
        "exit 0\n"
    )
    (rig.bin / "uv").write_text(stub)
    (rig.bin / "uv").chmod(0o755)
    return rig


def run_on_a_terminal(rig, *args, timeout=60):
    """Runs install.sh as `curl ... | sh` does on a terminal: its stdout is a terminal, its stdin is a pipe, /dev/tty exists."""
    import pty

    r, w = os.pipe()
    pid, master = pty.fork()
    if pid == 0:  # the child: a session leader whose controlling terminal is the pty
        try:
            os.dup2(r, 0)
            os.execve(
                "/bin/sh",
                ["/bin/sh", str(INSTALL_SH), *args],
                {"PATH": str(rig.bin), "HOME": str(rig.home), "STUB_LOG": str(rig.log), "TERM": "dumb"},
            )
        finally:
            os._exit(127)
    os.close(r)
    os.close(w)
    out = b""
    while True:
        ready, _, _ = select.select([master], [], [], timeout)
        if not ready:
            os.kill(pid, 9)
            raise AssertionError(f"install.sh on a terminal printed nothing for {timeout} s: {out!r}")
        try:
            chunk = os.read(master, 4096)
        except OSError:  # EIO: the child closed the terminal
            break
        if not chunk:
            break
        out += chunk
    _, status = os.waitpid(pid, 0)
    return os.waitstatus_to_exitcode(status), out.decode(errors="replace")


def intendora_calls(rig):
    return [line for line in rig.lines() if line.startswith("intendora args=")]


def test_the_rig_runs_the_installer_on_a_terminal_and_records_the_program_it_starts(tmp_path):
    """Guards the two checks below: a rig that recorded nothing would make 'not start' pass."""
    rig = stubbed_rig(tmp_path)
    code, out = run_on_a_terminal(rig)
    assert code == 0, out
    assert len(intendora_calls(rig)) == 1, rig.lines()


def test_on_a_terminal_it_runs_intendora_with_no_argument_and_the_terminal_as_input(tmp_path):
    rig = stubbed_rig(tmp_path)
    code, out = run_on_a_terminal(rig)
    assert code == 0, out
    assert intendora_calls(rig) == ["intendora args=[] stdin_tty=yes"], rig.lines()
    assert "Starting Intendora. Next time, run: intendora" in out


def test_on_a_terminal_with_no_browser_it_still_starts_without_questions(tmp_path):
    rig = stubbed_rig(tmp_path)
    code, out = run_on_a_terminal(rig, "--no-browser")
    assert code == 0, out
    [call] = intendora_calls(rig)
    assert re.fullmatch(r"intendora args=\[start --no-browser\] stdin_tty=\w+", call), call


def test_without_a_terminal_it_runs_start(tmp_path):
    rig = stubbed_rig(tmp_path)
    proc = rig.run()  # its stdout is a pipe, as in a script or a service
    assert proc.returncode == 0, proc.stderr
    [call] = intendora_calls(rig)
    assert call.startswith("intendora args=[start]"), call
    assert "Starting Intendora. Next time, run: intendora" in proc.stdout + proc.stderr


def test_install_sh_tests_a_terminal_by_stdout_and_dev_tty():
    code = "\n".join(tail_lines(INSTALL_SH))
    assert re.search(r"\[ -t 1 \]\s*&&\s*\[ -r /dev/tty \]", code), "no `[ -t 1 ] && [ -r /dev/tty ]` test"
    assert "</dev/tty" in code
