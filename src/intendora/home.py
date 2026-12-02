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


def private_data_folder(folder):
    """Make the data folder (and its parents) if missing, and leave it 0o700 whatever the umask; the folder only, never what is inside."""
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(folder, 0o700)
