"""Decision 0018, point 5: a word the glossary says is "never used for it" does not appear in any text a person or the AI reads.

The forbidden words come from `docs/GLOSSARY.md`: every table row's last column ("Never used for it"), read as comma-separated
words, with parenthesised notes dropped. Two kinds of entry cannot be told apart from everyday English by a word match, and are
listed in `NOT_ENFORCED` with their reason instead of being skipped silently (a test pins that list to the glossary).

Text scanned (the exact fields, so a new field is a decision, not an accident):

1. The served setup script `src/intendora/content/sessions.json` (the one copy of it). Per question: `text`, `why`, `ai_note`, `ai_guidance`, `note`, `stores_nothing_because`, `choices`, `alternative_answers`,
   `text_variants[].text`. Per part: `title`, `label`, `label_later_runs`, `labels_by_run`, `purpose`, `ai_may`, `person_decides`,
   `good_enough`, `screen_notes`, `flow_steps`, `extra_sections[].heading` and `.text`. Per branch: `description` and its questions
   (same fields). The top-level `rules[].text`, `moments[].when`, `.where`, `.brings_back`, `triggers[].what`, `.offered`, and
   `open_any_time` (`button`, `where`, `what_it_does`, `never`). NOT scanned: ids, `how` anchors, `needs`, `suggested_from`, `entity`,
   `stores`, `keep_writes`, `used_later`, `writes`, `*_1_5`, `reworded_in_2`, `changed_in_2`, `captures`, `cut`, `names_from_1_5`,
   `new_store_names`, `*_forms`, `build_impact`, `decision*`, `value_map` (its keys repeat `choices`).
2. The served Markdown: the method guide below its frontmatter (`guide.md`), the connector instructions (`connector.md`), and the
   skill `src/intendora/skills/set-up-my-intendora/SKILL.md` below its frontmatter; HTML comments (the guide's source citations)
   are left out, as comments are in the page's code. The `-v2` copies are checked to stay identical.
3. The AI-facing tool texts: for every tool of `intendora.mcp`, its `title`, the docstring the server serves as the description, and
   every `description` inside its `parameters`.
4. `src/intendora/content/reward_lines.json`: every line's `text` (shown to the person); not `config`, ids or arc descriptions.
5. Strings shown on screen in `src/intendora/web/static/js/*.js` and `static/features/*.js`: string literals that look like words
   (not comments, not CSS class lists, not object keys, not `x["key"]` lookups, not a lone identifier or path), with a backticked
   lowercase single token (an identifier such as `routine`) left out.

A forbidden word counts only as a whole word (or phrase), case-insensitive, with an optional plural `s` or `es`.
"""

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
CONTENT = ROOT / "src" / "intendora" / "content"
STATIC = ROOT / "src" / "intendora" / "web" / "static"
GLOSSARY = ROOT / "docs" / "GLOSSARY.md"

# Words decision 0018 retires on top of the glossary's own column, per glossary term (the glossary text itself is not edited here).
EXTRA_FORBIDDEN = {
    # Decision 0018 point 5: "Habit" is the one name a person reads for a repeated action, in the setup too ("daily action" retires).
    "Habit": ["daily action"],
}

# Glossary entries a word match cannot enforce, because the word is ordinary English the product's own text needs for something else
# ("save" a single field, "the script", "a target for today", "a message"). The glossary forbids each only for the one thing it names,
# which a word match cannot see. Nothing here is a word the glossary forbids and the product has no other use for. key: word -> why.
ORDINARY = "ordinary English in another sense; the glossary forbids it only for the one thing named in its row"
NOT_ENFORCED = {
    word: ORDINARY
    for word in (
        "save", "script", "grid", "name", "off", "target", "revision", "version", "message", "comment", "complete", "home",
        "menu", "exception", "entry", "current", "label", "title", "stage", "refresh", "approve", "squares",
    )
}  # fmt: skip

