"""Inject keyboard / mouse input with SendInput (Windows only)."""
from __future__ import annotations

import ctypes
import os
import subprocess
from ctypes import wintypes as wt

from ..keyparse import EXTENDED
from . import MAGIC

user32 = ctypes.WinDLL("user32", use_last_error=True)
ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _U)]


user32.SendInput.argtypes = (wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wt.UINT
user32.MapVirtualKeyW.argtypes = (wt.UINT, wt.UINT)
user32.MapVirtualKeyW.restype = wt.UINT
user32.VkKeyScanW.argtypes = (wt.WCHAR,)
user32.VkKeyScanW.restype = ctypes.c_short

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x1, 0x2, 0x4
MOUSE_FLAGS = {  # button -> (down flag, up flag, mouseData)
    "left": (0x0002, 0x0004, 0),
    "right": (0x0008, 0x0010, 0),
    "middle": (0x0020, 0x0040, 0),
    "x1": (0x0080, 0x0100, 1),
    "x2": (0x0080, 0x0100, 2),
}
MOUSEEVENTF_WHEEL = 0x0800
SPI_GETWHEELSCROLLLINES = 0x0068
MASK_VK = 0xE8  # unassigned VK, used to stop a lone Alt/Win release opening menus


def _send(*inputs: INPUT) -> None:
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def _key(vk: int, up: bool) -> INPUT:
    flags = KEYEVENTF_KEYUP if up else 0
    if vk in EXTENDED:
        flags |= KEYEVENTF_EXTENDEDKEY
    scan = user32.MapVirtualKeyW(vk, 0)
    i = INPUT(type=INPUT_KEYBOARD)
    i.ki = KEYBDINPUT(vk, scan, flags, 0, MAGIC)
    return i


class WinOutput:
    def key_down(self, vk: int) -> None:
        _send(_key(vk, False))

    def key_up(self, vk: int) -> None:
        _send(_key(vk, True))

    def char(self, c: str) -> None:
        r = user32.VkKeyScanW(c)
        if r != -1 and not (r >> 8) & 0b110:  # no Ctrl/Alt needed: use the real key
            vk, shift = r & 0xFF, (r >> 8) & 1
            seq = ([_key(0xA0, False)] if shift else []) + [_key(vk, False), _key(vk, True)] \
                + ([_key(0xA0, True)] if shift else [])
            _send(*seq)
            return
        data = c.encode("utf-16-le")  # surrogate pairs become two units
        for n in range(0, len(data), 2):
            code = int.from_bytes(data[n:n + 2], "little")
            for up in (False, True):
                i = INPUT(type=INPUT_KEYBOARD)
                i.ki = KEYBDINPUT(0, code, KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0), 0, MAGIC)
                _send(i)

    def mask(self) -> None:
        _send(_key(MASK_VK, False), _key(MASK_VK, True))

    def mouse_down(self, button: str) -> None:
        d, _, data = MOUSE_FLAGS[button]
        i = INPUT(type=INPUT_MOUSE)
        i.mi = MOUSEINPUT(0, 0, data, d, 0, MAGIC)
        _send(i)

    def mouse_up(self, button: str) -> None:
        _, u, data = MOUSE_FLAGS[button]
        i = INPUT(type=INPUT_MOUSE)
        i.mi = MOUSEINPUT(0, 0, data, u, 0, MAGIC)
        _send(i)

    def wheel(self, lines: int) -> None:
        """Scroll by `lines` lines (positive = up), respecting the system setting."""
        sys_lines = wt.UINT(3)
        user32.SystemParametersInfoW(SPI_GETWHEELSCROLLLINES, 0, ctypes.byref(sys_lines), 0)
        per = max(1, sys_lines.value) if sys_lines.value < 0xFFFF else 3
        delta = int(round(120 * lines / per))
        i = INPUT(type=INPUT_MOUSE)
        i.mi = MOUSEINPUT(0, 0, ctypes.c_uint32(delta).value, MOUSEEVENTF_WHEEL, 0, MAGIC)
        _send(i)

    def launch(self, path: str, args: str = "") -> None:
        if not path:
            return
        if args:
            subprocess.Popen(f'"{path}" {args}', shell=False)
        else:
            os.startfile(path)  # also handles URLs and documents
