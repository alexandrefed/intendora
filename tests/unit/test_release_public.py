"""The release script `scripts/release-public.sh <version> [--dry-run]`, run for real against throwaway repositories.

Contract the builder must honour (decided by the app's owner lane; the rest is pinned below):
  * run from inside the source repository (the working directory is the source), executable, POSIX sh or bash;
  * `INTENDORA_PUBLIC_REMOTE` names the public repository (a path or URL); unset -> refuses and names the variable;
  * the export is `git archive` of the tag `v<version>`, which must exist and be an ancestor of (or equal to) `main`;
    `.gitattributes` `export-ignore` decides what leaves; the working tree is never read;
  * the exported tree (not a clone, not the working tree) is scanned: `gitleaks dir`, and these personal-data rules,
    which are named in the refusal with the file's path relative to the export, never with the matched text:
      private-address  any 100.a.b.c address except exactly 100.64.0.9 (the one invented address the forbidden-words
                       test allows; that test's only other exception is a path skip, and no file needs it today)
      home-path        a path under the fleet machines' home folders
      goal-text        the owner's centre-goal sentence
      task-id          the word task (any case), a space and 8 hex digits
      secrets-tool     a line that runs the fleet's secret injector
      internal-agent-name, private-planning-path, private-spec-path, private-user-data, private-prompt-file,
      private-review-path   the name of the agent that plans the build and the paths of the private planning repository
  * a refusal exits non-zero and pushes nothing; the remote's branch is `main`;
  * a temp clone of the remote gets the whole tree replaced by the export and ONE commit "Intendora <version>" on top
    of the previous public commit (a root commit when the remote is empty); plain push, never a force;
  * `--dry-run` does everything but push and prints the commit it would push (its subject line).
Identity for the new commit comes from GIT_AUTHOR_* / GIT_COMMITTER_* when set (the tests set them and give git an empty HOME).
"""

import os
import pathlib
import re
import shutil
import subprocess
import tarfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
SCRIPT = ROOT / "scripts" / "release-public.sh"

needs_private_attributes = pytest.mark.skipif(
    not (pathlib.Path(__file__).resolve().parents[2] / ".gitattributes").exists(),
    reason=".gitattributes (which marks what stays home) is itself left out of the public tree",
)
needs_gitleaks = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is not installed")

# Assembled from pieces so this file never holds what the export scan refuses.
PLAN_DIR = "." + "planning"  # the private planning folder, spelled in pieces so the export scan finds nothing here
REVIEWS_DIR = "docs/" + "reviews"
GOAL = "Mu" + "tora serving 1 million users who enjoy it and whose lives it improves"
PLANTED = {
    "private-address": "x = '100." + "77.8.9'\n",
    "home-path": "p = '/home/" + "alex/notes'\n",
    "home-path-mac": "p = '/Users/" + "alex/Desktop/x'\n",
    "goal-text": "goal = '" + GOAL + "'\n",
    "task-id": "# see task " + "6573ebdd for why\n",
    "secrets-tool": "run: infisical" + "-run -p /x -- ./go\n",
    "task-id-capital": "# Task " + "6573ebdd, node x\n",
    "internal-agent-name": "# Test fix for ji" + "mmy\n",
    "for-agent-note": "# see for-ji" + "mmy.md\n",
    "private-planning-path": "# plan: ." + "planning/2026-11-28-x.md\n",
    "private-spec-path": "# spec: _" + "bmad-output/prd.md\n",
    "private-user-data": "# data: user" + "-one/grid.md\n",
    "private-prompt-file": "# see NEXT" + "-PROMPT.md\n",
    "private-review-path": "# review: docs/" + "reviews/x.md\n",
}
RULE_OF = {
    "home-path-mac": "home-path",
    "task-id-capital": "task-id",
    "for-agent-note": "internal-agent-name",
}
SECRET_BITS = {
    "private-address": "100." + "77.8.9",
    "home-path": "alex/notes",
    "home-path-mac": "alex/Desktop",
    "goal-text": "1 million users",
    "task-id": "6573ebdd",
    "task-id-capital": "6573ebdd",
    "secrets-tool": "-run -p",
    "internal-agent-name": "Test fix for",
    "for-agent-note": "for-ji" + "mmy.md",
    "private-planning-path": "2026-11-28-x.md",
    "private-spec-path": "bmad-output",
    "private-user-data": "grid.md",
    "private-prompt-file": "PROMPT.md",
    "private-review-path": "reviews/x.md",
}
GITLEAKS_TOKEN = "ghp_" + "aB3dE5gH7jK9mN1pQ3sT5vW7yZ9bC1dE3fG5"

