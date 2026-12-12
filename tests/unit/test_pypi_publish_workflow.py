"""The PyPI publishing workflow `.github/workflows/publish.yml`.

Intendora goes to PyPI through trusted publishing (no token): on a pushed tag `v<version>` a single job, in the
`pypi` environment, checks the tag against pyproject's version, builds the sdist and wheel, and publishes them with
the PyPA action. The job must do nothing on any other host (the primary server also reads this folder) or any other
repository. Each rule below is a function over the parsed workflow, and each is exercised on a good and a bad inline
sample first, so a check that refuses everything (or allows everything) cannot pass.
"""

import pathlib
import re
import subprocess

import pytest

yaml = pytest.importorskip("yaml")

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "publish.yml"
WORKFLOW_PATH = ".github/workflows/publish.yml"

SHA_CHECKOUT = "11bd71901bbe5b1630ceea73d27597364c9af683"
SHA_UV = "d4b2f3b6ecc6e67c4457f6d3e41ec42d3d0fcb86"
SHA_PUBLISH = "76f52bc884231f62b9a034ebfe128415bbaabdfc"

GOOD = """
name: publish
on:
  push:
    tags:
      - "v*"
jobs:
  publish:
    if: github.server_url == 'https://github.com' && github.repository == 'alexandrefed/intendora'
    runs-on: ubuntu-latest
    environment: pypi
    permissions:
      id-token: write
      contents: read
    steps:
      - uses: actions/checkout@SHA_CHECKOUT # v4.2.2
      - uses: astral-sh/setup-uv@SHA_UV # v5.4.1
      - name: tag matches version
        run: |
          version=$(python -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])")
          if [ "$GITHUB_REF_NAME" != "v$version" ]; then echo mismatch; exit 1; fi
      - run: uv build
      - uses: pypa/gh-action-pypi-publish@SHA_PUBLISH # v1.12.4
"""
for _name in ("SHA_CHECKOUT", "SHA_UV", "SHA_PUBLISH"):
    GOOD = GOOD.replace("@" + _name, "@" + globals()[_name])


def load(text):
    return yaml.safe_load(text)


def good_variant(old, new):
    assert old in GOOD
    return load(GOOD.replace(old, new))


def triggers(wf):
    # YAML 1.1 reads the bare key `on` as the boolean True.
    return wf.get("on", wf.get(True))


def the_job(wf):
    jobs = wf.get("jobs") or {}
    assert len(jobs) == 1, f"expected exactly one job, found {sorted(jobs)}"
    return next(iter(jobs.values()))


def steps_of(wf):
    return the_job(wf).get("steps") or []


def step_text(step):
    return str(step.get("run", ""))


def uses_list(wf):
    return [s["uses"] for s in steps_of(wf) if "uses" in s]


# ---------------------------------------------------------------- rule functions (return a list of problems)
def trigger_problems(wf):
    on = triggers(wf)
    if not isinstance(on, dict) or set(on) != {"push"}:
        return [f"triggers must be only a push, found {on!r}"]
    push = on["push"] or {}
    problems = []
    tags = push.get("tags")
    if not tags or not all(isinstance(t, str) and t.startswith("v") for t in tags):
        problems.append(f"push must be limited to tags matching v*, found {tags!r}")
    if set(push) - {"tags"}:
        problems.append(f"push may only carry tags, found {sorted(push)}")
    return problems


def condition_problems(wf):
    job = the_job(wf)
    problems = []
    if job.get("environment") != "pypi" and (job.get("environment") or {}).get("name") != "pypi":
        problems.append(f"environment must be pypi, found {job.get('environment')!r}")
    perms = job.get("permissions", wf.get("permissions"))
    if not isinstance(perms, dict) or perms.get("id-token") != "write":
        problems.append(f"permissions must grant id-token: write, found {perms!r}")
    elif perms.get("contents") != "read":
        problems.append(f"permissions must grant contents: read, found {perms!r}")
    elif {k for k, v in perms.items() if v == "write"} not in ({"id-token"}, {"id-token", "attestations"}):
        problems.append(f"only id-token and attestations (the build provenance) may be write, found {perms!r}")
    cond = " ".join(str(job.get("if", "")).replace("${{", "").replace("}}", "").split())
    parts = [p.strip(" ()") for p in cond.split("&&")]
    for needed in ("github.server_url == 'https://github.com'", "github.repository == 'alexandrefed/intendora'"):
        if needed not in parts:
            problems.append(f"the job's if must require `{needed}` joined by &&, found {cond!r}")
    if "||" in cond:
        problems.append("the job's if must not use ||")
    return problems


