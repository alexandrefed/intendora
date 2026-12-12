## What this changes, and why

<!-- Say what changes for the person using Intendora, and why it is worth changing. -->

## How you checked it

<!-- The commands are in CONTRIBUTING.md. Paste what they printed, or say which you ran. -->

```
uv run ruff check .
uv run ruff format --check .
uv run pytest tests/unit tests/service -q
npx --yes @biomejs/biome@2.6.10 lint src/intendora/web/static
```

- [ ] These checks pass on my change.
