# -*- coding: utf-8 -*-
"""Темы, акцент, шрифт и цвет текста, переливающийся неоновый фон и настройки (config.json)."""

import json
import math
import os
import random
import re

from PySide6.QtCore import QPointF, QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame

import config
import hotkeys as hotkeys_mod
import theme as theme_mod

# Базовый фон окна — глубокий графитово-чёрный
WINDOW_BG = "#0B0D12"

# --------------------------------------------------------------------------- #
#  Пресеты тем (фон)
# --------------------------------------------------------------------------- #
# spheres: (color, x, y, radius, amp_x, amp_y, speed_x, speed_y, phase, alpha)
# Радиусы и непрозрачность подобраны так, чтобы сферы давали мягкие локальные
# блики в глубине тёмного фона, а не заливали окно сплошным цветом.
THEMES = {
    "pink_neon": {
        "title": "Розовый Неон",
        "accent": "#EC4899",
        "accent2": "#8B5CF6",
        "glow": "#EC4899",
        "bg_top": "#120C18",
        "bg_bottom": WINDOW_BG,
        "spheres": [
            ("#EC4899", 0.18, 0.24, 0.44, 0.20, 0.18, 0.36, 0.28, 0.0, 106),
            ("#F43F5E", 0.84, 0.72, 0.40, 0.18, 0.20, -0.31, 0.25, 1.9, 92),
            ("#8B5CF6", 0.52, 0.50, 0.50, 0.22, 0.18, 0.23, -0.25, 3.2, 88),
        ],
    },
    "cyber_synthwave": {
        "title": "Cyber Synthwave",
        "accent": "#06B6D4",
        "accent2": "#EC4899",
        "glow": "#06B6D4",
        "bg_top": "#0C0E16",
        "bg_bottom": WINDOW_BG,
        "spheres": [
            ("#EC4899", 0.16, 0.24, 0.42, 0.20, 0.18, 0.35, 0.27, 0.4, 98),
            ("#06B6D4", 0.86, 0.72, 0.42, 0.18, 0.21, -0.30, 0.29, 2.3, 100),
            ("#7C3AED", 0.50, 0.50, 0.46, 0.21, 0.18, 0.22, -0.24, 4.0, 68),
        ],
    },
    "electric_purple": {
        "title": "Электрический Фиолет",
        "accent": "#8B5CF6",
        "accent2": "#6366F1",
        "glow": "#8B5CF6",
        "bg_top": "#100C1B",
        "bg_bottom": WINDOW_BG,
        "spheres": [
            ("#8B5CF6", 0.20, 0.28, 0.46, 0.19, 0.19, 0.31, 0.25, 0.0, 102),
            ("#6366F1", 0.82, 0.72, 0.42, 0.20, 0.18, -0.27, 0.27, 2.1, 96),
            ("#A855F7", 0.58, 0.18, 0.36, 0.19, 0.15, 0.24, 0.22, 3.6, 64),
        ],
    },
    "emerald_matrix": {
        "title": "Изумрудная Матрица",
        "accent": "#10B981",
        "accent2": "#059669",
        "glow": "#10B981",
        "bg_top": "#0A1210",
        "bg_bottom": WINDOW_BG,
        "spheres": [
            ("#10B981", 0.22, 0.28, 0.43, 0.19, 0.18, 0.29, 0.24, 0.0, 86),
            ("#059669", 0.82, 0.74, 0.40, 0.20, 0.18, -0.26, 0.26, 2.4, 82),
            ("#34D399", 0.55, 0.50, 0.35, 0.20, 0.16, 0.21, -0.22, 4.1, 54),
        ],
    },
    "cyberpunk_neon": {
        "title": "Киберпанк Неон",
        "accent": "#06B6D4",
        "accent2": "#EC4899",
        "glow": "#22D3EE",
        "bg_top": "#0A1022",
        "bg_bottom": WINDOW_BG,
        "spheres": [
            ("#06B6D4", 0.16, 0.22, 0.44, 0.20, 0.18, 0.34, 0.27, 0.0, 112),
            ("#EC4899", 0.86, 0.74, 0.42, 0.18, 0.20, -0.30, 0.26, 1.8, 104),
            ("#7C3AED", 0.52, 0.50, 0.48, 0.22, 0.18, 0.24, -0.24, 3.4, 78),
        ],
    },
    "blood_sunset": {
        "title": "Кровавый Закат",
        "accent": "#F43F5E",
        "accent2": "#FB923C",
        "glow": "#F43F5E",
        "bg_top": "#1B0A0D",
        "bg_bottom": WINDOW_BG,
        "spheres": [
            ("#F43F5E", 0.18, 0.70, 0.46, 0.20, 0.16, 0.30, 0.22, 0.0, 106),
            ("#FB923C", 0.72, 0.28, 0.40, 0.17, 0.18, -0.26, 0.24, 2.2, 94),
            ("#9F1239", 0.50, 0.52, 0.48, 0.20, 0.16, 0.20, -0.20, 3.9, 72),
        ],
    },
    "new_year_night": {
        "title": "Новогодняя Ночь",
        "accent": "#38BDF8",
        "accent2": "#A78BFA",
        "glow": "#7DD3FC",
        "bg_top": "#08101E",
        "bg_bottom": WINDOW_BG,
        "spheres": [
            ("#38BDF8", 0.20, 0.24, 0.44, 0.18, 0.16, 0.28, 0.22, 0.0, 104),
            ("#A78BFA", 0.82, 0.72, 0.42, 0.19, 0.18, -0.25, 0.24, 2.0, 96),
            ("#E0F2FE", 0.56, 0.44, 0.36, 0.16, 0.14, 0.20, -0.18, 3.7, 58),
        ],
    },
}

