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
    hdmi = wlr.parse(SAMPLE)[1]
    assert hdmi.enabled is False
    assert hdmi.current is None


def test_parse_empty():
    assert wlr.parse("") == []