# changed: the real tree carries its release constants, so it is released as the version they name
RELEASE = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(), re.M).group(1)

ATTRIBUTES = (
    "/.planning export-ignore\n/docs/reviews export-ignore\n/trial-connector export-ignore\n/evidence export-ignore\n"
)


def git(cwd, *args, env=None, check=True):
    full = dict(GIT_ENV)
    full.update(env or {})
    proc = subprocess.run(["git", *args], cwd=str(cwd), env=full, capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {proc.stderr}")
    return proc.stdout.strip()


GIT_ENV = {
    "PATH": os.environ["PATH"],
    "HOME": "/nonexistent-home-for-tests",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Release Test",
    "GIT_AUTHOR_EMAIL": "release@example.invalid",
    "GIT_COMMITTER_NAME": "Release Test",
    "GIT_COMMITTER_EMAIL": "release@example.invalid",
}


def show(repo, ref, name):
    """A file's exact text in `ref` (git() strips the end of its output, which would hide a missing final newline)."""
    return subprocess.run(
        ["git", "show", f"{ref}:{name}"], cwd=str(repo), env=GIT_ENV, capture_output=True, check=True
    ).stdout.decode("utf-8", errors="replace")


class World:
    """A throwaway source repository on `main`, an empty bare repository as the public remote, and a way to run the script."""

    def __init__(self, tmp_path):
        self.tmp = tmp_path
        self.src = tmp_path / "src"
        self.remote = tmp_path / "public.git"
        self.src.mkdir()
        git(self.src, "init", "-q", "-b", "main")
        git(tmp_path, "init", "-q", "--bare", "-b", "main", str(self.remote))
        git(self.remote, "config", "receive.denyNonFastForwards", "true")
        git(self.remote, "config", "receive.denyDeletes", "true")
        self.write(".gitattributes", ATTRIBUTES)
        self.write("README.md", "# Demo\n")
        self.write("src/app.py", "print('hi')\n")
        self.write("tests/test_a.py", "ADDRESS = '100.64.0.9'\n")  # the one invented address: must be allowed
        self.write(f"{PLAN_DIR}/ROADMAP.md", "private plan\n")
        self.write(f"{REVIEWS_DIR}/page.md", "private review\n")
        self.write("trial-connector/deploy/unit.service", "private unit\n")
        self.write("evidence/scan.md", "private evidence\n")
        self.commit("first")

    def write(self, name, text):
        path = self.src / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, message):
        git(self.src, "add", "-A")
        git(self.src, "commit", "-q", "-m", message)

    def tag(self, version, ref="main"):
        git(self.src, "tag", f"v{version}", ref)

    def run(self, version, *args, remote=True, env=None):
        assert SCRIPT.exists(), "scripts/release-public.sh does not exist yet"
        assert os.access(SCRIPT, os.X_OK), "scripts/release-public.sh is not executable"
        full = dict(GIT_ENV)
        if remote:
            full["INTENDORA_PUBLIC_REMOTE"] = str(self.remote)
        full.update(env or {})
        return subprocess.run(
            [str(SCRIPT), version, *args], cwd=str(self.src), env=full, capture_output=True, text=True, timeout=120
        )

    def refs(self):
        return git(self.remote, "for-each-ref", "--format=%(refname) %(objectname)").splitlines()

    def tip(self):
        return git(self.remote, "rev-parse", "main")

    def export_of(self, version, into):
        into.mkdir()
        archive = self.tmp / f"export-{version}.tar"
        git(self.src, "archive", "--format=tar", "-o", str(archive), f"v{version}")
        with tarfile.open(archive) as tar:
            tar.extractall(into, filter="data")
        return into

    def remote_files(self, ref="main"):
        names = git(self.remote, "ls-tree", "-r", "--name-only", ref).splitlines()
        return {n: show(self.remote, ref, n) for n in names}


