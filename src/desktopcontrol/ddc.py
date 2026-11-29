"""DDC/CI access through the ddcutil CLI.

Maps a DRM connector (for example DP-1) to a ddcutil display number and
reads or writes VCP feature values (brightness, contrast, sharpness).
Gamma (0x72) is a preset list: the monitor's capabilities string gives
the SL bytes, written as two-byte values with SH = 0 (tested on BenQ
GW2490: setvcp 72 x0050 .. x00a0 accepted).
Calls block, so run them from a worker thread, never the GTK main loop.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass

_DISPLAY_RE = re.compile(r"^Display (\d+)\s*$")
_CONNECTOR_RE = re.compile(r"DRM_connector:\s+card\d+-(\S+)")
_VALUE_RE = re.compile(r"current value =\s*(\d+),\s*max value =\s*(\d+)")
_GAMMA_SL_RE = re.compile(r"sl=0x([0-9A-Fa-f]{2})")
_FEATURE_RE = re.compile(r"^\s*Feature:\s*(\S+)")
_DESCRIPTOR_RE = re.compile(r"descriptor:\s*((?:[0-9A-Fa-f]{2}\s*)+)")

GAMMA_CODE = "0x72"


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


def _run(args: list[str], timeout: int = 20) -> str:
    """stdout of a ddcutil call, or "" when it cannot run."""
    try:
        return subprocess.run(["ddcutil", *args], capture_output=True,
                              text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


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
    out = _run(["--display", str(display), "getvcp", code])
    m = _VALUE_RE.search(out)
    return (int(m.group(1)), int(m.group(2))) if m else None


def get_gamma(display: int) -> int | None:
    """Current gamma preset (SL byte) from getvcp 72, or None."""
    m = _GAMMA_SL_RE.search(_run(["--display", str(display), "getvcp", GAMMA_CODE]))
    return int(m.group(1), 16) if m else None


def gamma_presets(display: int) -> list[int]:
    """Gamma preset SL bytes, in the order the monitor lists them.

    Read from the feature 72 descriptor in `ddcutil capabilities`.
    Empty list when the monitor lists none.
    """
    in_gamma = False
    for line in _run(["--display", str(display), "capabilities"]).splitlines():
        m = _FEATURE_RE.match(line)
        if m:
            in_gamma = m.group(1).upper() == "72"
            continue
        if in_gamma:
            d = _DESCRIPTOR_RE.search(line)
            if d:
                return [int(t, 16) for t in d.group(1).split()]
    return []


def set_value(display: int, code: str, value: int) -> bool:
    """Write one VCP feature value. True when ddcutil exits 0.

    Gamma: value is the preset SL byte, sent as x00SS (SH = 0).
    """
    arg = f"x{value:04x}" if code == GAMMA_CODE else str(value)
    try:
        proc = subprocess.run(
            ["ddcutil", "--display", str(display), "setvcp", code, arg],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0
