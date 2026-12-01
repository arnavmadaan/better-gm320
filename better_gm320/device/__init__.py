"""Talking to the mouse itself over its vendor HID channel (RGB lighting).

The GM320 (USB 30FA:1440) uses an Instant Microelectronics controller. The
lighting protocol below was documented by the OpenRGB project
(Controllers/InstantMouseController, GPL-2.0-or-later); this is an independent
implementation of the same packets. Thanks to the OpenRGB contributors.

All packets are 8-byte HID feature reports, report ID 0x07, sent to the
interface 1 collection with usage page 0xFF01, usage 0x01. Lighting changes
are live and not written to the mouse's flash memory.

Verified on a GM320 (30FA:1440), Dec 2026: static colour, brightness,
breathing (0x08 and 0x09 both work), spectrum, rainbow wave, fill, loop,
multicolour breathing and off. Feature reports must go to the FF01
collection (7 data bytes + report ID); FF00 is input-only.

    Set mode:   07 13 FF [mode<<4 | speed] [dir<<4 | 0xB] [0xF - brightness] [mode & 0xF0] 00
    Set colour: 07 14 [slot<<4 | G] [R<<4 | B] 00 00 00 00
                (4-bit inverted channels: 0x0 = full, 0xF = off; sent for slots 0,2,..,10)
"""
from __future__ import annotations

import logging
import threading

log = logging.getLogger(__name__)

try:
    import hid  # pip install hidapi
except ImportError:  # pragma: no cover
    hid = None

VID, PID = 0x30FA, 0x1440
CONFIG_USAGE_PAGE, CONFIG_USAGE = 0xFF01, 0x01
REPORT_ID = 0x07
CMD_MODE, CMD_COLOR = 0x13, 0x14

SPEED_MAX = 5        # 0..5
BRIGHTNESS_MAX = 7   # 0..7

# Our lighting mode names -> firmware mode values.
MODES: dict[str, int] = {
    "static": 0x0A,      # "direct" mode + a colour
    "breathing": 0x08,   # 0x09 also works on the GM320
    "spectrum": 0x06,
    "rainbow": 0x07,
    "fill": 0x03,
    "loop": 0x04,
    "multi_breathing": 0x01,
    "off": 0x0A,         # direct mode with black
}
MODE_LABELS: dict[str, str] = {
    "unchanged": "Don't change",
    "static": "Static colour",
    "breathing": "Breathing (one colour)",
    "spectrum": "Spectrum cycle",
    "rainbow": "Rainbow wave",
    "fill": "Fill / drain",
    "loop": "Loop",
    "multi_breathing": "Multicolour breathing",
    "off": "Off",
}
USES_COLOR = {"static", "breathing"}


def mode_packet(mode: int, speed: int, brightness: int, direction: int = 0) -> bytes:
    speed = max(0, min(SPEED_MAX, speed))
    brightness = max(0, min(BRIGHTNESS_MAX, brightness))
    return bytes([REPORT_ID, CMD_MODE, 0xFF,
                  ((mode << 4) | speed) & 0xFF,
                  ((direction & 1) << 4) | 0x0B,
                  0x0F - brightness,
                  mode & 0xF0,
                  0x00])


def color_packets(rgb: tuple[int, int, int]) -> list[bytes]:
    r, g, b = (0x0F - (max(0, min(255, c)) >> 4) for c in rgb)
    return [bytes([REPORT_ID, CMD_COLOR, (slot << 4) | g, (r << 4) | b, 0, 0, 0, 0])
            for slot in range(0, 0x0B, 2)]


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    c = color.lstrip("#")
    if len(c) != 6:
        return (255, 255, 255)
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))


