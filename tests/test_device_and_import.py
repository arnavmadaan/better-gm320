from better_gm320.device import color_packets, mode_packet
from better_gm320.xmbc_import import import_file


def test_mode_packet_layout():
    # rainbow wave, speed 2, full brightness (7), direction 0
    assert mode_packet(0x07, 2, 7) == bytes([0x07, 0x13, 0xFF, 0x72, 0x0B, 0x08, 0x00, 0x00])


def test_mode_packet_high_mode_masks():
    p = mode_packet(0xBB, 3, 7)
    assert p[3] == 0xB3 and p[6] == 0xB0


def test_color_packets_inverted_nibbles():
    pk = color_packets((255, 0, 0))   # red: R full (0), G off (F), B off (F)
    assert len(pk) == 6
    assert pk[0] == bytes([0x07, 0x14, 0x0F, 0x0F, 0, 0, 0, 0])
    assert pk[5][2] == 0xAF


SAMPLE = """<?xml version="1.0"?>
<root>
  <Layers Number="2" />
  <Default ScrollLines="3" InvertScrolling="false">
    <XLeft action="11" keys="" keyaction="2" />
    <XRight action="40" keys="{CTRL}" keyaction="2" />
    <Layer1><XRight action="28" keys="{SPACE}" keyaction="0" /></Layer1>
  </Default>
  <Applications>
    <Application Name="matlab.exe" Description="" Enabled="true" MatchType="1" ScrollLines="3">
      <XLeft action="28" keys="{CTRL}{SHIFT}r" keyaction="2" keyrepeat="0" />
      <XRight action="28" keys="{CTRL}r" keyaction="2" keyrepeat="0" />
      <Middle action="40" keys="" keyaction="2" />
      <XLeft_Layer1 action="40" keys="" />
    </Application>
    <Application Name="blasphemous.exe" Description="Blasphemous" Enabled="true" MatchType="1">
      <Left action="28" keys="k" keyaction="0" />
      <Right action="28" keys="j" keyaction="0" />
      <TiltLeft action="28" keys="x" keyaction="0" />
    </Application>
    <Application Name="javaw.exe" Description="Eclipse" Enabled="false" MatchType="1" InvertScrolling="true" ScrollLines="5">
      <XLeft_Layer1 action="28" keys="{F11}" keyaction="0" />
    </Application>
  </Applications>
</root>"""


def test_xmbc_import(tmp_path):
    f = tmp_path / "x.xml"
    f.write_text(SAMPLE)
    r = import_file(str(f))
    d, m, b, e = r.profiles
    assert d.is_default and len(d.layers) == 2 and d.layers[1].buttons["7"].keys == "{SPACE}"
    assert m.match == "matlab.exe" and m.match_type == "process"
    assert m.layers[0].buttons["8"].keys == "{CTRL}{SHIFT}r"
    assert m.layers[0].buttons["8"].mode == "during"
    assert m.layers[0].buttons["7"].keys == "{CTRL}r"
    assert "3" not in m.layers[0].buttons and len(m.layers) == 1
    assert b.name == "Blasphemous" and b.layers[0].buttons["1"].keys == "k"
    assert b.layers[0].buttons["1"].mode == "press"
    assert not e.enabled and e.invert_scroll and e.scroll_lines == 5
    assert e.layers[1].buttons["8"].keys == "{F11}"
    assert any("#11" in s for s in r.skipped) and any("tilt" in s for s in r.skipped)
