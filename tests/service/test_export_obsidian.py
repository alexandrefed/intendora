"""16c, the Obsidian export: one Markdown file per node, its links as wiki links with their reasons, Markdown files only (Story 11.3; FR-44; decision 47). Written by the tester; the builder never edits tests/.

Names (derived; the story names none): `intendora.export_obsidian.export_obsidian(store, out_dir, *, now=None)` -> `{ok: True, path, files}` and the command `intendora export-obsidian --store S --out-dir D [--agent NAME]`. The module is NOT the Obsidian adapter of Story 4.6
(`intendora.adapters.obsidian`, which reads and writes nothing of this kind), and nothing in the output calls it that. Each node `<id>` becomes `<out_dir>/<id>.md` (the id is the file's stem, so a wiki link `[[<id>]]` finds it) with the title as its first heading;
one line per live outgoing link holds the wiki link of its target and the link's reason; `README.md` says what the folder is, calling it "the Obsidian export" and never "the Obsidian adapter". Only `.md` files are written; an agent is refused as for `intendora export`.
Pinned: the file for each node of the demo grid; every live link as a wiki link line with its reason; only `.md` in the folder; the README wording; exporting again leaves the same files; the refusal of an agent beside the person's twin.
"""

import pytest
from support_backup_restore_export import (  # noqa: F401  (clean_env is autouse)
    clean_env,
    closed_day_store,
    demo_store,
    names,
    run,
)

from conftest import mod


@pytest.fixture
def store(tmp_path):
    s = demo_store(tmp_path)
    yield s
    s.close()


def exported(store, out):
    return mod("export_obsidian").export_obsidian(store, out)


def live_links(store):
    document = mod("ops.backup").export_all(store)
    return [link for link in document["links"] if not (link.get("props") or {}).get("ended_at")]


def test_one_markdown_file_per_node_and_nothing_else_but_the_readme(store, tmp_path):
    out = tmp_path / "vault"
    result = exported(store, out)
    assert result["ok"] is True
    node_ids = sorted(n["id"] for n in mod("ops.backup").export_all(store)["nodes"])
    assert names(out) == sorted([*(f"{i}.md" for i in node_ids), "README.md"])  # Markdown files only
    assert result["files"] == len(node_ids)
    head = (out / "g-pantry.md").read_text().splitlines()[0]
    assert head == "# Pantry in order"  # the title is the first heading


def test_every_live_link_is_a_wiki_link_with_its_reason_on_the_source_note(store, tmp_path):
    out = tmp_path / "vault"
    exported(store, out)
    links = live_links(store)
    assert len(links) >= 16  # the demo grid's links, all four kinds
    for link in links:
        note = (out / f"{link['from']}.md").read_text().splitlines()
        reason = link["props"].get("reason")
        lines = [ln for ln in note if f"[[{link['to']}]]" in ln]
        assert lines, (link["from"], link["to"])
        if reason:
            assert any(reason in ln for ln in lines), (link["from"], link["to"], reason)
    # the twin: a note holds no wiki link to a node it has no link to
    pantry = (out / "g-pantry.md").read_text()
    assert "[[g-guests]]" not in pantry and "[[g-kitchen]]" in pantry


def test_the_readme_calls_it_the_obsidian_export_and_never_the_adapter(store, tmp_path):
    out = tmp_path / "vault"
    exported(store, out)
    readme = (out / "README.md").read_text()
    assert "Obsidian export" in readme
    assert "Obsidian adapter" not in readme and "Obsidian adapter" not in " ".join(
        p.read_text() for p in out.glob("*.md") if p.name != "README.md"
    )


def test_exporting_again_leaves_the_same_files(store, tmp_path):
    out = tmp_path / "vault"
    exported(store, out)
    first = {p.name: p.read_text() for p in out.glob("*.md")}
    exported(store, out)
    second = {p.name: p.read_text() for p in out.glob("*.md")}
    assert first.keys() == second.keys() and len(second) == len(first)


def test_the_command_writes_the_folder_for_the_person_and_an_agent_is_refused(tmp_path, capsys):
    path = closed_day_store(tmp_path)
    refused = run(capsys, "export-obsidian", "--store", path, "--out-dir", tmp_path / "other", "--agent", "helper")
    assert refused.code != 0 and not (tmp_path / "other").exists()
    r = run(capsys, "export-obsidian", "--store", path, "--out-dir", tmp_path / "vault")  # the twin
    assert r.code == 0, r.text
    files = names(tmp_path / "vault")
    assert "README.md" in files and len(files) > 1 and all(f.endswith(".md") for f in files)