class GM320:
    def __init__(self):
        self._dev = None
        self._lock = threading.Lock()
        self.last_error = ""

    @staticmethod
    def find() -> dict | None:
        if hid is None:
            return None
        for d in hid.enumerate(VID, PID):
            if d.get("usage_page") == CONFIG_USAGE_PAGE and d.get("usage") == CONFIG_USAGE:
                return d
        return None

    @property
    def connected(self) -> bool:
        return self.find() is not None

    supported = connected  # lighting protocol is known for this device

    def _open(self) -> bool:
        if self._dev is not None:
            return True
        info = self.find()
        if info is None:
            self.last_error = "mouse not found" if hid else "hidapi not installed"
            return False
        try:
            dev = hid.device()
            dev.open_path(info["path"])
            self._dev = dev
            return True
        except OSError as e:
            self.last_error = f"could not open mouse: {e}"
            return False

    def _send(self, packets: list[bytes]) -> bool:
        with self._lock:
            for attempt in range(2):          # reopen once after an unplug/replug
                if not self._open():
                    return False
                try:
                    for p in packets:
                        # cython-hidapi returns -1 on failure instead of raising
                        n = self._dev.send_feature_report(p)
                        if n is None or n < 0:
                            err = ""
                            try:
                                err = self._dev.error() or ""
                            except Exception:  # noqa: BLE001
                                pass
                            raise OSError(f"feature report rejected ({n}) {err}".strip())
                    self.last_error = ""
                    return True
                except (OSError, ValueError) as e:
                    self.last_error = str(e)
                    self.close()
            return False

    def close(self) -> None:
        if self._dev is not None:
            try:
                self._dev.close()
            except OSError:
                pass
            self._dev = None

    # ---- public API ----
    def set_lighting(self, mode: str, color: str = "#ffffff", brightness_pct: int = 100,
                     speed: int = 3, direction: int = 0) -> bool:
        if mode == "unchanged" or mode not in MODES:
            return True
        bright = round(BRIGHTNESS_MAX * max(0, min(100, brightness_pct)) / 100)
        if mode in ("static", "off"):
            speed = 0   # direct mode: the firmware ignores the command unless speed is 0 (verified on hardware)
        packets = [mode_packet(MODES[mode], speed, bright, direction)]
        if mode == "off":
            packets += color_packets((0, 0, 0))
        elif mode in USES_COLOR:
            packets += color_packets(hex_to_rgb(color))
        return self._send(packets)

    def apply_profile(self, profile) -> None:
        lt = profile.lighting
        self.set_lighting(lt.mode, lt.color, lt.brightness, lt.speed)

    def cycle_dpi(self) -> None:
        log.info("DPI control not implemented yet (needs protocol capture)")


EVENT_USAGE_PAGE = 0xFF00
EVENT_REPORT_ID = 0x06


class EventListener(threading.Thread):
    """Reads the mouse's private button messages (FF00 input report 0x06: 06 <code> <value>).

    Buttons bound in the official app to "advanced" functions (e.g. F13 or the DPI cycle)
    arrive here instead of as keystrokes. Reconnects after an unplug."""

    def __init__(self, on_event):
        super().__init__(daemon=True, name="gm320-events")
        self.on_event = on_event
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        if hid is None:
            return
        while not self._stop.is_set():
            info = next((d for d in hid.enumerate(VID, PID)
                         if d.get("usage_page") == EVENT_USAGE_PAGE), None)
            if info is None:
                self._stop.wait(2)
                continue
            dev = hid.device()
            try:
                dev.open_path(info["path"])
                log.info("listening for button messages on FF00")
                while not self._stop.is_set():
                    data = dev.read(64, 250)
                    if data and len(data) >= 3 and data[0] == EVENT_REPORT_ID:
                        try:
                            self.on_event(data[1], data[2])
                        except Exception:  # noqa: BLE001
                            log.exception("button message handler")
            except (OSError, ValueError) as e:
                log.info("button message channel closed: %s", e)
            finally:
                try:
                    dev.close()
                except Exception:  # noqa: BLE001
                    pass
            self._stop.wait(1)
