"""Main window.

    ┌ rail ────────┬ canvas ─────────────────────────┬ inspector ─────┐
    │ wordmark     │ profile name · match · layers   │ context panel   │
    │ profiles     │ Buttons  Lighting  Scroll       │ (selected       │
    │              │        [ the GM320 + labels ]   │  button, light, │
    │ + Add app ⋯  │                                 │  scroll, prefs) │
    ├──────────────┴─────────────────────────────────┴────────────────┤
    │ ● GM320 connected · Now: Hollow Knight · Layer 1      Remapping ◉│
    └──────────────────────────────────────────────────────────────────┘
"""
from __future__ import annotations

import copy
import json
from typing import Callable

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QGridLayout, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QPushButton, QScrollArea, QSlider, QStackedWidget,
                               QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__, keyparse
from ..device import MODE_LABELS, USES_COLOR
from ..model import Action, Config, Layer, Profile, load_config
from . import theme as t
from .action_editor import ActionEditor, humanize
from .mouse_view import MouseView
from .widgets import Switch, hline

SWATCHES = ["#ff4552", "#ff8a1f", "#ffd60a", "#41d98a", "#22d3ee", "#3b82f6", "#a855f7", "#ececf0"]
ROLE_PROFILE = Qt.UserRole + 1


def label(text: str, name: str = "label") -> QLabel:
    lab = QLabel(text)
    lab.setObjectName(name)
    return lab


def action_summary(a: Action) -> str:
    if a.type == "keys":
        suffix = {"during": " · held", "release": " · on release", "repeat": " · repeat"}.get(a.mode, "")
        return humanize(a.keys) + suffix if a.keys else "Keys: —"
    return a.summary()