DEFAULT_THEME = "pink_neon"
THEME_ORDER = [
    "cyberpunk_neon", "emerald_matrix", "blood_sunset", "new_year_night",
    "pink_neon", "electric_purple", "cyber_synthwave",
]

# Стили кнопки включения (PowerButton)
POWER_STYLES = [
    ("neon", "Неоновое кольцо (Стандарт)"),
    ("pulse", "Кибер-радар (Pulse)"),
    ("reactor", "Энергоядро (Reactor)"),
    ("anime", "Аниме-кнопка (Цензор-тян)"),
]
DEFAULT_POWER_STYLE = "neon"

# Типы живого фона (NeonPanel)
BACKGROUND_TYPES = [
    ("aurora", "Переливающаяся Аврора"),
    ("cyber_waves", "Кибер-волны"),
    ("star_dust", "Звёздная пыль"),
]
DEFAULT_BACKGROUND = "aurora"

# Пресеты цвета акцента: (название, hex)
ACCENT_PRESETS = [
    ("Розовый", "#EC4899"),
    ("Циан", "#06B6D4"),
    ("Изумрудный", "#10B981"),
    ("Фиолетовый", "#8B5CF6"),
    ("Янтарный", "#F59E0B"),
]

# Шрифты и размеры (только гарнитуры с гарантированной кириллицей в Windows)
FONT_FAMILIES = ["Segoe UI", "Trebuchet MS", "Verdana", "Consolas", "Tahoma", "Arial"]
FONT_SIZE_OPTIONS = [("small", "Мелкий"), ("normal", "Обычный"), ("large", "Крупный")]
_FONT_SCALES = {"small": 0.9, "normal": 1.0, "large": 1.12}
_FONT_POINTS = {"small": 9, "normal": 10, "large": 12}
DEFAULT_FONT = "Segoe UI"
DEFAULT_FONT_SIZE = "normal"

# Пресеты основного цвета текста: (название, hex)
DEFAULT_TEXT_COLOR = "#E8EAF0"
TEXT_COLOR_PRESETS = [
    ("Светлый", "#E8EAF0"),
    ("Белый", "#FFFFFF"),
    ("Голубой", "#BFDBFE"),
    ("Мятный", "#BBF7D0"),
    ("Янтарный", "#FDE68A"),
]

_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def is_hex_color(value: str) -> bool:
    return bool(isinstance(value, str) and _HEX_RE.match(value.strip()))


