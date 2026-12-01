"""Inline editor for one button's action (lives in the inspector panel)."""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMenu, QPlainTextEdit, QPushButton, QSpinBox, QStackedWidget,
                               QVBoxLayout, QWidget)

from .. import keyparse
from ..model import BUTTONS, MEDIA_KEYS, MOUSE_BUTTONS, Action
from . import theme as t
from .widgets import HexBadge

ACTION_ORDER = [
    ("default", "Default (don't change)"),
    ("keys", "Simulated keys"),
    ("text", "Type text"),
    ("media", "Media / volume key"),
    ("mouse", "Act as another mouse button"),
    ("scroll", "Scroll"),
    ("launch", "Open program, file or URL"),
    ("layer_hold", "Hold for layer"),
    ("layer_set", "Switch to layer"),
    ("layer_next", "Next layer"),
    ("disable", "Disable button"),
    ("toggle_remap", "Pause / resume Better GM320"),
]
KEY_MODES = [
    ("press", "As the button is pressed"),
    ("release", "As the button is released"),
    ("during", "While held (press on down, release on up)"),
    ("repeat", "Repeat while held"),
]

# The {…} insert menu, modelled on X-Mouse's.
TAG_MENU = {
    "Modifier keys": ["CTRL", "RCTRL", "ALT", "RALT", "SHIFT", "RSHIFT", "LWIN", "RWIN", "APPS"],
    "Standard keys": ["ENTER", "TAB", "ESC", "SPACE", "BACKSPACE", "DEL", "INS", "HOME", "END",
                      "PGUP", "PGDN", "PRTSCN", "PAUSE", "CAPSLOCK", "NUMLOCK", "SCROLLLOCK",
                      "BREAK", "CTRLBREAK"],
    "Direction keys": ["UP", "DOWN", "LEFT", "RIGHT"],
    "Function keys": [f"F{i}" for i in range(1, 25)],
    "Numeric keypad": [f"NUM{i}" for i in range(10)],
    "Media keys": ["VOL+", "VOL-", "MUTE", "MEDIAPLAY", "MEDIASTOP", "MEDIANEXT", "MEDIAPREV"],
    "Browser keys": ["BROWSERBACK", "BROWSERFORWARD", "BROWSERREFRESH"],
    "Mouse buttons": ["LMB", "RMB", "MMB", "MB4", "MB5", "LMBD", "LMBU"],
    "Timing": ["WAIT:50", "WAIT:100", "WAIT:250", "WAIT:500"],
}
PRETTY = {0xA2: "Ctrl", 0xA3: "Right Ctrl", 0xA0: "Shift", 0xA1: "Right Shift", 0xA4: "Alt",
          0xA5: "Right Alt", 0x5B: "Win", 0x5C: "Right Win"}

QT_NAMES = {
    Qt.Key_Return: "ENTER", Qt.Key_Enter: "ENTER", Qt.Key_Tab: "TAB", Qt.Key_Escape: "ESC",
    Qt.Key_Space: "SPACE", Qt.Key_Backspace: "BACKSPACE", Qt.Key_Delete: "DEL",
    Qt.Key_Insert: "INS", Qt.Key_Home: "HOME", Qt.Key_End: "END", Qt.Key_PageUp: "PGUP",
    Qt.Key_PageDown: "PGDN", Qt.Key_Up: "UP", Qt.Key_Down: "DOWN", Qt.Key_Left: "LEFT",
    Qt.Key_Right: "RIGHT", Qt.Key_Print: "PRTSCN", Qt.Key_CapsLock: "CAPSLOCK",
    Qt.Key_Pause: "PAUSE", Qt.Key_Menu: "APPS",
    Qt.Key_VolumeUp: "VOL+", Qt.Key_VolumeDown: "VOL-", Qt.Key_VolumeMute: "MUTE",
    Qt.Key_MediaPlay: "MEDIAPLAY", Qt.Key_MediaTogglePlayPause: "MEDIAPLAY",
    Qt.Key_MediaNext: "MEDIANEXT", Qt.Key_MediaPrevious: "MEDIAPREV", Qt.Key_MediaStop: "MEDIASTOP",
    **{getattr(Qt, f"Key_F{i}"): f"F{i}" for i in range(1, 25)},
}
MOD_KEYS = {Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta}


