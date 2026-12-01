"""The GM320, drawn from geometry traced off the product render, with leader-line
labels for every button (the clarity of the official app's layout, quieter).

Click a button or its label to select it. Physical presses light it up.
The RGB strips preview the profile's lighting.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QConicalGradient, QFont, QFontMetrics, QPainter, QPainterPath,
                           QPen, QPolygonF)
from PySide6.QtWidgets import QWidget

from . import theme as t

SHAPE = json.loads(Path(__file__).with_name("mouse_shape.json").read_text())
BUTTON_IDS = ["1", "2", "3", "4", "5", "6", "7", "8"]
LEFT_COL = ["1", "6", "7", "8"]
RIGHT_COL = ["3", "2", "4", "5"]
NAMES = {"1": "Left click", "2": "Right click", "3": "Wheel click", "4": "Top front",
         "5": "Top rear", "6": "Side front", "7": "Side forward", "8": "Side back"}
LABEL_W, LABEL_H, GAP_Y = 172, 48, 12
LABEL_GAP = 44  # mouse edge -> label
RAINBOW_LEDS = ("#ff3b30", "#ff9500", "#ffd60a", "#34c759", "#32d2ff", "#5856ff", "#d63bff", "#ff2d78")


def _poly(points) -> QPainterPath:
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
    path.closeSubpath()
    return path


def hexagon(c: QPointF, r: float) -> QPolygonF:
    return QPolygonF([QPointF(c.x() + r * math.cos(math.radians(60 * i + 30)),
                              c.y() + r * math.sin(math.radians(60 * i + 30))) for i in range(6)])


def chamfer_rect(r: QRectF, c: float) -> QPainterPath:
    """Rectangle with two opposite corners cut (top-left and bottom-right)."""
    p = QPainterPath(QPointF(r.left() + c, r.top()))
    p.lineTo(r.right(), r.top())
    p.lineTo(r.right(), r.bottom() - c)
    p.lineTo(r.right() - c, r.bottom())
    p.lineTo(r.left(), r.bottom())
    p.lineTo(r.left(), r.top() + c)
    p.closeSubpath()
    return p


class MouseView(QWidget):
    buttonClicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(620, 460)
        self.setFocusPolicy(Qt.StrongFocus)
        self.body = _poly(SHAPE["body"])
        self.thumb = _poly(SHAPE["thumb"])
        self.regions = {b: _poly(SHAPE[b]) for b in BUTTON_IDS}
        self.strips = [_poly(s) for s in SHAPE["strips"]]
        self.anchors = {b: QPointF(*SHAPE["anchors"][b]) for b in BUTTON_IDS}
        self.mw, self.mh = SHAPE["size"]
        self.summaries: dict[str, tuple[str, bool]] = {b: ("Default", False) for b in BUTTON_IDS}
        self.selected = ""
        self.hovered = ""
        self.pressed: set[str] = set()
        self.flash: dict[str, int] = {}
        self.light_mode = "rainbow"
        self.light_color = QColor(t.ACCENT)
        self._label_rects: dict[str, QRectF] = {}
        self._timer = QTimer(self, interval=33, timeout=self._tick)
        self.f_title = t.font(t.FONT_BODY, 10.5, QFont.DemiBold)
        self.f_sub = t.font(t.FONT_BODY, 8.5, QFont.Medium)
        self.f_num = t.font(t.FONT_DISPLAY, 10, QFont.Bold)

    # ---------- public ----------
    def set_summaries(self, summaries: dict[str, tuple[str, bool]]) -> None:
        self.summaries = summaries
        self.update()

    def set_selected(self, b: str) -> None:
        self.selected = b
        self.update()

    def set_pressed(self, b: str, down: bool) -> None:
        if b not in self.regions:
            return
        if down:
            self.pressed.add(b)
        else:
            self.pressed.discard(b)
            self.flash[b] = 10
            self._timer.start()
        self.update()

    def set_lighting(self, mode: str, color: str) -> None:
        self.light_mode = mode
        self.light_color = QColor(color)
        self.update()

    # ---------- geometry ----------
    def _xf(self) -> tuple[float, float, float]:
        avail_h = self.height() - 24
        avail_w = self.width() - 2 * (LABEL_W + LABEL_GAP + 8)
        s = max(0.2, min(avail_h / self.mh, avail_w / self.mw))
        ox = (self.width() - self.mw * s) / 2
        oy = (self.height() - self.mh * s) / 2
        return s, ox, oy

    def _map(self, p: QPointF) -> QPointF:
        s, ox, oy = self._xf()
        return QPointF(ox + p.x() * s, oy + p.y() * s)

    def _logical(self, p: QPointF) -> QPointF:
        s, ox, oy = self._xf()
        return QPointF((p.x() - ox) / s, (p.y() - oy) / s)

    def _layout_labels(self) -> None:
        s, ox, oy = self._xf()
        mouse_l, mouse_r = ox, ox + self.mw * s
        rects = {}
        for col, ids in (("L", LEFT_COL), ("R", RIGHT_COL)):
            placed = []
            y_prev = -1e9
            for b in sorted(ids, key=lambda b: self.anchors[b].y()):
                want = self._map(self.anchors[b]).y() - LABEL_H / 2
                y = max(want, y_prev + LABEL_H + GAP_Y, 8)
                placed.append([b, y])
                y_prev = y
            over = (placed[-1][1] + LABEL_H) - (self.height() - 8)
            if over > 0:
                for item in placed:
                    item[1] -= over
            x = mouse_l - LABEL_GAP - LABEL_W if col == "L" else mouse_r + LABEL_GAP
            for b, y in placed:
                rects[b] = QRectF(x, y, LABEL_W, LABEL_H)
        self._label_rects = rects

    def button_at(self, pos) -> str:
        for b, r in self._label_rects.items():
            if r.contains(pos):
                return b
        p = self._logical(pos)
        for b in ("3", "4", "5", "6", "7", "8", "1", "2"):
            if self.regions[b].contains(p):
                return b
        return ""

    # ---------- events ----------
    def resizeEvent(self, e):
        self._layout_labels()
        super().resizeEvent(e)

    def mouseMoveEvent(self, e):
        b = self.button_at(e.position())
        self.setCursor(Qt.PointingHandCursor if b else Qt.ArrowCursor)
        if b != self.hovered:
            self.hovered = b
            self.update()

    def leaveEvent(self, e):
        self.hovered = ""
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            b = self.button_at(e.position())
            if b:
                self.buttonClicked.emit(b)

    def keyPressEvent(self, e):
        order = LEFT_COL + RIGHT_COL
        if e.key() in (Qt.Key_Down, Qt.Key_Right, Qt.Key_Up, Qt.Key_Left):
            i = order.index(self.selected) if self.selected in order else -1
            i = (i + (1 if e.key() in (Qt.Key_Down, Qt.Key_Right) else -1)) % len(order)
            self.buttonClicked.emit(order[i])
        else:
            super().keyPressEvent(e)

    def _tick(self):
        self.flash = {k: v - 1 for k, v in self.flash.items() if v > 1}
        if not self.flash:
            self._timer.stop()
        self.update()

    # ---------- painting ----------
    def _led_brush(self):
        if self.light_mode == "off":
            return QColor(t.LINE_STRONG)
        if self.light_mode in ("static", "breathing"):
            return self.light_color
        g = QConicalGradient(QPointF(self.mw / 2, self.mh * 0.62), 90)
        for i, c in enumerate(RAINBOW_LEDS + RAINBOW_LEDS[:1]):
            g.setColorAt(i / len(RAINBOW_LEDS), QColor(c))
        return g

    def paintEvent(self, _):
        if not self._label_rects:
            self._layout_labels()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s, ox, oy = self._xf()

        # ---- mouse, in traced coordinates ----
        p.save()
        p.translate(ox, oy)
        p.scale(s, s)
        hair = 1.0 / s
        p.setPen(QPen(QColor(t.MOUSE_EDGE), 1.2 * hair))
        p.setBrush(QColor(t.MOUSE_BODY))
        p.drawPath(self.body)
        p.setBrush(QColor(t.MOUSE_SHELL))
        p.drawPath(self.thumb)

        led = self._led_brush()
        lit = self.light_mode != "off"
        for strip in self.strips:
            if lit:   # faint bloom so the strip reads as light, not paint
                p.setOpacity(0.12)
                p.strokePath(strip, QPen(led, 7 * hair, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.setOpacity(1)
            p.fillPath(strip, led)

        for b in BUTTON_IDS:
            path = self.regions[b]
            main = b in ("1", "2")
            # Main buttons are part of the shell: never outlined (no seam line).
            # Hover lightens them, selection tints them.
            base = QColor(t.MOUSE_BODY if main else "#09090b")
            edge, width = QColor(t.MOUSE_EDGE), 1.2
            if b == self.hovered:
                base, edge = (QColor(t.SURFACE_3) if main else base), QColor(t.TEXT_3)
            if b == self.selected:
                base, edge, width = QColor(t.ACCENT_TINT), QColor(t.ACCENT), 1.8
            if main:
                edge = None
            p.setPen(QPen(edge, width * hair) if edge is not None else Qt.NoPen)
            p.setBrush(base)
            p.drawPath(path)
            glow = 1.0 if b in self.pressed else self.flash.get(b, 0) / 10
            if glow:
                c = QColor(t.ACCENT)
                c.setAlphaF(0.55 * glow)
                p.fillPath(path, c)
            if b == "3":   # wheel: lit tyre + ribs
                if not lit:
                    ring = QColor(t.LINE_STRONG)
                elif self.light_mode in ("static", "breathing"):
                    ring = QColor(self.light_color)
                else:
                    ring = QColor(RAINBOW_LEDS[0])
                p.setPen(QPen(ring, 3 * hair))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
                p.setPen(QPen(QColor(t.MOUSE_EDGE), 1.4 * hair))
                for rib in SHAPE["wheel_ribs"]:
                    p.drawLine(QPointF(*rib[0]), QPointF(*rib[1]))
        p.restore()

        # ---- leader lines + labels, in pixels ----
        mouse_l, mouse_r = ox, ox + self.mw * s
        fm = QFontMetrics(self.f_title)
        snap = lambda v: math.floor(v) + 0.5          # crisp 1px lines on the pixel grid
        p.setRenderHint(QPainter.Antialiasing, True)
        for b, r in self._label_rects.items():
            active = b == self.selected
            hot = b == self.hovered or b in self.pressed or b in self.flash
            a = self._map(self.anchors[b])
            left = r.center().x() < a.x()
            ax, ay = snap(a.x()), snap(a.y())
            cy = snap(r.center().y())
            # Slide the start point within its button so the line can run dead straight.
            if abs(cy - ay) > 0.5 and self.regions[b].contains(self._logical(QPointF(ax, cy))):
                ay = cy
            edge_x = snap(r.right()) if left else snap(r.left())
            elbow_x = snap(mouse_l - 14) if left else snap(mouse_r + 14)
            # Route: straight out of the button, one 45-degree turn if the label
            # sits higher or lower, then straight into the label.
            dy = abs(cy - ay)
            turn_x = elbow_x + dy if left else elbow_x - dy
            if (left and turn_x > ax) or (not left and turn_x < ax):
                turn_x = ax
            col = QColor(t.ACCENT if active else (t.TEXT_3 if hot else t.LINE_STRONG))
            path = QPainterPath(QPointF(ax, ay))
            if dy >= 1:
                path.lineTo(turn_x, ay)
                path.lineTo(elbow_x, cy)
            path.lineTo(edge_x, cy)
            p.setPen(QPen(col, 1, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(QPointF(ax, ay), 2.5, 2.5)

            rr = QRectF(round(r.left()) + 0.5, round(r.top()) + 0.5, round(r.width()), round(r.height()))
            shape = chamfer_rect(rr, t.CHAMFER)
            if active:
                p.fillPath(shape, QColor(t.ACCENT_TINT))
                p.strokePath(shape, QPen(QColor(t.ACCENT_LINE), 1))
            elif hot:
                p.fillPath(shape, QColor(t.SURFACE_2))

            badge_c = QPointF(rr.right() - 22, cy) if left else QPointF(rr.left() + 22, cy)
            if active:
                p.setBrush(QColor(t.ACCENT))
                p.setPen(Qt.NoPen)
            else:
                p.setBrush(QColor(t.BG))
                p.setPen(QPen(QColor(t.ACCENT if b in self.pressed else t.TEXT_3), 1.3))
            p.drawPolygon(hexagon(badge_c, 12.5))
            p.setFont(self.f_num)
            p.setPen(QColor(t.BG if active else (t.ACCENT if b in self.pressed else t.TEXT)))
            p.drawText(QRectF(badge_c.x() - 12, badge_c.y() - 12, 24, 24), Qt.AlignCenter, b)

            summary, bound = self.summaries.get(b, ("Default", False))
            text_w = rr.width() - 50
            if left:
                tx, align = rr.right() - 42 - text_w, Qt.AlignRight
            else:
                tx, align = rr.left() + 42, Qt.AlignLeft
            p.setFont(self.f_title)
            p.setPen(QColor(t.TEXT if bound else t.TEXT_2))
            p.drawText(QRectF(tx, cy - 19, text_w, 20), align | Qt.AlignVCenter,
                       fm.elidedText(summary, Qt.ElideRight, int(text_w)))
            p.setFont(self.f_sub)
            p.setPen(QColor(t.TEXT_3))
            p.drawText(QRectF(tx, cy + 1, text_w, 16), align | Qt.AlignVCenter, NAMES[b])
