"""Design tokens and the Qt stylesheet built from them.

Better GM320 · tone: technical, after-dark · AMOLED black canvas
Elevation by lightness (no glow shadows). One signal accent, taken from the
GM320's red scroll wheel. Display: Chakra Petch (angular, used sparingly for
the wordmark, numbers and headings). Interface: IBM Plex Sans. Values and key
strings: JetBrains Mono. Every colour below is a named token; widgets reference
tokens, never raw values.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase

# ---- colour tokens ----
BG = "#000000"          # AMOLED canvas (true black by request: pixels off)
SURFACE_1 = "#0a0a0c"   # rails, inspector
SURFACE_2 = "#121215"   # inputs, hovered rows
SURFACE_3 = "#1a1a1e"   # pressed, selected rows
LINE = "#1e1e23"        # hairlines
LINE_STRONG = "#2e2e35" # control borders, leader lines
TEXT = "#ececf0"        # primary text (not pure white)
TEXT_2 = "#b4b4be"      # secondary
TEXT_3 = "#7c7c87"      # tertiary
TEXT_OFF = "#55555e"    # disabled
ACCENT = "#ff4552"      # signal red, from the scroll wheel
ACCENT_HOVER = "#ff6670"
ACCENT_TINT = "#2a0b0e" # selected backgrounds
ACCENT_LINE = "#6b1c23"
OK = "#41d98a"
WARN = "#ffb547"
MOUSE_BODY = "#0d0d10"
MOUSE_SHELL = "#131317"
MOUSE_EDGE = "#34343c"

# ---- type tokens ----
FONT_DISPLAY = "Chakra Petch"
FONT_BODY = "IBM Plex Sans"
FONT_MONO = "JetBrains Mono"

# ---- spacing (4 pt scale) & shape ----
SPACE_XS, SPACE_SM, SPACE_MD, SPACE_LG, SPACE_XL = 4, 8, 12, 16, 24
RADIUS = 4
CHAMFER = 6  # cut-corner size on display elements

_FONTS = Path(__file__).with_name("fonts")
_CHEVRON = (Path(__file__).with_name("icons") / "chevron.svg").as_posix()


def load_fonts() -> None:
    for f in _FONTS.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))


def font(family: str, size: float, weight: QFont.Weight = QFont.Normal) -> QFont:
    f = QFont(family)
    f.setPointSizeF(size)
    f.setWeight(weight)
    f.setHintingPreference(QFont.PreferNoHinting)
    if family == FONT_DISPLAY:
        f.setLetterSpacing(QFont.PercentageSpacing, 104)
    return f


QSS = f"""
* {{ font-family: "{FONT_BODY}", "Segoe UI", sans-serif; font-size: 10pt; font-weight: 500; color: {TEXT};
     outline: none; }}
QMainWindow, QDialog, QWidget#canvas {{ background: {BG}; }}
QWidget#rail, QWidget#inspector, QWidget#inspectorBody {{ background: {SURFACE_1}; }}
QWidget#rail {{ border-right: 1px solid {LINE}; }}
QWidget#inspector {{ border-left: 1px solid {LINE}; }}
QWidget#statusbar {{ background: {BG}; border-top: 1px solid {LINE}; }}

QLabel#wordmark {{ font-family: "{FONT_DISPLAY}"; font-size: 13pt; font-weight: 600; letter-spacing: 1px; }}
QLabel#h1 {{ font-family: "{FONT_DISPLAY}"; font-size: 17pt; font-weight: 600; }}
QLabel#h2 {{ font-family: "{FONT_DISPLAY}"; font-size: 12pt; font-weight: 600; }}
QLabel#label {{ color: {TEXT_2}; font-size: 9.5pt; font-weight: 600; }}
QLabel#muted {{ color: {TEXT_3}; font-size: 9.5pt; }}
QLabel#mono {{ font-family: "{FONT_MONO}"; font-size: 9.5pt; font-weight: 600; color: {TEXT}; }}
QLabel#value {{ font-family: "{FONT_MONO}"; font-size: 9pt; color: {TEXT}; min-width: 32px; }}
QLabel#ok {{ color: {OK}; font-size: 9pt; }}
QLabel#warn {{ color: {WARN}; font-size: 9pt; }}
QLabel#notice {{ background: {SURFACE_2}; border: 1px solid {LINE_STRONG}; border-radius: {RADIUS}px;
                 color: {TEXT_2}; padding: 8px 10px; font-size: 9pt; }}

QPushButton {{ background: {SURFACE_2}; border: 1px solid {LINE_STRONG}; border-radius: {RADIUS}px;
               padding: 6px 12px; color: {TEXT}; }}