def tree_of(directory):
    return {
        str(p.relative_to(directory)): p.read_text() for p in sorted(pathlib.Path(directory).rglob("*")) if p.is_file()
    }


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


# ---------------------------------------------------------------- the script itself


def test_the_script_exists_is_executable_and_valid_shell():
    assert SCRIPT.exists(), "scripts/release-public.sh does not exist yet"
    assert os.access(SCRIPT, os.X_OK)
    first = SCRIPT.read_text().splitlines()[0]
    assert first in ("#!/bin/sh", "#!/usr/bin/env sh", "#!/bin/bash", "#!/usr/bin/env bash"), first
    shell = "bash" if "bash" in first else "sh"
    assert subprocess.run([shell, "-n", str(SCRIPT)], capture_output=True).returncode == 0


def test_the_script_never_forces_a_push_but_does_push():
    text = SCRIPT.read_text() if SCRIPT.exists() else ""
    assert "git push" in text or " push " in text, "the script never pushes"
    forced = [
        line
        for line in text.splitlines()
        if not line.strip().startswith("#")
        and (
            "--force" in line
            or "--mirror" in line
            or " -f " in line
            or "push -f" in line
            or "+refs/" in line
            or "push +" in line
        )
    ]
    assert forced == []


# ---------------------------------------------------------------- first and second release (must-allow)


@needs_gitleaks
def test_a_first_release_is_one_root_commit_whose_tree_is_the_export(world):
    world.tag("0.1.0")
    proc = world.run("0.1.0")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert git(world.remote, "rev-list", "--count", "main") == "1"
    assert git(world.remote, "log", "-1", "--format=%s", "main") == "Intendora 0.1.0"
    assert git(world.remote, "rev-list", "--parents", "-n1", "main").split() == [world.tip()]  # no parent
    got = world.remote_files()
    assert got == tree_of(world.export_of("0.1.0", world.tmp / "e1"))
    assert "README.md" in got and "src/app.py" in got and "tests/test_a.py" in got  # not an empty export
    assert not any(n.startswith((f"{PLAN_DIR}/", f"{REVIEWS_DIR}/", "trial-connector/", "evidence/")) for n in got)


@needs_gitleaks
def test_a_second_release_adds_exactly_one_commit_on_top_and_never_rewrites_history(world):
    world.tag("0.1.0")
    assert world.run("0.1.0").returncode == 0
    first = world.tip()
    (world.src / "src" / "app.py").unlink()
    world.write("src/new.py", "print('new')\n")
    world.write("README.md", "# Demo 2\n")
    world.commit("second")
    world.tag("0.2.0")
    proc = world.run("0.2.0")
    assert proc.returncode == 0, (
        proc.stdout + proc.stderr
    )  # the remote refuses non-fast-forwards, so this was a plain push
    assert git(world.remote, "rev-list", "--count", "main") == "2"
    assert git(world.remote, "rev-parse", "main~1") == first
    assert git(world.remote, "log", "-1", "--format=%s", "main") == "Intendora 0.2.0"
    git(world.remote, "merge-base", "--is-ancestor", first, world.tip())
    got = world.remote_files()
    assert got == tree_of(world.export_of("0.2.0", world.tmp / "e2"))
    assert "src/app.py" not in got and "src/new.py" in got  # the whole tree is replaced, a deleted file goes


