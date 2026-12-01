ACCENT = "#1fc8ff"
ACCENT_DIM = "#0e6f8f"
PRESSED = "#ffb020"
BG = "#0d1117"
PANEL = "#141a22"
PANEL_2 = "#1b2330"
BORDER = "#263243"
TEXT = "#e6edf3"
MUTED = "#8b98a8"

QSS = f"""
* {{ font-family: "Segoe UI", "Inter", sans-serif; font-size: 10pt; color: {TEXT}; }}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget#sidebar, QWidget#panel {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 10px; }}
QLabel#h1 {{ font-size: 15pt; font-weight: 700; letter-spacing: 2px; }}
QLabel#h2 {{ font-size: 9pt; font-weight: 700; color: {MUTED}; letter-spacing: 1.5px; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#banner {{ background: #2a2210; border: 1px solid #5c4a17; color: #f3d48a;
                 border-radius: 6px; padding: 8px; }}
QLabel#chip {{ background: {PANEL_2}; border: 1px solid {BORDER}; border-radius: 11px; padding: 3px 10px; }}
QLabel#chipOn {{ background: #0f3a2a; border: 1px solid #1f7a52; color: #7ee2b0; border-radius: 11px; padding: 3px 10px; }}
QLabel#chipOff {{ background: #3a1414; border: 1px solid #7a2a2a; color: #f19a9a; border-radius: 11px; padding: 3px 10px; }}
QPushButton {{ background: {PANEL_2}; border: 1px solid {BORDER}; border-radius: 6px; padding: 6px 12px; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton:pressed {{ background: {ACCENT_DIM}; }}
QPushButton#primary {{ background: {ACCENT_DIM}; border-color: {ACCENT}; font-weight: 600; }}
QPushButton:checked {{ background: {ACCENT_DIM}; border-color: {ACCENT}; }}
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit {{ background: {BG}; border: 1px solid {BORDER};
    border-radius: 6px; padding: 5px 8px; selection-background-color: {ACCENT_DIM}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: {PANEL}; border: 1px solid {BORDER}; selection-background-color: {ACCENT_DIM}; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ padding: 8px 6px; border-radius: 6px; margin: 1px 0; }}
QListWidget::item:selected {{ background: {ACCENT_DIM}; }}
QListWidget::item:hover:!selected {{ background: {PANEL_2}; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; padding: 8px 18px; margin-right: 4px; color: {MUTED};
    border-bottom: 2px solid transparent; font-weight: 600; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {ACCENT}; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {BORDER}; border-radius: 4px; background: {BG}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QSlider::groove:horizontal {{ height: 4px; background: {BORDER}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; margin: -6px 0; border-radius: 7px; background: {ACCENT}; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 4px; min-height: 20px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QToolTip {{ background: {PANEL_2}; border: 1px solid {BORDER}; color: {TEXT}; padding: 4px; }}

ButtonCard {{ background: {PANEL_2}; border: 1px solid {BORDER}; border-radius: 8px; }}
ButtonCard[selected="true"] {{ border: 1px solid {ACCENT}; background: #12303d; }}
ButtonCard[pressed="true"] {{ border: 1px solid {PRESSED}; }}
ButtonCard[hover="true"] {{ border: 1px solid {ACCENT_DIM}; }}
"""
