"""The one-line installer for macOS and Linux (`install.sh`), run for real with stub commands.

Arguments and variables the builder must honour:
  --version <x>        or INTENDORA_VERSION=<x>   pins the release: the GitHub archive of tag v<x> (never PyPI)
  INTENDORA_SOURCE=<s> replaces the package (`git+https://...` or a local path)
  --no-browser         is passed on to `intendora start`
After `uv tool install`, the installer runs `uv tool update-shell`, then starts `intendora start` (the stub
`intendora` that the stub `uv tool install` puts in $HOME/.local/bin, or `uv tool run intendora start`).
A platform that cannot run Intendora (musl, an unknown system or processor) is refused before anything is fetched.
Platform is read with `uname -s`, `uname -m`, and musl with `ldd --version` or a /lib/ld-musl-* file.
"""

import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
SCRIPT = ROOT / "install.sh"
BASICS = (
    "sh",
    "mkdir",
    "chmod",
    "cat",
    "rm",
    "mktemp",
    "dirname",
    "basename",
    "tr",
    "sed",
    "grep",
    "head",
    "tail",
    "id",
    "env",
    "ln",
    "cp",
    "mv",
    "touch",
    "awk",
    "cut",
    "sort",
    "expr",
    "date",
    "sleep",
    "wc",
    "tee",
    "test",
)

FAKE_UV_INSTALLER = """#!/bin/sh
mkdir -p "$HOME/.local/bin"
cat > "$HOME/.local/bin/uv" <<'UV'
#!/bin/sh
printf 'uv[%s] %s\\n' "$0" "$*" >> "$STUB_LOG"
case "$*" in
  "tool install"*)
    mkdir -p "$HOME/.local/bin"
    printf '#!/bin/sh\\nprintf "intendora %%s\\\\n" "$*" >> "$STUB_LOG"\\n' > "$HOME/.local/bin/intendora"
    chmod +x "$HOME/.local/bin/intendora"
    ;;
esac
exit 0
UV
chmod +x "$HOME/.local/bin/uv"
"""

STUB_UV_ON_PATH = """#!/bin/sh
printf 'uv[%s] %s\\n' "$0" "$*" >> "$STUB_LOG"
case "$*" in
  "tool install"*)
    mkdir -p "$HOME/.local/bin"
    printf '#!/bin/sh\\nprintf "intendora %%s\\\\n" "$*" >> "$STUB_LOG"\\n' > "$HOME/.local/bin/intendora"
    chmod +x "$HOME/.local/bin/intendora"
    ;;
esac
exit 0
"""


PINNED_SH_SHA256 = "b8e6c43099ee9f9a550984d3ad56948457c689e7a99c090b35377234ac241491"  # astral.sh/uv/0.12.23/install.sh


def archive(version):
    """The one install target: the GitHub source archive of a release tag (the package is not on PyPI)."""
    return f"intendora @ https://github.com/alexandrefed/intendora/archive/refs/tags/v{version}.tar.gz"


def release_constant():
    m = re.search(r'^INTENDORA_RELEASE="([^"]+)"', SCRIPT.read_text(), re.M)
    assert m, 'install.sh has no line INTENDORA_RELEASE="<version>"'
    return m.group(1)


def stub(directory, name, body):
    path = directory / name
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)


