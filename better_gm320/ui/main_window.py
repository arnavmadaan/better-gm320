"""Main window: profile sidebar on the left, the mouse with numbered cards in the middle."""
from __future__ import annotations

import copy
import json
from typing import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMenu, QMessageBox, QPushButton, QSlider, QSpinBox,
                               QTabWidget, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__
from ..device import MODE_LABELS, USES_COLOR
from ..model import BUTTONS, Config, Layer, Profile
from . import theme
from .mouse_view import MouseView

LEFT_CARDS = ["1", "2", "3", "4"]
RIGHT_CARDS = ["5", "6", "7", "8"]


def _repolish(w: QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)


class ButtonCard(QFrame):
    clicked = Signal(str)
    hovered = Signal(str)

    def __init__(self, button: str):
        super().__init__()
        self.button = button
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(210)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 8, 10, 8)
        badge = QLabel(button if button.isdigit() else ("▲" if button == "wheel_up" else "▼"))
        badge.setFixedSize(30, 30)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet(f"background:{theme.ACCENT_DIM}; border-radius:6px; font-weight:700; font-size:12pt;")
        lay.addWidget(badge)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.name = QLabel(BUTTONS[button])
        self.name.setObjectName("muted")
        self.summary = QLabel("Default")
        self.summary.setStyleSheet("font-weight:600;")
        self.summary.setWordWrap(True)
        col.addWidget(self.name)
        col.addWidget(self.summary)
        lay.addLayout(col, 1)

    def set_state(self, key: str, value: bool) -> None:
        if self.property(key) != value:
            self.setProperty(key, value)
            _repolish(self)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self.button)

    def enterEvent(self, e):
        self.hovered.emit(self.button)

    def leaveEvent(self, e):
        self.hovered.emit("")


