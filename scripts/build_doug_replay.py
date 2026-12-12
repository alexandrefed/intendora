"""Builds demo/doug-replay.json, the turns the demo's "See how his AI built it" steps through, from demo/doug-exchange/ and nothing else.

The exchange files hold the words as spoken and the squares each AI turn saved; plan.json chooses the turns, the 3x3 to show and what is cut for length (a whole
paragraph kept or an exact stretch removed). Every line of the output is a stretch of a turn in the exchange files, so a line that is not in the exchange cannot be built.
`--check` compares with the committed file and fails when they differ (the test runs it); without it the file is written. Never edit demo/doug-replay.json by hand.
"""

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
FOLDER = ROOT / "demo" / "doug-exchange"
OUT = ROOT / "demo" / "doug-replay.json"
ABOUT = (
    "Built by scripts/build_doug_replay.py from demo/doug-exchange/: do not edit by hand. Doug is an invented claims adjuster shipping his first paid app; the turns are his and his AI's "
    "own words from real exchanges between a simulated Doug and an AI connected to Intendora, shortened by whole paragraphs or sentences. Each step names the squares its AI turn saved "
    "(`saved`, with the title they had then), squares that were there before (`already`), squares removed (`removed`), a reason on a link (`reason`), titles that changed (`titles`) "
    "and the 3x3 to show (`view`: goal, pillar:<id>, milestone:<id> or grid)."
)


def parse(path):
    """{turn number: {"who", "text", "saved", "reason", "removed"}} of one exchange file."""
    turns, cur = {}, None
    for line in path.read_text("utf-8").split("\n"):
        m = re.fullmatch(r"## (\d+) (me|ai)", line)
        if m:
            cur = turns[int(m[1])] = {"who": m[2], "lines": [], "saved": [], "reason": [], "removed": []}
        elif cur is not None:
            tag = re.match(r"(saved|reason|removed): (.*)", line)
            if tag and cur["who"] == "ai":
                cur[tag[1]].append(tag[2])
            else:
                cur["lines"].append(line)
    for t in turns.values():
        t["text"] = "\n".join(t.pop("lines")).strip()
    return turns


def plain(text):
    """The words without their markdown: links become their text, bold and italics lose their marks."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return text.replace("**", "").replace("*", "")


def shown(turn_no, text, step):
    for cut in step.get("cut", {}).get(str(turn_no), []):
        assert cut in text, f"turn {turn_no}: the cut {cut!r} is not in the turn"
        text = text.replace(cut, "")
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    keep = step.get("keep", {}).get(str(turn_no))
    if keep is not None:
        paras = [paras[i] for i in keep]
    return plain("\n\n".join(paras))


def square(line):
    kind, id, title, pos, parent, icon = [x.strip() for x in line.split("|")]
    return {
        "kind": kind,
        "id": id,
        "title": title,
        **({"pos": int(pos)} if pos else {}),
        **({"parent": parent} if parent else {}),
        **({"icon": icon} if icon else {}),
    }


def build():
    plan = json.loads((FOLDER / "plan.json").read_text("utf-8"))
    sittings = []
    for sitting in plan["sittings"]:
        turns = parse(FOLDER / sitting["file"]) if "file" in sitting else {}
        names, parents = {}, {}  # a square's title and its parent, as far as the replay has shown it
        steps = []
        for step in sitting["steps"]:
            out = {"view": step["view"]}
            if "intro" in step:
                out["intro"] = step["intro"]
            talk, saved, reasons, removed = [], list(step.get("saved", [])), [], []
            for n in step["turns"]:
                t = turns[n]
                talk.append({"who": t["who"], "words": shown(n, t["text"], step)})
                saved += [square(x) for x in t["saved"]]
                reasons += [x.split("|", 1) for x in t["reason"]]
                removed += [x.strip() for x in t["removed"]]
            out["talk"] = talk
            for key in ("titles", "already"):
                if key in step:
                    out[key] = step[key]
            if saved:
                out["saved"] = saved
            if removed:
                out["removed"] = removed
            for item in [*step.get("already", []), *saved]:
                names[item["id"]], parents[item["id"]] = item["title"], item.get("parent")
            names.update(step.get("titles", {}))
            if len(reasons) == 1:
                sq, text = reasons[0][0].strip(), reasons[0][1].strip()
                out["reason"] = {
                    "id": sq,
                    "to": names[parents[sq]] if parents.get(sq) else "the main goal",
                    "text": text,
                }
            out["note"] = step["note"]
            steps.append(out)
        sittings.append(
            {
                "title": sitting["title"],
                "key": sitting["key"],
                **({"own_squares": True} if sitting.get("own_squares") else {}),
                "steps": steps,
            }
        )
        spoken = [x["who"] for s in steps for x in s["talk"]]
        assert all(a != b for a, b in zip(spoken, spoken[1:], strict=False)), (
            f"{sitting['title']}: the talk does not alternate"
        )
        assert all(not s["talk"] or s["talk"][-1]["who"] == "ai" for s in steps), (
            f"{sitting['title']}: a step ends on Doug"
        )
    return {"about": ABOUT, "sittings": sittings}


if __name__ == "__main__":
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if "--check" in sys.argv:
        sys.exit(
            0
            if OUT.read_text("utf-8") == text
            else "demo/doug-replay.json is not what scripts/build_doug_replay.py builds from demo/doug-exchange/"
        )
    OUT.write_text(text, "utf-8")