class Rig:
    def __init__(self, tmp_path):
        self.bin = tmp_path / "bin"
        self.home = tmp_path / "home"
        self.log = tmp_path / "log.txt"
        self.bin.mkdir()
        self.home.mkdir()
        self.log.write_text("")
        for name in BASICS:
            found = shutil.which(name)
            if found and not (self.bin / name).exists():
                (self.bin / name).symlink_to(found)
        fake = tmp_path / "fake-uv-installer.sh"
        fake.write_text(FAKE_UV_INSTALLER)
        # curl and wget print the fake uv installer for Astral's address and record every call
        fetch = (
            'printf "%s %s\\n" "$(basename "$0")" "$*" >> "$STUB_LOG"\n'
            'case "$*" in *astral.sh/uv/*) cat "' + str(fake) + '";; *) echo "# nothing";; esac\n'
        )
        stub(self.bin, "curl", fetch)
        # the machine's own hash tool is replaced by one that reports STUB_HASH (default: the pinned hash), so the
        # fake installer "downloads" as the pinned one; the real-hash checks below use the real tool instead
        stub(self.bin, "sha256sum", 'printf "%s  %s\\n" "${STUB_HASH:-' + PINNED_SH_SHA256 + '}" "$1"\n')
        self.uname("Linux", "x86_64")
        self.ldd_glibc()

    def uname(self, system, machine):
        stub(
            self.bin,
            "uname",
            f'case "$1" in -s) echo {system};; -m) echo {machine};; -sm) echo "{system} {machine}";; *) echo {system};; esac\n',
        )

    def ldd_glibc(self):
        stub(self.bin, "ldd", 'echo "ldd (GNU libc) 2.36"\n')

    def ldd_musl(self):
        stub(self.bin, "ldd", 'echo "musl libc (x86_64)" >&2\necho "Version 1.2.4" >&2\nexit 1\n')

    def uv_on_path(self):
        (self.bin / "uv").write_text(STUB_UV_ON_PATH)
        (self.bin / "uv").chmod(0o755)

    def run(self, *args, env=None, script=SCRIPT):
        full = {"PATH": str(self.bin), "HOME": str(self.home), "STUB_LOG": str(self.log), "TERM": "dumb"}
        full.update(env or {})
        proc = subprocess.run(
            ["/bin/sh", str(script), *args], env=full, capture_output=True, text=True, timeout=60, cwd=str(self.home)
        )
        return proc  # noqa: RET504

    def lines(self):
        return [line for line in self.log.read_text().splitlines() if line.strip()]

    def uv_calls(self):
        return [line for line in self.lines() if line.startswith("uv[")]

    def uv_calls_plain(self):
        """uv_calls() with ` --upgrade` removed: the older checks name the package, not the flag."""
        return [line.replace(" --upgrade", "") for line in self.uv_calls()]

    def fetched(self):
        return [line for line in self.lines() if line.startswith(("curl ", "wget "))]


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path)


def test_the_stub_rig_itself_records_calls_and_runs_the_fake_installer(rig):
    """Guards the checks below: a rig that never records would make every 'not called' pass."""
    rig.uv_on_path()
    subprocess.run(
        ["uv", "tool", "install", "x"],
        env={"PATH": str(rig.bin), "HOME": str(rig.home), "STUB_LOG": str(rig.log)},
        check=True,
    )
    assert rig.uv_calls() == [f"uv[{rig.bin}/uv] tool install x"]
    assert (rig.home / ".local" / "bin" / "intendora").exists()


# ---------------------------------------------------------------- shape of the file


def text():
    assert SCRIPT.exists(), "install.sh is not at the repository root"
    return SCRIPT.read_text()


def code_lines():
    return [line for line in text().splitlines() if line.strip() and not line.strip().startswith("#")]


def test_the_install_script_exists_and_is_valid_shell():
    assert SCRIPT.exists(), "install.sh is not at the repository root"
    assert subprocess.run(["/bin/sh", "-n", str(SCRIPT)], capture_output=True).returncode == 0


def test_the_whole_body_is_in_a_function_called_on_the_last_line():
    last = code_lines()[-1].strip()
    m = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)(\s+"\$@")?', last)
    assert m, f"the last line must only call the main function, it is: {last!r}"
    name = m.group(1)
    body = code_lines()
    first_call = next(i for i, line in enumerate(body) if re.match(rf"\s*{name}(\s|$)", line) and "()" not in line)
    assert first_call == len(body) - 1, "the function is also called before the last line"
    assert re.search(rf"^\s*(function\s+)?{name}\s*\(\)\s*\{{?", text(), re.M), f"{name} is not defined as a function"


