"""Where Intendora keeps a person's data: one folder, named by INTENDORA_HOME or the platform's usual place."""

import os
import pathlib
import sys


def data_home():
    """The folder that holds the store: INTENDORA_HOME, else the platform default (not created here)."""
    named = os.environ.get("INTENDORA_HOME")
    if named:
        return pathlib.Path(named)
    home = pathlib.Path(os.path.expanduser("~"))
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "Intendora"
    if sys.platform == "win32":
        base = os.environ.get("APPDATA")
        return (pathlib.Path(base) if base else home / "AppData" / "Roaming") / "Intendora"
    xdg = os.environ.get("XDG_DATA_HOME")
    return (pathlib.Path(xdg) if xdg else home / ".local" / "share") / "intendora"