def shortcut_to_keys(key: int, mods) -> str | None:
    """Qt key event -> X-Mouse style string, e.g. {CTRL}{SHIFT}r."""
    if key in MOD_KEYS:
        return None
    out = ""
    if mods & Qt.ControlModifier:
        out += "{CTRL}"
    if mods & Qt.AltModifier:
        out += "{ALT}"
    if mods & Qt.ShiftModifier:
        out += "{SHIFT}"
    if mods & Qt.MetaModifier:
        out += "{LWIN}"
    if key in QT_NAMES:
        return out + "{" + QT_NAMES[key] + "}"
    if Qt.Key_A <= key <= Qt.Key_Z:
        return out + chr(key).lower()
    if 32 < key < 127:
        return out + chr(key)
    return None


def humanize(keys: str) -> str:
    """'{CTRL}{SHIFT}r' -> 'Ctrl + Shift + R'. Sequences are joined with '  then  '."""
    steps = keyparse.parse(keys)
    groups: list[str] = []
    held: list[str] = []
    for kind, val in steps:
        if kind == "down":
            name = PRETTY.get(val) or keyparse.describe_vk(val).title()
            if val in PRETTY:
                held.append(name)
            else:
                groups.append(" + ".join(held + [name]))
                held = []
        elif kind == "up" and val in PRETTY and held and PRETTY[val] == held[-1]:
            groups.append(" + ".join(held))
            held = []
        elif kind == "char":
            groups.append(" + ".join(held + [val]))
            held = []
        elif kind == "wait":
            groups.append(f"wait {val} ms")
        elif kind == "mdown":
            groups.append({"left": "Left click", "right": "Right click", "middle": "Middle click",
                           "x1": "Mouse 4", "x2": "Mouse 5"}[val])
    out, prev = [], None
    for g in groups:   # collapse modifier-only duplicates from tap()
        if g != prev:
            out.append(g)
        prev = g
    return "  then  ".join(out) if out else "—"


class KeyRecorder(QPushButton):
    """Click, then press a shortcut: it replaces the field's text."""

    def __init__(self, target: QLineEdit):
        super().__init__("Record")
        self.target = target
        self.setCheckable(True)
        self.setToolTip("Click, then press the shortcut on your keyboard")
        self.toggled.connect(lambda on: self.setText("Press keys…" if on else "Record"))

    def keyPressEvent(self, e):
        if not self.isChecked():
            return super().keyPressEvent(e)
        s = shortcut_to_keys(e.key(), e.modifiers())
        if s is None:
            return
        self.target.setText(s)
        self.target.editingFinished.emit()
        self.setChecked(False)

    def focusOutEvent(self, e):
        self.setChecked(False)
        super().focusOutEvent(e)


def _form() -> tuple[QWidget, QFormLayout]:
    w = QWidget()
    f = QFormLayout(w)
    f.setContentsMargins(0, 0, 0, 0)
    f.setSpacing(t.SPACE_SM)
    f.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    f.setRowWrapPolicy(QFormLayout.WrapAllRows)
    return w, f