def test_it_stops_on_the_first_error_and_unset_variable():
    assert re.search(r"^\s*set\s+-[a-z]*e[a-z]*u|^\s*set\s+-[a-z]*u[a-z]*e", text(), re.M)


def test_downloads_fail_on_http_errors_and_fall_back_to_wget():
    t = text()
    assert "curl -fsSL" in t
    assert "wget" in t
    assert not re.search(r"curl\s+-[a-zA-Z]*k|--insecure", t)  # must-allow side: no switched-off certificate checks


def test_it_never_asks_for_administrator_rights():
    assert not re.search(r"\bsudo\b|\bdoas\b|\bsu\s+-", text())


def test_uvs_installer_comes_from_astral_with_a_pinned_version():
    assert re.search(r"https://astral\.sh/uv/\d+\.\d+\.\d+/install\.sh", text())
    assert not re.search(r"https://astral\.sh/uv/install\.sh", text())


def test_it_installs_a_tool_not_only_a_one_off_run_and_updates_the_shell():
    t = text()
    assert "tool install" in t
    assert "tool update-shell" in t


def test_after_installing_uv_it_names_uv_by_its_full_path():
    assert re.search(r"(\$HOME|\$\{HOME\})/\.local/bin/uv", text())


# ---------------------------------------------------------------- behaviour


def test_uv_already_there_means_no_uv_download_and_the_package_is_installed_then_started(rig):
    rig.uv_on_path()
    proc = rig.run()
    assert proc.returncode == 0, proc.stderr
    assert not any("astral.sh" in line for line in rig.fetched())
    installs = [line for line in rig.uv_calls_plain() if " tool install " in line]
    assert len(installs) == 1 and installs[0].endswith(f" tool install {archive(release_constant())}"), installs
    assert any(" tool update-shell" in line for line in rig.uv_calls_plain())
    lines = rig.lines()
    install_at = next(i for i, line in enumerate(lines) if " tool install " in line)
    assert any(re.search(r"intendora\b.*\bstart\b", line) for line in lines[install_at + 1 :]), lines


def test_no_uv_means_astrals_installer_is_fetched_and_uv_is_called_by_full_path(rig):
    proc = rig.run()
    assert proc.returncode == 0, proc.stderr
    assert any(re.search(r"https://astral\.sh/uv/\d+\.\d+\.\d+/install\.sh", line) for line in rig.fetched())
    full = f"uv[{rig.home}/.local/bin/uv] tool install"
    assert any(line.startswith(full) for line in rig.uv_calls_plain()), rig.uv_calls_plain()
    assert all(line.startswith(f"uv[{rig.home}/.local/bin/uv]") for line in rig.uv_calls_plain())


def test_without_curl_wget_does_the_fetching(rig):
    (rig.bin / "curl").unlink()
    fake = rig.bin.parent / "fake-uv-installer.sh"
    stub(rig.bin, "wget", 'printf "wget %s\\n" "$*" >> "$STUB_LOG"\ncat "' + str(fake) + '"\n')
    proc = rig.run()
    assert proc.returncode == 0, proc.stderr
    assert any(line.startswith("wget ") and "astral.sh/uv/" in line for line in rig.lines())
    assert any(" tool install" in line for line in rig.uv_calls_plain())


def test_with_neither_curl_nor_wget_it_refuses_plainly_and_installs_nothing(rig):
    (rig.bin / "curl").unlink()
    proc = rig.run()
    assert proc.returncode != 0
    assert "curl" in (proc.stdout + proc.stderr).lower()
    assert rig.uv_calls_plain() == []


@pytest.mark.parametrize(
    "system, machine, musl, word",
    [
        ("Linux", "x86_64", True, "musl"),
        ("Linux", "mips", False, "mips"),
        ("FreeBSD", "x86_64", False, "FreeBSD"),
    ],
)
def test_an_unsupported_platform_is_refused_by_name_with_the_manual_route_and_nothing_is_installed(
    rig, system, machine, musl, word
):
    rig.uname(system, machine)
    if musl:
        rig.ldd_musl()
    proc = rig.run()
    said = proc.stdout + proc.stderr
    assert proc.returncode != 0
    assert word.lower() in said.lower(), said
    assert "uv tool install" in said and "archive/refs/tags/v" in said, said
    assert "uv tool install intendora\n" not in said + "\n" and "install intendora ." not in said, said
    assert rig.fetched() == [] and rig.uv_calls_plain() == []
    assert not (rig.home / ".local").exists()


