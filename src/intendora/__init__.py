"""Intendora: a goal grid kept in an embedded graph database."""

from importlib import metadata

try:
    __version__ = metadata.version("intendora")
except metadata.PackageNotFoundError:  # run from a bare checkout that was never installed
    __version__ = "0.1.0"
