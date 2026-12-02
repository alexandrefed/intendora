#!/usr/bin/env python3
"""Generate the page's CSS custom properties from design/tokens.json."""

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_IN = ROOT / "design" / "tokens.json"
DEFAULT_OUT = ROOT / "src" / "intendora" / "web" / "static" / "css" / "tokens.css"
PREFIX = {
    "typography": "--typography-",
    "rounded": "--rounded-",
    "spacing": "--spacing-",
    "relief": "--relief-",
    "motion": "--motion-",
    "components": "--components-",
}
PALETTES = ("ember", "sunrise", "weight")
START_KEYS = ("iu", "i", "u", "n", "end")
HEADER = (
    "/* Generated from design/tokens.json by scripts/gen_tokens.py. "
    "Do not edit by hand: change the tokens and run the script again. */\n"
)


def kebab(name):
    return re.sub(r"([A-Z])", lambda m: "-" + m.group(1).lower(), name)


def text(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValueError("unsupported token value: %r" % (value,))  # noqa: UP031
    return str(value)


def reference(value):
    """A token reference such as {rounded.square} or {colors.text-primary} as a var(); None when it has no custom property."""
    m = re.fullmatch(r"\{(\w+)\.([\w-]+)\}", value)
    if not m:
        return value
    group, name = m.groups()
    if group == "colors":
        return "var(--%s)" % name  # noqa: UP031
    if group in PREFIX and group != "typography":
        return "var(%s%s)" % (PREFIX[group], name)  # noqa: UP031
    return None


def collect(tokens):
    palette = tokens.get("palette", "ember")
    if palette not in PALETTES:
        raise ValueError("unknown palette %r: choose one of %s" % (palette, ", ".join(PALETTES)))  # noqa: UP031
    light, dark = {}, {}
    for key, value in tokens["colors"].items():
        if key.endswith("-dark"):
            dark["--" + key[: -len("-dark")]] = text(value)
        else:
            light["--" + key] = text(value)
    for group, prefix in PREFIX.items():
        for key, value in tokens[group].items():
            if isinstance(value, dict):
                for sub, v in value.items():
                    shown = reference(text(v)) if group == "components" else text(v)
                    if shown is not None:
                        light[prefix + key + "-" + kebab(sub)] = shown
            else:
                light[prefix + key] = text(value)
    # The page paints from these five names and from no palette name: the chosen palette is the only thing that moves.
    for key in START_KEYS:
        light["--start-" + key] = "var(--%s-%s)" % (palette, key)  # noqa: UP031
        dark["--start-" + key] = "var(--%s-%s)" % (palette, key)  # noqa: UP031
    return light, dark


def block(selector, props, indent=""):
    lines = [indent + selector + " {"]
    lines += ["%s  %s: %s;" % (indent, n, props[n]) for n in sorted(props)]  # noqa: UP031
    lines.append(indent + "}")
    return "\n".join(lines)


def render(tokens):
    light, dark = collect(tokens)
    media = "@media (prefers-color-scheme: dark) {\n" + block(":root", dark, "  ") + "\n}"
    parts = [block(":root", light), media, block(':root[data-theme="dark"]', dark)]
    return HEADER + "\n" + "\n\n".join(parts) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tokens", type=pathlib.Path, default=DEFAULT_IN)
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    try:
        tokens = json.loads(args.tokens.read_text(encoding="utf-8"))
        css = render(tokens)
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as err:
        print("gen_tokens: cannot read tokens from %s: %s" % (args.tokens, err), file=sys.stderr)  # noqa: UP031
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(css)
    return 0


if __name__ == "__main__":
    sys.exit(main())