# Exact phrases that carry another meaning than the glossary term's, each tied to the one source that holds it. The phrase is matched
# inside the text of one field or one literal, so a second use of the same word elsewhere in that source still fails.
# key: (source, phrase) -> reason.
_JOKE = "an everyday sense in a reward line's joke or quotation, not the product word"
_CANCEL = "closes an edit form, it does not reverse a recorded event (the glossary's Undo)"
_ZOOM = "magnifies the page's picture, it is not a name for a goal's 3x3 (the glossary's trail)"
_REJECT = "refuses a proposal, it does not reopen a reached Goal (the glossary's Reopen)"
_CLARITY = "the person's own word for the work an AI must not start during the setup (GR32, W27: the words the product owner checked), not a node type"
ALLOWED = {
    (
        "skills/set-up-my-intendora/SKILL.md",
        "for clarity, not for solving tasks. Start no task during it: a task the person raises",
    ): _CLARITY,
    ("content/reward_lines.json", "one of their tasks was literally"): _JOKE,
    ("content/reward_lines.json", "That task just proved him"): _JOKE,
    ("content/reward_lines.json", "ordinary finished tasks"): _JOKE,
    ("content/reward_lines.json", "Some tasks feel longer"): _JOKE,
    ("content/reward_lines.json", "morning routines"): "a quotation (Sartre), not the product word",
    ("content/reward_lines.json", "has been archived"): _JOKE,
    ("web/static/features/edit_details.js", "Cancel"): _CANCEL,
    ("web/static/features/followups.js", "Cancel"): _CANCEL,
    ("web/static/features/goal_colour_icon.js", "Cancel"): _CANCEL,
    ("web/static/features/group_middle.js", "Cancel"): _CANCEL,
    ("content/reward_lines.json", "on the board before"): _JOKE,
    ("content/reward_lines.json", "drew a box"): _JOKE,
    ("content/reward_lines.json", "ticked a box"): _JOKE,
    ("content/reward_lines.json", "Q4 board deck"): _JOKE,
    (
        "web/static/js/main.js",
        "tap Share",
    ): "the name of the button on an iPhone's own screen that adds the app to the home screen, not the guide's share",
    ("web/static/js/views.js", "Zoom out"): _ZOOM,
    ("web/static/js/views.js", "Zoom in"): _ZOOM,
    (
        "web/static/features/history.js",
        "Start the next pillar when you are ready",
    ): "the owner's approved wording (decision 0015, the pause after a reached goal), with pillar for goal since the owner's 11 Dec word: a new centre goal, not the successor",
    (
        "content/sessions.json",
        "parked or archived; nothing is deleted",
    ): "rule 8 offers a choice between two states; archived is its own state (the glossary's Archived row), and the sentence says no node is destroyed",
    ("web/static/features/proposals_queue.js", "Reject"): _REJECT,
}

QUALIFIED = re.compile(r"\b(on its own|on screen|only)\b")
_PAREN = re.compile(r"\([^)]*\)")


# ------------------------------------------------------------------------------------------------- the glossary


def glossary_rows(text=None):
    """[(term, [forbidden entry, ...])] from every table row of the glossary (4 columns, header and rule rows left out)."""
    rows = []
    for line in (GLOSSARY.read_text(encoding="utf-8") if text is None else text).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
        if len(cells) != 4 or cells[0] in {"Term", ""} or set(cells[0]) <= set("-: "):
            continue
        entries = [e.strip(" `\"'") for e in _PAREN.sub("", cells[3]).split(",")]
        rows.append((cells[0], [e for e in entries if e]))
    return rows


def _term_names(rows):
    """Every word of every glossary term's own name: a forbidden entry that is another term's name is that term, not a leftover."""
    return {re.sub(r"s$", "", w) for term, _ in rows for w in re.findall(r"[a-z]+", term.lower())}


def forbidden_words(text=None):
    """{word or phrase (lower case): glossary term} for every enforceable entry, with decision 0018's extra words.

    Left out: an entry with a `<placeholder>` in it, an entry that is another term's own name ("done", "step", "draft"), an entry the
    glossary itself qualifies ("slot on its own", "edge on screen": the bare word is allowed elsewhere), and the ordinary-English words
    of `NOT_ENFORCED`.
    """
    rows = glossary_rows(text)
    names = _term_names(rows)
    found = {}
    for term, entries in rows:
        for entry in entries + EXTRA_FORBIDDEN.get(term, []):
            word = entry.lower()
            if "<" in word or word in NOT_ENFORCED or re.sub(r"s$", "", word) in names or QUALIFIED.search(word):
                continue
            found.setdefault(word, term)
    return found


def _pattern(word):
    body = r"[\s-]+".join(re.escape(part) for part in re.split(r"[\s-]+", word))
    return re.compile(rf"(?<![\w-]){body}(?:e?s)?(?![\w-])", re.IGNORECASE)


