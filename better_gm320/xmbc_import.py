"""Import profiles from X-Mouse Button Control (XMBCSettings.xml).

X-Mouse's XML layout has changed across versions, so this reader is
deliberately tolerant: it looks for elements that describe an application
(process / window caption) and, inside them, per-layer button settings.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from .model import Action, Layer, Profile

# X-Mouse button names -> our button ids. "Mouse button 4" (XButton1, Back)
# arrives from our side button 8 and "Mouse button 5" (Forward) from 7.
BUTTON_TAGS = {
    "leftbutton": "1", "left": "1", "lbutton": "1",
    "rightbutton": "2", "right": "2", "rbutton": "2",
    "middlebutton": "3", "middle": "3", "mbutton": "3",
    "mousebutton4": "8", "xbutton1": "8", "button4": "8", "mb4": "8",
    "mousebutton5": "7", "xbutton2": "7", "button5": "7", "mb5": "7",
    "wheelup": "wheel_up", "wheeldown": "wheel_down",
}
PROCESS_TAGS = {"process", "processname", "exe", "application"}
CAPTION_TAGS = {"windowcaption", "caption", "windowtitle", "title"}
NAME_TAGS = {"description", "name", "profilename"}
NO_CHANGE = re.compile(r"no\s*change|don'?t\s*intercept|^\s*$|^0$", re.I)
KEYS_IN_BRACKETS = re.compile(r"\[(.*)\]\s*$", re.S)


def _norm(tag: str) -> str:
    return re.sub(r"[^a-z0-9]", "", tag.split("}")[-1].lower())


def _text(el: ET.Element, tags: set[str]) -> str:
    for c in el:
        if _norm(c.tag) in tags and (c.text or "").strip():
            return c.text.strip()
    for k, v in el.attrib.items():
        if _norm(k) in tags and v.strip():
            return v.strip()
    return ""


def _all_text(el: ET.Element) -> list[str]:
    out = [el.text or ""] + list(el.attrib.values())
    for c in el.iter():
        if c is not el:
            out.append(c.text or "")
            out += list(c.attrib.values())
    return [t.strip() for t in out if t and t.strip()]


def _action_from(el: ET.Element) -> Action | None:
    texts = _all_text(el)
    blob = " ".join(texts)
    if not texts or all(NO_CHANGE.search(t) for t in texts):
        return None
    low = blob.lower()
    if "disable" in low:
        return Action(type="disable")
    mode = "press"
    if "(during)" in low or "while" in low:
        mode = "during"
    elif "release" in low:
        mode = "release"
    elif "repeat" in low:
        mode = "repeat"
    # Prefer an explicit key-string element / attribute.
    for c in [el, *el.iter()]:
        for name, val in [(c.tag, c.text or ""), *c.attrib.items()]:
            if _norm(name) in {"keys", "simulatedkeys", "keystrokes", "custom", "text"} and val.strip():
                return Action(type="keys", keys=val.strip(), mode=mode)
    m = KEYS_IN_BRACKETS.search(blob)
    if m:
        return Action(type="keys", keys=m.group(1), mode=mode)
    if "{" in blob:
        return Action(type="keys", keys=blob[blob.index("{"):].strip(), mode=mode)
    for media, words in (("VOLUP", "volume up"), ("VOLDOWN", "volume down"), ("MUTE", "mute"),
                         ("MEDIAPLAY", "play"), ("MEDIANEXT", "next track"),
                         ("MEDIAPREV", "previous track")):
        if words in low:
            return Action(type="media", media=media)
    return None


def _layer_from(el: ET.Element, name: str) -> Layer:
    layer = Layer(name=name)
    for c in el.iter():
        b = BUTTON_TAGS.get(_norm(c.tag))
        if b and b not in layer.buttons:
            a = _action_from(c)
            if a:
                layer.buttons[b] = a
    return layer


def _profile_from(el: ET.Element) -> Profile | None:
    proc = _text(el, PROCESS_TAGS)
    cap = _text(el, CAPTION_TAGS)
    desc = _text(el, NAME_TAGS)
    is_default = _norm(el.tag).startswith("default") or desc.lower() == "default"
    if not (proc or cap or is_default):
        return None
    layers_el = [c for c in el.iter() if re.fullmatch(r"layer\d+", _norm(c.tag))]
    if layers_el:
        layers = [_layer_from(l, f"Layer {i + 1}") for i, l in enumerate(layers_el)]
        # drop trailing empty layers
        while len(layers) > 1 and not layers[-1].buttons:
            layers.pop()
    else:
        layers = [_layer_from(el, "Layer 1")]
    if is_default:
        return Profile(name="Default", match_type="default", layers=layers)
    if proc and proc.lower() not in ("all", "*"):
        return Profile(name=desc or proc.rsplit(".", 1)[0], match_type="process",
                       match=proc.rsplit("\\", 1)[-1], layers=layers)
    if cap and cap.lower() not in ("all", "not defined", "*"):
        return Profile(name=(desc or cap)[:30], match_type="title", match=cap, layers=layers)
    return None


def import_file(path: str) -> list[Profile]:
    root = ET.parse(path).getroot()
    profiles: list[Profile] = []
    seen: set[int] = set()
    for el in root.iter():
        if id(el) in seen:
            continue
        p = _profile_from(el)
        if p is None:
            continue
        # skip nested matches inside this profile
        for d in el.iter():
            seen.add(id(d))
        profiles.append(p)
    return profiles
