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
<XMBC>
  <Applications>
    <Application>
      <Description>Default</Description>
      <Layer1><MouseButton4>No Change (Don't intercept)</MouseButton4></Layer1>
    </Application>
    <Application>
      <Description>matlab.exe</Description>
      <Process>matlab.exe</Process>
      <Layer1>
        <MouseButton4>Simulated Keys: (during)[{CTRL}{SHIFT}r]</MouseButton4>
        <MouseButton5>Simulated Keys: (during)[{CTRL}r]</MouseButton5>
        <MiddleButton>No Change (Don't intercept)</MiddleButton>
      </Layer1>
    </Application>
    <Application>
      <Description>eclipse</Description>
      <WindowCaption>eclipse-workspace - Java Programs</WindowCaption>
      <Layer1><MouseButton5><Keys>{F11}</Keys></MouseButton5></Layer1>
    </Application>
  </Applications>
</XMBC>"""


def test_xmbc_import(tmp_path):
    f = tmp_path / "x.xml"
    f.write_text(SAMPLE)
    ps = import_file(str(f))
    assert [p.match_type for p in ps] == ["default", "process", "title"]
    m = ps[1]
    assert m.match == "matlab.exe"
    assert m.layers[0].buttons["8"].keys == "{CTRL}{SHIFT}r"
    assert m.layers[0].buttons["8"].mode == "during"
    assert m.layers[0].buttons["7"].keys == "{CTRL}r"
    assert "3" not in m.layers[0].buttons
    assert ps[2].layers[0].buttons["7"].keys == "{F11}"