def violations(source, location, text, words=None):
    """[(source, location, forbidden word, glossary term, phrase around it)] for one piece of text, allow-list applied."""
    out = []
    allowed = [
        (m.start(), m.end()) for (src, phrase) in ALLOWED if src == source for m in re.finditer(re.escape(phrase), text)
    ]
    for word, term in (forbidden_words() if words is None else words).items():
        for m in _pattern(word).finditer(text):
            if any(a <= m.start() and m.end() <= b for a, b in allowed):
                continue
            around = text[max(0, m.start() - 30) : m.end() + 30].replace("\n", " ")
            out.append((source, location, word, term, around))
    return out


# ------------------------------------------------------------------------------------------------- what is scanned

_TEXT_KEYS = {
    "text", "why", "ai_note", "ai_guidance", "note", "stores_nothing_because", "title", "label", "label_later_runs",
    "purpose", "ai_may", "person_decides", "good_enough", "screen_notes", "heading", "description", "when", "where",
    "brings_back", "what", "offered", "button", "what_it_does", "never",
}  # fmt: skip
_LIST_KEYS = {"choices", "alternative_answers", "flow_steps"}
_SKIP_KEYS = {
    "how", "needs", "suggested_from", "entity", "stores", "keep_writes", "used_later", "writes", "captures", "cut",
    "names_from_1_5", "new_store_names", "build_impact", "decision", "decision_page", "value_map", "value_map_1_5",
    "keep_writes_forms", "needs_forms", "suggested_from_forms", "creates", "when_default", "condition", "answer_shape",
    "answer_shape_1_5", "for_each", "repeat", "check_of", "required_scope", "sets", "method", "scope",
}  # fmt: skip
_SKIP_SUFFIX = ("_1_5", "_in_2")


