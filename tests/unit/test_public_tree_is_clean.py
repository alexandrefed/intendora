"""The repository is public: no tracked text file holds a personal mail address, an 8-hex task id written as a ticket, or a path into someone's home folder.

Each rule reads every tracked text file (`git ls-files`). What is legitimate is listed below, with its reason. The planted examples in this file are spelled in pieces so the scan finds nothing here.
"""

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
MAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# a task id written as a ticket: the word, then eight hex digits
TICKET = re.compile(r"\b(?:ticket|task|ask)[ :#-]+[0-9a-f]{8}\b", re.I)
# a home folder with a real-looking name (the names below are the stand-ins the tests use)
HOME = re.compile(r"(?:/Users/|/home/)(?!someone\b|you\b|user\b|me\b|name\b|\.)[A-Za-z][\w.-]*")
MAIL_OK = re.compile(r"noreply|example\.(?:com|org|net|invalid)|\.invalid$|@types/|@users\.noreply")
ALLOWED_FILES = {
    "tests/unit/test_release_public.py",  # plants a home path and a task id to prove the export scan refuses them
    "tests/unit/test_release_tag_and_constants.py",  # plants a home path to prove a release is refused
    "scripts/release-public.sh",  # holds the scan's own patterns
    "tests/unit/test_public_tree_is_clean.py",
}


def tracked_text():
    names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.split(b"\0")
    for name in filter(None, names):
        path = ROOT / name.decode()
        if not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data[:4096]:
            continue  # a picture, a store file
        yield name.decode(), data.decode("utf-8", errors="replace")


def found(pattern, ok=None):
    out = []
    for name, text in tracked_text():
        if name in ALLOWED_FILES:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for m in pattern.finditer(line):
                if ok and ok.search(m.group(0)):
                    continue
                out.append(f"{name}:{number}: {m.group(0)}")
    return out


@pytest.mark.parametrize(
    ("what", "pattern", "ok"),
    [
        ("a mail address", MAIL, MAIL_OK),
        ("a task id written as a ticket", TICKET, None),
        ("a path into a home folder", HOME, None),
    ],
)
def test_no_tracked_file_holds(what, pattern, ok):
    hits = found(pattern, ok)
    assert not hits, f"{what} in a public file:\n" + "\n".join(hits[:30])


def test_the_rules_catch_what_they_are_for_and_pass_the_stand_ins():
    planted_mail = "me" + "@gmail" + ".com"
    assert MAIL.search(planted_mail) and not MAIL_OK.search(planted_mail)
    assert MAIL_OK.search("release@example.invalid") and MAIL_OK.search("x@users.noreply.github.com")
    assert TICKET.search("see ticket " + "0a1b2c3d" + " for why") and not TICKET.search("a ticket for the train")
    assert HOME.search("/home/" + "sam/notes") and HOME.search("/Users/" + "sam/x")
    assert not HOME.search("/home/someone/.local/bin") and not HOME.search("/Users/someone/secret.md")
