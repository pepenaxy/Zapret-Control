# -*- coding: utf-8 -*-
"""Оформление: палитра и генератор стилей под тему, акцент, цвет текста и шрифт."""

from PySide6.QtGui import QColor

BG = "#0B0D12"
CARD = "#11131B"
CARD_ALPHA = 220
BORDER = "#1E2230"
TEXT = "#E8EAF0"
TEXT_STRONG = "#F2F4F8"
MUTED = "#8A90A0"
GREEN = "#10B981"
BLUE = "#3B82F6"
DANGER = "#F87171"
CORAL = "#F87171"
STATE_ON = "#10B981"
STATE_OFF = "#F87171"

DEFAULT_ACCENT = "#EC4899"
DEFAULT_ACCENT2 = "#8B5CF6"


def hex_to_rgb(value: str) -> tuple:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def rgba(hex_color: str, alpha: int) -> str:
    r, g, b = hex_to_rgb(hex_color)
    return f"rgba({r}, {g}, {b}, {alpha})"


def white_border(alpha: int = 23) -> str:
    """Тонкая чёткая рамка карточек (0.09 * 255 ≈ 23)."""
    return f"rgba(255, 255, 255, {alpha})"


def build_qss(accent: str = DEFAULT_ACCENT, accent2: str = DEFAULT_ACCENT2,
              text_color: str = TEXT, font_family: str = "Segoe UI", font_scale: float = 1.0) -> str:
    """Собрать общий QSS: акцент, основной цвет текста, семейство и масштаб шрифта."""
    tcol = text_color or TEXT
    family = font_family or "Segoe UI"

    def fs(px: int) -> int:
        return max(8, int(round(px * font_scale)))

    card_border = white_border(23)
    card_border_soft = white_border(23)
    accent_hover = rgba(accent, 160)
    return f"""
* {{
    font-family: "{family}";
    color: {tcol};
    outline: none;
}}
QPushButton, QAbstractButton, QComboBox, QLineEdit, QSpinBox, QCheckBox {{
    outline: none;
}}
QPushButton:focus, QAbstractButton:focus, QComboBox:focus, QCheckBox:focus {{
    outline: none;
}}
QFrame#root {{
    background: transparent;
    border: none;
}}
QStackedWidget#pages {{
    background: transparent;
    border: none;
}}
QWidget#page {{
    background: transparent;
    border: none;
}}
QScrollArea#pageScroll {{
    background: transparent;
    border: none;
}}
QScrollArea#pageScroll > QWidget > QWidget {{
    background: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {rgba(accent, 95)};
    border-radius: 4px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: {rgba(accent, 160)};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
    border: none;
    background: transparent;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {rgba(accent, 95)};
    border-radius: 4px;
    min-width: 24px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
    border: none;
    background: transparent;
}}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
}}
QFrame#sidebar {{
    background-color: rgba(13, 15, 22, 255);
    border: none;
    border-right: 1px solid {rgba(accent, 70)};
    border-top-left-radius: 18px;
    border-bottom-left-radius: 18px;
}}
QLabel#sideTitle {{
    font-size: {fs(15)}px;
    font-weight: 700;
    color: #FFFFFF;
    background: transparent;
}}
QLabel#sideVersion {{
    font-size: {fs(11)}px;
    font-weight: 600;
    color: {MUTED};
    background: transparent;
}}
QPushButton#navBtn {{
    text-align: left;
    padding: 10px 12px;
    border: 1px solid transparent;
    border-radius: 10px;
    background: transparent;
    color: #C5CBD8;
    font-size: {fs(13)}px;
    font-weight: 700;
    icon-size: 20px 20px;
}}
QPushButton#navBtn:hover {{
    background: rgba(255, 255, 255, 18);
    color: #FFFFFF;
}}
QPushButton#navBtn:checked {{
    background: {rgba(accent, 78)};
    border: 1px solid {rgba(accent, 150)};
    color: #FFFFFF;
}}
QPushButton#navBtn[navKey="home"]:hover {{
    background: rgba(0, 245, 212, 26);
    border-color: rgba(0, 210, 255, 110);
}}
QPushButton#navBtn[navKey="home"]:checked {{
    background: rgba(0, 245, 212, 42);
    border: 1px solid rgba(0, 245, 212, 205);
    color: #EFFFFC;
}}
QPushButton#navBtn[navKey="presets"]:hover {{
    background: rgba(168, 85, 247, 26);
    border-color: rgba(245, 158, 11, 105);
}}
QPushButton#navBtn[navKey="presets"]:checked {{
    background: rgba(168, 85, 247, 44);
    border: 1px solid rgba(192, 132, 252, 205);
    color: #FBF3FF;
}}
QPushButton#navBtn[navKey="visual"]:hover {{
    background: rgba(236, 72, 153, 26);
    border-color: rgba(244, 63, 94, 105);
}}
QPushButton#navBtn[navKey="visual"]:checked {{
    background: rgba(236, 72, 153, 44);
    border: 1px solid rgba(244, 114, 182, 205);
    color: #FFF1F8;
}}
QPushButton#navBtn[navKey="telegram"]:hover {{
    background: rgba(41, 182, 246, 26);
    border-color: rgba(56, 189, 248, 110);
}}
QPushButton#navBtn[navKey="telegram"]:checked {{
    background: rgba(41, 182, 246, 44);
    border: 1px solid rgba(56, 189, 248, 205);
    color: #F0FAFF;
}}
QPushButton#navBtn[navKey="hotkeys"]:hover {{
    background: rgba(251, 146, 60, 26);
    border-color: rgba(250, 204, 21, 110);
}}
QPushButton#navBtn[navKey="hotkeys"]:checked {{
    background: rgba(251, 146, 60, 44);
    border: 1px solid rgba(251, 146, 60, 205);
    color: #FFF8EC;
}}
QPushButton#navBtn[collapsed="true"] {{
    padding: 10px 0px;
}}
QPushButton#sidebarToggle {{
    border: 1px solid transparent;
    background: rgba(255, 255, 255, 12);
    border-radius: 8px;
    color: {MUTED};
    font-size: {fs(15)}px;
    font-weight: 700;
    padding: 0px;
}}
QPushButton#sidebarToggle:hover {{
    background: {rgba(accent, 60)};
    border-color: {rgba(accent, 150)};
    color: #FFFFFF;
}}
QLabel#sidebarSign {{
    font-size: {fs(12)}px;
    font-style: italic;
    font-weight: 600;
    letter-spacing: 1.2px;
    color: {rgba(accent, 200)};
    background: transparent;
    padding-left: 2px;
}}
QFrame#card {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(24, 28, 44, 255), stop:0.55 rgba(15, 18, 29, 255), stop:1 rgba(11, 14, 23, 255));
    border: 1px solid {rgba(accent, 74)};
    border-radius: 16px;
}}
QFrame#card:hover {{
    border: 1px solid {rgba(accent, 195)};
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(30, 36, 56, 255), stop:0.55 rgba(19, 23, 37, 255), stop:1 rgba(14, 18, 29, 255));
}}
QFrame#miniCard {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(22, 26, 40, 255), stop:1 rgba(12, 15, 24, 255));
    border: 1px solid {rgba(accent, 58)};
    border-radius: 14px;
}}
QFrame#miniCard:hover {{
    border: 1px solid {rgba(accent, 180)};
    background-color: rgba(24, 29, 46, 255);
}}
QFrame#domainRow {{
    background-color: rgba(18, 22, 36, 255);
    border: 1px solid {rgba(accent, 74)};
    border-radius: 12px;
}}
QFrame#domainRow:hover {{
    background-color: rgba(26, 32, 50, 255);
    border: 1px solid {rgba(accent, 170)};
}}
QFrame#hudBar {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(18, 22, 36, 255), stop:0.5 rgba(24, 28, 46, 255), stop:1 rgba(14, 18, 30, 255));
    border: 1px solid {rgba(accent, 82)};
    border-radius: 16px;
}}
QFrame#hudBar:hover {{
    border: 1px solid {rgba(accent, 150)};
}}
QFrame#telemetryBar {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(16, 20, 32, 255), stop:0.5 rgba(22, 27, 44, 255), stop:1 rgba(13, 17, 28, 255));
    border: 1px solid {rgba(accent, 70)};
    border-radius: 16px;
}}
QFrame#pingBar {{
    background-color: rgba(9, 12, 20, 255);
    border: 1px solid {white_border(28)};
    border-radius: 12px;
}}
QFrame#ccTabBar {{
    background-color: rgba(13, 16, 26, 205);
    border: 1px solid {rgba(accent, 65)};
    border-radius: 13px;
}}
QPushButton#ccTab {{
    border: 1px solid transparent;
    background: transparent;
    color: {MUTED};
    border-radius: 10px;
    padding: 8px 14px;
    font-size: {fs(12)}px;
    font-weight: 700;
}}
QPushButton#ccTab:hover {{
    background: rgba(255, 255, 255, 16);
    color: {tcol};
}}
QPushButton#ccTab:checked {{
    background: {rgba(accent, 70)};
    border: 1px solid {rgba(accent, 185)};
    color: #FFFFFF;
}}
QLabel#hudBadge {{
    font-size: {fs(10)}px;
    font-weight: 700;
    color: #EAF7FF;
    background: {rgba(accent, 32)};
    border: 1px solid {rgba(accent, 58)};
    border-radius: 14px;
    padding: 0px 9px;
}}
QLabel#hudStatus {{
    font-size: {fs(10)}px;
    font-weight: 600;
    color: {MUTED};
    background: rgba(255, 255, 255, 10);
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 14px;
    padding: 0px 6px;
}}
QLabel#hudStatus[state="on"] {{
    color: #A7F3D0;
    border: 1px solid rgba(16, 185, 129, 70);
    background: rgba(16, 185, 129, 28);
}}
QLabel#hudStatus[state="off"] {{
    color: #FECACA;
    border: 1px solid rgba(248, 113, 113, 64);
    background: rgba(248, 113, 113, 24);
}}
QLabel#hudToast {{
    font-size: {fs(10)}px;
    font-weight: 600;
    color: #EAF7FF;
    background: rgba(10, 14, 24, 238);
    border: 1px solid {rgba(accent, 150)};
    border-radius: 12px;
    padding: 0px 12px;
}}
QLabel#hudToast[state="error"] {{
    color: #FEE2E2;
    border: 1px solid rgba(248, 113, 113, 170);
    background: rgba(38, 12, 16, 240);
}}
QLabel#toggleState {{
    font-size: {fs(11)}px;
    font-weight: 800;
    letter-spacing: 0.6px;
    border-radius: 8px;
    padding: 3px 7px;
    min-width: 30px;
}}
QLabel#toggleState[state="on"] {{
    color: #052E22;
    background: {STATE_ON};
    border: 1px solid #6EE7B7;
}}
QLabel#toggleState[state="off"] {{
    color: #2B0509;
    background: {STATE_OFF};
    border: 1px solid #FCA5A5;
}}
QPushButton#hudGuard {{
    background: rgba(255, 255, 255, 12);
    border: 1px solid rgba(255, 255, 255, 28);
    border-radius: 14px;
    color: {MUTED};
    font-size: 8px;
    font-weight: 700;
    padding: 0px 4px;
}}
QPushButton#hudGuard:hover {{
    background: rgba(255, 255, 255, 25);
    border-color: rgba(255, 255, 255, 68);
    color: {tcol};
}}
QPushButton#hudGuard[state="on"] {{
    background: rgba(16, 185, 129, 42);
    border: 1px solid rgba(0, 230, 118, 150);
    color: #A7F3D0;
}}
QPushButton#hudGuard[state="on"]:hover {{
    background: rgba(16, 185, 129, 72);
    border-color: #00E676;
    color: #D1FAE5;
}}
QPushButton#hudGear {{
    border: 1px solid {rgba(accent, 130)};
    background: {rgba(accent, 34)};
    border-radius: 11px;
    color: #FFFFFF;
    font-size: {fs(16)}px;
    font-weight: 700;
    padding: 0px;
}}
QPushButton#hudGear:hover {{
    background: {rgba(accent, 78)};
    border-color: {rgba(accent, 230)};
}}
QPushButton#compactBtn {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(30, 36, 54, 205), stop:1 rgba(17, 21, 34, 190));
    border: 1px solid {rgba(accent, 110)};
    border-radius: 11px;
    padding: 8px 14px;
    font-size: {fs(12)}px;
    font-weight: 700;
    color: {tcol};
}}
QPushButton#compactBtn:hover {{
    border-color: {rgba(accent, 225)};
    background: rgba(36, 43, 64, 220);
}}
QPushButton#compactBtn:disabled {{
    color: #5A6070;
    border-color: #232833;
}}
QPushButton#deleteBtn {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(30, 36, 54, 205), stop:1 rgba(17, 21, 34, 190));
    border: 1px solid {rgba(accent, 110)};
    border-radius: 11px;
    padding: 2px 12px;
    font-size: {fs(12)}px;
    font-weight: 700;
    color: {tcol};
}}
QPushButton#deleteBtn:hover {{
    border-color: {rgba(accent, 225)};
    background: rgba(36, 43, 64, 220);
}}
QPushButton#deleteBtn:disabled {{
    color: #5A6070;
    border-color: #232833;
}}
QPushButton#compactAccent {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {rgba(accent, 75)}, stop:1 {rgba(accent, 32)});
    border: 1px solid {rgba(accent, 190)};
    border-radius: 11px;
    padding: 8px 14px;
    font-size: {fs(12)}px;
    font-weight: 700;
    color: #FFFFFF;
}}
QPushButton#compactAccent:hover {{
    background: {rgba(accent, 110)};
    border-color: {rgba(accent, 245)};
}}
QLabel#pingName {{
    font-size: {fs(10)}px;
    font-weight: 600;
    color: {MUTED};
    background: transparent;
}}
QLabel#pingValue {{
    font-size: {fs(12)}px;
    font-weight: 800;
    background: transparent;
}}
QLabel#pingValue[state="ok"] {{ color: #34D399; }}
QLabel#pingValue[state="warn"] {{ color: #FBBF24; }}
QLabel#pingValue[state="bad"] {{ color: #F87171; }}
QLabel#pingValue[state="idle"] {{ color: {MUTED}; }}
QLabel#strategyOriginal {{
    font-size: {fs(10)}px;
    color: {MUTED};
    background: transparent;
}}
QLabel#telegramDot {{
    font-size: {fs(12)}px;
    background: transparent;
}}
QLabel#appTitle {{
    font-size: {fs(14)}px;
    font-weight: 600;
    color: {tcol};
    background: transparent;
}}
QLabel#versionChip {{
    font-size: {fs(11)}px;
    font-weight: 600;
    color: {MUTED};
    background: rgba(24, 27, 34, 170);
    border: 1px solid {card_border_soft};
    border-radius: 9px;
    padding: 2px 8px;
}}
QPushButton#titleBtn {{
    border: none;
    background: transparent;
    border-radius: 8px;
    color: {MUTED};
    font-size: {fs(14)}px;
    font-weight: 600;
    padding: 0px;
}}
QPushButton#titleBtn:hover {{
    background: rgba(255, 255, 255, 22);
    color: {tcol};
}}
QPushButton#closeBtn {{
    border: none;
    background: transparent;
    border-radius: 8px;
    color: {MUTED};
    font-size: {fs(13)}px;
    font-weight: 600;
    padding: 0px;
}}
QPushButton#closeBtn:hover {{
    background: #E5484D;
    color: #FFFFFF;
}}
QPushButton#gearBtn, QPushButton#diagBtn {{
    border: none;
    background: transparent;
    border-radius: 8px;
    color: {MUTED};
    font-size: {fs(16)}px;
    padding: 0px;
}}
QPushButton#gearBtn:hover, QPushButton#diagBtn:hover {{
    background: {rgba(accent, 55)};
    color: {tcol};
}}
QPushButton#updateChip {{
    background: {rgba(accent, 40)};
    border: 1px solid {rgba(accent, 150)};
    border-radius: 11px;
    color: #FFFFFF;
    font-size: {fs(11)}px;
    font-weight: 600;
    padding: 3px 10px;
}}
QPushButton#updateChip:hover {{
    background: {rgba(accent, 80)};
}}
QLabel#statusText {{
    font-size: {fs(18)}px;
    font-weight: 600;
    color: {tcol};
    background: transparent;
}}
QLabel#subText {{
    font-size: {fs(12)}px;
    color: {MUTED};
    background: transparent;
}}
QLabel#message {{
    font-size: {fs(11)}px;
    color: {MUTED};
    background: transparent;
}}
QLabel#rowTitle {{
    font-size: {fs(13)}px;
    font-weight: 600;
    color: {tcol};
    background: transparent;
}}
QLabel#cardTitle {{
    font-size: {fs(11)}px;
    font-weight: 600;
    color: {MUTED};
    background: transparent;
}}
QLabel#sectionTitle {{
    font-size: {fs(12)}px;
    font-weight: 700;
    color: {tcol};
    letter-spacing: 0.3px;
    background: transparent;
}}
QLabel#hintText {{
    font-size: {fs(11)}px;
    color: {MUTED};
    background: transparent;
}}
QLabel#serviceName {{
    font-size: {fs(11)}px;
    font-weight: 600;
    color: {MUTED};
    background: transparent;
}}
QLabel#serviceValue {{
    font-size: {fs(20)}px;
    font-weight: 700;
    color: {tcol};
    background: transparent;
}}
QLabel#serviceStatus {{
    font-size: {fs(11)}px;
    font-weight: 600;
    background: transparent;
}}
QLabel#authorSign {{
    font-size: {fs(12)}px;
    font-style: italic;
    font-weight: 600;
    letter-spacing: 1.2px;
    color: {rgba(accent, 170)};
    background: transparent;
    padding-left: 2px;
}}
QPushButton#secondary {{
    background: rgba(29, 33, 43, 175);
    border: 1px solid {rgba(accent, 75)};
    border-radius: 12px;
    padding: 11px;
    font-size: {fs(13)}px;
    font-weight: 600;
    color: {tcol};
}}
QPushButton#secondary:hover {{
    background: rgba(36, 42, 54, 200);
    border-color: {rgba(accent, 170)};
}}
QPushButton#secondary:pressed {{
    background: #171B24;
}}
QPushButton#secondary:disabled {{
    color: #5A6070;
    border-color: #232833;
}}
QPushButton#accent {{
    background: {rgba(accent, 34)};
    border: 1px solid {rgba(accent, 150)};
    border-radius: 12px;
    padding: 11px;
    font-size: {fs(13)}px;
    font-weight: 600;
    color: #FFFFFF;
}}
QPushButton#accent:hover {{
    background: {rgba(accent, 58)};
    border-color: {rgba(accent, 220)};
}}
QPushButton#accent:pressed {{
    background: {rgba(accent, 24)};
}}
QPushButton#accent:disabled {{
    color: #6A7080;
    border-color: #2A3040;
}}
QPushButton#tagBtn, QPushButton#chipBtn {{
    background: {rgba(accent, 30)};
    border: 1px solid {rgba(accent, 110)};
    border-radius: 9px;
    padding: 4px 10px;
    font-size: {fs(11)}px;
    font-weight: 600;
    color: {tcol};
}}
QPushButton#tagBtn:hover, QPushButton#chipBtn:hover {{
    background: {rgba(accent, 62)};
    border-color: {rgba(accent, 200)};
}}
QPushButton#chipBtn[customActive="true"] {{
    border-color: #FFFFFF;
    background: {rgba(accent, 70)};
}}
QPushButton#linkBtn {{
    border: none;
    background: transparent;
    color: {accent};
    font-size: {fs(11)}px;
    font-weight: 600;
    padding: 2px 0px;
}}
QPushButton#linkBtn:hover {{
    color: #FFFFFF;
}}
QPushButton#iconBtn {{
    border: 1px solid {rgba(accent, 110)};
    background: {rgba(accent, 30)};
    border-radius: 8px;
    color: {tcol};
    font-size: {fs(13)}px;
    font-weight: 600;
    padding: 0px;
}}
QPushButton#iconBtn:hover {{
    background: {rgba(accent, 62)};
    border-color: {rgba(accent, 200)};
}}
QComboBox#profileCombo, QComboBox#fontCombo, QComboBox#powerStyleCombo {{
    background: rgba(15, 17, 24, 205);
    border: 1px solid {card_border_soft};
    border-radius: 10px;
    padding: 9px 12px;
    font-size: {fs(13)}px;
    color: {tcol};
}}
QComboBox#profileCombo:hover, QComboBox#fontCombo:hover, QComboBox#powerStyleCombo:hover {{
    border-color: {rgba(accent, 150)};
}}
QComboBox#profileCombo:disabled, QComboBox#fontCombo:disabled, QComboBox#powerStyleCombo:disabled {{
    color: #5A6070;
}}
QComboBox#profileCombo::drop-down, QComboBox#fontCombo::drop-down, QComboBox#powerStyleCombo::drop-down {{
    border: none;
    width: 26px;
}}
QLineEdit#field {{
    background: rgba(15, 17, 24, 205);
    border: 1px solid {card_border_soft};
    border-radius: 10px;
    padding: 9px 12px;
    font-size: {fs(13)}px;
    color: {tcol};
    selection-background-color: {rgba(accent, 90)};
}}
QLineEdit#field:hover {{
    border-color: rgba(255, 255, 255, 46);
}}
QLineEdit#field:focus {{
    border-color: {rgba(accent, 160)};
}}
QLineEdit#field:disabled {{
      color: #5A6070;
  }}
  QSpinBox#portSpin {{
      background: rgba(15, 17, 24, 205);
      border: 1px solid {card_border_soft};
      border-radius: 10px;
      padding: 6px 8px;
      font-size: {fs(13)}px;
      color: {tcol};
      selection-background-color: {rgba(accent, 90)};
  }}
  QSpinBox#portSpin:hover {{
      border-color: rgba(255, 255, 255, 46);
  }}
  QSpinBox#portSpin:focus {{
      border-color: {rgba(accent, 160)};
  }}
  QSpinBox#portSpin:disabled {{
      color: #5A6070;
  }}
QComboBox QAbstractItemView {{
    background: {CARD};
    border: 1px solid {BORDER};
    selection-background-color: {rgba(accent, 70)};
    selection-color: #FFFFFF;
    outline: 0;
    padding: 4px;
}}
QPlainTextEdit#editor {{
    background: rgba(14, 16, 22, 215);
    border: 1px solid {card_border_soft};
    border-radius: 10px;
    color: {tcol};
    font-family: Consolas, "Cascadia Mono", monospace;
    font-size: {fs(12)}px;
    padding: 8px;
    selection-background-color: {rgba(accent, 90)};
}}
QPlainTextEdit#editor:focus {{
    border-color: {rgba(accent, 150)};
}}
QPlainTextEdit#logView {{
    background: rgba(8, 10, 14, 238);
    border: 1px solid {rgba(accent, 60)};
    border-radius: 10px;
    color: #CFD6E4;
    font-family: Consolas, "Cascadia Mono", monospace;
    font-size: {fs(12)}px;
    padding: 8px;
    selection-background-color: {rgba(accent, 90)};
}}
QDialog#updateDialog {{
    background: transparent;
}}
QFrame#updateCard {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(26, 30, 48, 246), stop:0.52 rgba(16, 19, 32, 242), stop:1 rgba(10, 13, 23, 244));
    border: 1px solid {rgba(accent, 190)};
    border-radius: 20px;
}}
QFrame#updateIconBadge {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {rgba(accent, 72)}, stop:1 {rgba(accent2, 38)});
    border: 1px solid {rgba(accent, 185)};
    border-radius: 18px;
}}
QLabel#updateTitle {{
    font-size: {fs(18)}px;
    font-weight: 800;
    color: #FFFFFF;
    background: transparent;
}}
QLabel#updateVersion {{
    font-size: {fs(12)}px;
    font-weight: 800;
    color: #FFFFFF;
    background: {rgba(accent, 46)};
    border: 1px solid {rgba(accent, 190)};
    border-radius: 12px;
    padding: 4px 12px;
}}
QLabel#updateSectionLabel {{
    font-size: {fs(10)}px;
    font-weight: 800;
    color: {accent};
    letter-spacing: 1.2px;
    background: transparent;
}}
QTextBrowser#releaseNotes {{
    background: rgba(8, 11, 18, 205);
    border: 1px solid {rgba(accent, 78)};
    border-radius: 14px;
    color: {tcol};
    font-size: {fs(12)}px;
    padding: 10px 12px;
    selection-background-color: {rgba(accent, 90)};
}}
QPushButton#updateInstall {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {accent}, stop:1 {accent2});
    border: 1px solid rgba(255, 255, 255, 90);
    border-radius: 12px;
    padding: 0px 22px;
    color: #FFFFFF;
    font-size: {fs(13)}px;
    font-weight: 800;
}}
QPushButton#updateInstall:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {QColor(accent).lighter(112).name()}, stop:1 {QColor(accent2).lighter(112).name()});
    border-color: rgba(255, 255, 255, 160);
}}
QPushButton#updateInstall:pressed {{
    background: {accent};
}}
QPushButton#updateInstall:disabled {{
    background: rgba(55, 62, 82, 160);
    border-color: rgba(255, 255, 255, 35);
    color: #8A90A0;
}}
QPushButton#updateLater {{
    background: rgba(255, 255, 255, 12);
    border: 1px solid rgba(255, 255, 255, 34);
    border-radius: 12px;
    padding: 0px 22px;
    color: {tcol};
    font-size: {fs(13)}px;
    font-weight: 700;
}}
QPushButton#updateLater:hover {{
    background: {rgba(accent, 42)};
    border-color: {rgba(accent, 180)};
}}
QPushButton#updateLater:disabled {{
    color: #5A6070;
    border-color: rgba(255, 255, 255, 18);
}}
QLabel#updateStatus {{
    color: {MUTED};
    font-size: {fs(11)}px;
    font-weight: 600;
    background: transparent;
}}
QLabel#presetDomains {{
    font-family: Consolas, "Cascadia Mono", monospace;
    font-size: {fs(11)}px;
    color: {MUTED};
    background: transparent;
}}
QPushButton#segBtn {{
    border: none;
    background: transparent;
    color: {MUTED};
    border-radius: 8px;
    padding: 6px 10px;
    font-size: {fs(12)}px;
    font-weight: 600;
}}
QPushButton#segBtn:hover {{
    background: rgba(255, 255, 255, 14);
    color: {tcol};
}}
QPushButton#segBtn:checked {{
    background: {accent};
    color: #FFFFFF;
    font-weight: 700;
}}
QPushButton#segBtn:checked:hover {{
    background: {accent};
    color: #FFFFFF;
}}
QPushButton#segBtn[stateRole="on"]:checked {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34D399, stop:1 #059669);
    color: #04231A;
    border: 1px solid #6EE7B7;
    font-weight: 800;
}}
QPushButton#segBtn[stateRole="on"]:checked:hover {{
    background: #34D399;
    color: #04231A;
}}
QPushButton#segBtn[stateRole="off"]:checked {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FB7185, stop:1 #E11D48);
    color: #2A0509;
    border: 1px solid #FCA5A5;
    font-weight: 800;
}}
QPushButton#segBtn[stateRole="off"]:checked:hover {{
    background: #FB7185;
    color: #2A0509;
}}
QPushButton#segBtn:disabled {{
    color: #5A6070;
}}
QPushButton#segBtn:checked:disabled {{
    background: {rgba(accent, 90)};
    color: #DDE1EA;
}}
QFrame#seg {{
    background: #141720;
    border: 1px solid {white_border(23)};
    border-radius: 11px;
}}
QScrollArea#settingsScroll {{
    background: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {rgba(accent, 90)};
    border-radius: 4px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: {rgba(accent, 150)};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QMenu {{
    background-color: #14161D;
    border: 1px solid {rgba(accent, 110)};
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{
    padding: 7px 22px 7px 12px;
    border-radius: 6px;
    color: {tcol};
    background: transparent;
}}
QMenu::item:selected {{
    background: {rgba(accent, 70)};
    color: #FFFFFF;
}}
QMenu::separator {{
    height: 1px;
    background: {BORDER};
    margin: 5px 8px;
}}
QCheckBox {{
    color: {tcol};
    font-size: {fs(12)}px;
    spacing: 8px;
    background: transparent;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid {rgba(accent, 130)};
    background: rgba(15, 17, 24, 205);
}}
QCheckBox::indicator:hover {{
    border-color: {rgba(accent, 210)};
}}
QCheckBox::indicator:checked {{
    background: {accent};
    border: 1px solid {accent};
}}
QCheckBox:disabled {{
    color: #5A6070;
}}
QProgressBar {{
    background: #141720;
    border: 1px solid {white_border(23)};
    border-radius: 5px;
    color: transparent;
}}
QProgressBar::chunk {{
    background: {accent};
    border-radius: 4px;
}}
QPushButton#diskBtn {{
    background: rgba(15, 17, 24, 205);
    border: 1px solid {white_border(23)};
    border-radius: 8px;
    padding: 5px 10px;
    font-size: {fs(12)}px;
    font-weight: 600;
    color: {tcol};
}}
QPushButton#diskBtn:hover {{
    border-color: {rgba(accent, 150)};
}}
QPushButton#diskBtn:checked {{
    background: {accent};
    border-color: {accent};
    color: #FFFFFF;
}}
QPushButton#diskBtn:disabled {{
    color: #5A6070;
}}
QToolTip {{
    background-color: {CARD};
    color: {tcol};
    border: 1px solid {rgba(accent, 130)};
    padding: 4px 6px;
}}
QMessageBox {{
    background-color: {CARD};
}}
QMessageBox QLabel {{
    color: {tcol};
    font-size: {fs(13)}px;
}}
QMessageBox QPushButton {{
    background: #232A38;
    border: 1px solid {rgba(accent, 110)};
    border-radius: 8px;
    padding: 6px 18px;
    color: {tcol};
    min-width: 70px;
}}
QMessageBox QPushButton:hover {{
    background: {rgba(accent, 55)};
}}
QMessageBox QPushButton:default {{
    background: {rgba(accent, 55)};
    border-color: {accent};
}}

QDialog#controlCenter {{
    background: transparent;
}}
QFrame#ccRoot {{
    background-color: transparent;
    border: none;
}}
QLabel#ccTitle {{
    font-size: {fs(15)}px;
    font-weight: 800;
    color: #FFFFFF;
    letter-spacing: 0.4px;
    background: transparent;
}}
QLabel#ccSubTitle {{
    font-size: {fs(11)}px;
    color: {MUTED};
    background: transparent;
}}
QLineEdit#quickSiteInput {{
    background: rgba(10, 13, 21, 205);
    border: 1px solid {rgba(accent, 100)};
    border-radius: 10px;
    padding: 9px 12px;
    font-size: {fs(13)}px;
    color: {tcol};
    selection-background-color: {rgba(accent, 90)};
}}
QLineEdit#quickSiteInput:focus {{
    border-color: {rgba(accent, 220)};
}}
QKeySequenceEdit#hotkeyField {{
    background: transparent;
    border: none;
    padding: 0px;
    margin: 0px;
}}
QKeySequenceEdit#hotkeyField QLineEdit {{
    background: rgba(15, 20, 32, 217);
    border: 1px solid rgba(255, 255, 255, 56);
    border-radius: 10px;
    padding: 4px 12px;
    font-size: {fs(12)}px;
    font-weight: 700;
    color: {tcol};
    selection-background-color: {rgba(accent, 90)};
}}
QKeySequenceEdit#hotkeyField QLineEdit:hover {{
    border: 1px solid rgba(0, 230, 118, 140);
    background: rgba(18, 26, 38, 228);
}}
QKeySequenceEdit#hotkeyField QLineEdit:focus {{
    border: 1.5px solid #00E676;
    background: rgba(12, 28, 26, 235);
}}
QKeySequenceEdit#hotkeyField:focus {{
    background: transparent;
}}
QLabel#quickSiteResult {{
    font-size: {fs(11)}px;
    font-weight: 600;
    color: {MUTED};
    background: transparent;
}}

QPushButton#hudTgBtn {{
    background: {rgba(accent, 38)};
    border: 1px solid {rgba(accent, 120)};
    border-radius: 14px;
    padding: 0px;
    font-size: {fs(9)}px;
    font-weight: 800;
    color: #EAF7FF;
}}
QPushButton#hudTgBtn:hover {{
    background: {rgba(accent, 78)};
    border-color: {rgba(accent, 220)};
}}
QPushButton#hudTgBtn[state="on"] {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34D399, stop:1 #059669);
    border: 1px solid #6EE7B7;
    color: #04231A;
}}
QPushButton#hudTgBtn[state="on"]:hover {{
    background: #34D399;
    border-color: #A7F3D0;
    color: #04231A;
}}
QProgressBar#autotestBar {{
    background: rgba(8, 11, 18, 225);
    border: 1px solid {rgba(accent, 150)};
    border-radius: 9px;
    color: #FFFFFF;
    font-size: {fs(10)}px;
    font-weight: 800;
    text-align: center;
}}
QProgressBar#autotestBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {accent}, stop:0.55 {accent2}, stop:1 #34D399);
    border-radius: 8px;
}}
"""