@needs_gitleaks
def test_the_source_repository_is_left_as_it_was_and_untracked_files_never_leave(world):
    world.tag("0.1.0")
    world.write("untracked-private.txt", PLANTED["private-address"])  # in the working tree only, never committed
    git(world.src, "reset", "-q")
    before = (git(world.src, "tag"), git(world.src, "rev-parse", "HEAD"))
    proc = world.run("0.1.0")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "untracked-private.txt" not in world.remote_files()
    assert (git(world.src, "tag"), git(world.src, "rev-parse", "HEAD")) == before
    assert "untracked-private.txt" in git(world.src, "status", "--porcelain")  # still there, untouched


# ---------------------------------------------------------------- dry run


@needs_gitleaks
def test_dry_run_pushes_nothing_and_prints_the_commit_it_would_push(world):
    world.tag("0.1.0")
    proc = world.run("0.1.0", "--dry-run")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert world.refs() == []
    assert "Intendora 0.1.0" in proc.stdout + proc.stderr


@needs_gitleaks
def test_dry_run_after_a_release_leaves_the_public_tip_where_it_was(world):
    world.tag("0.1.0")
    assert world.run("0.1.0").returncode == 0
    tip = world.tip()
    world.write("src/more.py", "x = 1\n")
    world.commit("more")
    world.tag("0.2.0")
    proc = world.run("0.2.0", "--dry-run")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert world.tip() == tip and "Intendora 0.2.0" in proc.stdout + proc.stderr


# ---------------------------------------------------------------- tag and remote refusals


@needs_gitleaks
def test_a_missing_tag_refuses_and_pushes_nothing(world):
    proc = world.run("9.9.9")
    assert proc.returncode != 0
    assert "v9.9.9" in proc.stdout + proc.stderr
    assert world.refs() == []


@needs_gitleaks
def test_a_tag_that_is_not_on_main_refuses_and_a_tag_on_main_does_not(world):
    git(world.src, "checkout", "-q", "-b", "side")
    world.write("src/side.py", "x = 1\n")
    world.commit("side only")
    world.tag("0.3.0", "side")
    git(world.src, "checkout", "-q", "main")
    refused = world.run("0.3.0")
    assert refused.returncode != 0
    assert "main" in refused.stdout + refused.stderr
    assert world.refs() == []
    world.tag("0.1.0")  # same repository, a tag that is on main
    assert world.run("0.1.0").returncode == 0


def test_without_the_remote_variable_it_refuses_and_names_it(world):
    world.tag("0.1.0")
    proc = world.run("0.1.0", remote=False)
    assert proc.returncode != 0
    assert "INTENDORA_PUBLIC_REMOTE" in proc.stdout + proc.stderr
    assert world.refs() == []


# ---------------------------------------------------------------- the export scan


@needs_gitleaks
@pytest.mark.parametrize("kind", sorted(PLANTED))
def test_a_planted_private_string_in_a_shipped_file_refuses_names_file_and_rule_and_pushes_nothing(world, kind):
    world.write("src/planted.py", PLANTED[kind])
    world.commit("plant")
    world.tag("0.1.0")
    proc = world.run("0.1.0")
    said = proc.stdout + proc.stderr
    assert proc.returncode != 0, said
    assert "src/planted.py" in said, said
    assert RULE_OF.get(kind, kind) in said, said
    assert SECRET_BITS[kind] not in said, "the refusal printed the matched text"
    assert world.refs() == []


@needs_gitleaks
@pytest.mark.parametrize("kind", sorted(PLANTED))
def test_the_same_string_inside_an_export_ignored_folder_does_not_refuse_and_does_not_leave(world, kind):
    world.write(f"{PLAN_DIR}/notes.md", PLANTED[kind])
    world.write(f"{REVIEWS_DIR}/notes.md", PLANTED[kind])
    world.write("trial-connector/notes.md", PLANTED[kind])
    world.write("evidence/notes.md", PLANTED[kind])
    world.commit("plant in the private folders")
    world.tag("0.1.0")
    proc = world.run("0.1.0")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    files = world.remote_files()
    assert "README.md" in files
    assert not any(SECRET_BITS[kind] in text for text in files.values())


