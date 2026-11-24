"""Smoke tests: import checks and data-file integrity (no display needed)."""

from pathlib import Path

import pytest


def test_imports():
    """Every package module imports without a display."""
    import desktopcontrol  # noqa: F401
    from desktopcontrol import app, main, util, window  # noqa: F401


def test_no_ui_xml_left():
    """The old data/ui XML directory must stay deleted."""
    assert not (Path(__file__).resolve().parents[1] / "data" / "ui").exists()


def test_util_data_dir():
    """data_dir() finds the icons directory in a source checkout."""
    pytest.importorskip("gi")
    from desktopcontrol.util import data_dir

    assert (data_dir() / "icons").is_dir()


def test_app_id_shape():
    """APP_ID looks like a reverse-domain D-Bus name."""
    from desktopcontrol.main import APP_ID

    assert "." in APP_ID and " " not in APP_ID
