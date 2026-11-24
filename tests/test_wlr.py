"""Tests for wlr-randr output parsing."""

from desktopcontrol import wlr

SAMPLE = '''\
DP-1 "GIGA-BYTE TECHNOLOGY CO., LTD. GS32Q 23482B600056 (DP-1)"
  Make: GIGA-BYTE TECHNOLOGY CO., LTD.
  Model: GS32Q
  Serial: 23482B600056
  Physical size: 698x393 mm
  Enabled: yes
  Modes:
    2560x1440 px, 164.998993 Hz (preferred,current)
    1920x1080 px, 120.000000 Hz
  Position: 1920,0
  Transform: normal
  Scale: 1.000000
HDMI-A-1 "BNQ BenQ GW2490 ETY5R00428SL0 (HDMI-A-1)"
  Make: BNQ
  Model: BenQ GW2490
  Enabled: no
  Modes:
    1920x1080 px, 60.000000 Hz (preferred)
  Position: 0,0
  Transform: normal
  Scale: 1.000000
'''


def test_parse_basic():
    """Text parser: identity, current/preferred flags, position, modes."""
    outs = wlr.parse(SAMPLE)
    assert [o.name for o in outs] == ["DP-1", "HDMI-A-1"]
    dp1 = outs[0]
    assert dp1.model == "GS32Q"
    assert dp1.display_name == "GS32Q"
    assert dp1.enabled is True
    assert dp1.current == wlr.Mode(2560, 1440, 164.998993)
    assert dp1.preferred == dp1.current  # (preferred,current) on one line
    assert dp1.position == (1920, 0)
    assert len(dp1.modes) == 2
    assert dp1.scale == 1.0


def test_parse_disabled_output():
    """Disabled outputs keep enabled=False and no current mode."""
    hdmi = wlr.parse(SAMPLE)[1]
    assert hdmi.enabled is False
    assert hdmi.current is None


def test_parse_empty():
    """Empty input yields no outputs."""
    assert wlr.parse("") == []


SAMPLE_JSON = """
[{"name": "DP-1", "description": "desc (DP-1)", "make": "GIGA-BYTE",
 "model": "GS32Q", "serial": "23482B600056", "enabled": true,
 "physical_size": {"width": 698, "height": 393},
 "modes": [
   {"width": 2560, "height": 1440, "refresh": 164.999, "preferred": true, "current": true},
   {"width": 1920, "height": 1080, "refresh": 120.0, "preferred": false, "current": false}],
 "position": {"x": 1920, "y": 0}, "transform": "normal", "scale": 1.0,
 "adaptive_sync": false}]
"""


def test_parse_json():
    """JSON parser: all extended fields land on the Output."""
    outs = wlr.parse_json(SAMPLE_JSON)
    assert len(outs) == 1
    o = outs[0]
    assert o.name == "DP-1" and o.model == "GS32Q"
    assert o.current == wlr.Mode(2560, 1440, 164.999)
    assert o.preferred == o.current
    assert o.position == (1920, 0)
    assert o.physical_size == (698, 393)
    assert o.adaptive_sync is False
    assert o.max_refresh == 164.999


def test_parse_json_adaptive_sync_missing():
    """Absent adaptive_sync key means unsupported, not off."""
    import json as _json
    data = _json.loads(SAMPLE_JSON)
    del data[0]["adaptive_sync"]
    assert wlr.parse_json(_json.dumps(data))[0].adaptive_sync is None


def _edid_with_hdr():
    """Synthetic 2-block EDID: BNQ id, dated, one HDR data block (PQ+HLG)."""
    block0 = bytearray(128)
    block0[:8] = b"\x00\xff\xff\xff\xff\xff\xff\x00"
    v = (2 << 10) | (14 << 5) | 17  # BNQ (bit 15 reserved)
    block0[8], block0[9] = v >> 8, v & 0xFF
    block0[16], block0[17] = 20, 2024 - 1990
    block0[126] = 1  # one extension block
    cea = bytearray(128)
    cea[0] = 0x02
    cea[2] = (1 << 4) | 0  # one data block
    cea[3] = (6 << 5) | 1  # HDR video block, length 1
    cea[4] = 0x02 | 0x04  # PQ + HLG EOTFs
    return bytes(block0) + bytes(cea)


def test_parse_edid():
    """EDID parser: PNP letters, date, HDR EOTF list from CEA block."""
    info = wlr._parse_edid(_edid_with_hdr())
    assert info["mfg"] == "BNQ"
    assert info["date"] == "2024, week 20"
    assert info["hdr"] == ["HDR10 (PQ)", "HLG"]


def test_parse_edid_no_hdr_block():
    """Without a tag-6 data block the HDR list stays empty."""
    data = _edid_with_hdr()
    cea = bytearray(data[128:])
    cea[3] = (2 << 5) | 1  # video data block instead of HDR
    info = wlr._parse_edid(bytes(cea))
    assert info["hdr"] == []
