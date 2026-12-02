"""The remapping engine: turns button events into actions for the active profile.

Platform-independent: input arrives as plain calls (handle_mouse / handle_key /
handle_wheel / set_focus) and output goes to an `output` object, so the logic
can be unit-tested without Windows.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Callable

from . import keyparse
from .model import MEDIA_KEYS, Action, Config, Profile

log = logging.getLogger(__name__)

GENERIC_MODS = {0xA0: 0x10, 0xA1: 0x10, 0x10: 0x10,   # shift
                0xA2: 0x11, 0xA3: 0x11, 0x11: 0x11,   # ctrl
                0xA4: 0x12, 0xA5: 0x12, 0x12: 0x12,   # alt
                0x5B: 0x5B, 0x5C: 0x5B}               # win
RELEASE_VK = {0x10: 0xA0, 0x11: 0xA2, 0x12: 0xA4, 0x5B: 0x5B}


class NullOutput:
    """Records what would be sent. Used in tests and on non-Windows systems."""

    def __init__(self):
        self.log: list[tuple] = []

    def __getattr__(self, name):
        return lambda *a: self.log.append((name, *a))


class Engine:
    def __init__(self, cfg: Config, output, device=None,
                 on_button: Callable[[str, bool], None] | None = None,
                 on_profile: Callable[[Profile, int], None] | None = None,
                 synchronous: bool = False):
        self.cfg = cfg
        self.out = output
        self.device = device
        self.on_button = on_button or (lambda b, d: None)
        self.on_profile = on_profile or (lambda p, layer: None)
        self.profile: Profile = cfg.default_profile
        self.layer = 0
        self._layer_stack: list[int] = []
        self._active: dict[str, Action] = {}      # button -> action captured on press
        self._repeat: dict[str, threading.Event] = {}
        self._mods: set[int] = set()              # physically held modifier groups
        self._swallowed_keys: set[int] = set()
        self.learn_cb: Callable[[str], None] | None = None   # set while detecting a trigger
        self._learn_vk: int | None = None
        self._learn_mouse: str | None = None
        self._sync = synchronous
        self._q: queue.Queue = queue.Queue()
        if not synchronous:
            threading.Thread(target=self._worker, daemon=True, name="actions").start()
        self.reload()

    # ---------- configuration ----------
    def reload(self) -> None:
        """Rebuild trigger lookup tables after settings change."""
        self._mouse_map: dict[str, str] = {}
        self._vendor_map: dict[str, str] = {}
        self._key_map: dict[int, list[tuple[frozenset[int], str]]] = {}
        for button, spec in self.cfg.settings.triggers.items():
            if not spec or spec.startswith("none"):
                continue
            kind, mods, value = keyparse.parse_trigger(spec)
            if kind == "mouse":
                self._mouse_map[value] = button
            elif kind == "vendor":
                self._vendor_map[value] = button
            elif value:
                self._key_map.setdefault(value, []).append((mods, button))
        # Most specific combo first.
        for v in self._key_map.values():
            v.sort(key=lambda x: -len(x[0]))
        if self.profile not in self.cfg.profiles:
            self.profile = self.cfg.default_profile
            self.layer = 0

    @property
    def enabled(self) -> bool:
        return self.cfg.settings.remap_enabled

    # ---------- focus / profiles ----------
    def set_focus(self, exe: str, title: str) -> None:
        p = self.cfg.find_profile(exe, title)
        if p is not self.profile:
            self.activate(p)

    def activate(self, p: Profile) -> None:
        self.profile = p
        self.layer = 0
        self._layer_stack.clear()
        self.on_profile(p, self.layer)
        if self.device is not None:
            self._run(lambda: self.device.apply_profile(p))

    def _set_layer(self, n: int) -> None:
        n = max(0, min(n, len(self.profile.layers) - 1))
        if n != self.layer:
            self.layer = n
            self.on_profile(self.profile, n)

    def current_action(self, button: str) -> Action:
        return self.profile.layers[self.layer].action(button)

    # ---------- input entry points (called from hook thread; must be fast) ----------
    def handle_mouse(self, name: str, down: bool) -> bool:
        # Detect mode: capture the next button (left click stays usable for the UI).
        if self.learn_cb is not None and name != "left":
            if down:
                cb, self.learn_cb = self.learn_cb, None
                self._learn_mouse = name
                cb(f"mouse:{name}")
            return True
        if not down and name == self._learn_mouse:
            self._learn_mouse = None
            return True
        button = self._mouse_map.get(name)
        if button is None:
            return False
        return self._button(button, down)

    def handle_vendor(self, code: int, value: int) -> None:
        """A private button message from the mouse's FF00 channel: 06 <code> <value>.

        Bit 7 of value set = release. DPI events (0xF8) only come as a pair per
        press, so they're treated as a tap."""
        down = not value & 0x80
        spec = keyparse.vendor_spec(code, value)[len("vendor:"):]
        if self.learn_cb is not None:
            if down:
                cb, self.learn_cb = self.learn_cb, None
                cb("vendor:" + spec)
            return
        button = self._vendor_map.get(spec)
        if button is None and code != keyparse.DPI_EVENT:
            return
        if code == keyparse.DPI_EVENT:
            button = self._vendor_map.get(f"{code:02x}")
            if button is None:
                return
            if down:   # one tap per press
                self._button(button, True)
                self._button(button, False)
            return
        self._button(button, down)

    def handle_key(self, vk: int, down: bool) -> bool:
        g = GENERIC_MODS.get(vk)
        if g is not None:
            (self._mods.add if down else self._mods.discard)(g)
            return False
        if self.learn_cb is not None and down:
            cb, self.learn_cb = self.learn_cb, None
            self._learn_vk = vk
            cb(keyparse.trigger_spec_for_key(vk, set(self._mods)))
            return True
        if vk == self._learn_vk:
            if not down:
                self._learn_vk = None
            return True
        if not down and vk in self._swallowed_keys:
            self._swallowed_keys.discard(vk)
            button = self._key_button(vk, frozenset(self._mods), any_mods=True)
            if button:
                self._button(button, False)
            return True
        candidates = self._key_map.get(vk)
        if not candidates:
            return False
        button = self._key_button(vk, frozenset(self._mods))
        if button is None:
            return False
        # Swallow the trigger key itself always: an F13 or a Ctrl+Alt+Shift+F9
        # leaking into apps is never what the user wants. Key repeat (held key)
        # produces more downs; only the first counts.
        if vk in self._swallowed_keys:
            return True
        self._swallowed_keys.add(vk)
        mods = [m for m in self._key_map[vk] if m[1] == button][0][0]
        if mods and self.enabled and self.current_action(button).type != "default":
            held = set(mods)
            self._run(lambda: self._release_mods(held))
        self._button(button, True)
        return True

    def _key_button(self, vk: int, mods: frozenset[int], any_mods: bool = False) -> str | None:
        for need, button in self._key_map.get(vk, []):
            if any_mods or need <= mods:
                return button
        return None

    def handle_wheel(self, delta: int) -> bool:
        notches = delta / 120
        if notches == 0:
            return False
        button = "wheel_up" if notches > 0 else "wheel_down"
        self.on_button(button, True)
        if not self.enabled:
            return False
        a = self.current_action(button)
        if a.type != "default":
            self._press(button, a)
            self._release(button)
            return True
        p = self.profile
        if p.scroll_lines or p.invert_scroll:
            lines = (p.scroll_lines or 3) * notches
            if p.invert_scroll:
                lines = -lines
            self._run(lambda: self.out.wheel(round(lines)))
            return True
        return False

    # ---------- button dispatch ----------
    def _button(self, button: str, down: bool) -> bool:
        self.on_button(button, down)
        if down:
            a = self.current_action(button)
            if a.type == "toggle_remap":
                self.cfg.settings.remap_enabled = not self.cfg.settings.remap_enabled
                self.on_profile(self.profile, self.layer)
                self._active[button] = a
                return True
            if not self.enabled or a.type == "default":
                return False
            self._active[button] = a
            self._press(button, a)
            return True
        a = self._active.pop(button, None)
        if a is None:
            return False
        self._release(button, a)
        return True

    def _press(self, button: str, a: Action) -> None:
        self._active[button] = a
        t = a.type
        if t == "keys":
            steps = keyparse.parse(a.keys)
            if a.mode == "press":
                self._run(lambda: self._play(steps))
            elif a.mode == "during":
                down, _ = keyparse.split_hold(steps)
                self._run(lambda: self._play(down))
            elif a.mode == "repeat":
                stop = threading.Event()
                self._repeat[button] = stop
                interval = max(10, a.interval_ms) / 1000

                def loop():
                    while not stop.is_set():
                        self._play(steps)
                        if stop.wait(interval):
                            break
                threading.Thread(target=loop, daemon=True).start()
        elif t == "text":
            self._run(lambda: [self.out.char(c) for c in a.text])
        elif t == "media":
            vk = keyparse.NAMED.get(a.media) if a.media in MEDIA_KEYS else None
            if vk:
                self._run(lambda: (self.out.key_down(vk), self.out.key_up(vk)))
        elif t == "mouse":
            if a.mouse == "double":
                self._run(lambda: [f("left") for _ in range(2)
                                   for f in (self.out.mouse_down, self.out.mouse_up)])
            else:
                self._run(lambda: self.out.mouse_down(a.mouse))
        elif t == "scroll":
            self._run(lambda: self.out.wheel(a.scroll_lines))
        elif t == "launch":
            self._run(lambda: self.out.launch(a.path, a.args))
        elif t == "layer_next":
            self._set_layer((self.layer + 1) % len(self.profile.layers))
        elif t == "layer_set":
            self._set_layer(a.layer)
        elif t == "layer_hold":
            self._layer_stack.append(self.layer)
            self._set_layer(a.layer)
        elif t == "dpi_cycle":
            if self.device is not None:
                self._run(self.device.cycle_dpi)
        # "disable": nothing happens, the event is just swallowed

    def _release(self, button: str, a: Action | None = None) -> None:
        a = a or self._active.pop(button, None)
        if a is None:
            return
        t = a.type
        if t == "keys":
            steps = keyparse.parse(a.keys)
            if a.mode == "release":
                self._run(lambda: self._play(steps))
            elif a.mode == "during":
                _, up = keyparse.split_hold(steps)
                self._run(lambda: self._play(up))
            elif a.mode == "repeat":
                stop = self._repeat.pop(button, None)
                if stop:
                    stop.set()
        elif t == "mouse" and a.mouse != "double":
            self._run(lambda: self.out.mouse_up(a.mouse))
        elif t == "layer_hold" and self._layer_stack:
            self._set_layer(self._layer_stack.pop())

    # ---------- output helpers (worker thread) ----------
    def _play(self, steps) -> None:
        for kind, val in steps:
            if kind == "down":
                self.out.key_down(val)
            elif kind == "up":
                self.out.key_up(val)
            elif kind == "char":
                self.out.char(val)
            elif kind == "mdown":
                self.out.mouse_down(val)
            elif kind == "mup":
                self.out.mouse_up(val)
            elif kind == "wait":
                time.sleep(val / 1000)

    def _release_mods(self, groups: set[int]) -> None:
        """The firmware is holding modifiers for a combo trigger: let go of them
        so they don't mix into our action. The mask key stops a lone Alt/Win
        release from opening the menu bar / Start menu."""
        self.out.mask()
        for g in groups:
            self.out.key_up(RELEASE_VK[g])

    def _run(self, fn: Callable[[], object]) -> None:
        if self._sync:
            fn()
        else:
            self._q.put(fn)

    def _worker(self) -> None:
        while True:
            fn = self._q.get()
            try:
                fn()
            except Exception:  # noqa: BLE001
                log.exception("action failed")
