"""Adapters to the places an agent's tasks live (architecture FR-40, Appendix C B12). None is imported until a command asks for one by name.

An adapter answers three read-only calls and never writes: `goal_of(task_ref)` is `(goal_ref, goal_reason)` or None, `tasks_for(goal_id)`
lists the task references that point at the goal, `exists(task_ref)` is true or false. A task reference is `<system>:<id>`.
"""

import importlib

KNOWN = {"obsidian": ("intendora.adapters.obsidian", "ObsidianAdapter")}


def adapter_class(name):
    """The adapter class called `name`, imported now; None when there is no such adapter."""
    found = KNOWN.get(name)
    if found is None:
        return None
    return getattr(importlib.import_module(found[0]), found[1])


class AdapterFileError(Exception):
    """An adapter file that cannot be used; the words say what is wrong with it and name the file."""


def load_file(path):
    """The adapter an adapter FILE defines, built and ready: its class `Adapter`, which takes no argument.

    Only `tasks-check --adapter-file` calls this, so a file is read when somebody names it and never before. The file is run as code."""
    import importlib.util
    import pathlib

    file = pathlib.Path(path)
    if not file.is_file():
        raise AdapterFileError(f"there is no adapter file '{file.name}'.")
    spec = importlib.util.spec_from_file_location("intendora_adapter_file", file)
    if spec is None or spec.loader is None:
        raise AdapterFileError(f"'{file.name}' is not a Python file.")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as e:  # noqa: BLE001 - the file is the owner's code: whatever it raises is a refusal, not a crash
        raise AdapterFileError(f"'{file.name}' failed when it was loaded ({type(e).__name__}).") from None
    made = getattr(module, "Adapter", None)
    if not isinstance(made, type):
        raise AdapterFileError(f"'{file.name}' defines no class `Adapter`.")
    try:
        found = made()
    except Exception as e:  # noqa: BLE001
        raise AdapterFileError(f"the `Adapter` of '{file.name}' could not be built ({type(e).__name__}).") from None
    for call in ("refs", "goal_of", "tasks_for", "exists"):
        if not callable(getattr(found, call, None)):
            raise AdapterFileError(f"the `Adapter` of '{file.name}' has no `{call}`.")
    return found