QPushButton:hover {{ background: {SURFACE_3}; border-color: {TEXT_3}; }}
QPushButton:pressed {{ background: {LINE_STRONG}; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: {TEXT_OFF}; border-color: {LINE}; background: {SURFACE_1}; }}
QPushButton:checked {{ border-color: {ACCENT}; color: {ACCENT}; background: {ACCENT_TINT}; }}
QPushButton#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: {BG}; font-weight: 600; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; border-color: {ACCENT_HOVER}; }}
QPushButton#primary:pressed {{ background: {ACCENT_LINE}; color: {TEXT}; }}
QPushButton#ghost {{ background: transparent; border-color: transparent; color: {TEXT_2}; padding: 6px 8px; }}
QPushButton#ghost:hover {{ color: {TEXT}; background: {SURFACE_2}; }}
QPushButton#ghost:focus {{ border-color: {ACCENT}; }}
QPushButton#tab {{ background: transparent; border: none; border-bottom: 2px solid transparent;
                   border-radius: 0; color: {TEXT_2}; padding: 8px 2px; margin-right: 18px;
                   font-family: "{FONT_DISPLAY}"; font-size: 10.5pt; font-weight: 600; }}
QPushButton#tab:hover {{ color: {TEXT}; }}
QPushButton#tab:checked {{ color: {TEXT}; border-bottom-color: {ACCENT}; background: transparent; }}
QPushButton#tab:focus {{ color: {TEXT}; }}
QPushButton#pill {{ background: transparent; border: 1px solid {LINE_STRONG}; border-radius: 11px;
                    padding: 2px 10px; color: {TEXT_2}; font-family: "{FONT_MONO}"; font-size: 9pt; font-weight: 600; }}
QPushButton#pill:hover {{ color: {TEXT}; border-color: {TEXT_3}; }}
QPushButton#pill:checked {{ color: {TEXT}; border-color: {ACCENT}; background: {ACCENT_TINT}; }}
QPushButton::menu-indicator {{ image: none; width: 0; }}

QLineEdit, QComboBox, QSpinBox, QPlainTextEdit {{ background: {SURFACE_2}; border: 1px solid {LINE_STRONG};
    border-radius: {RADIUS}px; padding: 6px 8px; selection-background-color: {ACCENT_LINE}; }}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QPlainTextEdit:hover {{ border-color: {TEXT_3}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border-color: {ACCENT}; }}
QLineEdit:disabled, QComboBox:disabled {{ color: {TEXT_OFF}; background: {SURFACE_1}; border-color: {LINE}; }}
QLineEdit#keys {{ font-family: "{FONT_MONO}"; font-size: 10pt; }}
QLineEdit#title {{ background: transparent; border: 1px solid transparent; padding: 2px 4px;
                   font-family: "{FONT_DISPLAY}"; font-size: 17pt; font-weight: 600; }}
QLineEdit#title:hover {{ border-color: {LINE_STRONG}; }}
QLineEdit#title:focus {{ border-color: {ACCENT}; background: {SURFACE_1}; }}
QLineEdit#match {{ font-family: "{FONT_MONO}"; font-size: 9.5pt; font-weight: 600; color: {TEXT_2};
                   background: transparent; border-color: transparent; padding: 3px 6px; }}
QLineEdit#match:hover {{ border-color: {LINE_STRONG}; }}
QComboBox#bare {{ background: transparent; border-color: transparent; color: {TEXT_2}; padding: 3px 6px; }}
QComboBox#bare:hover {{ border-color: {LINE_STRONG}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url("{_CHEVRON}"); width: 10px; height: 6px; margin-right: 10px; }}
QComboBox QAbstractItemView {{ background: {SURFACE_2}; border: 1px solid {LINE_STRONG};
    selection-background-color: {SURFACE_3}; selection-color: {TEXT}; padding: 4px; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

QListWidget {{ background: transparent; border: none; }}
QListWidget::item {{ border: none; }}

QMenu {{ background: {SURFACE_2}; border: 1px solid {LINE_STRONG}; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: 3px; }}
QMenu::item:selected {{ background: {SURFACE_3}; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 4px 6px; }}
QMenu::right-arrow {{ width: 8px; }}

QSlider::groove:horizontal {{ height: 2px; background: {LINE_STRONG}; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; }}
QSlider::handle:horizontal {{ width: 12px; height: 12px; margin: -5px 0; border-radius: 6px;
    background: {TEXT}; }}
QSlider::handle:horizontal:hover {{ background: {ACCENT_HOVER}; }}
QSlider:disabled {{ }}

QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {LINE_STRONG}; border-radius: 3px; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: {TEXT_3}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
QToolTip {{ background: {SURFACE_2}; border: 1px solid {LINE_STRONG}; color: {TEXT}; padding: 4px 6px; }}
QDialogButtonBox QPushButton {{ min-width: 72px; }}
"""
