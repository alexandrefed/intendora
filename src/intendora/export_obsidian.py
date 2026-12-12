"""The Obsidian export: one Markdown file per node, its live links as wiki links with their reasons.

It writes files from the same read the deep dive shows (`ops.graph.graph_nodes`) and only `.md` files, where the person names: never
inside the store, never inside a repository. Only the person exports, as for `intendora export`. It is not the Obsidian adapter of
the check of an agent's task notes; nothing it writes calls it that.
"""

import pathlib

from intendora.ops import Refused
from intendora.ops.graph import graph_nodes

README = "README.md"
KIND_WORD = {
    "SUPPORTS": "supports",
    "REQUIRES": "requires",
    "BLOCKS": "blocks",
    "STEP_OF": "step of",
    "FOLLOWS": "comes after",
}
README_TEXT = """# Intendora: the Obsidian export

This folder is the Obsidian export of an Intendora store: one note for each square of the graph, named by its id, with its title as the
first heading. Each live link is a line on the note it starts from, holding a wiki link to its target and the reason it was given.

It is a copy to read and explore, not a way back in: nothing here is read by Intendora, and editing a note changes nothing in the store.
Export again to refresh it; the same notes are written again.
"""


def _inside(path, folder):
    path, folder = pathlib.Path(path).resolve(), pathlib.Path(folder).resolve()
    return path == folder or folder in path.parents


def _refuse_unsafe(store, out_dir):
    out = pathlib.Path(out_dir).resolve()
    held = getattr(store, "path", None)
    if held is not None and _inside(out, held):
        raise Refused("an_export_never_goes_inside_the_store", "Name a folder outside the store.", "out_dir")
    for folder in (out, *out.parents):
        if (folder / ".git").exists():
            raise Refused(
                "an_export_never_goes_inside_a_repository",
                f"{out} is inside a repository: name a folder outside any repository.",
                "out_dir",
            )


def _note(node):
    lines = [f"# {node['title'] or node['id']}", "", f"{node['type']}", ""]
    for link in node["links"]:
        line = f"- {KIND_WORD.get(link['type'], link['type'].lower())}: [[{link['to']}]]"
        if link.get("reason"):
            line += f" - {link['reason']}"
        lines.append(line)
    return "\n".join(lines).rstrip() + "\n"


def export_obsidian(store, out_dir, *, now=None):
    """Write the folder; returns `{ok: True, path, files}`, `files` being the notes (the README is not counted)."""
    del now  # unused: the signature is fixed by its callers
    _refuse_unsafe(store, out_dir)
    nodes = graph_nodes(store)
    for node in nodes:
        if any(c in node["id"] for c in "/\\") or node["id"] in (".", ".."):
            raise Refused("a_node_id_cannot_name_a_file", f"'{node['id']}' cannot be a file name.", "out_dir")
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for node in nodes:
        (out / f"{node['id']}.md").write_text(_note(node), encoding="utf-8")
    (out / README).write_text(README_TEXT, encoding="utf-8")
    return {"ok": True, "path": str(out), "files": len(nodes)}
