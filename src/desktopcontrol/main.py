"""Application entry point."""

from __future__ import annotations

import argparse
import sys

from gi.repository import Gio

from . import __version__
from .app import DesktopControlApp

APP_ID = "io.github.desktopcontrol"


def main() -> int:
    """Parse CLI arguments and run the application; returns the exit code."""
    parser = argparse.ArgumentParser(prog="desktop-control", description="desktop-control")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--app-id",
        default=APP_ID,
        help="Override the application ID (useful when running unpackaged).",
    )
    args, extra = parser.parse_known_args()

    flags = Gio.ApplicationFlags.DEFAULT_FLAGS
    app = DesktopControlApp(application_id=args.app_id, flags=flags)
    return app.run([args.app_id, *extra])


if __name__ == "__main__":
    sys.exit(main())
