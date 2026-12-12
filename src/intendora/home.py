"""Where Intendora keeps a person's data: one folder, named by INTENDORA_HOME or the platform's usual place."""

import os
import pathlib
import sys


def default_data_home():
    """The platform's usual place for the data folder, whatever INTENDORA_HOME says."""
    home = pathlib.Path(os.path.expanduser("~"))
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "Intendora"
    if sys.platform == "win32":
        base = os.environ.get("APPDATA")
        return (pathlib.Path(base) if base else home / "AppData" / "Roaming") / "Intendora"
    xdg = os.environ.get("XDG_DATA_HOME")
    return (pathlib.Path(xdg) if xdg else home / ".local" / "share") / "intendora"


def data_home():
    """The folder that holds the store: INTENDORA_HOME, else the platform default (not created here)."""
    named = os.environ.get("INTENDORA_HOME")
    return pathlib.Path(named) if named else default_data_home()


MARKER = ".intendora-home"
MARKER_TEXT = "This folder belongs to Intendora. `intendora remove` takes it away, with everything Intendora put on this computer.\n"


def private_data_folder(folder):
    """Make the data folder (and its parents) if missing, and leave it 0o700 whatever the umask; the folder only, never what is inside.

    It also leaves the marker file that tells `intendora remove` the folder is Intendora's own.
    """
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(folder, 0o700)
    marker = folder / MARKER
    if not marker.exists():
        marker.write_text(MARKER_TEXT, "utf-8")
