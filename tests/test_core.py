from better_gm320 import keyparse
from better_gm320.engine import Engine, NullOutput
from better_gm320.model import Action, Config, Layer, Profile

CTRL, SHIFT, R = 0xA2, 0xA0, 0x52


def test_parse_combo():
    assert keyparse.parse("{CTRL}{SHIFT}r") == [
        ("down", CTRL), ("down", SHIFT), ("down", R), ("up", R), ("up", SHIFT), ("up", CTRL)]


def test_parse_named_wait_text():
    s = keyparse.parse("{ENTER}{WAIT:50}hi")
    assert s == [("down", 0x0D), ("up", 0x0D), ("wait", 50), ("down", 0x48), ("up", 0x48),
                 ("down", 0x49), ("up", 0x49)]


def test_parse_uppercase_text_is_char():
    assert keyparse.parse("A!") == [("char", "A"), ("char", "!")]


def test_split_hold():
    down, up = keyparse.split_hold(keyparse.parse("{CTRL}c"))
    assert down == [("down", CTRL), ("down", 0x43)]
    assert up == [("up", 0x43), ("up", CTRL)]


def test_trigger_parse():
    assert keyparse.parse_trigger("mouse:x1") == ("mouse", frozenset(), "x1")
    assert keyparse.parse_trigger("key:f13") == ("key", frozenset(), 0x7C)
    kind, mods, vk = keyparse.parse_trigger("key:ctrl+alt+shift+f9")
    assert mods == {0x11, 0x12, 0x10} and vk == 0x78


def make(profiles):
    cfg = Config(profiles=profiles)
    out = NullOutput()
    events = []
    eng = Engine(cfg, out, on_button=lambda b, d: events.append((b, d)), synchronous=True)
    return eng, out, events


def test_profile_switching_and_keys():
    default = Profile()
    matlab = Profile(name="MATLAB", match_type="process", match="matlab.exe",
                     layers=[Layer(buttons={"8": Action(type="keys", keys="{CTRL}r")})])
    eng, out, _ = make([default, matlab])
    # default profile: side button passes through untouched
    assert eng.handle_mouse("x1", True) is False
    eng.set_focus("MATLAB.exe", "MATLAB R2025b")
    assert eng.profile is matlab
    assert eng.handle_mouse("x1", True) is True
    assert eng.handle_mouse("x1", False) is True
    assert out.log == [("key_down", CTRL), ("key_down", R), ("key_up", R), ("key_up", CTRL)]


def test_title_match():
    eclipse = Profile(name="Eclipse", match_type="title", match="eclipse-workspace")
    eng, _, _ = make([Profile(), eclipse])
    eng.set_focus("javaw.exe", "eclipse-workspace - Java Programs/src/P1.java - Eclipse IDE")
    assert eng.profile is eclipse


def test_during_mode_holds_until_release():
    p = Profile(layers=[Layer(buttons={"7": Action(type="keys", keys="{SHIFT}", mode="during")})])
    eng, out, _ = make([p])
    eng.handle_mouse("x2", True)
    assert out.log == [("key_down", SHIFT)]
    eng.handle_mouse("x2", False)
    assert out.log[-1] == ("key_up", SHIFT)


def test_key_trigger_f13_swallowed_and_mapped():
    p = Profile(layers=[Layer(buttons={"4": Action(type="media", media="VOLUP")})])
    eng, out, events = make([p])
    assert eng.handle_key(0x7C, True) is True    # F13 down
    assert eng.handle_key(0x7C, True) is True    # auto-repeat ignored
    assert eng.handle_key(0x7C, False) is True   # F13 up
    assert out.log == [("key_down", 0xAF), ("key_up", 0xAF)]
    assert events == [("4", True), ("4", False)]


def test_combo_trigger_releases_firmware_mods():
    cfg_p = Profile(layers=[Layer(buttons={"5": Action(type="keys", keys="{CTRL}v")})])
    eng, out, _ = make([cfg_p])
    eng.cfg.settings.triggers["5"] = "key:ctrl+alt+shift+f9"
    eng.reload()
    for vk in (0xA2, 0xA4, 0xA0):
        assert eng.handle_key(vk, True) is False
    assert eng.handle_key(0x78, True) is True
    assert out.log[0] == ("mask",)
    assert {e[1] for e in out.log[1:4]} == {0xA0, 0xA2, 0xA4}
    assert out.log[4:] == [("key_down", CTRL), ("key_down", 0x56), ("key_up", 0x56), ("key_up", CTRL)]


