"""Smoke tests: import checks and data-file integrity (no display needed)."""

import xml.etree.ElementTree as ET

import pytest


def test_imports():
    import displaymon  # noqa: F401
    from displaymon import app, main, util, window  # noqa: F401


def test_util_module_imports_gi():
    pytest.importorskip("gi")
    from displaymon.util import data_dir, load_ui

    d = data_dir()
    assert (d / "ui" / "window.ui").is_file()


def test_window_ui_is_valid_xml():
    from pathlib import Path

    ui = Path(__file__).resolve().parents[1] / "data" / "ui" / "window.ui"
    root = ET.parse(ui).getroot()
    assert root.tag == "interface"


def test_app_id_shape():
    from displaymon.main import APP_ID

    assert "." in APP_ID and " " not in APP_ID