# ====================================================================== rail
class ProfileDelegate(QStyledItemDelegate):
    def __init__(self, window: "MainWindow"):
        super().__init__(window)
        self.w = window
        self.f_name = t.font(t.FONT_BODY, 10, QFont.Medium)
        self.f_sub = t.font(t.FONT_MONO, 8)

    def sizeHint(self, option, index) -> QSize:
        return QSize(200, 50)

    def paint(self, p: QPainter, option, index):
        prof: Profile = index.data(ROLE_PROFILE)
        r = QRectF(option.rect).adjusted(8, 2, -8, -2)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if option.state & QStyle.State_Selected:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(t.SURFACE_3))
            p.drawRoundedRect(r, t.RADIUS, t.RADIUS)
        elif option.state & QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(t.SURFACE_2))
            p.drawRoundedRect(r, t.RADIUS, t.RADIUS)
        live = prof is self.w.engine.profile
        if live:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(t.ACCENT))
            p.drawEllipse(QRectF(r.left() + 10, r.center().y() - 3, 6, 6))
        x = r.left() + 24
        avail = int(r.right() - x - 8)
        name_c = QColor(t.TEXT if prof.enabled or prof.is_default else t.TEXT_3)
        p.setFont(self.f_name)
        p.setPen(name_c)
        fm = QFontMetrics(self.f_name)
        p.drawText(QRectF(x, r.top() + 6, avail, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(prof.name, Qt.ElideRight, avail))
        if prof.is_default:
            sub = "every other app"
        elif not prof.enabled:
            sub = "off · " + prof.match
        else:
            sub = prof.match if prof.match_type == "process" else f'title ~ "{prof.match}"'
        p.setFont(self.f_sub)
        p.setPen(QColor(t.TEXT_3))
        p.drawText(QRectF(x, r.top() + 25, avail, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(self.f_sub).elidedText(sub, Qt.ElideRight, avail))
        if option.state & QStyle.State_HasFocus and self.w.plist.hasFocus():
            p.setPen(QPen(QColor(t.TEXT_3), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r, t.RADIUS, t.RADIUS)
        p.restore()


class AppPicker(QDialog):
    """Pick a running app (or type / browse an exe) for a new profile."""

    def __init__(self, apps: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self.setWindowTitle("New profile")
        self.setMinimumSize(440, 440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(t.SPACE_XL, t.SPACE_XL, t.SPACE_XL, t.SPACE_LG)
        lay.addWidget(label("New profile", "h2"))
        lay.addWidget(label("Pick a running app, or type its .exe name."))
        self.list = QListWidget()
        self.list.setStyleSheet(f"QListWidget {{ background:{t.SURFACE_1}; border:1px solid {t.LINE}; "
                                f"border-radius:{t.RADIUS}px; }} QListWidget::item {{ padding:6px 8px; }}"
                                f"QListWidget::item:selected {{ background:{t.SURFACE_3}; }}")
        for exe, title in apps:
            it = QListWidgetItem(f"{exe}  ·  {title[:48]}")
            it.setData(Qt.UserRole, exe)
            self.list.addItem(it)
        self.list.itemDoubleClicked.connect(lambda *_: self.accept())
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.exe = QLineEdit()
        self.exe.setObjectName("keys")
        self.exe.setPlaceholderText("HollowKnight.exe")
        browse = QPushButton("Browse")
        browse.clicked.connect(self._browse)
        row.addWidget(self.exe, 1)
        row.addWidget(browse)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Create")
        bb.button(QDialogButtonBox.Ok).setObjectName("primary")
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


# ================================================================ inspector
def _panel() -> tuple[QWidget, QVBoxLayout]:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(t.SPACE_XL, t.SPACE_XL, t.SPACE_XL, t.SPACE_XL)
    lay.setSpacing(t.SPACE_MD)
    return w, lay


class Swatch(QPushButton):
    def __init__(self, color: str):
        super().__init__()
        self.color = color
        self.setCheckable(True)
        self.setFixedSize(26, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(color.upper())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(3, 3, 20, 20)
        if self.isChecked() or self.hasFocus():
            p.setPen(QPen(QColor(t.TEXT), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(0.75, 0.75, 24.5, 24.5))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.color))
        p.drawRect(r)


# ================================================================== window
def describe_trigger(spec: str) -> str:
    kind, _, value = spec.partition(":")
    if kind == "none" or not spec:
        return "Not set"
    if kind == "vendor":
        return "DPI button" if value == "f8" else f"Mouse signal {value.upper()}"
    if kind == "mouse":
        return {"x1": "Back button", "x2": "Forward button", "left": "Left click",
                "right": "Right click", "middle": "Middle click"}.get(value, value)
    return " + ".join(part.upper() if len(part) <= 3 else part.capitalize()
                      for part in value.split("+")) if value else "—"


class MainWindow(QMainWindow):
    learned = Signal(str, str)   # button, trigger spec (emitted from the hook thread)

    def __init__(self, cfg: Config, engine, device, save: Callable[[], None],
                 running_apps: Callable[[], list[tuple[str, str]]],
                 import_xmbc: Callable, autostart_get: Callable[[], bool],
                 autostart_set: Callable[[bool], None]):
        super().__init__()
        self.cfg, self.engine, self.device, self._save = cfg, engine, device, save
        self.running_apps, self.import_xmbc = running_apps, import_xmbc
        self.autostart_get, self.autostart_set = autostart_get, autostart_set
        self.selected_button = ""
        self.identify = False
        self._loading = False
        self.dirty = False
        self._detecting = ""
        self.setWindowTitle(APP_NAME)
        self.resize(1440, 860)
        self.setMinimumSize(1200, 700)
        self.setStyleSheet(t.QSS)

        root = QWidget()
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        h = QHBoxLayout()
        h.setSpacing(0)
        h.addWidget(self._build_rail())
        h.addWidget(self._build_canvas(), 1)
        h.addWidget(self._build_inspector())
        v.addLayout(h, 1)
        v.addWidget(self._build_status())

        self.learned.connect(self._learned)
        QShortcut(QKeySequence.Save, self, activated=self.save)
        self.refresh_profiles()
        self.plist.setCurrentRow(0)
        self.show_tab("buttons")
        self.refresh_device()

    # ------------------------------------------------------------ build
    def _build_rail(self) -> QWidget:
        w = QWidget()
        w.setObjectName("rail")
        w.setFixedWidth(236)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, t.SPACE_LG, 0, t.SPACE_LG)
        lay.setSpacing(t.SPACE_SM)
        mark = QLabel(f"BETTER <span style='color:{t.ACCENT}'>GM320</span>")
        mark.setObjectName("wordmark")
        mark.setContentsMargins(t.SPACE_LG + 2, 0, 0, t.SPACE_SM)
        lay.addWidget(mark)
        cap = label("Profiles", "muted")
        cap.setContentsMargins(t.SPACE_LG + 2, t.SPACE_SM, 0, 0)
        lay.addWidget(cap)
        self.plist = QListWidget()
        self.plist.setItemDelegate(ProfileDelegate(self))
        self.plist.setMouseTracking(True)
        self.plist.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.plist.currentRowChanged.connect(self._profile_selected)
        self.plist.setContextMenuPolicy(Qt.CustomContextMenu)
        self.plist.customContextMenuRequested.connect(lambda pos: self._profile_menu().exec(
            self.plist.mapToGlobal(pos)))
        lay.addWidget(self.plist, 1)
        row = QHBoxLayout()
        row.setContentsMargins(t.SPACE_LG, 0, t.SPACE_LG, 0)
        add = QPushButton("New profile")
        add.setObjectName("primary")
        add.clicked.connect(self._add_app)
        more = QPushButton("···")
        more.setFixedWidth(40)
        more.setToolTip("More profile actions")
        more.setMenu(self._profile_menu())
        row.addWidget(add, 1)
        row.addWidget(more)
        lay.addLayout(row)
        settings = QPushButton("Settings")
        settings.setObjectName("ghost")
        settings.clicked.connect(lambda: self.show_tab("settings"))
        srow = QHBoxLayout()
        srow.setContentsMargins(t.SPACE_LG - 6, 0, t.SPACE_LG, 0)
        srow.addWidget(settings)
        srow.addStretch(1)
        lay.addLayout(srow)
        return w

    def _profile_menu(self) -> QMenu:
        m = QMenu(self)
        m.addAction("New profile for a running app…", self._add_app)
        m.addAction("New profile by window title…", self._add_title)
        m.addSeparator()
        m.addAction("Duplicate", self._duplicate)
        m.addAction("Move up", lambda: self._move(-1))
        m.addAction("Move down", lambda: self._move(1))
        m.addAction("Delete", self._remove)
        m.addSeparator()
        m.addAction("Import from X-Mouse Button Control…", self._import_xmbc)
        m.addAction("Import profiles (.json)…", self._import)
        m.addAction("Export profiles (.json)…", self._export)
        return m

    def _build_canvas(self) -> QWidget:
        w = QWidget()
        w.setObjectName("canvas")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(t.SPACE_XL + 4, t.SPACE_LG, t.SPACE_XL, 0)
        lay.setSpacing(t.SPACE_XS)

        top = QHBoxLayout()
        self.pname = QLineEdit()
        self.pname.setObjectName("title")
        self.pname.editingFinished.connect(self._header_changed)
        top.addWidget(self.pname, 1)
        self.layer_box = QHBoxLayout()
        self.layer_box.setSpacing(t.SPACE_XS)
        top.addLayout(self.layer_box)
        lay.addLayout(top)

        meta = QHBoxLayout()
        meta.setSpacing(t.SPACE_SM)
        self.mtype = QComboBox()
        self.mtype.addItem("App", "process")
        self.mtype.addItem("Window title", "title")
        self.mtype.setObjectName("bare")
        self.mtype.setFixedWidth(96)
        self.mtype.setToolTip("Match this profile by app or by window title")
        self.mtype.currentIndexChanged.connect(self._header_changed)
        self.match = QLineEdit()
        self.match.setObjectName("match")
        self.match.setMinimumWidth(240)
        self.match.editingFinished.connect(self._header_changed)
        self.enabled_sw = Switch()
        self.enabled_sw.toggled.connect(self._enabled_toggled)
        self.enabled_lab = label("Enabled")
        self.default_note = label("Used for every app that has no profile of its own.", "muted")
        for wdg in (self.mtype, self.match):
            meta.addWidget(wdg)
        meta.addSpacing(t.SPACE_SM)
        meta.addWidget(self.enabled_sw)
        meta.addWidget(self.enabled_lab)
        meta.addWidget(self.default_note)
        meta.addStretch(1)
        lay.addLayout(meta)
        lay.addSpacing(t.SPACE_MD)

        tabs = QHBoxLayout()
        self.tab_group = QButtonGroup(self)
        self.tabs: dict[str, QPushButton] = {}
        for key, text in (("buttons", "Buttons"), ("lighting", "Lighting"), ("scroll", "Scroll")):
            b = QPushButton(text)
            b.setObjectName("tab")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=key: self.show_tab(k))
            self.tab_group.addButton(b)
            self.tabs[key] = b
            tabs.addWidget(b)
        tabs.addStretch(1)
        self.identify_btn = QPushButton("Identify")
        self.identify_btn.setObjectName("ghost")
        self.identify_btn.setCheckable(True)
        self.identify_btn.setToolTip("Press any button on the mouse to select it")
        self.identify_btn.toggled.connect(self._identify_toggled)
        tabs.addWidget(self.identify_btn)
        lay.addLayout(tabs)
        lay.addWidget(hline())

        self.mouse = MouseView()
        self.mouse.buttonClicked.connect(self.select_button)
        lay.addWidget(self.mouse, 1)
        return w

    def _build_inspector(self) -> QWidget:
        w = QWidget()
        w.setObjectName("inspector")
        w.setFixedWidth(336)
        outer = QVBoxLayout(w)
        outer.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        self.stack.setObjectName("inspectorBody")
        self.stack.setMaximumWidth(334)
        scroll = QScrollArea()
        scroll.viewport().setObjectName("inspectorBody")
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.stack)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll)

        # buttons: empty state + editor
        self.pg_hint, lay = _panel()
        lay.addWidget(label("Pick a button", "h2"))
        hint = label("Click a button or its label. Or press Identify, then the button on your mouse.", "muted")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch(1)
        self.stack.addWidget(self.pg_hint)

        self.pg_editor, lay = _panel()
        self.editor = ActionEditor()
        self.editor.changed.connect(self._action_changed)
        lay.addWidget(self.editor)
        self.stack.addWidget(self.pg_editor)

        self.stack.addWidget(self._build_lighting())
        self.stack.addWidget(self._build_scroll())
        self.stack.addWidget(self._build_settings())
        return w

    def _build_lighting(self) -> QWidget:
        self.pg_light, lay = _panel()
        lay.addWidget(label("Lighting", "h2"))
        sub = label("Changes automatically with the profile.", "muted")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        self.light_notice = label("", "notice")
        self.light_notice.setWordWrap(True)
        lay.addWidget(self.light_notice)
        lay.addSpacing(t.SPACE_SM)
        lay.addWidget(label("Effect"))
        self.lmode = QComboBox()
        for k, v in MODE_LABELS.items():
            self.lmode.addItem(v, k)
        self.lmode.currentIndexChanged.connect(self._light_changed)
        lay.addWidget(self.lmode)
        self.color_head = label("Colour")
        lay.addWidget(self.color_head)
        sw_row = QGridLayout()
        sw_row.setSpacing(6)
        self.swatch_group = QButtonGroup(self)
        self.swatches: list[Swatch] = []
        for i, c in enumerate(SWATCHES):
            s = Swatch(c)
            s.clicked.connect(lambda _=False, c=c: self._set_color(c))
            self.swatch_group.addButton(s)
            self.swatches.append(s)
            sw_row.addWidget(s, 0, i)
        lay.addLayout(sw_row)
        crow = QHBoxLayout()
        self.color_edit = QLineEdit()
        self.color_edit.setObjectName("keys")
        self.color_edit.setMaxLength(7)
        self.color_edit.setFixedWidth(100)
        self.color_edit.editingFinished.connect(lambda: self._set_color(self.color_edit.text()))
        self.pick_btn = QPushButton("Pick…")
        self.pick_btn.clicked.connect(self._pick_color)
        crow.addWidget(self.color_edit)
        crow.addWidget(self.pick_btn)
        crow.addStretch(1)
        lay.addLayout(crow)
        self.lbright, self.lbright_v = self._slider(lay, "Brightness", 0, 100, "%")
        self.lspeed, self.lspeed_v = self._slider(lay, "Speed", 0, 5, "")
        lay.addSpacing(t.SPACE_SM)
        apply_now = QPushButton("Resend to mouse")
        apply_now.clicked.connect(lambda: self.device.apply_profile(self.profile))
        lay.addWidget(apply_now, 0, Qt.AlignLeft)
        lay.addStretch(1)
        return self.pg_light

    def _slider(self, lay, text, lo, hi, unit):
        head = QHBoxLayout()
        name = label(text)
        head.addWidget(name)
        head.addStretch(1)
        val = label("", "value")
        val.setAlignment(Qt.AlignRight)
        head.addWidget(val)
        lay.addLayout(head)
        s = QSlider(Qt.Horizontal)
        s.setRange(lo, hi)
        s.valueChanged.connect(lambda v: val.setText(f"{v}{unit}"))
        s.valueChanged.connect(self._light_changed)
        lay.addWidget(s)
        self._effect_rows = getattr(self, "_effect_rows", []) + [name, val, s]
        return s, val

    def _build_scroll(self) -> QWidget:
        self.pg_scroll, lay = _panel()
        lay.addWidget(label("Scroll", "h2"))
        sub = label("For this profile only.", "muted")
        sub.setWordWrap(True)
        lay.addWidget(sub)
        lay.addSpacing(t.SPACE_SM)
        head = QHBoxLayout()
        head.addWidget(label("Lines per notch"))
        head.addStretch(1)
        self.lines_v = label("", "value")
        head.addWidget(self.lines_v)
        lay.addLayout(head)
        self.lines = QSlider(Qt.Horizontal)
        self.lines.setRange(0, 20)
        self.lines.valueChanged.connect(lambda v: self.lines_v.setText("default" if v == 0 else str(v)))
        self.lines.valueChanged.connect(self._scroll_changed)
        lay.addWidget(self.lines)
        inv = QHBoxLayout()
        self.invert = Switch()
        self.invert.toggled.connect(self._scroll_changed)
        inv.addWidget(self.invert)
        inv.addWidget(label("Invert direction"))
        inv.addStretch(1)
        lay.addLayout(inv)
        lay.addSpacing(t.SPACE_MD)
        lay.addWidget(hline())
        lay.addSpacing(t.SPACE_SM)
        lay.addWidget(label("Wheel actions"))
        self.wheel_btns: dict[str, QPushButton] = {}
        for b, text in (("wheel_up", "Wheel up"), ("wheel_down", "Wheel down")):
            btn = QPushButton()
            btn.setStyleSheet("text-align:left; padding:8px 10px;")
            btn.clicked.connect(lambda _=False, b=b: self.select_button(b))
            self.wheel_btns[b] = btn
            lay.addWidget(btn)
        lay.addStretch(1)
        return self.pg_scroll

    def _build_settings(self) -> QWidget:
        self.pg_settings, lay = _panel()
        lay.addWidget(label("Settings", "h2"))
        lay.addSpacing(t.SPACE_SM)
        lay.addWidget(label("Button setup", "label"))
        guide = QLabel("Click Detect, then press that button on the mouse.")
        guide.setWordWrap(True)
        guide.setObjectName("muted")
        lay.addWidget(guide)
        grid = QGridLayout()
        grid.setHorizontalSpacing(t.SPACE_SM)
        grid.setVerticalSpacing(t.SPACE_XS)
        self.trigger_vals: dict[str, QLabel] = {}
        self.trigger_warn: dict[str, QLabel] = {}
        self.detect_btns: dict[str, QPushButton] = {}
        for i, b in enumerate(("4", "5", "6", "7", "8")):
            grid.addWidget(label(f"Button {b}"), 2 * i, 0)
            val = label("", "mono")
            val.setMinimumWidth(0)
            val.setWordWrap(True)
            grid.addWidget(val, 2 * i, 1)
            btn = QPushButton("Detect")
            btn.setToolTip(f"Click, then press button {b} on the mouse")
            btn.clicked.connect(lambda _=False, b=b: self._detect(b))
            grid.addWidget(btn, 2 * i, 2)
            warn = label("", "warn")
            warn.setWordWrap(True)
            warn.hide()
            grid.addWidget(warn, 2 * i + 1, 0, 1, 3)
            self.trigger_vals[b], self.trigger_warn[b], self.detect_btns[b] = val, warn, btn
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        lay.addSpacing(t.SPACE_MD)
        lay.addWidget(hline())
        lay.addSpacing(t.SPACE_SM)
        self.sw_osd = self._switch_row(lay, "Show a popup when the profile changes")
        self.sw_autostart = self._switch_row(lay, "Start with Windows")
        self.sw_min = self._switch_row(lay, "Start minimised to the tray")
        self.sw_osd.toggled.connect(self._settings_changed)
        self.sw_min.toggled.connect(self._settings_changed)
        self.sw_autostart.toggled.connect(lambda on: None if self._loading else self.autostart_set(on))
        lay.addStretch(1)
        lay.addWidget(label(f"{APP_NAME} {__version__} · GPL-3.0 · unofficial", "muted"))
        return self.pg_settings

    def _switch_row(self, lay, text) -> Switch:
        row = QHBoxLayout()
        sw = Switch()
        row.addWidget(sw)
        row.addWidget(label(text))
        row.addStretch(1)
        lay.addLayout(row)
        return sw

    def _build_status(self) -> QWidget:
        w = QWidget()
        w.setObjectName("statusbar")
        w.setFixedHeight(34)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(t.SPACE_LG, 0, t.SPACE_LG, 0)
        self.dev_label = QLabel()
        self.now_label = label("", "muted")
        lay.addWidget(self.dev_label)
        lay.addSpacing(t.SPACE_LG)
        lay.addWidget(self.now_label)
        self.undo_btn = QPushButton("Undo")
        self.undo_btn.setObjectName("ghost")
        self.undo_btn.hide()
        self.undo_btn.clicked.connect(self._do_undo)
        lay.addWidget(self.undo_btn)
        lay.addStretch(1)
        self.remap_label = label("Remapping")
        self.remap_sw = Switch()
        self.remap_sw.toggled.connect(self._remap_toggled)
        lay.addWidget(self.remap_label)
        lay.addWidget(self.remap_sw)
        lay.addSpacing(t.SPACE_XL)
        self.unsaved_label = label("Unsaved changes", "warn")
        self.discard_btn = QPushButton("Discard")
        self.discard_btn.setObjectName("ghost")
        self.discard_btn.clicked.connect(self.discard)
        self.save_btn = QPushButton("Save")
        self.save_btn.setObjectName("primary")
        self.save_btn.setToolTip("Save all changes (Ctrl+S)")
        self.save_btn.setFixedHeight(26)
        self.save_btn.clicked.connect(self.save)
        for wdg in (self.unsaved_label, self.discard_btn, self.save_btn):
            lay.addWidget(wdg)
        self.unsaved_label.hide()
        self.discard_btn.hide()
        self.save_btn.setEnabled(False)
        return w

    # ------------------------------------------------------------ state
    @property
    def profile(self) -> Profile:
        row = max(0, self.plist.currentRow())
        return self.cfg.profiles[min(row, len(self.cfg.profiles) - 1)]

    @property
    def layer_index(self) -> int:
        return min(getattr(self, "_layer", 0), len(self.profile.layers) - 1)

    @property
    def layer(self) -> Layer:
        return self.profile.layers[self.layer_index]

    def changed(self) -> None:
        """Apply edits live (so they can be tested) and mark them unsaved."""
        self.engine.reload()
        self.set_dirty(True)

    def set_dirty(self, dirty: bool) -> None:
        self.dirty = dirty
        self.save_btn.setEnabled(dirty)
        self.discard_btn.setVisible(dirty)
        self.unsaved_label.setVisible(dirty)
        self.setWindowTitle(APP_NAME + (" •" if dirty else ""))

    def save(self) -> None:
        self._save()
        self.set_dirty(False)
        self.flash_status("Saved.")

    def discard(self) -> None:
        fresh = load_config()
        self.cfg.profiles[:] = fresh.profiles
        self.cfg.settings = fresh.settings
        self.engine.reload()
        self.engine.activate(self.cfg.default_profile)
        self.refresh_profiles()
        self.plist.setCurrentRow(0)
        self._profile_selected(0)
        self._load_settings()
        self.set_dirty(False)
        self.flash_status("Changes discarded.")

    # ------------------------------------------------------------ profiles
    def refresh_profiles(self) -> None:
        self._loading = True
        row = self.plist.currentRow()
        self.plist.clear()
        for p in self.cfg.profiles:
            it = QListWidgetItem()
            it.setData(ROLE_PROFILE, p)
            self.plist.addItem(it)
        self._loading = False
        if 0 <= row < self.plist.count():
            self.plist.setCurrentRow(row)

    def _profile_selected(self, row: int) -> None:
        if row < 0 or self._loading:
            return
        p = self.profile
        self._layer = 0
        self._loading = True
        self.pname.setText(p.name)
        self.pname.setReadOnly(p.is_default)
        for wdg in (self.mtype, self.match, self.enabled_sw, self.enabled_lab):
            wdg.setVisible(not p.is_default)
        self.default_note.setVisible(p.is_default)
        self.mtype.setCurrentIndex(max(0, self.mtype.findData(p.match_type)))
        self.match.setText(p.match)
        self.match.setPlaceholderText("game.exe" if p.match_type == "process" else "part of the window title")
        self.enabled_sw.setChecked(p.enabled)
        self.lines.setValue(p.scroll_lines)
        self.invert.setChecked(p.invert_scroll)
        self.lmode.setCurrentIndex(max(0, self.lmode.findData(p.lighting.mode)))
        self.lbright.setValue(p.lighting.brightness)
        self.lspeed.setValue(p.lighting.speed)
        self.lbright_v.setText(f"{p.lighting.brightness}%")
        self.lspeed_v.setText(str(p.lighting.speed))
        self.lines_v.setText("default" if p.scroll_lines == 0 else str(p.scroll_lines))
        self._loading = False
        self._sync_color()
        self.refresh_layers()
        self.refresh_buttons()
        if self.selected_button:
            self.select_button(self.selected_button)

    def _header_changed(self):
        if self._loading or self.profile.is_default:
            return
        p = self.profile
        p.name = self.pname.text().strip() or p.name
        p.match_type = self.mtype.currentData()
        p.match = self.match.text().strip()
        self.changed()
        self.plist.viewport().update()

    def _enabled_toggled(self, on: bool):
        if self._loading:
            return
        self.profile.enabled = on
        self.changed()
        self.plist.viewport().update()

    def _add_app(self):
        dlg = AppPicker(self.running_apps(), self)
        dlg.setStyleSheet(t.QSS)
        if dlg.exec() and dlg.chosen():
            exe = dlg.chosen()
            self._add_profile(Profile(name=exe.rsplit(".", 1)[0], match_type="process", match=exe))

    def _add_title(self):
        text, ok = QInputDialog.getText(self, "Window-title profile",
                                        "Use this profile when the window title contains:")
        if ok and text.strip():
            self._add_profile(Profile(name=text.strip()[:32], match_type="title", match=text.strip()))

    def _add_profile(self, p: Profile):
        self.cfg.profiles.append(p)
        self.changed()
        self.refresh_profiles()
        self.plist.setCurrentRow(len(self.cfg.profiles) - 1)

    def _duplicate(self):
        p = copy.deepcopy(self.profile)
        if p.is_default:
            p.match_type, p.match = "process", ""
        p.name += " copy"
        self._add_profile(p)

    def _remove(self):
        p = self.profile
        if p.is_default:
            QMessageBox.information(self, APP_NAME, "The default profile can't be deleted.")
            return
        i = self.cfg.profiles.index(p)
        self.cfg.profiles.remove(p)
        self.changed()
        self.refresh_profiles()
        self.plist.setCurrentRow(max(0, i - 1))
        self.flash_status(f"Deleted “{p.name}”.", undo=lambda: self._undo_delete(i, p))

    def _undo_delete(self, i: int, p: Profile):
        self.cfg.profiles.insert(i, p)
        self.changed()
        self.refresh_profiles()
        self.plist.setCurrentRow(i)

    def _move(self, d: int):
        i = self.plist.currentRow()
        j = i + d
        if 0 <= j < len(self.cfg.profiles):
            ps = self.cfg.profiles
            ps[i], ps[j] = ps[j], ps[i]
            self.changed()
            self.refresh_profiles()
            self.plist.setCurrentRow(j)

    # ------------------------------------------------------------ layers
    def refresh_layers(self) -> None:
        while self.layer_box.count():
            item = self.layer_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        n = len(self.profile.layers)
        for i in range(n if n > 1 else 0):
            b = QPushButton(self.profile.layers[i].name or f"L{i + 1}")
            b.setObjectName("pill")
            b.setCheckable(True)
            b.setChecked(i == self.layer_index)
            b.setToolTip(f"Layer {i + 1}. Right-click to rename or delete.")
            b.clicked.connect(lambda _=False, i=i: self._pick_layer(i))
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda pos, i=i, b=b: self._layer_menu(i).exec(
                b.mapToGlobal(pos)))
            self.layer_box.addWidget(b)
        add = QPushButton("+ Layer")
        add.setObjectName("pill")
        add.setToolTip("Add a layer: a second set of bindings you switch to from a button")
        add.clicked.connect(self._add_layer)
        self.layer_box.addWidget(add)

    def _pick_layer(self, i: int):
        self._layer = i
        self.refresh_layers()
        self.refresh_buttons()
        if self.selected_button:
            self.select_button(self.selected_button)

    def _layer_menu(self, i: int) -> QMenu:
        m = QMenu(self)
        m.addAction("Rename…", lambda: self._rename_layer(i))
        act = m.addAction("Delete", lambda: self._del_layer(i))
        act.setEnabled(len(self.profile.layers) > 1)
        return m

    def _add_layer(self):
        p = self.profile
        p.layers.append(Layer(name=""))
        self.changed()
        self._pick_layer(len(p.layers) - 1)

    def _rename_layer(self, i: int):
        text, ok = QInputDialog.getText(self, "Rename layer", "Name:", text=self.profile.layers[i].name)
        if ok:
            self.profile.layers[i].name = text.strip()[:16]
            self.changed()
            self.refresh_layers()

    def _del_layer(self, i: int):
        if len(self.profile.layers) > 1:
            self.profile.layers.pop(i)
            self.changed()
            self._pick_layer(0)

    # ------------------------------------------------------------ buttons
    def refresh_buttons(self) -> None:
        summaries = {}
        for b in ("1", "2", "3", "4", "5", "6", "7", "8"):
            a = self.layer.action(b)
            summaries[b] = (action_summary(a) if a.type != "default" else "Default", a.type != "default")
        self.mouse.set_summaries(summaries)
        for b, btn in self.wheel_btns.items():
            a = self.layer.action(b)
            btn.setText(f"{'Wheel up' if b == 'wheel_up' else 'Wheel down'}  ·  "
                        f"{action_summary(a) if a.type != 'default' else 'Default'}")

    def select_button(self, b: str) -> None:
        self.selected_button = b
        self.mouse.set_selected(b if b.isdigit() else "")
        self.editor.set_action(b, self.layer.action(b), [l.name for l in self.profile.layers])
        self.tabs["buttons"].setChecked(True)
        self.stack.setCurrentWidget(self.pg_editor)

    def _action_changed(self, a: Action) -> None:
        b = self.selected_button
        if not b:
            return
        if a.type == "default":
            self.layer.buttons.pop(b, None)
        else:
            self.layer.buttons[b] = a
        self.changed()
        self.refresh_buttons()

    def on_physical_button(self, b: str, down: bool) -> None:
        self.mouse.set_pressed(b, down)
        if down and self.identify and self.isActiveWindow() and b.isdigit():
            self.identify_btn.setChecked(False)
            self.select_button(b)

    def _identify_toggled(self, on: bool) -> None:
        self.identify = on
        self.identify_btn.setText("Press a button on the mouse…" if on else "Identify")

    # ------------------------------------------------------------ tabs
    def show_tab(self, key: str) -> None:
        for k, b in self.tabs.items():
            b.setChecked(k == key)
        if key == "settings":
            self.tab_group.setExclusive(False)
            for b in self.tabs.values():
                b.setChecked(False)
            self.tab_group.setExclusive(True)
            self._load_settings()
            self.stack.setCurrentWidget(self.pg_settings)
        elif key == "lighting":
            self.stack.setCurrentWidget(self.pg_light)
        elif key == "scroll":
            self.stack.setCurrentWidget(self.pg_scroll)
        else:
            if self.selected_button:
                self.select_button(self.selected_button)
            else:
                self.stack.setCurrentWidget(self.pg_hint)

    # ------------------------------------------------------------ lighting
    def _light_changed(self, *_):
        if self._loading:
            return
        lt = self.profile.lighting
        lt.mode = self.lmode.currentData()
        lt.brightness = self.lbright.value()
        lt.speed = self.lspeed.value()
        self._sync_color()
        self.changed()
        if self.profile is self.engine.profile:
            self.device.apply_profile(self.profile)

    def _set_color(self, c: str):
        c = c.strip()
        if not c.startswith("#"):
            c = "#" + c
        if not QColor(c).isValid():
            self._sync_color()
            return
        self.profile.lighting.color = QColor(c).name()
        self._light_changed()

    def _pick_color(self):
        c = QColorDialog.getColor(QColor(self.profile.lighting.color), self, "Lighting colour")
        if c.isValid():
            self._set_color(c.name())

    def _sync_color(self):
        lt = self.profile.lighting
        uses = lt.mode in USES_COLOR
        self.color_head.setVisible(uses)
        for s in self.swatches:
            s.setVisible(uses)
            s.setChecked(s.color.lower() == lt.color.lower())
        self.color_edit.setVisible(uses)
        self.pick_btn.setVisible(uses)
        for w in getattr(self, "_effect_rows", []):
            w.setVisible(lt.mode not in ("unchanged", "off"))
        self.color_edit.setText(lt.color.upper())
        self.mouse.set_lighting(lt.mode if lt.mode != "unchanged" else "rainbow", lt.color)

    # ------------------------------------------------------------ scroll
    def _scroll_changed(self, *_):
        if self._loading:
            return
        self.profile.scroll_lines = self.lines.value()
        self.profile.invert_scroll = self.invert.isChecked()
        self.changed()

    # ------------------------------------------------------------ settings
    def _load_settings(self):
        self._loading = True
        s = self.cfg.settings
        for b in self.trigger_vals:
            self._show_trigger(b)
        self.sw_osd.setChecked(s.show_osd)
        self.sw_min.setChecked(s.start_minimized)
        self.sw_autostart.setChecked(self.autostart_get())
        self._loading = False

    def _show_trigger(self, b: str) -> None:
        spec = self.cfg.settings.triggers.get(b, "")
        self.trigger_vals[b].setText(describe_trigger(spec))
        msg = keyparse.trigger_conflict(spec) if spec and not spec.startswith("none") else ""
        dupes = [o for o, v in self.cfg.settings.triggers.items()
                 if o != b and v == spec and not spec.startswith("none")]
        if dupes:
            msg = f"Same signal as button {', '.join(dupes)}. Detect one of them again."
        self.trigger_warn[b].setText(msg)
        self.trigger_warn[b].setVisible(bool(msg))

    def _detect(self, b: str) -> None:
        if self._detecting:            # second click cancels
            self._stop_detect()
            return
        self._detecting = b
        self._detect_hit = False
        self.detect_btns[b].setText("Cancel")
        self.trigger_vals[b].setText("Press it now…")
        self.trigger_warn[b].hide()
        self.engine.learn_cb = lambda spec, b=b: self.learned.emit(b, spec)
        QTimer.singleShot(10000, lambda: self._detect_timeout(b))

    def _detect_timeout(self, b: str) -> None:
        if self._detecting != b:
            return
        self._stop_detect()
        self.trigger_warn[b].setText("Nothing detected. If this button acts as a left click, set it "
                                     "to a key (e.g. F15) in the official app, then try again.")
        self.trigger_warn[b].show()

    def _stop_detect(self) -> None:
        b, self._detecting = self._detecting, ""
        self.engine.learn_cb = None
        if b:
            self.detect_btns[b].setText("Detect")
            self._show_trigger(b)

    def _learned(self, b: str, spec: str) -> None:
        if self._detecting != b:
            return
        moved = [o for o, v in self.cfg.settings.triggers.items() if o != b and v == spec]
        for o in moved:                       # one signal can only belong to one button
            self.cfg.settings.triggers[o] = "none:"
        self.cfg.settings.triggers[b] = spec
        self._detect_hit = True
        self._stop_detect()
        for o in moved:
            if o in self.trigger_vals:
                self._show_trigger(o)
        if moved:
            self.flash_status(f"That signal was on button {', '.join(moved)}. It's now on button {b} only.")
        self.changed()

    def _settings_changed(self, *_):
        if self._loading:
            return
        self.cfg.settings.show_osd = self.sw_osd.isChecked()
        self.cfg.settings.start_minimized = self.sw_min.isChecked()
        self.changed()

    def _remap_toggled(self, on: bool):
        if self._loading:
            return
        self.cfg.settings.remap_enabled = on
        self.changed()
        self.refresh_status()

    # ------------------------------------------------------------ import / export
    def _import_xmbc(self):
        path, _ = QFileDialog.getOpenFileName(self, "X-Mouse Button Control settings", "",
                                              "X-Mouse settings (XMBCSettings.xml *.xml)")
        if not path:
            return
        try:
            report = self.import_xmbc(path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, f"Couldn't read that file.\n\n{e}")
            return
        existing = {(p.match_type, p.match.lower()) for p in self.cfg.profiles}
        added = 0
        for p in report.profiles:
            if p.is_default:
                d = self.cfg.default_profile
                for i, layer in enumerate(p.layers):
                    while len(d.layers) <= i:
                        d.layers.append(Layer())
                    for b, a in layer.buttons.items():
                        d.layers[i].buttons.setdefault(b, a)
                continue
            if (p.match_type, p.match.lower()) not in existing:
                self.cfg.profiles.append(p)
                added += 1
        self.changed()
        self.refresh_profiles()
        self._profile_selected(self.plist.currentRow())
        msg = f"Imported {added} profile{'s' if added != 1 else ''} from X-Mouse."
        if report.skipped:
            msg += "\n\nNot converted:\n• " + "\n• ".join(report.skipped)
        QMessageBox.information(self, APP_NAME, msg)

    def _export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export profiles", "better-gm320-profiles.json",
                                              "JSON (*.json)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.cfg.to_dict(), f, indent=2)
            self.flash_status("Profiles exported.")

    def _import(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import profiles", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                other = Config.from_dict(json.load(f))
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, f"Couldn't read that file.\n\n{e}")
            return
        self.cfg.profiles += [p for p in other.profiles if not p.is_default]
        self.changed()
        self.refresh_profiles()

    # ------------------------------------------------------------ status
    def refresh_device(self) -> None:
        if self.device.connected:
            self.dev_label.setObjectName("ok")
            self.dev_label.setText("●  GM320 connected")
            self.light_notice.hide()
        else:
            self.dev_label.setObjectName("warn")
            self.dev_label.setText("●  GM320 not found")
            self.light_notice.setText("The mouse isn't detected, so lighting can't be sent right "
                                      "now. Button remapping still works.")
            self.light_notice.show()
        self.dev_label.style().unpolish(self.dev_label)
        self.dev_label.style().polish(self.dev_label)
        self.refresh_status()

    def refresh_status(self) -> None:
        self._loading = True
        self.remap_sw.setChecked(self.cfg.settings.remap_enabled)
        self._loading = False
        p, layer = self.engine.profile, self.engine.layer
        lname = (p.layers[layer].name or f"Layer {layer + 1}") if len(p.layers) > 1 else ""
        state = "" if self.cfg.settings.remap_enabled else "  ·  paused"
        self.now_label.setText(f"Now: {p.name}" + (f"  ·  {lname}" if lname else "") + state)

    def flash_status(self, text: str, undo: Callable | None = None) -> None:
        self.now_label.setText(text)
        self._undo = undo
        self.undo_btn.setVisible(undo is not None)
        if not hasattr(self, "_status_timer"):
            self._status_timer = QTimer(self, singleShot=True, timeout=self._clear_flash)
        self._status_timer.start(6000 if undo else 3000)

    def _clear_flash(self) -> None:
        self._undo = None
        self.undo_btn.hide()
        self.refresh_status()

    def _do_undo(self) -> None:
        if getattr(self, "_undo", None):
            self._undo()
        self._clear_flash()

    def on_profile_activated(self) -> None:
        self.plist.viewport().update()
        self.refresh_status()