def test_layers_hold_and_next():
    p = Profile(layers=[
        Layer(buttons={"6": Action(type="layer_hold", layer=1), "8": Action(type="keys", keys="a")}),
        Layer(buttons={"8": Action(type="keys", keys="b")}),
    ])
    eng, out, _ = make([p])
    eng.handle_key(0x7E, True)            # F15 = button 6, hold layer 2
    eng.handle_mouse("x1", True)
    eng.handle_mouse("x1", False)
    eng.handle_key(0x7E, False)
    eng.handle_mouse("x1", True)
    assert [v for k, v in out.log if k == "key_down"] == [0x42, 0x41]


def test_disable_and_pause():
    p = Profile(layers=[Layer(buttons={"3": Action(type="disable"),
                                       "8": Action(type="toggle_remap")})])
    eng, out, _ = make([p])
    assert eng.handle_mouse("middle", True) is True
    eng.handle_mouse("x1", True); eng.handle_mouse("x1", False)   # pause
    assert eng.handle_mouse("middle", True) is False
    assert out.log == []


def test_scroll_invert():
    p = Profile(invert_scroll=True)
    eng, out, _ = make([p])
    assert eng.handle_wheel(120) is True
    assert out.log == [("wheel", -3)]


def test_config_roundtrip(tmp_path):
    from better_gm320.model import load_config, save_config
    cfg = Config(profiles=[Profile(), Profile(name="X", match_type="process", match="x.exe",
                                              layers=[Layer(buttons={"4": Action(type="keys", keys="{F5}")})])])
    f = tmp_path / "c.json"
    save_config(cfg, f)
    back = load_config(f)
    assert back.profiles[1].layers[0].buttons["4"].keys == "{F5}"
    assert back.settings.triggers["7"] == "mouse:x2"


def test_xmouse_tags():
    assert keyparse.parse("{VOL+}{LMB}") == [("down", 0xAF), ("up", 0xAF), ("mdown", "left"), ("mup", "left")]
    down, up = keyparse.split_hold(keyparse.parse("{RMB}"))
    assert down == [("mdown", "right")] and up == [("mup", "right")]


def test_learn_trigger_key_and_mouse():
    eng, out, _ = make([Profile()])
    got = []
    eng.learn_cb = got.append
    assert eng.handle_key(0xA2, True) is False          # ctrl passes through
    assert eng.handle_key(0x43, True) is True           # C captured
    assert eng.handle_key(0x43, False) is True
    assert got == ["key:ctrl+c"] and eng.learn_cb is None
    assert "keyboard can send Ctrl + C" in keyparse.trigger_conflict(got[0])
    eng.learn_cb = got.append
    assert eng.handle_mouse("left", True) is False      # UI clicks still work
    assert eng.handle_mouse("x2", True) is True
    assert eng.handle_mouse("x2", False) is True
    assert got[-1] == "mouse:x2" and keyparse.trigger_conflict("mouse:x2") == ""
    assert keyparse.trigger_conflict("key:f13") == ""
    assert keyparse.trigger_conflict("key:ctrl+alt+shift+f9") == ""
    assert keyparse.parse_trigger(keyparse.trigger_spec_for_key(0x2C, set())) == ("key", frozenset(), 0x2C)


def test_vendor_messages():
    p = Profile(layers=[Layer(buttons={"5": Action(type="media", media="MUTE"),
                                       "4": Action(type="keys", keys="a")})])
    eng, out, events = make([p])
    eng.cfg.settings.triggers.update({"5": "vendor:f6:04", "4": "vendor:f8"})
    eng.reload()
    eng.handle_vendor(0xF6, 0x04)          # press
    eng.handle_vendor(0xF6, 0x84)          # release
    assert out.log == [("key_down", 0xAD), ("key_up", 0xAD)]
    assert events[:2] == [("5", True), ("5", False)]
    out.log.clear()
    eng.handle_vendor(0xF8, 0x02)          # DPI press with stage 2
    eng.handle_vendor(0xF8, 0x83)          # its pair: no second tap
    eng.handle_vendor(0xF8, 0x03)          # next press, stage 3: same trigger
    assert [e for e in out.log if e[0] == "key_down"] == [("key_down", 0x41)] * 2
    got = []
    eng.learn_cb = got.append
    eng.handle_vendor(0xF6, 0x04)
    assert got == ["vendor:f6:04"]
    assert keyparse.trigger_conflict("vendor:f6:04") == ""


def test_duplicate_triggers_repaired_on_load():
    c = Config.from_dict({"profiles": [], "settings": {"triggers": {
        "5": "vendor:f6:04", "6": "vendor:f6:04", "4": "vendor:f8"}}})
    assert c.settings.triggers["5"] == "vendor:f6:04"
    assert c.settings.triggers["6"] == "none:"
    eng, out, events = make([Profile()])
    eng.cfg.settings.triggers.update(c.settings.triggers)
    eng.reload()
    eng.handle_vendor(0xF6, 0x04)
    assert events[0] == ("5", True)
