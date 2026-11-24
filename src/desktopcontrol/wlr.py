"""Monitor information via wlr-randr (wlr-output-management protocol).

Parses `wlr-randr` stdout into Output dataclasses. Fetch is async via
Gio.Subprocess so the UI never blocks.
"""
from __future__ import annotations

import glob
import json
import re
from dataclasses import dataclass, field
from typing import Callable

from gi.repository import Gio, GLib


@dataclass
class Mode:
    """One video mode: pixel size plus refresh rate in Hz."""

    width: int
    height: int
    refresh: float  # Hz


@dataclass
class Output:
    """One display output (connector) with its modes, placement and details."""

    name: str  # connector, e.g. "DP-1"
    description: str = ""
    make: str = ""
    model: str = ""
    serial: str = ""
    enabled: bool = False
    modes: list[Mode] = field(default_factory=list)
    preferred: Mode | None = None
    current: Mode | None = None
    position: tuple[int, int] = (0, 0)
    transform: str = "normal"
    scale: float = 1.0
    physical_size: tuple[int, int] | None = None  # mm (width, height)
    adaptive_sync: bool | None = None  # None = not reported / unsupported

    @property
    def display_name(self) -> str:
        """Human-friendly name: model, else description, else connector."""
        return self.model or self.description or self.name

    @property
    def max_refresh(self) -> float | None:
        """Highest refresh rate among all modes this output reports."""
        return max((m.refresh for m in self.modes), default=None)


_MODE_RE = re.compile(r"^(\d+)x(\d+) px, ([\d.]+) Hz")


def parse(text: str) -> list[Output]:
    """Parse `wlr-randr` output into a list of Outputs."""
    outputs: list[Output] = []
    cur: Output | None = None
    for line in text.splitlines():
        if not line.strip():
            continue
        if not line[0].isspace():
            m = re.match(r'^(\S+)(?:\s+"(?P<desc>.*)")?\s*$', line)
            if m:
                cur = Output(name=m.group(1), description=m.group("desc") or "")
                outputs.append(cur)
            continue
        if cur is None:
            continue
        s = line.strip()
        if s.startswith("Make:"):
            cur.make = s[5:].strip()
        elif s.startswith("Model:"):
            cur.model = s[6:].strip()
        elif s.startswith("Serial:"):
            cur.serial = s[7:].strip()
        elif s.startswith("Enabled:"):
            cur.enabled = s[8:].strip() == "yes"
        elif s.startswith("Modes:"):
            pass
        elif (m := _MODE_RE.match(s)):
            mode = Mode(int(m.group(1)), int(m.group(2)), float(m.group(3)))
            cur.modes.append(mode)
            flags = set()
            if "(" in s and s.endswith(")"):
                flags = {f.strip() for f in s[s.index("(") + 1:-1].split(",")}
            if "current" in flags:
                cur.current = mode
            if "preferred" in flags:
                cur.preferred = mode
        elif s.startswith("Position:"):
            x, _, y = s[9:].strip().partition(",")
            try:
                cur.position = (int(x), int(y.strip()))
            except ValueError:
                pass
        elif s.startswith("Transform:"):
            cur.transform = s[10:].strip()
        elif s.startswith("Scale:"):
            try:
                cur.scale = float(s[6:].strip())
            except ValueError:
                pass
    return outputs


def parse_json(text: str) -> list[Output]:
    """Parse `wlr-randr --json` output into a list of Outputs."""
    outputs: list[Output] = []
    for o in json.loads(text):
        out = Output(
            name=o["name"],
            description=o.get("description", ""),
            make=o.get("make", ""),
            model=o.get("model", ""),
            serial=o.get("serial", ""),
            enabled=bool(o.get("enabled", False)),
            transform=o.get("transform", "normal"),
            scale=float(o.get("scale", 1.0)),
            adaptive_sync=o.get("adaptive_sync"),
        )
        pos = o.get("position") or {}
        try:
            out.position = (int(pos.get("x", 0)), int(pos.get("y", 0)))
        except (TypeError, ValueError):
            pass
        ps = o.get("physical_size") or {}
        if ps.get("width") and ps.get("height"):
            out.physical_size = (int(ps["width"]), int(ps["height"]))
        for m in o.get("modes", []):
            mode = Mode(int(m["width"]), int(m["height"]), float(m["refresh"]))
            out.modes.append(mode)
            if m.get("current"):
                out.current = mode
            if m.get("preferred"):
                out.preferred = mode
        outputs.append(out)
    return outputs


