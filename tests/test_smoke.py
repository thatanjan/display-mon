"""Smoke tests: import checks and data-file integrity (no display needed)."""

from pathlib import Path

import pytest


def test_imports():
    import desktopcontrol  # noqa: F401
    from desktopcontrol import app, main, util, window  # noqa: F401


def test_no_ui_xml_left():
    assert not (Path(__file__).resolve().parents[1] / "data" / "ui").exists()


def test_util_data_dir():
    pytest.importorskip("gi")
    from desktopcontrol.util import data_dir

    assert (data_dir() / "icons").is_dir()


def test_app_id_shape():
    from desktopcontrol.main import APP_ID

    assert "." in APP_ID and " " not in APP_ID