def _script_strings(node, path=""):
    """(location, string) for the person- and AI-facing fields of the script (see the module docstring)."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key in _SKIP_KEYS or key.endswith(_SKIP_SUFFIX):
                continue
            here = f"{path}.{key}" if path else key
            if key == "labels_by_run" and isinstance(value, dict):
                for run, label in value.items():
                    yield f"{here}.{run}", label
            elif isinstance(value, str):
                if key in _TEXT_KEYS:
                    yield here, value
            elif key in _LIST_KEYS and isinstance(value, list):
                for i, item in enumerate(value):
                    if isinstance(item, str):
                        yield f"{here}[{i}]", item
            else:
                yield from _script_strings(value, here)
    elif isinstance(node, list):
        for i, item in enumerate(node):
            yield from _script_strings(item, f"{path}[{i}]")


def script_texts():
    script = json.loads((CONTENT / "sessions.json").read_text(encoding="utf-8"))
    for location, text in _script_strings(script):
        yield "content/sessions.json", location, text


def _after_frontmatter(text):
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() == "---"), 0)
        return end + 2, "\n".join(lines[end + 1 :])
    return 1, text


def markdown_texts():
    for name, path in (
        ("content/guide.md", CONTENT / "guide.md"),
        ("content/connector.md", CONTENT / "connector.md"),
        (
            "skills/set-up-my-intendora/SKILL.md",
            ROOT / "src" / "intendora" / "skills" / "set-up-my-intendora" / "SKILL.md",
        ),
    ):
        first, body = _after_frontmatter(path.read_text(encoding="utf-8"))
        body = _HTML_COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), body)  # keeps the line numbers
        for number, line in enumerate(body.split("\n"), first):
            yield name, f"line {number}", _without_identifiers(line)


def _walk_descriptions(node, path):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "description" and isinstance(value, str):
                yield f"{path}.description", value
            else:
                yield from _walk_descriptions(value, f"{path}.{key}")
    elif isinstance(node, list):
        for i, item in enumerate(node):
            yield from _walk_descriptions(item, f"{path}[{i}]")


def tool_texts():
    from intendora.mcp import load_tools

    for tool in load_tools("intendora.mcp"):
        where = f"tool {tool.name}"
        yield "mcp tools", f"{where} title", tool.title or ""
        yield "mcp tools", f"{where} description", tool.run.__doc__ or tool.title or ""
        for location, text in _walk_descriptions(tool.parameters or {}, f"{where}.parameters"):
            yield "mcp tools", location, text


def reward_texts():
    data = json.loads((CONTENT / "reward_lines.json").read_text(encoding="utf-8"))

    def walk(node, path):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "text" and isinstance(value, str):
                    yield f"{path}.text", value
                elif key not in {"config", "notes"}:
                    yield from walk(value, f"{path}.{key}")
        elif isinstance(node, list):
            for i, item in enumerate(node):
                yield from walk(item, f"{path}[{i}]")

    for location, text in walk(data, ""):
        yield "content/reward_lines.json", location.lstrip("."), text


_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_IDENTIFIER_SPAN = re.compile(r"`[a-z_][a-z0-9_.-]*`")


def _without_identifiers(text):
    """A backticked lowercase single token is an identifier (a part id, a field), not words a person reads."""
    return _IDENTIFIER_SPAN.sub(" ", text)


# --- the page's string literals


def _css_classes():
    names = set()
    for css in list((STATIC / "css").glob("*.css")) + list((STATIC / "features").glob("*.css")):
        names.update(re.findall(r"\.([A-Za-z_][\w-]*)", css.read_text(encoding="utf-8")))
    return names


def js_literals(src):
    """[(line, text, prev, next)] for each string literal of a JavaScript source; comments and regular expressions are skipped.

    `prev` and `next` are the nearest non-blank characters either side, so an object key or a `x["key"]` lookup can be told apart.
    """
    out, i, n, line = [], 0, len(src), 1
    while i < n:
        c = src[i]
        if c == "\n":
            line, i = line + 1, i + 1
        elif src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            line += src.count("\n", i, j)
            i = j
        elif c == "/" and _regex_starts_here(src, i):
            i = _end_of_regex(src, i)
        elif c in "'\"`":
            j, text, start = i + 1, [], line
            while j < n and src[j] != c:
                if src[j] == "\\":
                    text.append(src[j + 1] if j + 1 < n else "")
                    j += 2
                    continue
                if c == "`" and src.startswith("${", j):
                    depth, j = 1, j + 2
                    while j < n and depth:
                        depth += (src[j] == "{") - (src[j] == "}")
                        j += 1
                    text.append(" ")
                    continue
                if src[j] == "\n":
                    line += 1
                text.append(src[j])
                j += 1
            before = src[:i].rstrip()
            after = src[j + 1 :].lstrip()
            out.append((start, "".join(text), before[-1:], after[:1]))
            i = j + 1
        else:
            i += 1
    return out


def _regex_starts_here(src, i):
    k = i - 1
    while k >= 0 and src[k] in " \t":
        k -= 1
    return k < 0 or src[k] in "(,=:[!&|?{};\n" or src[max(0, k - 5) : k + 1] == "return"


def _end_of_regex(src, i):
    j, in_class, n = i + 1, False, len(src)
    while j < n and src[j] != "\n" and (src[j] != "/" or in_class):
        if src[j] == "\\":
            j += 1
        elif src[j] == "[":
            in_class = True
        elif src[j] == "]":
            in_class = False
        j += 1
    return j + 1 if j < n and src[j] == "/" else i + 1


TAG = re.compile(r"</?[A-Za-z][^<>]*>")  # a real tag, never a "<" in words


def shown_literals(src, classes):
    """The string literals of one script that a person could read: see the module docstring, item 5."""
    for line, text, prev, nxt in js_literals(src):
        if not re.search(r"[A-Za-z]{3,}", text) or not re.search(r"[A-Za-z]{2,}\s+[A-Za-z]|^[A-Z][a-z]+", text.strip()):
            continue  # a lone lower-case token is an identifier, a key or a path
        if nxt == ":" and prev in "{,":
            continue  # an object key
        if prev == "[" and nxt == "]":
            continue  # a lookup such as holders["target date"]
        text = TAG.sub(" ", text)  # markup is not shown as words, but the text between its tags is
        if not re.search(r"[A-Za-z]{3,}", text):
            continue  # nothing but tags (a drawing)
        tokens = text.split()
        if tokens and all(t in classes for t in tokens):
            continue  # a list of CSS classes
        yield line, _without_identifiers(text)


def page_texts():
    classes = _css_classes()
    files = sorted((STATIC / "js").glob("*.js")) + sorted((STATIC / "features").glob("*.js"))
    for path in files:
        for line, text in shown_literals(path.read_text(encoding="utf-8"), classes):
            yield f"web/static/{path.parent.name}/{path.name}", f"line {line}", text


def everything_read():
    yield from script_texts()
    yield from markdown_texts()
    yield from tool_texts()
    yield from reward_texts()
    yield from page_texts()


# ------------------------------------------------------------------------------------------------- the checks


def test_the_glossary_yields_its_forbidden_words_and_decision_0018s_extra_one():
    words = forbidden_words()
    assert words["routine"] == "Habit"
    assert words["daily action"] == "Habit"
    assert words["sub-goal"] == "lasting pillar"  # GR37: the pillar row is two, the first holds the words
    assert words["tile"] == "square"
    assert "<block>-<position>" not in words and not any("(" in w for w in words)
    assert len(words) > 40


def test_the_guard_bites_on_a_sub_goal_and_on_a_daily_action():
    found = violations("synthetic", "field", "Break the goal into sub-goals.")
    assert [(w, t) for _, _, w, t, _ in found] == [("sub-goal", "lasting pillar")]
    found = violations("synthetic", "field", "Press Done on your Daily action today.")
    assert [(w, t) for _, _, w, t, _ in found] == [("daily action", "Habit")]
    both = violations("synthetic", "field", "A sub goal and a daily action, then a routine.")
    assert {w for _, _, w, _, _ in both} == {"sub-goal", "daily action", "routine"}


def test_the_guard_does_not_flag_the_word_inside_a_longer_word_or_a_clean_sentence():
    assert violations("synthetic", "field", "Add one Habit to this Goal; the grid shows the next Step.") == []
    assert violations("synthetic", "field", "A subgoalie is not it, and routinely is a different word.") == []


def test_the_failure_message_names_the_source_the_place_the_word_and_the_term():
    [(source, location, word, term, around)] = violations("content/guide.md", "line 12", "Set up your daily action.")
    assert (source, location, word, term) == ("content/guide.md", "line 12", "daily action", "Habit")
    assert "daily action" in around


def test_the_page_scan_reads_shown_words_and_leaves_identifiers_keys_and_comments():
    src = (
        "// a daily action in a comment\n"
        'const a = { class: "sq sq-empty", title: "Plan your daily action" };\n'
        'const b = holders["target date"];\n'
        "const c = /a 'quoted' routine/.test(x);\n"
        "const d = `Move your ${name} sub-goal`;\n"
        "const e = \"<svg><circle r='3'/></svg>\";\n"
        'const f = "<h2>Move your daily action</h2>";\n'
    )
    shown = [t.strip() for _, t in shown_literals(src, {"sq", "sq-empty", "class"})]
    assert shown == ["Plan your daily action", "Move your   sub-goal", "Move your daily action"]


def test_the_scan_has_something_to_look_at_in_every_source():
    seen = {}
    for source, _, text in everything_read():
        seen[source] = seen.get(source, 0) + bool(text.strip())
    for expected in (
        "content/sessions.json",
        "content/guide.md",
        "mcp tools",
        "content/reward_lines.json",
    ):
        assert seen.get(expected, 0) > 5, expected
    assert seen.get("content/connector.md", 0) > 0  # the connector instructions are two short paragraphs now
    assert sum(v for k, v in seen.items() if k.startswith("web/static")) > 100


def test_no_word_the_glossary_forbids_is_in_any_text_a_person_or_the_ai_reads():
    words = forbidden_words()
    found = []
    for source, location, text in everything_read():
        found += violations(source, location, text, words)
    report = "\n".join(
        f"{source} {location}: '{word}' (glossary term: {term}) in: ...{around}..."
        for source, location, word, term, around in found
    )
    assert not found, f"{len(found)} forbidden word(s) in person- or AI-facing text:\n{report}"


def test_the_allow_list_and_the_not_enforced_list_name_real_things():
    """No stale entry: an allowed phrase still occurs in its source, an unenforced word is still in the glossary's column."""
    present = {(src, phrase): False for (src, phrase) in ALLOWED}
    for source, _, text in everything_read():
        for key in present:
            present[key] |= key[0] == source and key[1] in text
    assert [k for k, seen in present.items() if not seen] == []
    in_glossary = {e.lower() for _, entries in glossary_rows() for e in entries}
    assert sorted(set(NOT_ENFORCED) - in_glossary) == []
    assert all(reason for reason in {**ALLOWED, **NOT_ENFORCED}.values())
