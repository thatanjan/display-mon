#!/usr/bin/env python3
"""Generate VCP (DDC/CI) data files from the ddcutil CLI.

Run on the target machine (needs I2C access, usually group i2c):

    python tools/gen_vcp_catalog.py

Outputs:
    data/vcp_catalog.json    static catalog: every VCP code ddcutil knows
                             (name, description, MCCS versions, subsets,
                             attributes) from `ddcutil vcpinfo`
    data/vcp_monitors.json   per-monitor snapshot: which codes each
                             attached monitor supports, with current/max
                             values from `ddcutil getvcp all`

JSON over a Python literal: plain data, no import side effects, readable
by any tool.
"""
from __future__ import annotations

import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT_DIR = REPO / "data"

_VCP_RE = re.compile(r"^VCP code 0x([0-9a-fA-F]{2}) \((.*?)\s*\): (.*)$")
_CONT_RE = re.compile(r"current value =\s*(\d+), max value =\s*(\d+)")


def run(args: list[str]) -> str:
    proc = subprocess.run(args, capture_output=True, text=True)
    if proc.returncode != 0:
        sys.exit(f"FAILED: {' '.join(args)}\n{proc.stderr.strip()}")
    return proc.stdout


def parse_vcpinfo(text: str) -> list[dict]:
    """Parse `ddcutil vcpinfo` into catalog entries."""
    entries: list[dict] = []
    cur: dict | None = None
    desc_lines: list[str] = []

    def flush() -> None:
        if cur is not None:
            cur["description"] = " ".join(desc_lines).strip()
            entries.append(cur)

    for line in text.splitlines():
        if line.startswith("VCP code "):
            flush()
            m = re.match(r"VCP code ([0-9A-Fa-f]{2}): (.*)", line)
            cur, desc_lines = {
                "code": f"0x{m.group(1).upper()}",
                "name": m.group(2).strip(),
                "mccs_versions": [],
                "feature_subsets": [],
                "attributes": [],
            }, []
        elif cur is None:
            continue
        elif line.strip().startswith("MCCS versions:"):
            cur["mccs_versions"] = _csv(line.split(":", 1)[1])
        elif line.strip().startswith("ddcutil feature subsets:"):
            cur["feature_subsets"] = _csv(line.split(":", 1)[1])
        elif "Attributes" in line and line.strip().startswith("Attributes"):
            ver_m = re.search(r"Attributes \(v([\d.]+)\):", line)
            rw, kind, detail = _split_attrs(line.split(":", 1)[1])
            cur["attributes"].append({
                "version": f"v{ver_m.group(1)}" if ver_m else None,
                "rw": rw, "kind": kind, "detail": detail,
            })
        elif line.startswith("   "):
            desc_lines.append(line.strip())
    flush()
    return entries


def _csv(part: str) -> list[str]:
    return [x.strip() for x in part.strip().split(",") if x.strip()]


def _split_attrs(part: str) -> tuple[str | None, str | None, str | None]:
    """'Read Write, Continuous (normal)' -> ('Read Write','Continuous','normal')"""
    part = part.strip().rstrip(",")
    if not part:
        return None, None, None
    pieces = _csv(part)
    rw = pieces[0] if pieces else None
    kind = detail = None
    if len(pieces) > 1:
        m = re.match(r"(\S+)\s+\((\w+)\)", pieces[1])
        if m:
            kind, detail = m.group(1), m.group(2)
        else:
            kind = pieces[1]
    return rw, kind, detail


def parse_getvcp_all(text: str) -> list[dict]:
    """Parse `ddcutil getvcp all` lines into value records."""
    out = []
    for line in text.splitlines():
        m = _VCP_RE.match(line.strip())
        if not m:
            continue
        code, name, rest = f"0x{m.group(1).upper()}", m.group(2).strip(), m.group(3)
        rec: dict = {"code": code, "name": name, "raw": rest}
        c = _CONT_RE.search(rest)
        if c:
            rec.update(continuous=True, current=int(c.group(1)),
                       maximum=int(c.group(2)))
        else:
            rec["continuous"] = False
        out.append(rec)
    return out


def parse_detect(text: str) -> list[dict]:
    """Map ddcutil display numbers to i2c bus numbers."""
    displays = []
    cur = None
    for line in text.splitlines():
        m = re.match(r"Display (\d+)", line)
        if m:
            cur = {"display": int(m.group(1))}
            displays.append(cur)
        elif cur is not None and "I2C bus" in line:
            bus = line.split(":", 1)[1].strip()
            cur["i2c_bus"] = bus
            cur["busnum"] = int(re.search(r"i2c-(\d+)", bus).group(1))
    return displays


def connector_map() -> dict[int, str]:
    """bus number -> connector name via /sys/class/drm/*-<conn>/ddc."""
    out = {}
    for d in Path("/sys/class/drm").glob("card*-*"):
        ddc = d / "ddc"
        if ddc.is_symlink():
            m = re.search(r"i2c-(\d+)", ddc.resolve().name)
            if m:
                out[int(m.group(1))] = d.name.split("-", 1)[1]
    return out


def main() -> None:
    version = run(["ddcutil", "--version"]).splitlines()[0]
    now = datetime.date.today().isoformat()

    catalog = parse_vcpinfo(run(["ddcutil", "vcpinfo"]))
    (OUT_DIR / "vcp_catalog.json").write_text(
        json.dumps({
            "source": "ddcutil vcpinfo",
            "ddcutil": version,
            "generated": now,
            "codes": catalog,
        }, indent=2) + "\n")

    monitors = []
    for disp in parse_detect(run(["ddcutil", "detect"])):
        values = parse_getvcp_all(run(
            ["ddcutil", "-d", str(disp["display"]), "getvcp", "all"]))
        monitors.append({**disp,
                         "connector": connector_map().get(disp["busnum"]),
                         "values": values})
    (OUT_DIR / "vcp_monitors.json").write_text(
        json.dumps({
            "source": "ddcutil getvcp all",
            "ddcutil": version,
            "generated": now,
            "monitors": monitors,
        }, indent=2) + "\n")

    print(f"catalog: {len(catalog)} codes; "
          f"monitors: {[(m['connector'], len(m['values'])) for m in monitors]}")


if __name__ == "__main__":
    main()
