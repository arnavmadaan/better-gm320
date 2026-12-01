"""Import profiles from X-Mouse Button Control (XMBCSettings.xml, v2.x).

Layout of the file (2.20):
    <root>
      <Default ...>                    default profile
        <Left action=".." keys=".." keyaction=".." .../>   layer 1
        <Layer1> <Left .../> ... </Layer1>                 layer 2 (Layer2 = layer 3, ...)
      </Default>
      <Applications>
        <Application Name="game.exe" Description=".." Enabled="true" ScrollLines="3" InvertScrolling="false">
          <Left .../>          layer 1
          <Left_Layer1 .../>   layer 2 (_Layer2 = layer 3, ...)

Button elements: Left, Right, Middle, XLeft (mouse button 4 / Back),
XRight (mouse button 5 / Forward), WheelUp, WheelDown, TiltLeft, TiltRight.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from .model import Action, Layer, Profile

# X-Mouse element -> our button id. Back (XButton1) comes from side button 8,
# Forward (XButton2) from side button 7, given the default trigger setup.
BUTTONS = {"Left": "1", "Right": "2", "Middle": "3", "XLeft": "8", "XRight": "7",
           "WheelUp": "wheel_up", "WheelDown": "wheel_down"}
NO_CHANGE = "40"
SIMULATED_KEYS = "28"
# keyaction index -> our key mode (X-Mouse's "How to send the simulated keys" list)
KEY_MODES = {"0": "press", "1": "release", "2": "during", "3": "repeat", "4": "repeat"}
LAYER_SUFFIX = re.compile(r"^(\w+?)_Layer(\d+)$")


@dataclass
class ImportReport:
    profiles: list[Profile] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)   # human-readable notes


def _action(el: ET.Element) -> Action | None:
    code = el.get("action", NO_CHANGE)
    if code == NO_CHANGE:
        return None
    if code == SIMULATED_KEYS:
        keys = el.get("keys", "")
        if not keys:
            return None
        return Action(type="keys", keys=keys, mode=KEY_MODES.get(el.get("keyaction", "0"), "press"),
                      interval_ms=max(10, int(el.get("keyrepeat", "50") or 50)))
    return Action(type="unsupported", text=code)


def _collect(owner: str, elements, layers: dict[int, Layer], report: ImportReport) -> None:
    for el, layer_no in elements:
        base = el.tag
        m = LAYER_SUFFIX.match(base)
        if m:
            base = m.group(1)
        button = BUTTONS.get(base)
        if button is None:
            if base in ("TiltLeft", "TiltRight") and el.get("action", NO_CHANGE) != NO_CHANGE:
                report.skipped.append(f"{owner}: {base} (the GM320 has no tilt wheel)")
            continue
        a = _action(el)
        if a is None:
            continue
        if a.type == "unsupported":
            report.skipped.append(f"{owner}: {base} uses an X-Mouse action (#{a.text}) "
                                  "that has no equivalent yet")
            continue
        layers.setdefault(layer_no, Layer(name=f"Layer {layer_no + 1}")).buttons[button] = a


def _finish(layers: dict[int, Layer]) -> list[Layer]:
    if not layers:
        return [Layer(name="Layer 1")]
    top = max(layers)
    return [layers.get(i, Layer(name=f"Layer {i + 1}")) for i in range(top + 1)]


def _scroll(p: Profile, el: ET.Element) -> None:
    lines = el.get("ScrollLines", "3")
    if lines.isdigit() and lines != "3" and el.get("ScrollPages") != "true":
        p.scroll_lines = int(lines)
    p.invert_scroll = el.get("InvertScrolling") == "true"


def import_file(path: str) -> ImportReport:
    root = ET.parse(path).getroot()
    report = ImportReport()

    d = root.find("Default")
    if d is not None:
        layers: dict[int, Layer] = {}
        items = [(c, 0) for c in d]
        for c in d:
            m = re.fullmatch(r"Layer(\d+)", c.tag)
            if m:
                items += [(b, int(m.group(1))) for b in c]
        _collect("Default", items, layers, report)
        p = Profile(name="Default", match_type="default", layers=_finish(layers))
        _scroll(p, d)
        report.profiles.append(p)

    apps = root.find("Applications")
    for a in (apps if apps is not None else []):
        exe = (a.get("Name") or "").strip()
        if not exe:
            continue
        desc = (a.get("Description") or "").strip()
        name = desc if desc else exe.rsplit(".", 1)[0]
        if len(name) > 48:
            name = name[:47].rstrip() + "…"
        layers = {}
        items = []
        for c in a:
            m = LAYER_SUFFIX.match(c.tag)
            items.append((c, int(m.group(2)) if m else 0))
        _collect(name, items, layers, report)
        match_type = "process" if a.get("MatchType", "1") == "1" or exe.lower().endswith(".exe") else "title"
        p = Profile(name=name, match_type=match_type, match=exe,
                    enabled=a.get("Enabled", "true") == "true", layers=_finish(layers))
        _scroll(p, a)
        report.profiles.append(p)
    return report