@pytest.mark.parametrize(
    "system, machine",
    [("Darwin", "arm64"), ("Darwin", "x86_64"), ("Linux", "x86_64"), ("Linux", "aarch64")],
)
def test_the_supported_platforms_go_through(rig, system, machine):
    rig.uname(system, machine)
    rig.uv_on_path()
    proc = rig.run()
    assert proc.returncode == 0, proc.stderr
    assert any(f" tool install {archive(release_constant())}" in line for line in rig.uv_calls_plain())


def test_the_version_variable_pins_the_package(rig):
    rig.uv_on_path()
    proc = rig.run(env={"INTENDORA_VERSION": "1.2.3"})
    assert proc.returncode == 0, proc.stderr
    assert any(line.endswith(f" tool install {archive('1.2.3')}") for line in rig.uv_calls_plain()), (
        rig.uv_calls_plain()
    )


def test_the_version_argument_pins_the_package_too(rig):
    rig.uv_on_path()
    proc = rig.run("--version", "1.2.3")
    assert proc.returncode == 0, proc.stderr
    assert any(line.endswith(f" tool install {archive('1.2.3')}") for line in rig.uv_calls_plain()), (
        rig.uv_calls_plain()
    )


def test_the_source_variable_replaces_the_package_for_use_before_publication(rig):
    rig.uv_on_path()
    proc = rig.run(env={"INTENDORA_SOURCE": "git+https://example.invalid/x.git"})
    assert proc.returncode == 0, proc.stderr
    installs = [line for line in rig.uv_calls_plain() if " tool install " in line]
    assert len(installs) == 1 and installs[0].endswith(" tool install git+https://example.invalid/x.git"), installs
    assert "github.com/alexandrefed/intendora/archive" not in installs[0]


def test_a_local_path_works_as_the_source(rig, tmp_path):
    rig.uv_on_path()
    proc = rig.run(env={"INTENDORA_SOURCE": str(tmp_path)})
    assert proc.returncode == 0, proc.stderr
    assert any(line.endswith(f" tool install {tmp_path}") for line in rig.uv_calls_plain()), rig.uv_calls_plain()


def test_no_browser_is_passed_on_to_start(rig):
    rig.uv_on_path()
    proc = rig.run("--no-browser")
    assert proc.returncode == 0, proc.stderr
    assert any(re.search(r"intendora\b.*\bstart\b.*--no-browser", line) for line in rig.lines()), rig.lines()


def test_a_failing_uv_install_stops_the_script_with_a_non_zero_exit(rig):
    assert SCRIPT.exists(), "install.sh is not at the repository root"
    stub(rig.bin, "uv", 'printf "uv[%s] %s\\n" "$0" "$*" >> "$STUB_LOG"\nexit 3\n')
    proc = rig.run()
    assert proc.returncode != 0
    assert not any(re.search(r"intendora\b.*\bstart\b", line) for line in rig.lines())


# ---------------------------------------------------------------- running the one line again updates (release-public slice)


def test_the_install_is_an_upgrade_so_the_same_line_updates_an_existing_install():
    assert re.search(r"tool install\s+--upgrade\b", text()), "install.sh must call `uv tool install --upgrade`"


def test_a_second_run_with_an_existing_install_calls_tool_install_upgrade(rig):
    rig.uv_on_path()
    (rig.home / ".local" / "bin").mkdir(parents=True)
    existing = rig.home / ".local" / "bin" / "intendora"
    existing.write_text('#!/bin/sh\nprintf "old intendora %s\\n" "$*" >> "$STUB_LOG"\n')
    existing.chmod(0o755)
    proc = rig.run()
    assert proc.returncode == 0, proc.stderr
    installs = [line for line in rig.uv_calls() if " tool install " in line]
    assert len(installs) == 1, installs
    assert installs[0].endswith(f" tool install --upgrade {archive(release_constant())}"), installs