def tag_check_problems(wf):
    steps = steps_of(wf)
    for i, step in enumerate(steps):
        t = step_text(step)
        if (
            "pyproject" in t
            and re.search(r"GITHUB_REF_NAME|github\.ref_name|GITHUB_REF\b", t)
            and re.search(r"exit\s+1", t)
        ):
            publish_at = [j for j, s in enumerate(steps) if "gh-action-pypi-publish" in str(s.get("uses", ""))]
            if publish_at and i < publish_at[0]:
                return []
            return ["the tag check must come before the publish step"]
    return ["no run step compares the tag with pyproject's version and exits 1 on a mismatch"]


def build_problems(wf):
    steps = steps_of(wf)
    uses = uses_list(wf)
    runs = "\n".join(step_text(s) for s in steps)
    builds = "uv build" in runs and any(u.startswith("astral-sh/setup-uv@") for u in uses)
    builds = builds or re.search(r"python3? -m build", runs)
    problems = (
        [] if builds else ["no step builds the sdist and wheel (uv build after astral-sh/setup-uv, or python -m build)"]
    )
    publish = [s for s in steps if str(s.get("uses", "")).startswith("pypa/gh-action-pypi-publish@")]
    if len(publish) != 1:
        return problems + [f"expected exactly one pypa/gh-action-pypi-publish step, found {len(publish)}"]
    ref = publish[0]["uses"].split("@", 1)[1]
    if not (re.fullmatch(r"v?\d+\.\d+\.\d+", ref) or re.fullmatch(r"[0-9a-f]{40}", ref)):
        problems.append(f"the publish action must be pinned to a release tag or a commit SHA, found @{ref}")
    return problems


def credential_problems(wf, text):
    problems = []
    for step in steps_of(wf):
        with_ = step.get("with") or {}
        for key in with_:
            if str(key).lower() in {"password", "user", "token", "api-token", "api_token"}:
                problems.append(f"a step passes `{key}`; trusted publishing needs no credential")
    if re.search(r"secrets\.|pypi_api_token|pypi-[A-Za-z0-9_-]{20,}", text, re.IGNORECASE):
        problems.append("the workflow refers to a secret or token")
    return problems


PINNED = re.compile(r"^\s*-?\s*uses:\s+[\w.-]+/[\w./-]+@[0-9a-f]{40} # v\d+(\.\d+){0,2}[\w.-]*\s*$")


def pin_problems(wf, text):
    """Every `uses:` line is `owner/repo@<40 lowercase hex> # vX.Y.Z`; a tag or branch can be moved, a SHA cannot."""
    uses = uses_list(wf)
    if not uses:
        return ["no `uses:` found, nothing is pinned"]
    lines = [ln for ln in text.splitlines() if re.match(r"^\s*-?\s*uses:", ln)]
    problems = []
    if len(lines) != len(uses):
        problems.append(f"found {len(uses)} actions but {len(lines)} plain `uses:` lines; write each on one line")
    for ln in lines:
        if not PINNED.match(ln):
            problems.append(f"{ln.strip()!r} is not `owner/repo@<40 hex SHA> # vX.Y.Z`")
    return problems


# ---------------------------------------------------------------- the rules refuse bad samples and allow the good one
def test_the_good_sample_passes_every_rule():
    wf = load(GOOD)
    assert trigger_problems(wf) == []
    assert condition_problems(wf) == []
    assert tag_check_problems(wf) == []
    assert build_problems(wf) == []
    assert credential_problems(wf, GOOD) == []
    assert pin_problems(wf, GOOD) == []


def test_the_trigger_rule_refuses_branches_pull_requests_and_other_tags():
    assert trigger_problems(good_variant('tags:\n      - "v*"', "branches: [main]"))
    assert trigger_problems(good_variant('on:\n  push:\n    tags:\n      - "v*"', "on: [push, pull_request]"))
    assert trigger_problems(good_variant('tags:\n      - "v*"', 'tags: ["v*"]\n    branches: [main]'))
    assert trigger_problems(good_variant('- "v*"', '- "release-*"'))
    assert trigger_problems(good_variant("on:\n  push:", "on:\n  pull_request:\n  push:"))


def test_the_condition_rule_refuses_a_missing_or_loosened_guard():
    assert condition_problems(good_variant("    environment: pypi\n", ""))
    assert condition_problems(good_variant("id-token: write", "id-token: read"))
    assert condition_problems(good_variant("contents: read", "contents: write"))
    assert condition_problems(good_variant(" && github.repository == 'alexandrefed/intendora'", ""))
    assert condition_problems(good_variant("github.server_url == 'https://github.com' && ", ""))
    assert condition_problems(good_variant("&&", "||"))
    assert condition_problems(good_variant("alexandrefed/intendora", "someone/else"))


