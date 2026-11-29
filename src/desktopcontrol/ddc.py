"""DDC/CI access through the ddcutil CLI.

Maps a DRM connector (for example DP-1) to a ddcutil display number and
reads or writes VCP feature values (brightness, contrast, sharpness).
Calls block, so run them from a worker thread, never the GTK main loop.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass

_DISPLAY_RE = re.compile(r"^Display (\d+)\s*$")
_CONNECTOR_RE = re.compile(r"DRM_connector:\s+card\d+-(\S+)")
_VALUE_RE = re.compile(r"current value =\s*(\d+),\s*max value =\s*(\d+)")


@dataclass(frozen=True)
class Feature:
    """One adjustable VCP feature. Range comes from the monitor itself."""

    code: str
    label: str


FEATURES: tuple[Feature, ...] = (
    Feature("0x10", "Brightness"),
    Feature("0x12", "Contrast"),
    Feature("0x87", "Sharpness"),
)


def find_displays() -> dict[str, int]:
    """Return {connector: display number} from `ddcutil detect`.

    Empty dict when ddcutil is missing or no DDC display answers.
    """
    try:
        out = subprocess.run(
            ["ddcutil", "detect"], capture_output=True, text=True, timeout=30
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    result: dict[str, int] = {}
    number: int | None = None
    for line in out.splitlines():
        m = _DISPLAY_RE.match(line)
        if m:
            number = int(m.group(1))
            continue
        m = _CONNECTOR_RE.search(line)
        if m and number is not None:
            result[m.group(1)] = number
    return result


def get_value(display: int, code: str) -> tuple[int, int] | None:
    """Read (current, maximum) of one VCP feature, or None on failure."""
    try:
        out = subprocess.run(
            ["ddcutil", "--display", str(display), "getvcp", code],
            capture_output=True, text=True, timeout=20,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = _VALUE_RE.search(out)
    return (int(m.group(1)), int(m.group(2))) if m else None


def set_value(display: int, code: str, value: int) -> bool:
    """Write one VCP feature value. True when ddcutil exits 0."""
    try:
        proc = subprocess.run(
            ["ddcutil", "--display", str(display), "setvcp", code, str(value)],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0