def theme_colors(theme_id: str, accent_override: str = "") -> dict:
    """Эффективная палитра: фон из темы + акцент (переопределённый или тематический)."""
    base = dict(THEMES.get(theme_id) or THEMES[DEFAULT_THEME])
    accent = (accent_override or "").strip()
    if is_hex_color(accent):
        accent = accent.upper()
        base["accent"] = accent
        base["accent2"] = accent
        base["glow"] = accent
    return base


def font_scale(size_key: str) -> float:
    return _FONT_SCALES.get(size_key, 1.0)


def font_points(size_key: str) -> int:
    return _FONT_POINTS.get(size_key, 10)


def effective_text_color(settings: dict) -> str:
    color = (settings.get("text_color") or "").strip()
    return color.upper() if is_hex_color(color) else DEFAULT_TEXT_COLOR


# --------------------------------------------------------------------------- #
#  Настройки (config.json рядом со скриптами / .exe)
# --------------------------------------------------------------------------- #

def _default_settings() -> dict:
    return {
        "theme": DEFAULT_THEME,
        "animated": True,
        "snow": False,
        "background": DEFAULT_BACKGROUND,
        "power_style": DEFAULT_POWER_STYLE,
        "sidebar_collapsed": False,
        "accent": "",
        "minimized": True,
        "watchdog": False,
        "connection_guard": False,
        "connection_guard_interval_min": 30,
        "hotkeys_enabled": True,
        "hotkey_toggle": getattr(config, "DEFAULT_HOTKEY_TOGGLE", "Ctrl+Alt+Z"),
        "hotkey_restart": getattr(config, "DEFAULT_HOTKEY_RESTART", "Ctrl+Alt+X"),
        "sounds_enabled": bool(getattr(config, "DEFAULT_SOUNDS_ENABLED", True)),
        "font": DEFAULT_FONT,
        "font_size": DEFAULT_FONT_SIZE,
        "text_color": "",
    }


def _parse_bool(value, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "on", "yes", "вкл")
    return default


def _parse_guard_interval(value, default: int = 30) -> int:
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        return default
    return max(1, min(1440, minutes))