@needs_gitleaks
def test_a_secret_gitleaks_finds_refuses_names_the_file_and_never_prints_it(world):
    world.write("src/config.py", f'TOKEN = "{GITLEAKS_TOKEN}"\n')
    world.commit("plant a token")
    world.tag("0.1.0")
    proc = world.run("0.1.0")
    said = proc.stdout + proc.stderr
    assert proc.returncode != 0, said
    assert "src/config.py" in said, said
    assert GITLEAKS_TOKEN not in said and GITLEAKS_TOKEN[4:] not in said
    assert world.refs() == []


@needs_gitleaks
def test_the_invented_test_address_and_ordinary_numbers_pass_the_scan(world):
    world.write(
        "src/ok.py", "A = '100.64.0.9'\nB = '100.64.0.9:8771'\nC = 'version 1.100.2'\nD = 'task done'\nE = 'task id'\n"
    )
    world.commit("allowed look-alikes")
    world.tag("0.1.0")
    proc = world.run("0.1.0")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "src/ok.py" in world.remote_files()


# ---------------------------------------------------------------- the real repository


def real_repository_copy(tmp_path):
    """Today's working tree (tracked and new, not ignored files) as a throwaway repository on main, tagged at the current release."""
    listing = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "-z"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    copy = tmp_path / "real"
    for name in filter(None, listing.split("\0")):
        source = ROOT / name
        if source.is_file():
            target = copy / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target, follow_symlinks=False)
    git(copy, "init", "-q", "-b", "main")
    git(copy, "add", "-A")
    git(copy, "commit", "-q", "-m", "today")
    git(copy, "tag", f"v{RELEASE}")
    return copy


@needs_private_attributes
def test_the_repository_marks_its_internal_folders_export_ignore(tmp_path):
    copy = real_repository_copy(tmp_path)
    for path in (
        f"{PLAN_DIR}/x.md",
        f"{REVIEWS_DIR}/x.md",
        "trial-connector/x.md",
        "trial-connector/deploy/intendora-trial.service",
        "evidence/x.md",
        "rehearsal/x.md",
    ):
        out = git(copy, "check-attr", "export-ignore", "--", path)
        assert out.endswith(": export-ignore: set"), f"{path} is not export-ignored: {out}"
    for path in ("README.md", "install.sh", "install.ps1", "src/intendora/cli.py", "tests/unit/test_install_sh.py"):
        out = git(copy, "check-attr", "export-ignore", "--", path)
        assert not out.endswith(": set"), f"{path} must ship: {out}"


@needs_gitleaks
def test_the_export_of_todays_main_holds_nothing_the_history_held(tmp_path):
    copy = real_repository_copy(tmp_path)
    remote = tmp_path / "public.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    assert SCRIPT.exists(), "scripts/release-public.sh does not exist yet"
    env = dict(GIT_ENV, INTENDORA_PUBLIC_REMOTE=str(remote))
    proc = subprocess.run([str(SCRIPT), RELEASE], cwd=str(copy), env=env, capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    names = git(remote, "ls-tree", "-r", "--name-only", "main").splitlines()
    assert {"README.md", "install.sh", "install.ps1", "src/intendora/cli/__init__.py"} <= set(names)
    assert not any(n.startswith((f"{PLAN_DIR}/", f"{REVIEWS_DIR}/", "trial-connector/", "evidence/")) for n in names), (
        names
    )
    assert not any("intendora-trial" in n or n.endswith(".service") for n in names), names
    banned = {
        "the owner's goal sentence": GOAL,
        "a home path": "/home/" + "alex",
        "a home path on the Mac": "/Users/" + "alex",
        "the secrets injector": "infisical" + "-run",
    }
    for name in names:
        text = show(remote, "main", name) if not name.endswith((".png", ".ico", ".woff2")) else ""
        for what, value in banned.items():
            assert value not in text, f"{name} holds {what}"