def test_the_tag_check_rule_refuses_a_missing_or_late_check():
    assert tag_check_problems(good_variant("exit 1", "exit 0"))
    assert tag_check_problems(good_variant("pyproject.toml", "setup.cfg"))
    assert tag_check_problems(good_variant("$GITHUB_REF_NAME", "$SOMETHING"))


def test_the_build_rule_refuses_no_build_and_a_floating_publish_action():
    assert build_problems(good_variant("uv build", "echo skip"))
    assert build_problems(good_variant(SHA_PUBLISH, "main"))
    assert build_problems(good_variant(SHA_PUBLISH, "release/v1"))
    assert build_problems(good_variant(SHA_PUBLISH, "v1.12.3")) == []
    assert build_problems(good_variant(SHA_PUBLISH, "a" * 40)) == []


def test_the_credential_rule_refuses_a_password_or_secret():
    text = GOOD + "        with:\n          password: ${{ secrets.PYPI_TOKEN }}\n"
    assert credential_problems(load(text), text)
    text2 = GOOD + "        env:\n          X: ${{ secrets.ANYTHING }}\n"
    assert credential_problems(load(text2), text2)


def test_the_pin_rule_refuses_tags_branches_and_a_sha_without_its_version_comment():
    co = f"actions/checkout@{SHA_CHECKOUT} # v4.2.2"
    for bad in (
        "actions/checkout@v4",
        "actions/checkout@v4.2.2",
        "actions/checkout@main",
        "actions/checkout@release/v1",
        "actions/checkout",
        f"actions/checkout@{SHA_CHECKOUT}",
        f"actions/checkout@{SHA_CHECKOUT} # latest",
        f"actions/checkout@{SHA_CHECKOUT[:39]} # v4.2.2",
        f"actions/checkout@{SHA_CHECKOUT.upper()} # v4.2.2",
        "actions/checkout@v4 # v4.2.2",
    ):
        text = GOOD.replace(co, bad)
        assert pin_problems(load(text), text), bad
    for other in ("astral-sh/setup-uv", "pypa/gh-action-pypi-publish"):
        text = re.sub(rf"({other})@[0-9a-f]{{40}} # \S+", r"\1@v1.14.3", GOOD)
        assert pin_problems(load(text), text), other


def test_the_pin_rule_allows_a_sha_with_a_version_comment():
    other = "b" * 40
    text = GOOD.replace(SHA_UV, other)
    assert pin_problems(load(text), text) == []


# ---------------------------------------------------------------- the real workflow
@pytest.fixture(scope="module")
def real():
    assert WORKFLOW.is_file(), f"{WORKFLOW_PATH} does not exist"
    text = WORKFLOW.read_text()
    return load(text), text


def test_the_workflow_file_exists_and_parses_to_one_job():
    assert WORKFLOW.is_file(), f"{WORKFLOW_PATH} does not exist"
    wf = load(WORKFLOW.read_text())
    assert isinstance(wf, dict) and len(wf.get("jobs") or {}) == 1


def check_attr(path):
    out = subprocess.run(
        ["git", "check-attr", "export-ignore", "--", path], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    return out.strip().rsplit(": ", 1)[-1]


@pytest.mark.skipif(
    not (ROOT / ".gitattributes").exists(),
    reason=".gitattributes (which marks what stays home) is itself left out of the public tree",
)
def test_check_attr_tells_an_ignored_path_from_an_exported_one():
    assert check_attr("docs/revi" + "ews/x.md") == "set"
    assert check_attr("src/intendora/__init__.py") in {"unset", "unspecified"}


def test_the_workflow_is_exported_in_the_release():
    assert WORKFLOW.is_file(), f"{WORKFLOW_PATH} does not exist"
    assert check_attr(WORKFLOW_PATH) in {"unset", "unspecified"}


def test_it_runs_only_on_pushed_v_tags(real):
    assert trigger_problems(real[0]) == []


def test_one_job_in_the_pypi_environment_guarded_to_github_and_this_repository(real):
    assert condition_problems(real[0]) == []


def test_it_fails_unless_the_tag_equals_v_plus_the_pyproject_version(real):
    assert tag_check_problems(real[0]) == []


def test_it_builds_sdist_and_wheel_and_publishes_with_a_pinned_action(real):
    assert build_problems(real[0]) == []


def test_it_carries_no_password_or_token(real):
    assert credential_problems(*real) == []


def test_every_action_is_pinned(real):
    assert pin_problems(*real) == []
