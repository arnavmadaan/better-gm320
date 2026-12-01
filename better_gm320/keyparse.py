"""Parse X-Mouse-style key strings into key steps.

Syntax (compatible with X-Mouse Button Control's "Simulated Keys"):
    {CTRL}{SHIFT}r     modifiers apply to the next normal key, then release
    {CTRLDOWN} ... {CTRLUP}   explicit hold / release
    {ENTER} {TAB} {F5} {PRTSCN} {VOLUP} ...  named keys
    {WAIT:100}         pause 100 ms
    abc                plain characters are typed as-is
"""
from __future__ import annotations

import re

MODIFIERS = {"CTRL": 0xA2, "SHIFT": 0xA0, "ALT": 0xA4, "WIN": 0x5B,
             "LCTRL": 0xA2, "RCTRL": 0xA3, "LSHIFT": 0xA0, "RSHIFT": 0xA1,
             "LALT": 0xA4, "RALT": 0xA5, "LWIN": 0x5B, "RWIN": 0x5C}

NAMED = {
    "ENTER": 0x0D, "RETURN": 0x0D, "TAB": 0x09, "ESC": 0x1B, "ESCAPE": 0x1B,
    "SPACE": 0x20, "BACKSPACE": 0x08, "BS": 0x08, "BKSP": 0x08,
    "DEL": 0x2E, "DELETE": 0x2E, "INS": 0x2D, "INSERT": 0x2D,
    "HOME": 0x24, "END": 0x23, "PGUP": 0x21, "PGDN": 0x22,
    "UP": 0x26, "DOWN": 0x28, "LEFT": 0x25, "RIGHT": 0x27,
    "PRTSCN": 0x2C, "PRTSC": 0x2C, "PRINTSCREEN": 0x2C, "SNAPSHOT": 0x2C,
    "CAPSLOCK": 0x14, "NUMLOCK": 0x90, "SCROLLLOCK": 0x91, "PAUSE": 0x13,
    "BREAK": 0x13, "APPS": 0x5D, "MENU": 0x5D,
    "VOLUP": 0xAF, "VOLDOWN": 0xAE, "MUTE": 0xAD,
    "MEDIANEXT": 0xB0, "MEDIAPREV": 0xB1, "MEDIASTOP": 0xB2, "MEDIAPLAY": 0xB3,
    "VOL+": 0xAF, "VOL-": 0xAE, "CTRLBREAK": 0x03, "ESCAPE": 0x1B,
    "BROWSERBACK": 0xA6, "BROWSERFORWARD": 0xA7, "BROWSERREFRESH": 0xA8,
    **{f"NUM{i}": 0x60 + i for i in range(10)},
    **{f"F{i}": 0x6F + i for i in range(1, 25)},
}

# Keys that need KEYEVENTF_EXTENDEDKEY when injected.
EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E,
            0x5B, 0x5C, 0x5D, 0xA3, 0xA5, 0x2C, 0x90,
            0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3, 0xA6, 0xA7, 0xA8}

# X-Mouse mouse-button tags. A trailing D / U means "down only" / "up only".
MOUSE_TAGS = {"LMB": "left", "RMB": "right", "MMB": "middle",
              "MB4": "x1", "XMB1": "x1", "MB5": "x2", "XMB2": "x2"}

_TOKEN = re.compile(r"\{([^{}]+)\}|(.)", re.S)

# A step is one of: ("down", vk) ("up", vk) ("wait", ms) ("char", c)
Step = tuple


def char_vk(c: str) -> int | None:
    """VK for characters that map 1:1 to a key without shift."""
    if "a" <= c <= "z":
        return ord(c.upper())
    if "0" <= c <= "9":
        return ord(c)
    return None


def parse(s: str) -> list[Step]:
    steps: list[Step] = []
    pending: list[int] = []   # modifiers waiting for the next key

    def tap(vk: int) -> None:
        for m in pending:
            steps.append(("down", m))
        steps.append(("down", vk))
        steps.append(("up", vk))
        for m in reversed(pending):
            steps.append(("up", m))
        pending.clear()

    for name, ch in _TOKEN.findall(s):
        if name:
            n = name.strip().upper()
            if n.startswith("WAIT:") or n.startswith("SLEEP:"):
                try:
                    steps.append(("wait", int(n.split(":", 1)[1])))
                except ValueError:
                    pass
                continue
            if n in MODIFIERS:
                pending.append(MODIFIERS[n])
                continue
            if n.endswith("DOWN") and n[:-4] in MODIFIERS:
                steps.append(("down", MODIFIERS[n[:-4]]))
                continue
            if n.endswith("UP") and n[:-2] in MODIFIERS:
                steps.append(("up", MODIFIERS[n[:-2]]))
                continue
            if n in NAMED:
                tap(NAMED[n])
                continue
            base, suffix = (n[:-1], n[-1]) if n[-1:] in "DU" and n[:-1] in MOUSE_TAGS else (n, "")
            if base in MOUSE_TAGS:
                btn = MOUSE_TAGS[base]
                if suffix != "U":
                    steps.append(("mdown", btn))
                if suffix != "D":
                    steps.append(("mup", btn))
                continue
            if len(n) == 1:  # {A}
                ch = n.lower()
            else:
                continue  # unknown token: ignore rather than type garbage
        vk = char_vk(ch.lower()) if pending else char_vk(ch)
        if vk is not None:
            tap(vk)
        elif pending and len(ch) == 1 and ch.isprintable():
            # Modifier + punctuation, e.g. {CTRL}= : fall back to the char's VK via OS
            for m in pending:
                steps.append(("down", m))
            steps.append(("char", ch))
            for m in reversed(pending):
                steps.append(("up", m))
            pending.clear()
        else:
            steps.append(("char", ch))
    # Dangling modifiers ("{CTRL}" alone): tap them.
    for m in pending:
        steps.append(("down", m))
        steps.append(("up", m))
    return steps


