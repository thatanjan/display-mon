"""DDC/CI access through the ddcutil CLI.

Maps a DRM connector (for example DP-1) to a ddcutil display number and
reads or writes VCP feature values (brightness, contrast, sharpness).
Gamma (0x72) and color preset (0x14) are preset lists: the monitor's
capabilities string gives the SL bytes. Gamma writes as a two-byte value
with SH = 0 (tested on BenQ GW2490: setvcp 72 x0050 .. x00a0 accepted);
color preset writes the one-byte SL value (setvcp 14 x05).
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
_COLOR_CUR_RE = re.compile(r"(?:\(0x|sl=0x)([0-9A-Fa-f]{2})")
_FEATURE_RE = re.compile(r"^\s*Feature:\s*(\S+)")
_DESCRIPTOR_RE = re.compile(r"descriptor:\s*((?:[0-9A-Fa-f]{2}\s*)+)")
_PRESET_VALUE_RE = re.compile(r"^\s+([0-9A-Fa-f]{2}):\s+(.+?)\s*$")

GAMMA_CODE = "0x72"
COLOR_PRESET_CODE = "0x14"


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


def get_color_preset(display: int) -> int | None:
    """Current color preset (SL byte) from getvcp 14, or None.

    Handles both "(0x05)" and "sl=0x06" readback forms.
    """
    m = _COLOR_CUR_RE.search(
        _run(["--display", str(display), "getvcp", COLOR_PRESET_CODE]))
    return int(m.group(1), 16) if m else None


def color_presets(display: int) -> list[tuple[int, str]]:
    """Color preset (SL byte, label) pairs from the feature 14 Values
    table in `ddcutil capabilities`, minus the "user" entries.

    Empty list when the monitor lists none.
    """
    in_feature = False
    result: list[tuple[int, str]] = []
    for line in _run(["--display", str(display), "capabilities"]).splitlines():
        m = _FEATURE_RE.match(line)
        if m:
            in_feature = m.group(1).upper() == "14"
            continue
        if not in_feature:
            continue
        v = _PRESET_VALUE_RE.match(line)
        if v:
            label = v.group(2).strip()
            if "user" not in label.lower():
                result.append((int(v.group(1), 16), label))
    return result


def set_value(display: int, code: str, value: int) -> bool:
    """Write one VCP feature value. True when ddcutil exits 0.

    Gamma: value is the preset SL byte, sent as x00SS (SH = 0).
    Color preset: value is the preset SL byte, sent as xSS (one byte).
    """
    if code == GAMMA_CODE:
        arg = f"x{value:04x}"
    elif code == COLOR_PRESET_CODE:
        arg = f"x{value:02x}"
    else:
        arg = str(value)
    try:
        proc = subprocess.run(
            ["ddcutil", "--display", str(display), "setvcp", code, arg],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0
