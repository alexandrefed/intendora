"""finish-public slice: the release script checks the installers' release constants and tags the public commit.

Contract: before any export, install.sh's INTENDORA_RELEASE and install.ps1's $IntendoraRelease must equal the version
being released (a mismatch refuses, names the file, pushes nothing). After the main push the script pushes the tag
v<version> to the public repository, pointing at the new "Intendora <version>" commit. --dry-run pushes neither.
A source tree that has no installer file is not refused for it (the older release tests build such trees).
"""

import re

import pytest

from test_release_public import SCRIPT, World, git, needs_gitleaks

SH = 'set -eu\nINTENDORA_RELEASE="{v}"\nmain() { :; }\nmain "$@"\n'
PS1 = '$ErrorActionPreference = "Stop"\n$IntendoraRelease = "{v}"\n'


def sh_text(v):
    return SH.replace("{v}", v)


def ps1_text(v):
    return PS1.replace("{v}", v)


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def with_installers(world, sh="0.1.0", ps1="0.1.0"):
    world.write("install.sh", sh_text(sh))
    world.write("install.ps1", ps1_text(ps1))
    world.commit("installers")


def public_tags(world):
    out = git(world.remote, "for-each-ref", "--format=%(refname:short) %(objectname) %(*objectname)", "refs/tags")
    return {line.split()[0]: line.split()[1:] for line in out.splitlines()}


def said(proc):
    return proc.stdout + proc.stderr


# ---------------------------------------------------------------- must-refuse, each beside its must-allow

@needs_gitleaks
def test_a_stale_install_sh_constant_refuses_names_the_file_and_pushes_nothing(world):
    with_installers(world, sh="0.0.9", ps1="0.1.0")
    world.tag("0.1.0")
    proc = world.run("0.1.0")
    assert proc.returncode != 0
    assert "install.sh" in said(proc) and "install.ps1" not in said(proc), said(proc)
    assert world.refs() == []
    assert "Scan clean" not in said(proc)  # refused before the export was even scanned


@needs_gitleaks
def test_a_stale_install_ps1_constant_refuses_names_the_file_and_pushes_nothing(world):
    with_installers(world, sh="0.1.0", ps1="0.0.9")
    world.tag("0.1.0")
    proc = world.run("0.1.0")
    assert proc.returncode != 0
    assert "install.ps1" in said(proc) and "install.sh" not in said(proc).replace("install.sh |", ""), said(proc)
    assert world.refs() == []
    assert "Scan clean" not in said(proc)


@needs_gitleaks
def test_matching_constants_release_and_the_tag_lands_on_the_new_commit(world):
    with_installers(world)
    world.tag("0.1.0")
    proc = world.run("0.1.0")
    assert proc.returncode == 0, said(proc)
    tags = public_tags(world)
    assert "v0.1.0" in tags, tags
    target = tags["v0.1.0"][-1]  # the peeled commit for an annotated tag, the object itself for a lightweight one
    assert target == world.tip()
    assert git(world.remote, "log", "-1", "--format=%s", "v0.1.0^{commit}") == "Intendora 0.1.0"


@needs_gitleaks
def test_a_second_release_tags_its_own_commit_and_keeps_the_first_tag(world):
    with_installers(world)
    world.tag("0.1.0")
    assert world.run("0.1.0").returncode == 0
    first = world.tip()
    world.write("src/app.py", "print('two')\n")
    world.write("install.sh", sh_text("0.2.0"))
    world.write("install.ps1", ps1_text("0.2.0"))
    world.commit("two")
    world.tag("0.2.0")
    proc = world.run("0.2.0")
    assert proc.returncode == 0, said(proc)
    assert git(world.remote, "rev-parse", "v0.1.0^{commit}") == first
    assert git(world.remote, "rev-parse", "v0.2.0^{commit}") == world.tip() != first


@needs_gitleaks
def test_dry_run_pushes_neither_main_nor_the_tag(world):
    with_installers(world)
    world.tag("0.1.0")
    proc = world.run("0.1.0", "--dry-run")
    assert proc.returncode == 0, said(proc)
    assert world.refs() == []


@needs_gitleaks
def test_a_refused_release_for_another_reason_pushes_no_tag(world):
    with_installers(world)
    world.write("src/leak.py", "p = '/home/" + "alexandre/x'\n")
    world.commit("leak")
    world.tag("0.1.0")
    proc = world.run("0.1.0")
    assert proc.returncode != 0
    assert world.refs() == []


def test_the_tag_is_pushed_without_force_and_without_a_plus_refspec():
    text = SCRIPT.read_text()
    code = [ln for ln in text.splitlines() if not ln.strip().startswith("#")]
    pushes = [ln for ln in code if re.search(r"\bpush\b", ln)]
    assert any(re.search(r"\$tag|v\$version|refs/tags", ln) for ln in pushes), f"no push names the tag: {pushes}"
    for ln in pushes:
        assert not re.search(r"--force|--mirror|\s-f\s|\s\+\S|--tags\s+--force", ln), ln
