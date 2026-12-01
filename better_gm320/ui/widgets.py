"""Small custom widgets that QSS can't express."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame

from . import theme as t
from .mouse_view import hexagon


class Switch(QAbstractButton):
    """A compact on/off toggle. Keyboard: Space toggles (inherited)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)

    def sizeHint(self) -> QSize:
        return QSize(34, 18)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(1, 1, 32, 16)
        on = self.isChecked()
        enabled = self.isEnabled()
        track = QColor(t.ACCENT if on else t.SURFACE_3)
        if not enabled:
            track = QColor(t.SURFACE_2)
        p.setPen(QPen(QColor(t.ACCENT if self.hasFocus() else (t.ACCENT if on else t.LINE_STRONG)), 1))
        p.setBrush(track)
        p.drawRoundedRect(r, 8, 8)
        knob = QColor(t.BG if on else (t.TEXT_2 if enabled else t.TEXT_3))
        if self.underMouse() and enabled and not on:
            knob = QColor(t.TEXT)
        p.setPen(Qt.NoPen)
        p.setBrush(knob)
        p.drawEllipse(QPointF(25 if on else 9, 9), 5.5, 5.5)


class HexBadge(QFrame):
    """The numbered hexagon used for button numbers outside the canvas."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.text = text
        self.setFixedSize(30, 30)

    def set_text(self, text: str) -> None:
        self.text = text
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t.ACCENT))
        p.drawPolygon(hexagon(QPointF(15, 15), 14))
        p.setPen(QColor(t.BG))
        from PySide6.QtGui import QFont
        p.setFont(t.font(t.FONT_DISPLAY, 10 if len(self.text) < 2 else 8, QFont.DemiBold))
        p.drawText(self.rect(), Qt.AlignCenter, self.text)


def hline() -> QFrame:
    f = QFrame()
    f.setFixedHeight(1)
    f.setStyleSheet(f"background: {t.LINE};")
    return f
