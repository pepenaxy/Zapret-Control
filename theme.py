# -*- coding: utf-8 -*-
"""Оформление: палитра и генератор стилей под тему, акцент, цвет текста и шрифт."""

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
QFrame#sidebar {{
    background-color: rgba(13, 15, 22, 215);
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
    color: {MUTED};
    font-size: {fs(13)}px;
    font-weight: 600;
    icon-size: 18px 18px;
}}
QPushButton#navBtn:hover {{
    background: rgba(255, 255, 255, 16);
    color: {tcol};
}}
QPushButton#navBtn:checked {{
    background: {rgba(accent, 78)};
    border: 1px solid {rgba(accent, 150)};
    color: #FFFFFF;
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
    background-color: rgba(17, 19, 27, {CARD_ALPHA});
    border: 1px solid {white_border(23)};
    border-radius: 14px;
}}
QFrame#card:hover {{
    border: 1px solid {accent_hover};
}}
QFrame#miniCard {{
    background-color: rgba(17, 19, 27, 200);
    border: 1px solid {white_border(23)};
    border-radius: 12px;
}}
QFrame#miniCard:hover {{
    border: 1px solid {rgba(accent, 140)};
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
    background-color: rgba(17, 19, 27, 248);
    border: 1px solid {rgba(accent, 150)};
    border-radius: 16px;
}}
QTextBrowser#releaseNotes {{
    background: rgba(8, 10, 14, 225);
    border: 1px solid {rgba(accent, 60)};
    border-radius: 10px;
    color: {tcol};
    font-size: {fs(13)}px;
    padding: 8px;
    selection-background-color: {rgba(accent, 90)};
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
"""