def test_upgrade_comes_with_a_pinned_version_and_with_a_source(rig):
    rig.uv_on_path()
    assert rig.run("--version", "1.2.3").returncode == 0
    assert any(line.endswith(f" tool install --upgrade {archive('1.2.3')}") for line in rig.uv_calls()), rig.uv_calls()
    rig.log.write_text("")
    assert rig.run(env={"INTENDORA_SOURCE": "git+https://example.invalid/x.git"}).returncode == 0
    assert any(line.endswith(" tool install --upgrade git+https://example.invalid/x.git") for line in rig.uv_calls())


# ---------------------------------------------------------------- install from GitHub, not PyPI (finish-public slice)


def test_install_sh_holds_one_release_constant_equal_to_the_package_version():
    import tomllib

    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert len(re.findall(r'^INTENDORA_RELEASE="', text(), re.M)) == 1
    assert release_constant() == version


def test_the_default_target_is_the_release_archive_and_never_a_bare_package_name(rig):
    rig.uv_on_path()
    proc = rig.run()
    assert proc.returncode == 0, proc.stderr
    installs = [line for line in rig.uv_calls() if " tool install " in line]
    assert len(installs) == 1, installs
    assert installs[0].endswith(f" tool install --upgrade {archive(release_constant())}"), installs
    assert "intendora==" not in installs[0]


def test_an_explicit_version_uses_the_same_archive_form_with_that_tag(rig):
    rig.uv_on_path()
    assert rig.run("--version", "9.8.7").returncode == 0
    assert rig.run(env={"INTENDORA_VERSION": "9.8.7"}).returncode == 0
    installs = [line for line in rig.uv_calls() if " tool install " in line]
    assert len(installs) == 2 and all(i.endswith(f" {archive('9.8.7')}") for i in installs), installs


def test_the_source_variable_still_wins_over_the_version_and_the_release(rig):
    rig.uv_on_path()
    proc = rig.run("--version", "9.8.7", env={"INTENDORA_SOURCE": "git+https://example.invalid/x.git"})
    assert proc.returncode == 0, proc.stderr
    installs = [line for line in rig.uv_calls() if " tool install " in line]
    assert len(installs) == 1 and installs[0].endswith(" tool install --upgrade git+https://example.invalid/x.git"), (
        installs
    )


def test_the_script_text_never_names_the_bare_package_to_install():
    code = "\n".join(code_lines())
    assert "intendora==" not in code
    assert not re.search(r'package="intendora"', code)
    assert not re.search(r"uv tool install intendora(\s|$|\")", text())


# ---------------------------------------------------------------- uv's installer is verified before it runs (open-source extras)


def test_the_pinned_installer_hash_is_held_next_to_the_version_and_is_64_hex():
    t = text()
    m = re.search(r'^UV_INSTALLER_SHA256="([0-9a-f]{64})"', t, re.M)
    assert m, 'install.sh has no line UV_INSTALLER_SHA256="<64 hex>"'
    assert m.group(1) == PINNED_SH_SHA256
    version_at = t.index('UV_VERSION="')
    assert 0 < t.index("UV_INSTALLER_SHA256=") - version_at < 400, "the hash is not next to the version"
    assert "renovate" in t[: t.index("UV_VERSION=")].splitlines()[-1]
    assert re.search(r"hash changes with the version", t, re.I), "no note that the hash changes with the version"


def test_a_download_that_matches_the_pinned_hash_is_run(rig):
    proc = rig.run()
    assert proc.returncode == 0, proc.stderr
    assert any(line.startswith(f"uv[{rig.home}/.local/bin/uv] tool install") for line in rig.uv_calls_plain())


