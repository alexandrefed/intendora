"""Step 1: nothing private or from the sibling product enters app/src or app/tests.

The two forbidden strings are assembled here so this file does not contain them itself.
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
FORBIDDEN = ("mu" + "tora", "user" + "-one")
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".venv", ".git"}
BINARY = {".pyc", ".png", ".ico", ".woff2"}


def offenders(*roots):
    found = []
    for root in roots:
        for path in sorted(pathlib.Path(root).rglob("*")):
            if not path.is_file() or SKIP_DIRS & set(path.parts) or path.suffix in {".pyc", ".png", ".ico", ".woff2"}:
                continue
            text = path.read_bytes().decode("utf-8", errors="ignore").lower()
            found += [(str(path), word) for word in FORBIDDEN if word in text]
    return found


def test_the_scan_finds_a_forbidden_word_when_one_is_there(tmp_path):
    (tmp_path / "a.py").write_text("x = 'See " + FORBIDDEN[0].capitalize() + "'\n")
    (tmp_path / "b.json").write_text('{"p": "' + FORBIDDEN[1] + '/notes"}')
    (tmp_path / "clean.txt").write_text("nothing here")
    assert sorted({word for _, word in offenders(tmp_path)}) == sorted(FORBIDDEN)
    assert [p for p, _ in offenders(tmp_path)] == [str(tmp_path / "a.py"), str(tmp_path / "b.json")]


def test_nothing_in_src_or_tests_names_the_sibling_product_or_the_private_folder():
    scanned = [p for p in (ROOT / "src").rglob("*.py")] + [p for p in (ROOT / "tests").rglob("*.json")]
    assert scanned, "the scan has nothing to look at"
    assert offenders(ROOT / "src", ROOT / "tests") == []


# ---------------------------------------------------------------- publication clean-up (review finding 9)
# Assembled from pieces, so this file does not hold what it forbids.
INVENTED_ADDRESS = "100.64.0.9"
PRIVATE_PATTERNS = {
    "a private-network address": re.compile(r"\b100\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"),
    "a machine name": re.compile("gaming" + "-?" + "pc", re.IGNORECASE),
    "a network name": re.compile("tail" + "2e142e", re.IGNORECASE),
    "a sibling product name": re.compile("sur" + "sora", re.IGNORECASE),
    "a task id": re.compile(r"task [0-9a-f]{8}"),
}
# The one public address of the sibling's domain that may be published (Alexandre accepted it on 1 Dec): exactly this host, as a whole host.
PUBLIC_HOST = re.compile(r"(?<![\w.-])intendora\." + "sur" + r"sora\.com(?![\w-]|\.\w)", re.IGNORECASE)
BUILD_FIXTURE = ROOT / "tests" / "fixtures" / "build-grid.json"
SCANNED = ("src", "tests", "README.md", "pyproject.toml", "run")


def private_hits(*paths, skip=(BUILD_FIXTURE,)):
    """(path, line number, what) for every line of every file under `paths` that holds one of the private patterns."""
    found = []
    for root in paths:
        root = pathlib.Path(root)
        files = [root] if root.is_file() else sorted(root.rglob("*")) if root.is_dir() else []
        for path in files:
            if not path.is_file() or SKIP_DIRS & set(path.parts) or path.suffix in BINARY or path in skip:
                continue
            for number, line in enumerate(path.read_bytes().decode("utf-8", errors="ignore").splitlines(), 1):
                public = [h.span() for h in PUBLIC_HOST.finditer(line)]
                for what, pattern in PRIVATE_PATTERNS.items():
                    for m in pattern.finditer(line):
                        inside_public = any(a <= m.start() and m.end() <= b for a, b in public)
                        if m.group(0) != INVENTED_ADDRESS and not inside_public:
                            found.append((str(path), number, what))
    return found


def test_the_private_scan_finds_each_kind_and_lets_the_invented_address_pass(tmp_path):
    bad = tmp_path / "bad.py"
    bad.write_text(
        "a = '100." + "112.0.1'\nb = 'Gaming" + "-PC'\nc = 'gaming" + "pc'\nd = 'tail" + "2e142e'\ne = 'Sur" + "sora'\n"
        "f = 'task " + "6573ebdd'\n"
    )
    ok = tmp_path / "ok.py"
    ok.write_text("a = '100.64.0.9'\nb = 'the browser test machine'\nc = 'task' + ' id'\nd = '100.64.0.9:8771'\n")
    got = private_hits(tmp_path)
    assert [(pathlib.Path(p).name, n) for p, n, _ in got] == [("bad.py", i) for i in range(1, 7)]
    assert {w for _, _, w in got} == set(PRIVATE_PATTERNS)
    assert private_hits(ok) == []  # must-allow: the one invented address and plain words


def test_the_public_address_passes_and_every_other_mention_of_the_domain_does_not(tmp_path):
    name = "sur" + "sora"
    ok = tmp_path / "ok.md"
    ok.write_text(
        f"curl -LsSf https://intendora.{name}.com/install.sh | sh\n"
        f"irm https://intendora.{name}.com/install.ps1 | iex\n"
        f"Open https://Intendora.{name.capitalize()}.com, then sign in.\n"
    )
    assert private_hits(ok) == []  # must-allow: exactly the public host, whatever follows its path
    bad = tmp_path / "bad.md"
    bad.write_text(
        f"https://api.{name}.com\nhttps://{name}.com\n{name.capitalize()} is the sibling\nhttps://myintendora.{name}.com\n"
        f"https://intendora.{name}.com.example.org\nhttps://intendora.{name}.co\nintendora.{name}.com and also {name}\n"
    )
    got = private_hits(bad)
    assert [n for _, n, _ in got] == [
        1,
        2,
        3,
        4,
        5,
        6,
        7,
    ]  # must-match: every other host, the bare name, and a second mention


def test_the_scan_skips_the_build_fixture_only(tmp_path):
    other = tmp_path / "build-grid.json"
    other.write_text('{"a": "100.' + '112.0.1"}')
    assert private_hits(other, skip=(BUILD_FIXTURE,)) != []  # same name elsewhere is scanned
    assert private_hits(BUILD_FIXTURE.parent / "demo-grid.json") == []


def test_nothing_in_the_published_tree_names_a_private_address_machine_network_or_task():
    found = private_hits(*(ROOT / name for name in SCANNED))
    assert found == [], "\n".join(f"{p}:{n}  {w}" for p, n, w in found)
