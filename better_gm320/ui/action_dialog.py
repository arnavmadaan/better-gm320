"""Dialog for choosing what a button does."""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                               QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from ..model import ACTION_TYPES, BUTTONS, KEY_MODES, MEDIA_KEYS, MOUSE_BUTTONS, Action

QT_NAMES = {
    Qt.Key_Return: "ENTER", Qt.Key_Enter: "ENTER", Qt.Key_Tab: "TAB", Qt.Key_Escape: "ESC",
    Qt.Key_Space: "SPACE", Qt.Key_Backspace: "BACKSPACE", Qt.Key_Delete: "DEL",
    Qt.Key_Insert: "INS", Qt.Key_Home: "HOME", Qt.Key_End: "END", Qt.Key_PageUp: "PGUP",
    Qt.Key_PageDown: "PGDN", Qt.Key_Up: "UP", Qt.Key_Down: "DOWN", Qt.Key_Left: "LEFT",
    Qt.Key_Right: "RIGHT", Qt.Key_Print: "PRTSCN", Qt.Key_CapsLock: "CAPSLOCK",
    Qt.Key_Pause: "PAUSE", Qt.Key_Menu: "APPS",
    Qt.Key_VolumeUp: "VOLUP", Qt.Key_VolumeDown: "VOLDOWN", Qt.Key_VolumeMute: "MUTE",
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
        out += "{WIN}"
    if key in QT_NAMES:
        return out + "{" + QT_NAMES[key] + "}"
    if Qt.Key_A <= key <= Qt.Key_Z:
        return out + chr(key).lower()
    if Qt.Key_0 <= key <= Qt.Key_9:
        return out + chr(key)
    if 32 < key < 127:
        return out + chr(key)
    return None


class KeyRecorder(QPushButton):
    """Click, then press a shortcut. Appends it to a target line edit."""

    def __init__(self, target: QLineEdit, replace_text: bool = True):
        super().__init__("⏺ Record")
        self.target = target
        self.replace_text = replace_text
        self.setCheckable(True)
        self.toggled.connect(lambda on: self.setText("Press a shortcut…" if on else "⏺ Record"))

    def keyPressEvent(self, e):
        if not self.isChecked():
            return super().keyPressEvent(e)
        s = shortcut_to_keys(e.key(), e.modifiers())
        if s is None:
            return
        self.target.setText(s if self.replace_text else self.target.text() + s)
        self.setChecked(False)

    def focusOutEvent(self, e):
        self.setChecked(False)
        super().focusOutEvent(e)


class ActionDialog(QDialog):
    def __init__(self, button: str, action: Action, layer_names: list[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Button {button}" if button.isdigit() else BUTTONS[button])
        self.setMinimumWidth(480)
        self.action = replace(action)

        lay = QVBoxLayout(self)
        title = QLabel(f"<b>{'Button ' + button + ' — ' if button.isdigit() else ''}{BUTTONS[button]}</b>")
        title.setObjectName("h1")
        lay.addWidget(title)

        self.type = QComboBox()
        for k, v in ACTION_TYPES.items():
            self.type.addItem(v, k)
        lay.addWidget(self.type)

        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {}
        lay.addWidget(self.stack)

        # keys
        w = QWidget(); f = QFormLayout(w)
        self.keys = QLineEdit(action.keys)
        self.keys.setPlaceholderText("{CTRL}{SHIFT}r")
        row = QHBoxLayout(); row.addWidget(self.keys, 1); row.addWidget(KeyRecorder(self.keys))
        f.addRow("Keys", row)
        self.mode = QComboBox()
        for k, v in KEY_MODES.items():
            self.mode.addItem(v, k)
        self.mode.setCurrentIndex(max(0, self.mode.findData(action.mode)))
        f.addRow("When", self.mode)
        self.interval = QSpinBox(); self.interval.setRange(10, 5000); self.interval.setSuffix(" ms")
        self.interval.setValue(action.interval_ms)
        f.addRow("Repeat every", self.interval)
        hint = QLabel("Same syntax as X-Mouse: {CTRL} {ALT} {SHIFT} {WIN}, named keys like "
                      "{ENTER} {TAB} {F5} {PRTSCN}, {WAIT:100} to pause, plain text is typed.")
        hint.setWordWrap(True); hint.setObjectName("muted")
        f.addRow(hint)
        self._page("keys", w)

        # text
        w = QWidget(); f = QFormLayout(w)
        self.text = QPlainTextEdit(action.text); self.text.setFixedHeight(80)
        f.addRow("Text", self.text)
        self._page("text", w)

        # media
        w = QWidget(); f = QFormLayout(w)
        self.media = QComboBox()
        for k, v in MEDIA_KEYS.items():
            self.media.addItem(v, k)
        self.media.setCurrentIndex(max(0, self.media.findData(action.media)))
        f.addRow("Key", self.media)
        self._page("media", w)

        # mouse
        w = QWidget(); f = QFormLayout(w)
        self.mouse = QComboBox()
        for k, v in MOUSE_BUTTONS.items():
            self.mouse.addItem(v, k)
        self.mouse.setCurrentIndex(max(0, self.mouse.findData(action.mouse)))
        f.addRow("Acts as", self.mouse)
        self._page("mouse", w)

        # scroll
        w = QWidget(); f = QFormLayout(w)
        self.scroll = QSpinBox(); self.scroll.setRange(-50, 50); self.scroll.setValue(action.scroll_lines)
        f.addRow("Lines (+ up / − down)", self.scroll)
        self._page("scroll", w)

        # launch
        w = QWidget(); f = QFormLayout(w)
        self.path = QLineEdit(action.path); self.path.setPlaceholderText("C:\\path\\app.exe, a file, or https://…")
        browse = QPushButton("Browse…"); browse.clicked.connect(self._browse)
        row = QHBoxLayout(); row.addWidget(self.path, 1); row.addWidget(browse)
        f.addRow("Open", row)
        self.args = QLineEdit(action.args)
        f.addRow("Arguments", self.args)
        self._page("launch", w)

        # layers
        for kind in ("layer_set", "layer_hold"):
            w = QWidget(); f = QFormLayout(w)
            combo = QComboBox()
            for i, n in enumerate(layer_names):
                combo.addItem(n or f"Layer {i + 1}", i)
            combo.setCurrentIndex(min(action.layer, len(layer_names) - 1))
            f.addRow("Layer", combo)
            setattr(self, f"{kind}_combo", combo)
            self._page(kind, w)

        self.empty = QWidget()
        self.stack.addWidget(self.empty)

        self.type.currentIndexChanged.connect(self._sync)
        self.mode.currentIndexChanged.connect(self._sync)
        self.type.setCurrentIndex(max(0, self.type.findData(action.type)))
        self._sync()

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setObjectName("primary")
        bb.accepted.connect(self._accept)
        bb.rejected.connect(self.reject)
        lay.addStretch(1)
        lay.addWidget(bb)

    def _page(self, kind: str, w: QWidget) -> None:
        self.pages[kind] = w
        self.stack.addWidget(w)

    def _sync(self) -> None:
        t = self.type.currentData()
        self.stack.setCurrentWidget(self.pages.get(t, self.empty))
        self.interval.setEnabled(self.mode.currentData() == "repeat")
        self.adjustSize()

    def _browse(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Choose program or file")
        if p:
            self.path.setText(p.replace("/", "\\"))

    def _accept(self) -> None:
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
        if a.type in ("layer_set", "layer_hold"):
            a.layer = getattr(self, f"{a.type}_combo").currentData()
        self.accept()
