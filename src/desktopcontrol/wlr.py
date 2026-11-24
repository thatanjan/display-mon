"""Monitor information via wlr-randr (wlr-output-management protocol).

Parses `wlr-randr` stdout into Output dataclasses. Fetch is async via
Gio.Subprocess so the UI never blocks.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from gi.repository import Gio, GLib


@dataclass
class Mode:
    width: int
    height: int
    refresh: float  # Hz


@dataclass
class Output:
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

    @property
    def display_name(self) -> str:
        return self.model or self.description or self.name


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


def fetch_outputs_async(
    callback: Callable[[list[Output], str | None], None]
) -> None:
    """Run wlr-randr asynchronously. Calls callback(outputs, error)."""

    def _done(proc: Gio.Subprocess, result) -> None:
        try:
            ok, stdout, _stderr = proc.communicate_utf8_finish(result)
        except GLib.Error as e:  # pragma: no cover
            callback([], str(e))
            return
        if not ok or proc.get_exit_status() != 0:
            callback([], "wlr-randr failed; is it installed and running on wlroots/Hyprland?")
            return
        callback(parse(stdout or ""), None)

    try:
        proc = Gio.Subprocess.new(
            ["wlr-randr"],
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE,
        )
    except Exception as e:
        callback([], f"could not run wlr-randr: {e}")
        return
    proc.communicate_utf8_async(None, None, _done)
