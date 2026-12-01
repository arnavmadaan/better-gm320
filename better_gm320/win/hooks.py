"""Low-level keyboard/mouse hooks and foreground-window tracking (Windows only).

All hooks live on one background thread with its own message loop. Hook
callbacks must return fast, so they only decide "suppress or not" and hand the
actual work to the engine's worker thread.
"""
from __future__ import annotations

import ctypes
import logging
import threading
from ctypes import wintypes as wt
from typing import Callable

from . import MAGIC

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
ULONG_PTR = ctypes.c_size_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)
WINEVENTPROC = ctypes.WINFUNCTYPE(None, wt.HANDLE, wt.DWORD, wt.HWND, wt.LONG,
                                  wt.LONG, wt.DWORD, wt.DWORD)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


user32.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD)
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = (wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = (wt.HHOOK,)
user32.SetWinEventHook.argtypes = (wt.DWORD, wt.DWORD, wt.HMODULE, WINEVENTPROC,
                                   wt.DWORD, wt.DWORD, wt.DWORD)
user32.SetWinEventHook.restype = wt.HANDLE
user32.UnhookWinEvent.argtypes = (wt.HANDLE,)
user32.GetMessageW.argtypes = (ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT)
user32.PostThreadMessageW.argtypes = (wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM)
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = (wt.HWND, ctypes.POINTER(wt.DWORD))
user32.GetWindowTextLengthW.argtypes = (wt.HWND,)
user32.GetWindowTextW.argtypes = (wt.HWND, wt.LPWSTR, ctypes.c_int)
user32.IsWindowVisible.argtypes = (wt.HWND,)
kernel32.GetModuleHandleW.argtypes = (wt.LPCWSTR,)
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.OpenProcess.argtypes = (wt.DWORD, wt.BOOL, wt.DWORD)
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = (wt.HANDLE, wt.DWORD, wt.LPWSTR,
                                                ctypes.POINTER(wt.DWORD))
kernel32.CloseHandle.argtypes = (wt.HANDLE,)

WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
WM_QUIT = 0x0012
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
WM_LBUTTONDOWN, WM_LBUTTONUP = 0x201, 0x202
WM_RBUTTONDOWN, WM_RBUTTONUP = 0x204, 0x205
WM_MBUTTONDOWN, WM_MBUTTONUP = 0x207, 0x208
WM_MOUSEWHEEL = 0x20A
WM_XBUTTONDOWN, WM_XBUTTONUP = 0x20B, 0x20C
EVENT_SYSTEM_FOREGROUND = 3
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

MOUSE_MSGS = {
    WM_LBUTTONDOWN: ("left", True), WM_LBUTTONUP: ("left", False),
    WM_RBUTTONDOWN: ("right", True), WM_RBUTTONUP: ("right", False),
    WM_MBUTTONDOWN: ("middle", True), WM_MBUTTONUP: ("middle", False),
}


def window_info(hwnd) -> tuple[str, str]:
    """(exe name, window title) for a window handle."""
    if not hwnd:
        return "", ""
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    exe = ""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if h:
        size = wt.DWORD(1024)
        path = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(h, 0, path, ctypes.byref(size)):
            exe = path.value.rsplit("\\", 1)[-1]
        kernel32.CloseHandle(h)
    return exe, buf.value


def foreground() -> tuple[str, str]:
    return window_info(user32.GetForegroundWindow())


def running_apps() -> list[tuple[str, str]]:
    """(exe, title) of visible, titled top-level windows — for the "add app" picker."""
    out: dict[str, str] = {}
    ENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd):
            exe, title = window_info(hwnd)
            if exe and exe.lower() not in ("explorer.exe", "textinputhost.exe"):
                out.setdefault(exe, title)
        return True

    user32.EnumWindows(ENUMPROC(cb), 0)
    return sorted(out.items(), key=lambda x: x[0].lower())


class HookThread(threading.Thread):
    """Runs the hooks. Callbacks return True to swallow the event."""

    def __init__(self,
                 on_key: Callable[[int, bool], bool],
                 on_mouse: Callable[[str, bool], bool],
                 on_wheel: Callable[[int], bool],
                 on_focus: Callable[[str, str], None]):
        super().__init__(daemon=True, name="hooks")
        self.on_key, self.on_mouse, self.on_wheel, self.on_focus = on_key, on_mouse, on_wheel, on_focus
        self._tid = 0
        self._ready = threading.Event()
        self.installed = False

    def run(self) -> None:
        self._tid = kernel32.GetCurrentThreadId()
        hmod = kernel32.GetModuleHandleW(None)
        # Keep references to the C callbacks, or they get garbage-collected.
        self._kproc = HOOKPROC(self._kb)
        self._mproc = HOOKPROC(self._ms)
        self._wproc = WINEVENTPROC(self._fg)
        hk = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kproc, hmod, 0)
        if not hk:   # some setups reject the exe's handle for low-level hooks; NULL works there
            log.warning("keyboard hook with module handle failed (%s), retrying", ctypes.get_last_error())
            hk = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kproc, None, 0)
        hm = user32.SetWindowsHookExW(WH_MOUSE_LL, self._mproc, hmod, 0)
        if not hm:
            log.warning("mouse hook with module handle failed (%s), retrying", ctypes.get_last_error())
            hm = user32.SetWindowsHookExW(WH_MOUSE_LL, self._mproc, None, 0)
        self.installed = bool(hk and hm)
        he = user32.SetWinEventHook(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND,
                                    None, self._wproc, 0, 0, 0)
        log.info("hooks installed: keyboard=%s mouse=%s focus=%s (last error %s)",
                 bool(hk), bool(hm), bool(he), ctypes.get_last_error())
        self._ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        user32.UnhookWindowsHookEx(hk)
        user32.UnhookWindowsHookEx(hm)
        user32.UnhookWinEvent(he)

    def stop(self) -> None:
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)

    # --- callbacks (must be fast; exceptions must never escape) ---
    def _kb(self, code, wparam, lparam):
        if code == 0:
            k = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            if k.dwExtraInfo != MAGIC:
                try:
                    down = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
                    if self.on_key(k.vkCode, down):
                        return 1
                except Exception:  # noqa: BLE001 - a crash here would freeze input
                    log.exception("keyboard hook")
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _ms(self, code, wparam, lparam):
        if code == 0:
            m = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            if m.dwExtraInfo != MAGIC:
                try:
                    if wparam in MOUSE_MSGS:
                        name, down = MOUSE_MSGS[wparam]
                        if self.on_mouse(name, down):
                            return 1
                    elif wparam in (WM_XBUTTONDOWN, WM_XBUTTONUP):
                        name = "x1" if (m.mouseData >> 16) == 1 else "x2"
                        if self.on_mouse(name, wparam == WM_XBUTTONDOWN):
                            return 1
                    elif wparam == WM_MOUSEWHEEL:
                        delta = ctypes.c_short(m.mouseData >> 16).value
                        if self.on_wheel(delta):
                            return 1
                except Exception:  # noqa: BLE001
                    log.exception("mouse hook")
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _fg(self, _hook, _event, hwnd, _obj, _child, _thread, _time):
        try:
            self.on_focus(*window_info(hwnd))
        except Exception:  # noqa: BLE001
            pass