def load_settings() -> dict:
    result = _default_settings()
    try:
        with open(config.CONFIG_JSON, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return result
    if not isinstance(data, dict):
        return result

    if data.get("theme") in THEMES:
        result["theme"] = data["theme"]
    if "animated" in data:
        result["animated"] = _parse_bool(data.get("animated"), result["animated"])
    if "snow" in data:
        result["snow"] = _parse_bool(data.get("snow"), result["snow"])
    if data.get("background") in {key for key, _label in BACKGROUND_TYPES}:
        result["background"] = data["background"]
    if "watchdog" in data:
        result["watchdog"] = _parse_bool(data.get("watchdog"), result["watchdog"])
    if "connection_guard" in data:
        result["connection_guard"] = _parse_bool(
            data.get("connection_guard"), result["connection_guard"]
        )
    if "connection_guard_interval_min" in data:
        result["connection_guard_interval_min"] = _parse_guard_interval(
            data.get("connection_guard_interval_min"),
            result["connection_guard_interval_min"],
        )
    if "hotkeys_enabled" in data:
        result["hotkeys_enabled"] = _parse_bool(
            data.get("hotkeys_enabled"), result["hotkeys_enabled"]
        )
    for key in ("hotkey_toggle", "hotkey_restart"):
        raw_seq = data.get(key)
        if isinstance(raw_seq, str):
            seq = hotkeys_mod.normalize_hotkey(raw_seq)
            if seq:
                result[key] = seq
    if "sounds_enabled" in data:
        result["sounds_enabled"] = _parse_bool(
            data.get("sounds_enabled"), result["sounds_enabled"]
        )
    power_style = data.get("power_style")
    if power_style in {key for key, _label in POWER_STYLES}:
        result["power_style"] = power_style
    if "sidebar_collapsed" in data:
        result["sidebar_collapsed"] = _parse_bool(data.get("sidebar_collapsed"), result["sidebar_collapsed"])
    accent = data.get("accent")
    if isinstance(accent, str) and is_hex_color(accent):
        result["accent"] = accent.strip().upper()
    if "minimized" in data:
        result["minimized"] = _parse_bool(data.get("minimized"), result["minimized"])
    if data.get("font") in FONT_FAMILIES:
        result["font"] = data["font"]
    if data.get("font_size") in _FONT_SCALES:
        result["font_size"] = data["font_size"]
    text_color = data.get("text_color")
    if isinstance(text_color, str) and is_hex_color(text_color):
        result["text_color"] = text_color.strip().upper()
    return result


def _read_raw_config() -> dict:
    try:
        with open(config.CONFIG_JSON, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(data: dict) -> None:
    existing = _read_raw_config()

    def current(key, default):
        if key in data:
            return data.get(key)
        return existing.get(key, default)

    theme_id = data.get("theme") if data.get("theme") in THEMES else DEFAULT_THEME
    accent = (data.get("accent") or "").strip()
    accent = accent.upper() if is_hex_color(accent) else ""
    text_color = (data.get("text_color") or "").strip()
    text_color = text_color.upper() if is_hex_color(text_color) else ""
    font = data.get("font") if data.get("font") in FONT_FAMILIES else DEFAULT_FONT
    font_size = data.get("font_size") if data.get("font_size") in _FONT_SCALES else DEFAULT_FONT_SIZE

    power_styles = {key for key, _label in POWER_STYLES}
    power_style = data.get("power_style", existing.get("power_style", DEFAULT_POWER_STYLE))
    if power_style not in power_styles:
        power_style = DEFAULT_POWER_STYLE

    def bool_value(key: str, default: bool) -> bool:
        if key in data:
            return _parse_bool(data.get(key), default)
        if key in existing:
            return _parse_bool(existing.get(key), default)
        return default

    background = data.get("background", existing.get("background", DEFAULT_BACKGROUND))
    if background not in {key for key, _label in BACKGROUND_TYPES}:
        background = DEFAULT_BACKGROUND

    guard_interval = _parse_guard_interval(
        data.get("connection_guard_interval_min",
                 existing.get("connection_guard_interval_min", 30)),
        30,
    )

    def hotkey_value(key: str, default: str) -> str:
        raw = data.get(key, existing.get(key, default))
        seq = hotkeys_mod.normalize_hotkey(raw) if isinstance(raw, str) else ""
        return seq or default

    payload = {
        "theme": theme_id,
        "theme_title": THEMES[theme_id]["title"],
        "animated": bool_value("animated", True),
        "snow": bool_value("snow", False),
        "background": background,
        "power_style": power_style,
        "sidebar_collapsed": bool_value("sidebar_collapsed", False),
        "accent": accent,
        "minimized": bool_value("minimized", True),
        "watchdog": bool_value("watchdog", False),
        "connection_guard": bool_value("connection_guard", False),
        "connection_guard_interval_min": guard_interval,
        "hotkeys_enabled": bool_value("hotkeys_enabled", True),
        "hotkey_toggle": hotkey_value(
            "hotkey_toggle", getattr(config, "DEFAULT_HOTKEY_TOGGLE", "Ctrl+Alt+Z")
        ),
        "hotkey_restart": hotkey_value(
            "hotkey_restart", getattr(config, "DEFAULT_HOTKEY_RESTART", "Ctrl+Alt+X")
        ),
        "sounds_enabled": bool_value(
            "sounds_enabled", bool(getattr(config, "DEFAULT_SOUNDS_ENABLED", True))
        ),
        "font": font,
        "font_size": font_size,
        "text_color": text_color,
    }
    try:
        with open(config.CONFIG_JSON, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    except OSError:
        pass


def load_visual_settings() -> dict:
    """Совместимый доступ к настройкам."""
    return load_settings()


def save_visual_settings(theme_id: str, animated: bool) -> None:
    """Совместимая запись только темы/анимации (остальные поля сохраняются)."""
    data = load_settings()
    data["theme"] = theme_id
    data["animated"] = bool(animated)
    save_settings(data)


def apply_app_theme(app, theme_id: str, accent_override: str = "", text_color: str = "",
                    font_family: str = "", font_size: str = "normal") -> None:
    """Пересобрать глобальный QSS (акцент, цвет текста, шрифт) и шрифт приложения."""
    data = theme_colors(theme_id, accent_override)
    color = text_color if is_hex_color(text_color or "") else DEFAULT_TEXT_COLOR
    family = font_family if font_family in FONT_FAMILIES else DEFAULT_FONT
    scale = font_scale(font_size)
    if app is not None:
        app.setStyleSheet(theme_mod.build_qss(data["accent"], data["accent2"], color, family, scale))
        app.setFont(QFont(family, font_points(font_size)))


# --------------------------------------------------------------------------- #
#  QColorDialog со светлой палитрой и тёмным текстом (читаемые RGB/HEX, OK/Cancel)
# --------------------------------------------------------------------------- #

_COLOR_DIALOG_QSS = """
QColorDialog { background-color: #F3F4F6; }
QColorDialog QLabel { color: #111111; background: transparent; }
QColorDialog QLineEdit, QColorDialog QSpinBox {
    background: #FFFFFF; color: #111111;
    border: 1px solid #9CA3AF; border-radius: 4px; padding: 2px 4px;
}
QColorDialog QPushButton {
    background: #E5E7EB; color: #111111;
    border: 1px solid #9CA3AF; border-radius: 4px; padding: 4px 14px; min-width: 64px;
}
QColorDialog QPushButton:hover { background: #D1D5DB; }
"""


def pick_color(parent, initial_hex: str, title: str = "Выбор цвета"):
    """QColorDialog с принудительной светлой палитрой и тёмным текстом #111111.

    Возвращает hex-строку (#RRGGBB) или None при отмене.
    """
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QColorDialog

    initial = QColor(initial_hex) if is_hex_color(initial_hex or "") else QColor("#FFFFFF")
    dialog = QColorDialog(initial, parent)
    dialog.setWindowTitle(title)
    dialog.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
    dialog.setStyleSheet(_COLOR_DIALOG_QSS)

    palette = dialog.palette()
    dark = QColor("#111111")
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
        QPalette.ColorRole.BrightText,
    ):
        palette.setColor(role, dark)
    palette.setColor(QPalette.ColorRole.Window, QColor("#F3F4F6"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#E5E7EB"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#E5E7EB"))
    dialog.setPalette(palette)

    if dialog.exec() == QColorDialog.DialogCode.Accepted:
        return dialog.selectedColor().name().upper()
    return None


# --------------------------------------------------------------------------- #
#  Панель с переливающимся неоновым фоном (QTimer 30 мс, t += 0.03)
# --------------------------------------------------------------------------- #

class NeonPanel(QFrame):
    """Корневая панель окна: тёмный фон, Aurora Flow и снегопад.

    QTimer с интервалом 33 мс (~30 FPS) плавно двигает неоновые градиентные
    пятна по всей площади окна, а при включённом новогоднем режиме рисует
    покачивающиеся полупрозрачные снежинки. Таймер работает только когда
    панель видима и включена анимация или снегопад.
    """

    RADIUS = 18
    FPS_INTERVAL_MS = 33
    PHASE_STEP = 0.045
    SNOW_TIME_STEP = 0.033

    def __init__(self, theme_id: str = DEFAULT_THEME, animated: bool = True, parent=None,
                 accent_override: str = "", snow: bool = False,
                 background: str = DEFAULT_BACKGROUND):
        super().__init__(parent)
        self.setObjectName("root")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._theme_id = theme_id if theme_id in THEMES else DEFAULT_THEME
        self._animated = bool(animated)
        self._accent_override = accent_override or ""
        self._snow = bool(snow)
        self._background = background if background in {k for k, _l in BACKGROUND_TYPES} else DEFAULT_BACKGROUND
        self._t = 0.0
        self._snow_time = 0.0
        self._snowflakes = self._make_snowflakes()
        self._stars = self._make_stars()
        self._timer = QTimer(self)
        self._timer.setInterval(self.FPS_INTERVAL_MS)
        self._timer.timeout.connect(self._tick)
        self._sync_timer()

    @staticmethod
    def _make_stars() -> list:
        rnd = random.Random(20270202)
        stars = []
        for _ in range(140):
            stars.append((
                rnd.random(), rnd.random(),
                rnd.uniform(0.7, 2.6),
                rnd.uniform(0.004, 0.022),
                rnd.uniform(0.0, 6.283),
                rnd.uniform(0.6, 2.4),
                rnd.randint(70, 230),
                rnd.choice((0, 1, 2)),
            ))
        return stars

    @staticmethod
    def _make_snowflakes() -> list:
        rnd = random.Random(20270101)
        flakes = []
        for _ in range(68):
            flakes.append((
                rnd.random(),                 # x0
                rnd.random(),                 # y0
                rnd.uniform(1.1, 4.3),        # radius
                rnd.uniform(0.035, 0.105),    # fall speed (screen heights per sec)
                rnd.uniform(0.008, 0.034),    # sway amplitude (screen widths)
                rnd.uniform(0.7, 1.9),        # sway frequency
                rnd.uniform(0.0, 6.283),      # phase
                rnd.randint(55, 175),         # alpha
            ))
        return flakes

    # --- управление -----------------------------------------------------------
    def theme_id(self) -> str:
        return self._theme_id

    def set_visual(self, theme_id: str, animated: bool, accent_override: str = "",
                   snow: bool = None, background: str = None) -> None:
        self._theme_id = theme_id if theme_id in THEMES else DEFAULT_THEME
        self._animated = bool(animated)
        self._accent_override = accent_override or ""
        if snow is not None:
            self._snow = bool(snow)
        if background is not None and background in {k for k, _l in BACKGROUND_TYPES}:
            self._background = background
        self._sync_timer()
        self.update()

    def set_animated(self, animated: bool) -> None:
        self._animated = bool(animated)
        self._sync_timer()
        self.update()

    def set_snow(self, enabled: bool) -> None:
        self._snow = bool(enabled)
        self._sync_timer()
        self.update()

    def _sync_timer(self) -> None:
        if (self._animated or self._snow) and self.isVisible():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()

    def _tick(self) -> None:
        self._t += self.PHASE_STEP
        self._snow_time += self.SNOW_TIME_STEP
        self.update()

    # --- события --------------------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    # --- отрисовка ------------------------------------------------------------
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        if w <= 1 or h <= 1:
            painter.end()
            return

        data = THEMES[self._theme_id]
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, self.RADIUS, self.RADIUS)
        painter.setClipPath(path)

        base = QLinearGradient(0.0, 0.0, 0.0, h)
        base.setColorAt(0.0, QColor(data["bg_top"]))
        base.setColorAt(1.0, QColor(WINDOW_BG))
        painter.fillRect(rect, base)

        t = self._t if self._animated else 0.0
        size = max(w, h)
        accent_hex = theme_colors(self._theme_id, self._accent_override)["accent"]
        accent2_hex = theme_colors(self._theme_id, self._accent_override)["accent2"]
        accent = QColor(accent_hex)
        accent2 = QColor(accent2_hex)

        if self._background == "cyber_waves":
            self._paint_waves(painter, w, h, t, accent, accent2)
        elif self._background == "star_dust":
            self._paint_stars(painter, w, h, t, accent, accent2)
        else:
            painter.setCompositionMode(QPainter.CompositionMode_Screen)
            painter.setPen(Qt.NoPen)
            for (hex_color, x, y, radius, amp_x, amp_y, speed_x, speed_y, phase, alpha) in data["spheres"][:3]:
                color = QColor(hex_color)
                cx = (x + amp_x * math.sin(t * speed_x + phase)) * w
                cy = (y + amp_y * math.cos(t * speed_y + phase * 1.3)) * h
                r = radius * size * (1.0 + 0.08 * math.sin(t * 0.55 + phase))
                breathe = 0.88 + 0.12 * math.sin(t * 0.72 + phase * 0.7)
                a0 = max(0, min(255, int(alpha * breathe)))
                gradient = QRadialGradient(QPointF(cx, cy), r)
                gradient.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), a0))
                gradient.setColorAt(0.34, QColor(color.red(), color.green(), color.blue(), int(a0 * 0.44)))
                gradient.setColorAt(0.68, QColor(color.red(), color.green(), color.blue(), int(a0 * 0.13)))
                gradient.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
                painter.setBrush(gradient)
                painter.drawEllipse(QPointF(cx, cy), r, r)

            # Дополнительное акцентное пятно, пересекающее окно по диагонали.
            if accent.isValid():
                ax = (0.50 + 0.37 * math.sin(t * 0.27 + 0.8)) * w
                ay = (0.50 + 0.33 * math.cos(t * 0.22 + 1.4)) * h
                ar = 0.50 * size * (1.0 + 0.10 * math.sin(t * 0.46))
                a_blob = int(64 + 18 * math.sin(t * 0.63))
                glow_grad = QRadialGradient(QPointF(ax, ay), ar)
                glow_grad.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), max(0, a_blob)))
                glow_grad.setColorAt(0.45, QColor(accent.red(), accent.green(), accent.blue(), int(a_blob * 0.38)))
                glow_grad.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
                painter.setBrush(glow_grad)
                painter.drawEllipse(QPointF(ax, ay), ar, ar)

        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
        if self._snow:
            self._paint_snow(painter, w, h)
        painter.setClipping(False)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 130), 1.2))
        painter.drawPath(path)
        painter.end()

    def _paint_waves(self, painter: QPainter, w: float, h: float, t: float,
                     accent: QColor, accent2: QColor) -> None:
        """Кибер-волны: светящиеся синусоидальные линии и мягкие градиентные полосы."""
        painter.setCompositionMode(QPainter.CompositionMode_Screen)
        painter.setPen(Qt.NoPen)
        # Мягкая цветная дымка в нижней части.
        for hex_color, x_frac, y_frac, radius, alpha in (
            (accent.name(), 0.24, 0.78, 0.62, 88),
            (accent2.name(), 0.78, 0.70, 0.58, 84),
        ):
            c = QColor(hex_color)
            cx, cy = x_frac * w, y_frac * h
            r = radius * max(w, h)
            grad = QRadialGradient(QPointF(cx, cy), r)
            grad.setColorAt(0.0, QColor(c.red(), c.green(), c.blue(), alpha))
            grad.setColorAt(0.5, QColor(c.red(), c.green(), c.blue(), int(alpha * 0.32)))
            grad.setColorAt(1.0, QColor(c.red(), c.green(), c.blue(), 0))
            painter.setBrush(grad)
            painter.drawEllipse(QPointF(cx, cy), r, r)

        painter.setBrush(Qt.NoBrush)
        waves = 7
        for i in range(waves):
            phase = i * 0.9
            base_y = h * (0.40 + 0.075 * i)
            amp = h * (0.055 + 0.012 * i) * (1.0 + 0.16 * math.sin(t * 0.7 + phase))
            speed = 0.55 + 0.11 * i
            freq = 1.35 + 0.16 * i
            if i % 2 == 0:
                color = QColor(accent)
            else:
                color = QColor(accent2)
            alpha = 90 + 30 * (i % 3)
            path = QPainterPath()
            steps = 48
            for step in range(steps + 1):
                x = w * step / steps
                y = (base_y
                     + amp * math.sin(x / w * math.tau * freq + t * speed + phase)
                     + amp * 0.35 * math.sin(x / w * math.tau * (freq * 2.1) - t * speed * 0.6))
                if step == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            glow_pen = QPen(QColor(color.red(), color.green(), color.blue(), int(alpha * 0.30)), 7.0)
            glow_pen.setCapStyle(Qt.RoundCap)
            painter.setPen(glow_pen)
            painter.drawPath(path)
            core_pen = QPen(QColor(color.red(), color.green(), color.blue(), alpha), 1.7)
            core_pen.setCapStyle(Qt.RoundCap)
            painter.setPen(core_pen)
            painter.drawPath(path)

    def _paint_stars(self, painter: QPainter, w: float, h: float, t: float,
                     accent: QColor, accent2: QColor) -> None:
        """Звёздная пыль: мерцающие частицы, медленно плывущие по тёмному небу."""
        painter.setCompositionMode(QPainter.CompositionMode_Screen)
        painter.setPen(Qt.NoPen)
        # Туманности.
        for color, xf, yf, radius, alpha in (
            (accent, 0.26, 0.30, 0.48, 46),
            (accent2, 0.76, 0.66, 0.46, 42),
            (QColor("#A78BFA"), 0.52, 0.50, 0.40, 28),
        ):
            cx = xf * w + 30 * math.sin(t * 0.2 + xf * 5)
            cy = yf * h + 22 * math.cos(t * 0.17 + yf * 5)
            r = radius * max(w, h)
            grad = QRadialGradient(QPointF(cx, cy), r)
            grad.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), alpha))
            grad.setColorAt(0.5, QColor(color.red(), color.green(), color.blue(), int(alpha * 0.3)))
            grad.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
            painter.setBrush(grad)
            painter.drawEllipse(QPointF(cx, cy), r, r)

        for (x0, y0, radius, speed, phase, twinkle_speed, alpha, kind) in self._stars:
            y = (y0 - t * speed) % 1.0
            x = (x0 + 0.006 * math.sin(t * 0.25 + phase)) % 1.0
            twinkle = 0.55 + 0.45 * math.sin(t * twinkle_speed + phase)
            a = max(0, min(255, int(alpha * twinkle)))
            px, py, r = x * w, y * h, radius
            halo = QRadialGradient(QPointF(px, py), r * 3.2)
            if kind == 0:
                c = QColor(accent)
            elif kind == 1:
                c = QColor(accent2)
            else:
                c = QColor("#FFFFFF")
            halo.setColorAt(0.0, QColor(c.red(), c.green(), c.blue(), a))
            halo.setColorAt(0.45, QColor(c.red(), c.green(), c.blue(), int(a * 0.35)))
            halo.setColorAt(1.0, QColor(c.red(), c.green(), c.blue(), 0))
            painter.setBrush(halo)
            painter.drawEllipse(QPointF(px, py), r * 3.0, r * 3.0)
            if kind == 2 and r > 1.6:
                pen = QPen(QColor(255, 255, 255, a), 0.9)
                painter.setPen(pen)
                painter.drawLine(QPointF(px - r * 2.4, py), QPointF(px + r * 2.4, py))
                painter.drawLine(QPointF(px, py - r * 2.4), QPointF(px, py + r * 2.4))
                painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, a))
            painter.drawEllipse(QPointF(px, py), r, r)

    def _paint_snow(self, painter: QPainter, w: float, h: float) -> None:
        scale = max(0.75, min(1.2, w / 880.0))
        t = self._snow_time
        for (x0, y0, radius, speed, sway, freq, phase, alpha) in self._snowflakes:
            y = ((y0 + t * speed) % 1.10) - 0.05
            x = (x0 + sway * math.sin(t * freq + phase)) % 1.0
            px, py, r = x * w, y * h, radius * scale
            if r >= 2.25:
                pen = QPen(QColor(236, 247, 255, max(0, min(255, int(alpha * 0.85)))),
                           max(0.8, r * 0.26))
                pen.setCapStyle(Qt.RoundCap)
                painter.setPen(pen)
                painter.setBrush(Qt.NoBrush)
                for angle in (0.0, math.pi / 3.0, 2.0 * math.pi / 3.0):
                    dx = math.cos(angle) * r * 1.45
                    dy = math.sin(angle) * r * 1.45
                    painter.drawLine(QPointF(px - dx, py - dy), QPointF(px + dx, py + dy))
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(244, 251, 255, alpha))
                painter.drawEllipse(QPointF(px, py), r * 0.52, r * 0.52)
            else:
                halo = QRadialGradient(QPointF(px, py), r * 1.8)
                halo.setColorAt(0.0, QColor(255, 255, 255, alpha))
                halo.setColorAt(1.0, QColor(220, 238, 255, 0))
                painter.setPen(Qt.NoPen)
                painter.setBrush(halo)
                painter.drawEllipse(QPointF(px, py), r * 1.6, r * 1.6)