def read_edid(connector: str) -> dict | None:
    """Read + parse the EDID of a connector from sysfs.

    Returns {"mfg": str, "date": str, "hdr": [str, ...]} or None when the
    EDID is missing/unreadable (needs read access to /sys/class/drm).
    """
    for path in glob.glob(f"/sys/class/drm/card*-{connector}/edid"):
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            return None
        if len(data) < 128 or data[:8] != b"\x00\xff\xff\xff\xff\xff\xff\x00":
            return None
        return _parse_edid(data)
    return None


def _parse_edid(data: bytes) -> dict:
    """Extract PNP manufacturer id, manufacture date and HDR EOTFs from
    a raw EDID blob (block 0 + CEA-861 extension blocks)."""
    info: dict = {"mfg": "", "date": "", "hdr": []}

    # Manufacturer ID: bytes 8-9 big-endian; bit 15 reserved, then three
    # 5-bit ASCII letters (offset 0x40) at shifts 10, 5, 0.
    v = (data[8] << 8) | data[9]
    letters = [(v >> 10) & 0x1F, (v >> 5) & 0x1F, v & 0x1F]
    info["mfg"] = "".join(chr(0x40 + c) for c in letters if 1 <= c <= 26)

    week, year = data[16], data[17] + 1990
    if 1 <= week <= 255:
        info["date"] = f"{year}, week {week}"
    elif year >= 1990:
        info["date"] = str(year)

    # CEA-861 extension blocks: HDR video data block (tag 6) lists EOTFs.
    ext_count = data[126] if len(data) >= 127 else 0
    for i in range(ext_count):
        off = 128 * (i + 1)
        if off + 4 > len(data) or data[off] != 0x02:
            continue
        p = off + 3
        for _ in range((data[off + 2] >> 4) & 0x0F):
            if p >= off + 128:
                break
            header = data[p]
            tag, length = header >> 5, header & 0x7F
            if tag == 6 and length >= 1 and p + 1 < off + 128:
                eotf = data[p + 1]
                if eotf & 0x01:
                    info["hdr"].append("Traditional Gamma")
                if eotf & 0x02:
                    info["hdr"].append("HDR10 (PQ)")
                if eotf & 0x04:
                    info["hdr"].append("HLG")
            p += 1 + length
    return info


def fetch_outputs_async(
    callback: Callable[[list[Output], str | None], None]
) -> None:
    """Run wlr-randr asynchronously. Calls callback(outputs, error)."""

    def _done(proc: Gio.Subprocess, result) -> None:
        """Subprocess finish: parse JSON stdout, hand result to callback."""
        try:
            ok, stdout, _stderr = proc.communicate_utf8_finish(result)
        except GLib.Error as e:  # pragma: no cover
            callback([], str(e))
            return
        if not ok or proc.get_exit_status() != 0:
            callback([], "wlr-randr failed; is it installed and running on wlroots/Hyprland?")
            return
        try:
            callback(parse_json(stdout or ""), None)
        except (ValueError, KeyError) as e:
            callback([], f"could not parse wlr-randr JSON: {e}")

    try:
        proc = Gio.Subprocess.new(
            ["wlr-randr", "--json"],
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE,
        )
    except Exception as e:
        callback([], f"could not run wlr-randr: {e}")
        return
    proc.communicate_utf8_async(None, None, _done)
