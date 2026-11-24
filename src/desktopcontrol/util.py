"""Helpers for locating data files (icons) during development."""

from __future__ import annotations

import sys
from pathlib import Path


def data_dir() -> Path:
    """Return the directory holding data files.

    In a source checkout this is ``<repo>/data``; when installed via pip it
    falls back to ``<prefix>/share/desktop-control``.
    """
    source_data = Path(__file__).resolve().parents[2] / "data"
    if source_data.is_dir():
        return source_data

    installed = Path(sys.prefix) / "share" / "desktop-control"
    if installed.is_dir():
        return installed

    raise FileNotFoundError("Could not locate the desktop-control data directory")