def split_hold(steps: list[Step]) -> tuple[list[Step], list[Step]]:
    """For "while held" mode: press everything on button down, release on up.

    Returns (down_steps, up_steps). Key-ups are moved to the release phase in
    reverse order, so {CTRL}c held gives Ctrl+C held.
    """
    down = [s for s in steps if s[0] in ("down", "char", "wait", "mdown")]
    held = [s[1] for s in steps if s[0] == "down"]
    seen: set[int] = set()
    up: list[Step] = [("mup", s[1]) for s in reversed(steps) if s[0] == "mdown"]
    for vk in reversed(held):
        if vk not in seen:
            seen.add(vk)
            up.append(("up", vk))
    return down, up


def parse_trigger(spec: str) -> tuple[str, frozenset[int], int | str]:
    """Parse a trigger spec.

    "mouse:x1"               -> ("mouse", {}, "x1")
    "key:f13"                -> ("key", {}, 0x7C)
    "key:ctrl+alt+shift+f9"  -> ("key", {ctrl, alt, shift}, 0x78)
    """
    kind, _, rest = spec.partition(":")
    if kind == "mouse":
        return "mouse", frozenset(), rest.strip().lower()
    if kind == "vendor":                       # private message on the mouse's FF00 channel
        return "vendor", frozenset(), rest.strip().lower()
    parts = [p.strip().upper() for p in rest.split("+") if p.strip()]
    mods = frozenset(_mod_group(p) for p in parts[:-1])
    last = parts[-1] if parts else ""
    vk = NAMED.get(last) or (char_vk(last.lower()) if len(last) == 1 else None) or 0
    if not vk and last.startswith("VK"):
        try:
            vk = int(last[2:], 16)
        except ValueError:
            vk = 0
    return "key", mods, vk


GROUP_NAMES = {0x11: "ctrl", 0x12: "alt", 0x10: "shift", 0x5B: "win"}


def trigger_spec_for_key(vk: int, mod_groups) -> str:
    """Build a trigger spec ("key:ctrl+f9") from a captured key and held modifier groups."""
    name = describe_vk(vk).lower()
    order = [g for g in (0x11, 0x12, 0x10, 0x5B) if g in mod_groups]
    return "key:" + "+".join([GROUP_NAMES[g] for g in order] + [name])


SAFE_TRIGGER_KEYS = {0x7C + i for i in range(12)}  # F13-F24: no keyboard has them


def trigger_conflict(spec: str) -> str:
    """Explain why a trigger would clash with normal keyboard/mouse use ('' if it's fine)."""
    kind, mods, value = parse_trigger(spec)
    if kind == "vendor":
        return ""
    if kind == "mouse":
        if value in ("left", "right", "middle"):
            return f"This is a normal {value} click, so it can't be told apart from buttons 1–3."
        return ""
    if value in SAFE_TRIGGER_KEYS:
        return ""
    if len(mods) >= 3:
        return ""
    combo = " + ".join(x.upper() if len(x) <= 3 else x.capitalize()
                       for x in spec.split(":", 1)[1].split("+"))
    return (f"Your keyboard can send {combo} too, and would trigger this button's action. "
            "Set the button to F13–F15 in the official app.")


def _mod_group(name: str) -> int:
    """Generic VK for a modifier (ctrl/shift/alt/win), used for matching."""
    return {"CTRL": 0x11, "CONTROL": 0x11, "SHIFT": 0x10, "ALT": 0x12,
            "WIN": 0x5B}.get(name, 0)


def describe_vk(vk: int) -> str:
    for k, v in NAMED.items():
        if v == vk:
            return k
    for k, v in MODIFIERS.items():
        if v == vk:
            return k
    if 0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39:
        return chr(vk)
    return f"VK{vk:02X}"


DPI_EVENT = 0xF8   # the mouse reports its own DPI-cycle presses with this code


def vendor_spec(code: int, value: int) -> str:
    """'vendor:f6:04'. DPI events carry a changing stage number, so only the code counts."""
    if code == DPI_EVENT:
        return f"vendor:{code:02x}"
    return f"vendor:{code:02x}:{value & 0x7F:02x}"
