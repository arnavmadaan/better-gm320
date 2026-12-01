"""Application entry point: wires the engine, hooks, device and UI together."""
from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QLockFile, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QMenu, QMessageBox, QSystemTrayIcon

from . import APP_NAME
from .device import GM320
from .engine import Engine, NullOutput
from .model import config_dir, load_config, save_config
from .ui import theme
from .ui.action_dialog import ActionDialog
from .ui.main_window import MainWindow
from .win import IS_WINDOWS
from .xmbc_import import import_file

log = logging.getLogger(__name__)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def make_icon(active: bool = True) -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    body = QPainterPath()
    body.addRoundedRect(QRectF(16, 6, 32, 52), 16, 16)
    p.setPen(QPen(QColor(theme.ACCENT if active else theme.MUTED), 4))
    p.setBrush(QColor(theme.BG))
    p.drawPath(body)
    p.drawLine(QPointF(32, 8), QPointF(32, 26))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(theme.PRESSED if active else theme.MUTED))
    p.drawRoundedRect(QRectF(29, 14, 6, 10), 3, 3)
    p.end()
    return QIcon(pm)


class Bridge(QObject):
    """Moves engine callbacks (worker / hook threads) onto the GUI thread."""
    button = Signal(str, bool)
    profile = Signal()


class Osd(QLabel):
    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(f"background:{theme.PANEL}; color:{theme.TEXT}; border:1px solid "
                           f"{theme.ACCENT}; border-radius:10px; padding:10px 18px; font-size:11pt;")
        self._t = QTimer(self, singleShot=True, interval=1400, timeout=self.hide)

    def show_text(self, text: str) -> None:
        self.setText(text)
        self.adjustSize()
        g = QApplication.primaryScreen().availableGeometry()
        self.move(g.center().x() - self.width() // 2, g.bottom() - self.height() - 60)
        self.show()
        self._t.start()


def autostart_get() -> bool:
    if not IS_WINDOWS:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def autostart_set(on: bool) -> None:
    if not IS_WINDOWS:
        return
    import winreg
    cmd = f'"{sys.executable}"' if getattr(sys, "frozen", False) \
        else f'"{sys.executable.replace("python.exe", "pythonw.exe")}" -m better_gm320'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, cmd + " --minimized")
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass


def edit_action(button, action, layer_names, parent):
    dlg = ActionDialog(button, action, layer_names, parent)
    return dlg.action if dlg.exec() else None


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(make_icon())

    lock = QLockFile(str(config_dir() / "instance.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None, APP_NAME, f"{APP_NAME} is already running (check the tray).")
        return 0

    cfg = load_config()
    device = GM320()
    bridge = Bridge()
    osd = Osd()

    if IS_WINDOWS:
        from .win.output import WinOutput
        output = WinOutput()
    else:
        output = NullOutput()

    engine = Engine(cfg, output, device=device,
                    on_button=lambda b, d: bridge.button.emit(b, d),
                    on_profile=lambda p, layer: bridge.profile.emit())

    def save():
        save_config(cfg)

    if IS_WINDOWS:
        from .win.hooks import running_apps
    else:
        def running_apps():
            return [("HollowKnight.exe", "Hollow Knight"), ("code.exe", "Visual Studio Code")]

    win = MainWindow(cfg, engine, device, save, running_apps, edit_action, import_file,
                     autostart_get, autostart_set)

    def profile_changed():
        win.on_profile_activated()
        p, layer = engine.profile, engine.layer
        tray.setIcon(make_icon(cfg.settings.remap_enabled))
        pause_act.setChecked(not cfg.settings.remap_enabled)
        if cfg.settings.show_osd:
            extra = f"  ·  {p.layers[layer].name or f'Layer {layer + 1}'}" if len(p.layers) > 1 else ""
            state = "" if cfg.settings.remap_enabled else "  (paused)"
            osd.show_text(f"🖱  {p.name}{extra}{state}")

    bridge.button.connect(win.on_physical_button, Qt.QueuedConnection)
    bridge.profile.connect(profile_changed, Qt.QueuedConnection)

    # tray
    tray = QSystemTrayIcon(make_icon(), app)
    tray.setToolTip(APP_NAME)
    menu = QMenu()
    menu.addAction("Open", lambda: (win.showNormal(), win.raise_(), win.activateWindow()))
    pause_act = QAction("Pause remapping", menu, checkable=True)
    pause_act.toggled.connect(lambda on: (setattr(cfg.settings, "remap_enabled", not on),
                                          save(), win.refresh_status(),
                                          tray.setIcon(make_icon(not on))))
    menu.addAction(pause_act)
    menu.addSeparator()
    menu.addAction("Quit", app.quit)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda r: r == QSystemTrayIcon.Trigger and
                           (win.showNormal(), win.raise_(), win.activateWindow()))
    tray.show()

    # hide to tray instead of quitting
    def close_event(e):
        e.ignore()
        win.hide()
        if not getattr(win, "_told", False):
            tray.showMessage(APP_NAME, "Still running in the tray. Right-click the icon to quit.")
            win._told = True
    win.closeEvent = close_event

    # input hooks
    hooks = None
    if IS_WINDOWS:
        from .win.hooks import HookThread, foreground
        hooks = HookThread(engine.handle_key, engine.handle_mouse, engine.handle_wheel,
                           engine.set_focus)
        hooks.start()
        # Title-based profiles need polling: titles change without a focus change.
        poll = QTimer(app, interval=750, timeout=lambda: engine.set_focus(*foreground()))
        poll.start()

    # re-check the mouse connection, re-apply lighting after a replug
    last = {"connected": device.connected}

    def check_device():
        now = device.connected
        if now != last["connected"]:
            last["connected"] = now
            win.refresh_device()
            if now:
                device.close()
                device.apply_profile(engine.profile)
    QTimer(app, interval=2000, timeout=check_device).start()
    if device.connected:
        device.apply_profile(engine.profile)

    if not (cfg.settings.start_minimized or "--minimized" in argv):
        win.show()

    code = app.exec()
    if hooks:
        hooks.stop()
    save()
    device.close()
    lock.unlock()
    return code