def test_a_download_that_does_not_match_is_refused_and_nothing_is_installed(rig, tmp_path):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    proc = rig.run(env={"STUB_HASH": "0" * 64, "TMPDIR": str(scratch)})
    said = proc.stdout + proc.stderr
    assert proc.returncode != 0
    assert "did not match" in said and "nothing was installed" in said, said
    assert "uv tool install" in said and "archive/refs/tags/v" in said, said  # the by-hand route
    assert rig.uv_calls_plain() == []
    assert not (rig.home / ".local").exists(), "the downloaded installer was run"
    assert list(scratch.iterdir()) == [], "the temporary download was left behind"


def test_the_real_hash_tool_refuses_the_fake_installer_and_accepts_it_once_pinned(rig, tmp_path):
    real = shutil.which("sha256sum") or shutil.which("shasum")
    assert real, "no hash tool on this machine"
    (rig.bin / "sha256sum").unlink()
    if shutil.which("sha256sum"):
        (rig.bin / "sha256sum").symlink_to(shutil.which("sha256sum"))
    else:
        stub(rig.bin, "shasum", f'exec "{real}" "$@"\n')
    refused = rig.run()
    assert refused.returncode != 0 and "did not match" in refused.stdout + refused.stderr
    assert rig.uv_calls_plain() == []
    import hashlib

    fake_hash = hashlib.sha256((tmp_path / "fake-uv-installer.sh").read_bytes()).hexdigest()
    pinned_copy = tmp_path / "install-pinned-to-fake.sh"
    pinned_copy.write_text(text().replace(PINNED_SH_SHA256, fake_hash))
    accepted = rig.run(script=pinned_copy)
    assert accepted.returncode == 0, accepted.stderr
    assert any(line.startswith(f"uv[{rig.home}/.local/bin/uv] tool install") for line in rig.uv_calls_plain())


def test_without_sha256sum_shasum_does_the_hashing(rig):
    (rig.bin / "sha256sum").unlink()
    stub(
        rig.bin,
        "shasum",
        f'printf "%s  %s\\n" "${{STUB_HASH:-{PINNED_SH_SHA256}}}" "$3"\nprintf "shasum %s\\n" "$*" >> "$STUB_LOG"\n',
    )
    proc = rig.run()
    assert proc.returncode == 0, proc.stderr
    assert any(line.startswith("shasum -a 256 ") for line in rig.lines()), rig.lines()
    refused = rig.run(env={"STUB_HASH": "f" * 64})
    assert refused.returncode != 0 and "did not match" in refused.stdout + refused.stderr


def test_with_no_hash_tool_at_all_it_refuses_and_installs_nothing(rig):
    (rig.bin / "sha256sum").unlink()
    proc = rig.run()
    assert proc.returncode != 0
    assert "nothing was installed" in proc.stdout + proc.stderr
    assert rig.uv_calls_plain() == []
    assert not (rig.home / ".local").exists()


def test_with_no_hash_tool_it_says_so_plainly_and_does_not_call_it_a_mismatch(rig):
    (rig.bin / "sha256sum").unlink()
    proc = rig.run()
    said = proc.stdout + proc.stderr
    assert proc.returncode == 1
    assert "no tool to check the download" in said and "was not run" in said, said
    assert "did not match" not in said, said
    assert "uv tool install" in said and "archive/refs/tags/v" in said, said
    assert rig.uv_calls_plain() == []


def test_it_says_the_command_works_in_a_new_terminal_before_it_starts_intendora():
    lines = text().splitlines()
    said = [i for i, line in enumerate(lines) if "The intendora command works in a new terminal" in line]
    start = [i for i, line in enumerate(lines) if line.lstrip().startswith("say") and "Starting Intendora" in line]
    assert said and start and said[0] < start[0]
    assert "reload" in lines[said[0]]


def test_the_readme_says_curl_must_be_installed_first():
    readme = (pathlib.Path(__file__).resolve().parent.parent.parent / "README.md").read_text(encoding="utf-8")
    assert "curl must be installed first" in readme