def _label(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("label")
    return lab


class ActionEditor(QWidget):
    changed = Signal(object)   # Action

    def __init__(self, parent=None):
        super().__init__(parent)
        self.button = ""
        self.action = Action()
        self._loading = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(t.SPACE_MD)

        head = QHBoxLayout()
        self.badge = HexBadge()
        col = QVBoxLayout()
        col.setSpacing(0)
        self.title = QLabel()
        self.title.setObjectName("h2")
        self.subtitle = QLabel()
        self.subtitle.setObjectName("muted")
        col.addWidget(self.title)
        col.addWidget(self.subtitle)
        head.addWidget(self.badge)
        head.addSpacing(t.SPACE_SM)
        head.addLayout(col, 1)
        self.reset = QPushButton("Reset")
        self.reset.setObjectName("ghost")
        self.reset.setToolTip("Back to the button's normal function")
        self.reset.clicked.connect(lambda: self._set_type("default"))
        head.addWidget(self.reset, 0, Qt.AlignTop)
        lay.addLayout(head)

        lay.addWidget(_label("Action"))
        self.type = QComboBox()
        for k, v in ACTION_ORDER:
            self.type.addItem(v, k)
        self.type.currentIndexChanged.connect(self._type_changed)
        lay.addWidget(self.type)

        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {}
        lay.addWidget(self.stack)

        # --- simulated keys ---
        w, f = _form()
        row = QHBoxLayout()
        self.keys = QLineEdit()
        self.keys.setObjectName("keys")
        self.keys.setPlaceholderText("{CTRL}{SHIFT}r")
        self.keys.textChanged.connect(self._keys_preview)
        self.keys.editingFinished.connect(self._emit)
        tags = QPushButton("{ }")
        tags.setToolTip("Insert a special key")
        tags.setFixedWidth(40)
        tags.setMenu(self._tag_menu())
        row.addWidget(self.keys, 1)
        row.addWidget(tags)
        row.addWidget(KeyRecorder(self.keys))
        f.addRow(_label("Keys"), row)
        self.preview = QLabel("—")
        self.preview.setObjectName("mono")
        self.preview.setWordWrap(True)
        f.addRow(self.preview)
        self.mode = QComboBox()
        for k, v in KEY_MODES:
            self.mode.addItem(v, k)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        f.addRow(_label("Send"), self.mode)
        self.interval = QSpinBox()
        self.interval.setRange(10, 5000)
        self.interval.setSuffix(" ms")
        self.interval.valueChanged.connect(self._emit)
        self.interval_label = _label("Repeat every")
        f.addRow(self.interval_label, self.interval)
        hint = QLabel("Type keys as text, use { } for special keys, or press Record. "
                      "{CTRL}c is Ctrl+C. Plain text is typed as-is.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        f.addRow(hint)
        self._page("keys", w)

        # --- text ---
        w, f = _form()
        self.text = QPlainTextEdit()
        self.text.setFixedHeight(84)
        self.text.textChanged.connect(self._emit)
        f.addRow(_label("Text to type"), self.text)
        self._page("text", w)

        # --- media ---
        w, f = _form()
        self.media = QComboBox()
        for k, v in MEDIA_KEYS.items():
            self.media.addItem(v, k)
        self.media.currentIndexChanged.connect(self._emit)
        f.addRow(_label("Key"), self.media)
        self._page("media", w)

        # --- mouse ---
        w, f = _form()
        self.mouse = QComboBox()
        for k, v in MOUSE_BUTTONS.items():
            self.mouse.addItem(v, k)
        self.mouse.currentIndexChanged.connect(self._emit)
        f.addRow(_label("Acts as"), self.mouse)
        self._page("mouse", w)

        # --- scroll ---
        w, f = _form()
        self.scroll = QSpinBox()
        self.scroll.setRange(-50, 50)
        self.scroll.valueChanged.connect(self._emit)
        f.addRow(_label("Lines (positive scrolls up)"), self.scroll)
        self._page("scroll", w)

        # --- launch ---
        w, f = _form()
        row = QHBoxLayout()
        self.path = QLineEdit()
        self.path.setPlaceholderText("C:\\…\\app.exe, a file, or https://…")
        self.path.editingFinished.connect(self._emit)
        browse = QPushButton("Browse")
        browse.clicked.connect(self._browse)
        row.addWidget(self.path, 1)
        row.addWidget(browse)
        f.addRow(_label("Open"), row)
        self.args = QLineEdit()
        self.args.editingFinished.connect(self._emit)
        f.addRow(_label("Arguments (optional)"), self.args)
        self._page("launch", w)

        # --- layers ---
        w, f = _form()
        self.layer = QComboBox()
        self.layer.currentIndexChanged.connect(self._emit)
        f.addRow(_label("Layer"), self.layer)
        self.layer_note = QLabel()
        self.layer_note.setObjectName("muted")
        self.layer_note.setWordWrap(True)
        f.addRow(self.layer_note)
        self._page("layer", w)

        self.empty = QLabel()
        self.empty.setObjectName("muted")
        self.empty.setWordWrap(True)
        self.stack.addWidget(self.empty)
        lay.addStretch(1)

    # ---------- helpers ----------
    def _page(self, kind: str, w: QWidget) -> None:
        self.pages[kind] = w
        self.stack.addWidget(w)

    def _tag_menu(self) -> QMenu:
        m = QMenu(self)
        for group, tags in TAG_MENU.items():
            sub = m.addMenu(group)
            for tag in tags:
                sub.addAction("{" + tag + "}", lambda tag=tag: self._insert("{" + tag + "}"))
        return m

    def _insert(self, s: str) -> None:
        self.keys.insert(s)
        self.keys.setFocus()
        self._emit()

    def _browse(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Choose a program or file")
        if p:
            self.path.setText(p.replace("/", "\\"))
            self._emit()

    def _keys_preview(self) -> None:
        self.preview.setText("→  " + humanize(self.keys.text()) if self.keys.text().strip() else "→  —")

    def _mode_changed(self) -> None:
        rep = self.mode.currentData() == "repeat"
        self.interval.setVisible(rep)
        self.interval_label.setVisible(rep)
        self._emit()

    def _set_type(self, kind: str) -> None:
        self.type.setCurrentIndex(max(0, self.type.findData(kind)))

    def _type_changed(self) -> None:
        kind = self.type.currentData()
        page = "layer" if kind in ("layer_set", "layer_hold") else kind
        if page in self.pages:
            self.stack.setCurrentWidget(self.pages[page])
        else:
            self.empty.setText({
                "default": "This button does what it normally does.",
                "disable": "Pressing this button does nothing.",
                "layer_next": "Each press moves to the next layer of this profile.",
                "toggle_remap": "Turns all remapping off or on, from the mouse.",
            }.get(kind, ""))
            self.stack.setCurrentWidget(self.empty)
        self.layer_note.setText("Layer stays active only while the button is held."
                                if kind == "layer_hold" else "Stays on that layer until changed.")
        self.reset.setEnabled(kind != "default")
        self._emit()

    # ---------- public ----------
    def set_action(self, button: str, action: Action, layer_names: list[str]) -> None:
        self._loading = True
        self.button = button
        self.action = replace(action)
        self.badge.set_text("" if not button.isdigit() else button)
        self.badge.setVisible(button.isdigit())
        self.title.setText(BUTTONS[button])
        self.subtitle.setText(f"Button {button}" if button.isdigit() else "Scroll wheel")
        self.layer.clear()
        for i, n in enumerate(layer_names):
            self.layer.addItem(n or f"Layer {i + 1}", i)
        a = action
        self.keys.setText(a.keys)
        self.mode.setCurrentIndex(max(0, self.mode.findData(a.mode)))
        self.interval.setValue(a.interval_ms)
        self.text.setPlainText(a.text)
        self.media.setCurrentIndex(max(0, self.media.findData(a.media)))
        self.mouse.setCurrentIndex(max(0, self.mouse.findData(a.mouse)))
        self.scroll.setValue(a.scroll_lines)
        self.path.setText(a.path)
        self.args.setText(a.args)
        self.layer.setCurrentIndex(min(a.layer, max(0, len(layer_names) - 1)))
        self._set_type(a.type)
        self._type_changed()
        self._mode_changed()
        self._keys_preview()
        self._loading = False

    def _emit(self, *_):
        if self._loading:
            return
        a = self.action
        a.type = self.type.currentData()
        a.keys = self.keys.text().strip()
        a.mode = self.mode.currentData()
        a.interval_ms = self.interval.value()
        a.text = self.text.toPlainText()
        a.media = self.media.currentData()
        a.mouse = self.mouse.currentData()
        a.scroll_lines = self.scroll.value()
        a.path = self.path.text().strip()
        a.args = self.args.text().strip()
        a.layer = max(0, self.layer.currentData() or 0)
        self.changed.emit(replace(a))
