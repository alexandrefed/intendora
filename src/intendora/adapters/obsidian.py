"""The Obsidian adapter: a folder of Markdown notes, each note a task. It reads the frontmatter and writes nothing.

A note is `<folder>/<name>.md` and its reference is `obsidian:<name>`. Its frontmatter keys are `goal:` (an Intendora node id) and
`goal_reason:` (text). A note with no `goal:` points at nothing, so it belongs to no goal.
"""

import pathlib

SYSTEM = "obsidian"


def _frontmatter(text):
    """The `key: value` lines between the opening `---` line and the next `---` line; {} when the note has no such block."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    found = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return found
        key, sep, value = line.partition(":")
        if sep and key.strip() and not key.startswith((" ", "\t")):
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            found[key.strip()] = value
    return {}  # no closing line: not frontmatter


class ObsidianAdapter:
    def __init__(self, folder):
        self.folder = pathlib.Path(folder)

    def _note(self, ref):
        """The path of the note a reference names, or None when it names none (another system, or outside the folder)."""
        prefix = SYSTEM + ":"
        if not isinstance(ref, str) or not ref.startswith(prefix) or not ref[len(prefix) :]:
            return None
        path = (self.folder / f"{ref[len(prefix) :]}.md").resolve()
        if self.folder.resolve() not in path.parents:
            return None
        return path if path.is_file() else None

    def _read(self, path):
        try:
            return _frontmatter(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            return {}

    def refs(self):
        """Every note's reference, sorted."""
        root = self.folder.resolve()
        return sorted(
            f"{SYSTEM}:{p.relative_to(root).with_suffix('').as_posix()}" for p in root.rglob("*.md") if p.is_file()
        )

    def exists(self, ref):
        return self._note(ref) is not None

    def goal_of(self, ref):
        """`(goal_ref, goal_reason)` of a note, None when the note is not there or points at no goal."""
        path = self._note(ref)
        if path is None:
            return None
        found = self._read(path)
        goal = found.get("goal")
        return (goal, found.get("goal_reason") or "") if goal else None

    def tasks_for(self, goal_id):
        """The references of the notes that point at `goal_id`, sorted; answered from the notes whether or not the node exists."""
        return [ref for ref in self.refs() if (self.goal_of(ref) or (None,))[0] == goal_id]
