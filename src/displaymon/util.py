"""Helpers for locating data files (UI XML, icons) during development."""

from __future__ import annotations

import sys
from pathlib import Path

from gi.repository import Adw, Gtk


def data_dir() -> Path:
    """Return the directory holding data files.

    In a source checkout this is ``<repo>/data``; when installed via pip it
    falls back to ``<prefix>/share/display-mon``.
    """
    source_data = Path(__file__).resolve().parents[2] / "data"
    if source_data.is_dir():
        return source_data

    installed = Path(sys.prefix) / "share" / "display-mon"
    if installed.is_dir():
        return installed

    raise FileNotFoundError("Could not locate the display-mon data directory")


def load_ui(name: str) -> Gtk.Builder:
    """Load ``data/ui/<name>.ui`` with Gtk.Builder.

    ``Adw.init()`` registers all libadwaita GTypes with the GObject type
    system; without it, GtkBuilder cannot resolve ``Adw*`` class names.
    """
    Adw.init()
    path = data_dir() / "ui" / f"{name}.ui"
    return Gtk.Builder.new_from_file(str(path))
