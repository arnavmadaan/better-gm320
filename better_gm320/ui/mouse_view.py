"""Top-down illustration of the mouse with numbered, clickable buttons.

Original vector drawing (no vendor artwork). Buttons highlight when hovered,
selected, or physically pressed, and the RGB strips preview the profile's
lighting colour.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import QWidget

from . import theme

W, H = 300.0, 470.0   # logical canvas

# Badge position for each button, plus the button's own shape for hit-testing.
BADGES = {
    "1": QPointF(108, 92), "2": QPointF(192, 92), "3": QPointF(150, 52),
    "4": QPointF(180, 174), "5": QPointF(180, 205),
    "6": QPointF(40, 120), "7": QPointF(28, 202), "8": QPointF(28, 258),
}


def _body() -> QPainterPath:
    p = QPainterPath(QPointF(150, 30))
    p.cubicTo(105, 30, 82, 46, 80, 92)
    p.cubicTo(79, 118, 74, 130, 62, 142)
    p.cubicTo(44, 162, 42, 250, 54, 302)
    p.cubicTo(64, 344, 72, 384, 98, 418)
    p.cubicTo(118, 446, 182, 446, 202, 418)
    p.cubicTo(228, 384, 238, 332, 238, 280)
    p.cubicTo(238, 220, 226, 172, 222, 132)
    p.cubicTo(219, 90, 205, 30, 150, 30)
    return p


def _shapes() -> dict[str, QPainterPath]:
    s: dict[str, QPainterPath] = {}
    left = QPainterPath(QPointF(147, 34))
    left.cubicTo(110, 34, 86, 48, 84, 92)
    left.lineTo(84, 148)
    left.cubicTo(110, 156, 135, 158, 147, 158)
    left.closeSubpath()
    s["1"] = left
    right = QPainterPath(QPointF(153, 34))
    right.cubicTo(190, 34, 214, 48, 217, 92)
    right.lineTo(219, 148)
    right.cubicTo(190, 156, 165, 158, 153, 158)
    right.closeSubpath()
    s["2"] = right
    for key, rect, r in (("3", QRectF(140, 66, 20, 50), 9), ("4", QRectF(141, 164, 18, 20), 5),
                         ("5", QRectF(141, 194, 18, 22), 5), ("6", QRectF(56, 128, 14, 34), 6),
                         ("7", QRectF(44, 186, 13, 46), 6), ("8", QRectF(46, 240, 13, 46), 6)):
        path = QPainterPath()
        path.addRoundedRect(rect, r, r)
        s[key] = path
    return s


class MouseView(QWidget):
    buttonClicked = Signal(str)
    buttonHovered = Signal(str)   # "" when nothing hovered

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(260, 400)
        self._body = _body()
        self._shapes = _shapes()
        self.selected = ""
        self.hovered = ""
        self.pressed: set[str] = set()
        self.flash: dict[str, int] = {}
        self.light_color: QColor | None = None   # None = rainbow
        self.light_off = False
        self._timer = QTimer(self, interval=40, timeout=self._tick)

    # ---- public API ----
    def set_selected(self, b: str) -> None:
        self.selected = b
        self.update()

    def set_hovered(self, b: str) -> None:
        if b != self.hovered:
            self.hovered = b
            self.update()

    def set_pressed(self, b: str, down: bool) -> None:
        if down:
            self.pressed.add(b)
        else:
            self.pressed.discard(b)
            self.flash[b] = 8     # short afterglow
            self._timer.start()
        self.update()

    def set_lighting(self, mode: str, color: str) -> None:
        self.light_off = mode == "off"
        self.light_color = QColor(color) if mode in ("static", "breathing") else None
        self.update()

    # ---- geometry ----
    def _xf(self):
        s = min(self.width() / W, self.height() / H)
        ox = (self.width() - W * s) / 2
        oy = (self.height() - H * s) / 2
        return s, ox, oy

    def _to_logical(self, pos) -> QPointF:
        s, ox, oy = self._xf()
        return QPointF((pos.x() - ox) / s, (pos.y() - oy) / s)

    def button_at(self, pos) -> str:
        p = self._to_logical(pos)
        for b, c in BADGES.items():
            if (p - c).manhattanLength() < 20:
                return b
        # small buttons first so they win over the big main buttons
        for b in ("3", "4", "5", "6", "7", "8", "1", "2"):
            if self._shapes[b].contains(p):
                return b
        return ""

    # ---- events ----
    def mouseMoveEvent(self, e):
        b = self.button_at(e.position())
        self.setCursor(Qt.PointingHandCursor if b else Qt.ArrowCursor)
        if b != self.hovered:
            self.hovered = b
            self.buttonHovered.emit(b)
            self.update()

    def leaveEvent(self, e):
        if self.hovered:
            self.hovered = ""
            self.buttonHovered.emit("")
            self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            b = self.button_at(e.position())
            if b:
                self.buttonClicked.emit(b)

    def _tick(self):
        self.flash = {k: v - 1 for k, v in self.flash.items() if v > 1}
        if not self.flash:
            self._timer.stop()
        self.update()

    # ---- painting ----
    def _state_color(self, b: str) -> QColor | None:
        if b in self.pressed:
            return QColor(theme.PRESSED)
        if b in self.flash:
            c = QColor(theme.PRESSED)
            c.setAlpha(int(255 * self.flash[b] / 8))
            return c
        if b == self.selected:
            return QColor(theme.ACCENT)
        if b == self.hovered:
            return QColor(theme.ACCENT_DIM)
        return None

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s, ox, oy = self._xf()
        p.translate(ox, oy)
        p.scale(s, s)

        # glow under the mouse
        g = QRadialGradient(QPointF(150, 250), 210)
        g.setColorAt(0, QColor(31, 200, 255, 38))
        g.setColorAt(1, QColor(31, 200, 255, 0))
        p.fillRect(QRectF(0, 0, W, H), g)

        # cable
        p.setPen(QPen(QColor("#2b3646"), 6, Qt.SolidLine, Qt.RoundCap))
        cable = QPainterPath(QPointF(150, 30))
        cable.cubicTo(150, 18, 152, 10, 150, 0)
        p.drawPath(cable)

        # body
        body_grad = QLinearGradient(80, 0, 238, 0)
        body_grad.setColorAt(0, QColor("#1a212b"))
        body_grad.setColorAt(0.5, QColor("#252e3b"))
        body_grad.setColorAt(1, QColor("#161c25"))
        p.setPen(QPen(QColor("#3a4757"), 1.6))
        p.setBrush(body_grad)
        p.drawPath(self._body)

        self._draw_rgb(p)

        # buttons
        for b, path in self._shapes.items():
            c = self._state_color(b)
            if b in ("1", "2"):
                fill = QColor("#1e2632")
                if c is not None:
                    fill = QColor(c)
                    fill.setAlpha(min(fill.alpha(), 70))
                p.setBrush(fill)
                p.setPen(QPen(c if c is not None else QColor("#344255"), 1.4))
            else:
                p.setBrush(QColor(c) if c is not None else QColor("#0f141b"))
                p.setPen(QPen(QColor("#4a5a6e"), 1.2))
            p.drawPath(path)
        # wheel grooves
        p.setPen(QPen(QColor("#53657c"), 1))
        for y in range(72, 112, 6):
            p.drawLine(QPointF(143, y), QPointF(157, y))

        # logo-free palm mark
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 18))
        p.drawEllipse(QPointF(150, 350), 26, 10)

        # badges + leader lines
        f = QFont(self.font())
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        for b, c in BADGES.items():
            col = self._state_color(b)
            r = 13.5 if b in (self.hovered, self.selected) or b in self.pressed else 12
            p.setPen(QPen(col if col is not None else QColor(theme.ACCENT), 2))
            p.setBrush(QColor(col) if col is not None and b != self.hovered else QColor(theme.BG))
            p.drawEllipse(c, r, r)
            p.setPen(QColor(theme.BG) if col is not None and b != self.hovered else QColor(theme.TEXT))
            p.drawText(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), Qt.AlignCenter, b)

    def _draw_rgb(self, p: QPainter) -> None:
        if self.light_off:
            return
        strips = []
        left = QPainterPath(QPointF(66, 150))
        left.cubicTo(52, 175, 52, 250, 62, 300)
        left.cubicTo(70, 340, 80, 380, 102, 410)
        strips.append(left)
        right = QPainterPath(QPointF(226, 150))
        right.cubicTo(232, 200, 232, 250, 231, 280)
        right.cubicTo(230, 330, 222, 380, 198, 410)
        strips.append(right)
        bottom = QPainterPath(QPointF(104, 414))
        bottom.cubicTo(122, 438, 178, 438, 196, 414)
        strips.append(bottom)
        if self.light_color is not None:
            brush = self.light_color
        else:
            grad = QLinearGradient(0, 150, 0, 440)
            for i, col in enumerate(("#ff3b3b", "#ffb020", "#3bff7a", "#1fc8ff", "#8a5bff", "#ff3bd0")):
                grad.setColorAt(i / 5, QColor(col))
            brush = grad
        for path in strips:
            glow = QPen(brush, 9, Qt.SolidLine, Qt.RoundCap)
            p.setOpacity(0.18)
            p.strokePath(path, glow)
            p.setOpacity(1)
            p.strokePath(path, QPen(brush, 3.2, Qt.SolidLine, Qt.RoundCap))
        # wheel glow
        p.setOpacity(0.5)
        p.setPen(Qt.NoPen)
        p.setBrush(self.light_color or QColor("#ff3b3b"))
        p.drawRoundedRect(QRectF(138, 64, 24, 54), 11, 11)
        p.setOpacity(1)
