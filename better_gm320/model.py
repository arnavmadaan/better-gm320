"""Profiles, layers and actions, plus the JSON store they live in."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Physical buttons, numbered the same way as the official Ant Esports app.
BUTTONS: dict[str, str] = {
    "1": "Left click",
    "2": "Right click",
    "3": "Middle click",
    "4": "Top button (front)",
    "5": "Top button (rear)",
    "6": "Side button (front)",
    "7": "Side button (forward)",
    "8": "Side button (back)",
    "wheel_up": "Wheel up",
    "wheel_down": "Wheel down",
}

# Action types. "default" means: don't intercept, let the button do what it normally does.
ACTION_TYPES: dict[str, str] = {
    "default": "No change (don't intercept)",
    "disable": "Disable button",
    "keys": "Simulated keys",
    "text": "Type text",
    "media": "Media / volume",
    "mouse": "Mouse button",
    "scroll": "Scroll",
    "launch": "Launch program / open file or URL",
    "layer_next": "Next layer",
    "layer_set": "Switch to layer",
    "layer_hold": "Hold for layer (while held)",
    "dpi_cycle": "Cycle DPI (needs device support)",
    "toggle_remap": "Pause / resume Better GM320",
}

# How a "keys" action behaves relative to the button.
KEY_MODES: dict[str, str] = {
    "press": "On press",
    "release": "On release",
    "during": "While held (keys down on press, up on release)",
    "repeat": "Repeat while held",
}

MEDIA_KEYS: dict[str, str] = {
    "VOLUP": "Volume up",
    "VOLDOWN": "Volume down",
    "MUTE": "Mute",
    "MEDIAPLAY": "Play / pause",
    "MEDIANEXT": "Next track",
    "MEDIAPREV": "Previous track",
    "MEDIASTOP": "Stop",
}

MOUSE_BUTTONS: dict[str, str] = {
    "left": "Left click",
    "right": "Right click",
    "middle": "Middle click",
    "x1": "Back (mouse button 4)",
    "x2": "Forward (mouse button 5)",
    "double": "Double left click",
}


@dataclass
class Action:
    type: str = "default"
    keys: str = ""          # X-Mouse style key string, e.g. "{CTRL}{SHIFT}r"
    mode: str = "press"     # see KEY_MODES
    interval_ms: int = 50   # for repeat mode
    text: str = ""
    media: str = "MEDIAPLAY"
    mouse: str = "left"
    scroll_lines: int = 3   # positive = up, negative = down
    path: str = ""
    args: str = ""
    layer: int = 0

    def summary(self) -> str:
        t = self.type
        if t == "default":
            return "Default"
        if t == "keys":
            m = "" if self.mode == "press" else f" ({self.mode})"
            return f"Keys: {self.keys or '—'}{m}"
        if t == "text":
            return f"Type: {self.text[:24]}"
        if t == "media":
            return MEDIA_KEYS.get(self.media, self.media)
        if t == "mouse":
            return MOUSE_BUTTONS.get(self.mouse, self.mouse)
        if t == "scroll":
            return f"Scroll {'up' if self.scroll_lines > 0 else 'down'} {abs(self.scroll_lines)}"
        if t == "launch":
            return f"Launch: {Path(self.path).name or self.path}"
        if t == "layer_set":
            return f"Layer {self.layer + 1}"
        if t == "layer_hold":
            return f"Hold → layer {self.layer + 1}"
        return ACTION_TYPES.get(t, t)

    @staticmethod
    def from_dict(d: dict) -> "Action":
        known = {k: v for k, v in d.items() if k in Action.__dataclass_fields__}
        return Action(**known)


@dataclass
class Layer:
    name: str = ""
    buttons: dict[str, Action] = field(default_factory=dict)

    def action(self, button: str) -> Action:
        return self.buttons.get(button) or Action()

    @staticmethod
    def from_dict(d: dict) -> "Layer":
        return Layer(
            name=d.get("name", ""),
            buttons={k: Action.from_dict(v) for k, v in d.get("buttons", {}).items()},
        )


@dataclass
class Lighting:
    mode: str = "unchanged"   # unchanged / static / breathing / spectrum / off ...
    color: str = "#00c8ff"
    brightness: int = 100
    speed: int = 3


@dataclass
class Profile:
    name: str = "Default"
    match_type: str = "default"   # default / process / title
    match: str = ""               # exe name (process) or substring (title)
    enabled: bool = True
    layers: list[Layer] = field(default_factory=lambda: [Layer(name="Layer 1")])
    scroll_lines: int = 0         # 0 = don't change; otherwise lines per notch
    invert_scroll: bool = False
    lighting: Lighting = field(default_factory=Lighting)
    dpi_stage: int = 0            # 0 = don't change; 1..N select a DPI stage

    @property
    def is_default(self) -> bool:
        return self.match_type == "default"

    def matches(self, exe: str, title: str) -> bool:
        if not self.enabled or self.is_default or not self.match:
            return False
        if self.match_type == "process":
            return exe.lower() == self.match.lower()
        if self.match_type == "title":
            return self.match.lower() in title.lower()
        return False

    @staticmethod
    def from_dict(d: dict) -> "Profile":
        p = Profile(
            name=d.get("name", "Profile"),
            match_type=d.get("match_type", "process"),
            match=d.get("match", ""),
            enabled=d.get("enabled", True),
            layers=[Layer.from_dict(x) for x in d.get("layers", [])] or [Layer(name="Layer 1")],
            scroll_lines=d.get("scroll_lines", 0),
            invert_scroll=d.get("invert_scroll", False),
            lighting=Lighting(**{k: v for k, v in d.get("lighting", {}).items()
                                 if k in Lighting.__dataclass_fields__}),
            dpi_stage=d.get("dpi_stage", 0),
        )
        return p


# Default triggers: what the mouse firmware must send for each extra button.
# 7 and 8 are bound to Back/Forward in the official app (real mouse buttons, so
# "while held" works). 4, 5, 6 are bound to keys nobody uses. F13-F15 are ideal;
# if the official app can't send them, use a combo like ctrl+alt+shift+f9.
DEFAULT_TRIGGERS: dict[str, str] = {
    "1": "mouse:left",
    "2": "mouse:right",
    "3": "mouse:middle",
    "4": "key:f13",
    "5": "key:f14",
    "6": "key:f15",
    "7": "mouse:x2",
    "8": "mouse:x1",
}


@dataclass
class Settings:
    triggers: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_TRIGGERS))
    show_osd: bool = True
    start_minimized: bool = False
    remap_enabled: bool = True


@dataclass
class Config:
    profiles: list[Profile] = field(default_factory=lambda: [Profile()])
    settings: Settings = field(default_factory=Settings)

    @property
    def default_profile(self) -> Profile:
        for p in self.profiles:
            if p.is_default:
                return p
        p = Profile()
        self.profiles.insert(0, p)
        return p

    def find_profile(self, exe: str, title: str) -> Profile:
        for p in self.profiles:
            if p.matches(exe, title):
                return p
        return self.default_profile

    def to_dict(self) -> dict:
        return {"version": 1, "profiles": [asdict(p) for p in self.profiles],
                "settings": asdict(self.settings)}

    @staticmethod
    def from_dict(d: dict) -> "Config":
        s = d.get("settings", {})
        settings = Settings(**{k: v for k, v in s.items() if k in Settings.__dataclass_fields__})
        for k, v in DEFAULT_TRIGGERS.items():
            settings.triggers.setdefault(k, v)
        # Repair duplicates saved by older versions: keep the first button, clear the rest.
        seen: set[str] = set()
        for k in sorted(settings.triggers):
            v = settings.triggers[k]
            if v.startswith("none"):
                continue
            if v in seen:
                settings.triggers[k] = "none:"
            seen.add(v)
        c = Config(profiles=[Profile.from_dict(p) for p in d.get("profiles", [])] or [Profile()],
                   settings=settings)
        c.default_profile  # make sure a default exists
        return c


def config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home()))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    d = base / "better-gm320"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_config(path: Path | None = None) -> Config:
    path = path or config_dir() / "config.json"
    if not path.exists():
        return Config()
    try:
        return Config.from_dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        # Keep the broken file for the user, start fresh.
        path.rename(path.with_suffix(".broken.json"))
        return Config()


def save_config(cfg: Config, path: Path | None = None) -> None:
    path = path or config_dir() / "config.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg.to_dict(), indent=2), encoding="utf-8")
    tmp.replace(path)