class AppPicker(QDialog):
    """Pick a running app (or type/browse an exe) for a new profile."""

    def __init__(self, apps: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add a profile for an app")
        self.setMinimumSize(460, 420)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Pick a running app:"))
        self.list = QListWidget()
        for exe, title in apps:
            it = QListWidgetItem(f"{exe}\n{title[:60]}")
            it.setData(Qt.UserRole, exe)
            self.list.addItem(it)
        self.list.itemDoubleClicked.connect(lambda *_: self.accept())
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.exe = QLineEdit()
        self.exe.setPlaceholderText("…or type an exe name, e.g. HollowKnight.exe")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        row.addWidget(self.exe, 1)
        row.addWidget(browse)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _browse(self):
        p, _ = QFileDialog.getOpenFileName(self, "Choose program", "", "Programs (*.exe)")
        if p:
            self.exe.setText(p.replace("\\", "/").rsplit("/", 1)[-1])

    def chosen(self) -> str:
        if self.exe.text().strip():
            return self.exe.text().strip()
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else ""


class MainWindow(QMainWindow):
    def __init__(self, cfg: Config, engine, device, save: Callable[[], None],
                 running_apps: Callable[[], list[tuple[str, str]]],
                 open_action_dialog: Callable, import_xmbc: Callable[[str], list[Profile]],
                 autostart_get: Callable[[], bool], autostart_set: Callable[[bool], None]):
        super().__init__()
        self.cfg, self.engine, self.device, self._save = cfg, engine, device, save
        self.running_apps, self.open_action_dialog = running_apps, open_action_dialog
        self.import_xmbc = import_xmbc
        self.autostart_get, self.autostart_set = autostart_get, autostart_set
        self.identify_mode = False
        self._loading = False
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1180, 740)
        self.setStyleSheet(theme.QSS)

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 10, 14, 10)
        outer.addLayout(self._build_header())
        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self._build_sidebar())
        body.addWidget(self._build_main(), 1)
        outer.addLayout(body, 1)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        outer.addWidget(self.status)

        self._save_timer = QTimer(self, singleShot=True, interval=400, timeout=self._save)
        self.refresh_profiles()
        self.select_profile_row(0)
        self.refresh_device()

    # ================= layout =================
    def _build_header(self):
        row = QHBoxLayout()
        t = QLabel("BETTER <span style='color:%s'>GM320</span>" % theme.ACCENT)
        t.setObjectName("h1")
        row.addWidget(t)
        row.addStretch(1)
        self.device_chip = QLabel()
        self.remap_btn = QPushButton()
        self.remap_btn.setCheckable(True)
        self.remap_btn.clicked.connect(self._toggle_remap)
        row.addWidget(self.device_chip)
        row.addWidget(self.remap_btn)
        return row

    def _build_sidebar(self):
        w = QWidget()
        w.setObjectName("sidebar")
        w.setFixedWidth(270)
        lay = QVBoxLayout(w)
        h = QLabel("PROFILES")
        h.setObjectName("h2")
        lay.addWidget(h)
        self.plist = QListWidget()
        self.plist.currentRowChanged.connect(self._profile_selected)
        self.plist.itemChanged.connect(self._profile_check_changed)
        lay.addWidget(self.plist, 1)
        grid = QGridLayout()
        add = QPushButton("+ Add app")
        add.setObjectName("primary")
        add.clicked.connect(self._add_app)
        addt = QPushButton("+ Window title")
        addt.clicked.connect(self._add_title)
        dup = QPushButton("Duplicate")
        dup.clicked.connect(self._duplicate)
        rem = QPushButton("Remove")
        rem.clicked.connect(self._remove)
        up = QPushButton("▲ Up")
        up.clicked.connect(lambda: self._move(-1))
        down = QPushButton("▼ Down")
        down.clicked.connect(lambda: self._move(1))
        for i, b in enumerate((add, addt, dup, rem, up, down)):
            grid.addWidget(b, i // 2, i % 2)
        lay.addLayout(grid)
        more = QPushButton("Import / export ▾")
        m = QMenu(more)
        m.addAction("Import from X-Mouse Button Control…", self._import_xmbc)
        m.addSeparator()
        m.addAction("Export profiles…", self._export)
        m.addAction("Import profiles…", self._import)
        more.setMenu(m)
        lay.addWidget(more)
        return w

    def _build_main(self):
        w = QWidget()
        w.setObjectName("panel")
        lay = QVBoxLayout(w)
        # profile header
        hdr = QHBoxLayout()
        self.pname = QLineEdit()
        self.pname.setPlaceholderText("Profile name")
        self.pname.editingFinished.connect(self._header_changed)
        self.mtype = QComboBox()
        self.mtype.addItem("App (.exe)", "process")
        self.mtype.addItem("Window title contains", "title")
        self.mtype.currentIndexChanged.connect(self._header_changed)
        self.match = QLineEdit()
        self.match.editingFinished.connect(self._header_changed)
        hdr.addWidget(self.pname, 2)
        hdr.addWidget(self.mtype)
        hdr.addWidget(self.match, 2)
        lay.addLayout(hdr)
        lrow = QHBoxLayout()
        lrow.addWidget(QLabel("Layer"))
        self.layer_combo = QComboBox()
        self.layer_combo.currentIndexChanged.connect(self._layer_selected)
        lrow.addWidget(self.layer_combo)
        for text, fn in (("+ Layer", self._add_layer), ("Rename", self._rename_layer),
                         ("Delete", self._del_layer)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            lrow.addWidget(b)
        lrow.addStretch(1)
        self.identify_btn = QPushButton("🖱  Identify a button")
        self.identify_btn.setCheckable(True)
        self.identify_btn.setToolTip("Press any button on the mouse to select it")
        self.identify_btn.toggled.connect(self._identify_toggled)
        lrow.addWidget(self.identify_btn)
        lay.addLayout(lrow)

        tabs = QTabWidget()
        tabs.addTab(self._build_buttons_tab(), "Buttons")
        tabs.addTab(self._build_scroll_tab(), "Scrolling")
        tabs.addTab(self._build_light_tab(), "Lighting")
        tabs.addTab(self._build_settings_tab(), "Settings")
        lay.addWidget(tabs, 1)
        return w

    def _build_buttons_tab(self):
        w = QWidget()
        g = QGridLayout(w)
        self.cards: dict[str, ButtonCard] = {}
        left, right = QVBoxLayout(), QVBoxLayout()
        for col, ids in ((left, LEFT_CARDS), (right, RIGHT_CARDS)):
            col.addStretch(1)
            for b in ids:
                c = ButtonCard(b)
                c.clicked.connect(self.edit_button)
                c.hovered.connect(self._hover)
                self.cards[b] = c
                col.addWidget(c)
                col.addSpacing(6)
            col.addStretch(1)
        self.mouse = MouseView()
        self.mouse.buttonClicked.connect(self.edit_button)
        self.mouse.buttonHovered.connect(self._hover)
        g.addLayout(left, 0, 0)
        g.addWidget(self.mouse, 0, 1)
        g.addLayout(right, 0, 2)
        wheel = QHBoxLayout()
        wheel.addStretch(1)
        for b in ("wheel_up", "wheel_down"):
            c = ButtonCard(b)
            c.clicked.connect(self.edit_button)
            c.hovered.connect(self._hover)
            self.cards[b] = c
            wheel.addWidget(c)
        wheel.addStretch(1)
        g.addLayout(wheel, 1, 0, 1, 3)
        g.setColumnStretch(1, 1)
        tip = QLabel("Click a button on the mouse or a card to change it. Physical presses light up live.")
        tip.setObjectName("muted")
        tip.setAlignment(Qt.AlignCenter)
        g.addWidget(tip, 2, 0, 1, 3)
        return w

    def _build_scroll_tab(self):
        w = QWidget()
        f = QFormLayout(w)
        self.scroll_lines = QSpinBox()
        self.scroll_lines.setRange(0, 30)
        self.scroll_lines.setSpecialValueText("Windows default")
        self.scroll_lines.valueChanged.connect(self._scroll_changed)
        self.invert = QCheckBox("Invert scroll direction")
        self.invert.toggled.connect(self._scroll_changed)
        f.addRow("Lines per notch", self.scroll_lines)
        f.addRow("", self.invert)
        note = QLabel("Wheel up / down can also be remapped to any action on the Buttons tab.")
        note.setObjectName("muted")
        f.addRow(note)
        return w

    def _build_light_tab(self):
        w = QWidget()
        f = QFormLayout(w)
        self.light_banner = QLabel()
        self.light_banner.setObjectName("banner")
        self.light_banner.setWordWrap(True)
        f.addRow(self.light_banner)
        self.lmode = QComboBox()
        for k, v in MODE_LABELS.items():
            self.lmode.addItem(v, k)
        self.lmode.currentIndexChanged.connect(self._light_changed)
        self.lcolor = QPushButton()
        self.lcolor.clicked.connect(self._pick_color)
        self.lbright = QSlider(Qt.Horizontal)
        self.lbright.setRange(0, 100)
        self.lbright.valueChanged.connect(self._light_changed)
        self.lspeed = QSlider(Qt.Horizontal)
        self.lspeed.setRange(0, 5)
        self.lspeed.valueChanged.connect(self._light_changed)
        f.addRow("Effect", self.lmode)
        f.addRow("Colour", self.lcolor)
        f.addRow("Brightness", self.lbright)
        f.addRow("Speed", self.lspeed)
        test = QPushButton("Apply to mouse now")
        test.clicked.connect(lambda: self.device.apply_profile(self.profile))
        f.addRow("", test)
        note = QLabel("Lighting switches automatically with the profile. Changes are live and "
                      "aren't written to the mouse's memory.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        f.addRow(note)
        return w

    def _build_settings_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        guide = QLabel(
            "<b>One-time setup in the official Ant Esports app</b><br>"
            "Better GM320 recognises buttons 4–8 by what the mouse sends. Bind them once in the "
            "official app, click Apply, then you never need it again:<br>"
            "• Buttons 7 and 8 → <b>Forward</b> / <b>Back</b><br>"
            "• Buttons 4, 5, 6 → <b>F13, F14, F15</b> (or any unused combo, e.g. Ctrl+Alt+Shift+F9)<br>"
            "If you use different keys, record them below so they match.")
        guide.setWordWrap(True)
        lay.addWidget(guide)
        form = QFormLayout()
        self.trigger_edits: dict[str, QLineEdit] = {}
        for b in ("4", "5", "6", "7", "8"):
            e = QLineEdit()
            e.setPlaceholderText("mouse:x1  |  key:f13  |  key:ctrl+alt+shift+f9")
            e.editingFinished.connect(self._triggers_changed)
            rec = _TriggerRecorder(e)
            row = QHBoxLayout()
            row.addWidget(e, 1)
            row.addWidget(rec)
            self.trigger_edits[b] = e
            form.addRow(f"Button {b} sends", row)
        lay.addLayout(form)
        self.osd = QCheckBox("Show a popup when the profile changes")
        self.osd.toggled.connect(self._settings_changed)
        self.autostart = QCheckBox("Start with Windows")
        self.autostart.toggled.connect(lambda on: self.autostart_set(on))
        self.start_min = QCheckBox("Start minimised to the tray")
        self.start_min.toggled.connect(self._settings_changed)
        for c in (self.osd, self.autostart, self.start_min):
            lay.addWidget(c)
        lay.addStretch(1)
        self._load_settings()
        return w

    # ================= profile list =================
    @property
    def profile(self) -> Profile:
        row = max(0, self.plist.currentRow())
        return self.cfg.profiles[min(row, len(self.cfg.profiles) - 1)]

    @property
    def layer(self) -> Layer:
        i = max(0, self.layer_combo.currentIndex())
        return self.profile.layers[min(i, len(self.profile.layers) - 1)]

    def refresh_profiles(self) -> None:
        self._loading = True
        row = self.plist.currentRow()
        self.plist.clear()
        for p in self.cfg.profiles:
            sub = "All other apps" if p.is_default else (
                p.match if p.match_type == "process" else f'Title: "{p.match}"')
            it = QListWidgetItem(f"{p.name}\n{sub}")
            if not p.is_default:
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked if p.enabled else Qt.Unchecked)
            if p is self.engine.profile:
                it.setForeground(QColor(theme.ACCENT))
            self.plist.addItem(it)
        self._loading = False
        if 0 <= row < self.plist.count():
            self.plist.setCurrentRow(row)

    def select_profile_row(self, row: int) -> None:
        self.plist.setCurrentRow(row)
        self._profile_selected(row)

    def _profile_selected(self, row: int) -> None:
        if row < 0 or self._loading:
            return
        p = self.profile
        self._loading = True
        self.pname.setText(p.name)
        self.pname.setEnabled(not p.is_default)
        self.mtype.setEnabled(not p.is_default)
        self.match.setEnabled(not p.is_default)
        self.mtype.setCurrentIndex(max(0, self.mtype.findData(p.match_type)))
        self.match.setText("" if p.is_default else p.match)
        self.match.setPlaceholderText("Used for every app without its own profile"
                                      if p.is_default else "HollowKnight.exe")
        self.layer_combo.clear()
        for i, l in enumerate(p.layers):
            self.layer_combo.addItem(l.name or f"Layer {i + 1}")
        self.scroll_lines.setValue(p.scroll_lines)
        self.invert.setChecked(p.invert_scroll)
        self.lmode.setCurrentIndex(max(0, self.lmode.findData(p.lighting.mode)))
        self.lbright.setValue(p.lighting.brightness)
        self.lspeed.setValue(p.lighting.speed)
        self._loading = False
        self._update_color_button()
        self.refresh_cards()
        self._update_light_preview()

    def _profile_check_changed(self, it: QListWidgetItem) -> None:
        if self._loading:
            return
        p = self.cfg.profiles[self.plist.row(it)]
        p.enabled = it.checkState() == Qt.Checked
        self.changed()

    def _add_app(self):
        dlg = AppPicker(self.running_apps(), self)
        if dlg.exec() and dlg.chosen():
            exe = dlg.chosen()
            self._add_profile(Profile(name=exe.rsplit(".", 1)[0], match_type="process", match=exe))

    def _add_title(self):
        text, ok = QInputDialog.getText(self, "Window title profile",
                                        "Activate when the window title contains:")
        if ok and text.strip():
            self._add_profile(Profile(name=text.strip()[:30], match_type="title", match=text.strip()))

    def _add_profile(self, p: Profile):
        self.cfg.profiles.append(p)
        self.changed()
        self.refresh_profiles()
        self.select_profile_row(len(self.cfg.profiles) - 1)

    def _duplicate(self):
        p = copy.deepcopy(self.profile)
        if p.is_default:
            p.match_type, p.match = "process", ""
        p.name += " (copy)"
        self._add_profile(p)

    def _remove(self):
        p = self.profile
        if p.is_default:
            QMessageBox.information(self, APP_NAME, "The default profile can't be removed.")
            return
        if QMessageBox.question(self, APP_NAME, f"Remove profile “{p.name}”?") == QMessageBox.Yes:
            self.cfg.profiles.remove(p)
            self.changed()
            self.refresh_profiles()
            self.select_profile_row(0)

    def _move(self, d: int):
        i = self.plist.currentRow()
        j = i + d
        if 0 <= j < len(self.cfg.profiles):
            ps = self.cfg.profiles
            ps[i], ps[j] = ps[j], ps[i]
            self.changed()
            self.refresh_profiles()
            self.select_profile_row(j)

    def _header_changed(self):
        if self._loading or self.profile.is_default:
            return
        p = self.profile
        p.name = self.pname.text().strip() or p.name
        p.match_type = self.mtype.currentData()
        p.match = self.match.text().strip()
        self.changed()
        self.refresh_profiles()

    # ================= layers =================
    def _layer_selected(self, _):
        if not self._loading:
            self.refresh_cards()

    def _add_layer(self):
        p = self.profile
        p.layers.append(Layer(name=f"Layer {len(p.layers) + 1}"))
        self.changed()
        self._profile_selected(self.plist.currentRow())
        self.layer_combo.setCurrentIndex(len(p.layers) - 1)

    def _rename_layer(self):
        text, ok = QInputDialog.getText(self, "Rename layer", "Name:", text=self.layer.name)
        if ok:
            self.layer.name = text.strip()
            i = self.layer_combo.currentIndex()
            self.changed()
            self._profile_selected(self.plist.currentRow())
            self.layer_combo.setCurrentIndex(i)

    def _del_layer(self):
        p = self.profile
        if len(p.layers) <= 1:
            return
        p.layers.pop(self.layer_combo.currentIndex())
        self.changed()
        self._profile_selected(self.plist.currentRow())

    # ================= buttons =================
    def refresh_cards(self) -> None:
        for b, c in self.cards.items():
            a = self.layer.action(b)
            c.summary.setText(a.summary())
            c.setToolTip(a.summary())
            c.summary.setStyleSheet("font-weight:600;" + ("" if a.type != "default"
                                                          else f"color:{theme.MUTED};"))

    def edit_button(self, b: str) -> None:
        self._select(b)
        a = self.open_action_dialog(b, self.layer.action(b),
                                    [l.name for l in self.profile.layers], self)
        if a is not None:
            if a.type == "default":
                self.layer.buttons.pop(b, None)
            else:
                self.layer.buttons[b] = a
            self.changed()
            self.refresh_cards()

    def _select(self, b: str) -> None:
        self.mouse.set_selected(b)
        for k, c in self.cards.items():
            c.set_state("selected", k == b)

    def _hover(self, b: str) -> None:
        self.mouse.set_hovered(b)
        for k, c in self.cards.items():
            c.set_state("hover", k == b)

    def on_physical_button(self, b: str, down: bool) -> None:
        """Called (on the GUI thread) for every physical press, for live feedback."""
        if b in ("wheel_up", "wheel_down"):
            c = self.cards.get(b)
            if c:
                c.set_state("pressed", True)
                QTimer.singleShot(150, lambda: c.set_state("pressed", False))
            return
        self.mouse.set_pressed(b, down)
        if b in self.cards:
            self.cards[b].set_state("pressed", down)
        if down and self.identify_mode and self.isActiveWindow():
            self.identify_btn.setChecked(False)
            QTimer.singleShot(0, lambda: self.edit_button(b))

    def _identify_toggled(self, on: bool) -> None:
        self.identify_mode = on
        self.identify_btn.setText("Press a mouse button…" if on else "🖱  Identify a button")

    # ================= scroll / lighting =================
    def _scroll_changed(self, *_):
        if self._loading:
            return
        self.profile.scroll_lines = self.scroll_lines.value()
        self.profile.invert_scroll = self.invert.isChecked()
        self.changed()

    def _light_changed(self, *_):
        if self._loading:
            return
        lt = self.profile.lighting
        lt.mode = self.lmode.currentData()
        lt.brightness = self.lbright.value()
        lt.speed = self.lspeed.value()
        self._update_color_button()
        self._update_light_preview()
        self.changed()
        if self.profile is self.engine.profile:
            self.device.apply_profile(self.profile)

    def _pick_color(self):
        c = QColorDialog.getColor(QColor(self.profile.lighting.color), self, "Lighting colour")
        if c.isValid():
            self.profile.lighting.color = c.name()
            self._light_changed()

    def _update_color_button(self):
        lt = self.profile.lighting
        self.lcolor.setText(lt.color.upper())
        self.lcolor.setStyleSheet(f"background:{lt.color}; color:#000; font-weight:700;")
        self.lcolor.setEnabled(lt.mode in USES_COLOR)

    def _update_light_preview(self):
        lt = self.profile.lighting
        self.mouse.set_lighting(lt.mode, lt.color)

    # ================= settings =================
    def _load_settings(self):
        self._loading = True
        s = self.cfg.settings
        for b, e in self.trigger_edits.items():
            e.setText(s.triggers.get(b, ""))
        self.osd.setChecked(s.show_osd)
        self.start_min.setChecked(s.start_minimized)
        self.autostart.setChecked(self.autostart_get())
        self._loading = False

    def _triggers_changed(self):
        for b, e in self.trigger_edits.items():
            t = e.text().strip().lower()
            if t.startswith(("mouse:", "key:")):
                self.cfg.settings.triggers[b] = t
        self.engine.reload()
        self.changed()

    def _settings_changed(self, *_):
        if self._loading:
            return
        self.cfg.settings.show_osd = self.osd.isChecked()
        self.cfg.settings.start_minimized = self.start_min.isChecked()
        self.changed()

    def _toggle_remap(self):
        self.cfg.settings.remap_enabled = not self.cfg.settings.remap_enabled
        self.changed()
        self.refresh_status()

    # ================= import / export =================
    def _import_xmbc(self):
        path, _ = QFileDialog.getOpenFileName(self, "X-Mouse Button Control settings", "",
                                              "X-Mouse settings (*.xml)")
        if not path:
            return
        try:
            new = self.import_xmbc(path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, f"Couldn't read that file:\n{e}")
            return
        existing = {(p.match_type, p.match.lower()) for p in self.cfg.profiles}
        added = 0
        for p in new:
            if p.is_default:
                # merge the X-Mouse default into ours
                d = self.cfg.default_profile
                for b, a in p.layers[0].buttons.items():
                    d.layers[0].buttons.setdefault(b, a)
                continue
            if (p.match_type, p.match.lower()) not in existing:
                self.cfg.profiles.append(p)
                added += 1
        self.changed()
        self.refresh_profiles()
        QMessageBox.information(self, APP_NAME, f"Imported {added} profile(s) from X-Mouse.")

    def _export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export profiles", "better-gm320-profiles.json",
                                              "JSON (*.json)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.cfg.to_dict(), f, indent=2)

    def _import(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import profiles", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                other = Config.from_dict(json.load(f))
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, f"Couldn't read that file:\n{e}")
            return
        self.cfg.profiles += [p for p in other.profiles if not p.is_default]
        self.changed()
        self.refresh_profiles()

    # ================= status =================
    def changed(self) -> None:
        self.engine.reload()
        self._save_timer.start()

    def refresh_device(self) -> None:
        if self.device.connected:
            self.device_chip.setText("● GM320 connected")
            self.device_chip.setObjectName("chipOn")
            self.light_banner.hide()
        else:
            self.device_chip.setText("○ GM320 not found")
            self.device_chip.setObjectName("chipOff")
            self.light_banner.setText("Mouse not detected, so lighting changes can't be sent. "
                                      "Button remapping still works with any mouse.")
            self.light_banner.show()
        _repolish(self.device_chip)
        self.refresh_status()

    def refresh_status(self) -> None:
        on = self.cfg.settings.remap_enabled
        self.remap_btn.setChecked(on)
        self.remap_btn.setText("Remapping ON" if on else "Remapping PAUSED")
        p, layer = self.engine.profile, self.engine.layer
        lname = p.layers[layer].name or f"Layer {layer + 1}" if p.layers else ""
        self.status.setText(f"Active now: {p.name}  ·  {lname}")

    def on_profile_activated(self) -> None:
        self.refresh_profiles()
        self.refresh_status()


class _TriggerRecorder(QPushButton):
    """Record what a mouse button sends: press the button (or the key) while armed."""

    def __init__(self, target: QLineEdit):
        super().__init__("⏺")
        self.setFixedWidth(40)
        self.setToolTip("Click, then press the key combo the mouse button sends")
        self.target = target
        self.setCheckable(True)

    def keyPressEvent(self, e):
        if not self.isChecked():
            return super().keyPressEvent(e)
        from .action_dialog import shortcut_to_keys
        s = shortcut_to_keys(e.key(), e.modifiers())
        if not s:
            return
        # {CTRL}{ALT}{F9} -> key:ctrl+alt+f9
        parts = [x.lower() for x in s.replace("}", "{").split("{") if x]
        self.target.setText("key:" + "+".join(parts))
        self.target.editingFinished.emit()
        self.setChecked(False)

    def focusOutEvent(self, e):
        self.setChecked(False)
        super().focusOutEvent(e)
