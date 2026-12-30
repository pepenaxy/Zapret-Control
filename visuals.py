# -*- coding: utf-8 -*-
"""Темы, акцент, шрифт и цвет текста, переливающийся неоновый фон и настройки (config.json)."""

import json
import math
import os
import re

from PySide6.QtCore import QPointF, QRectF, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame

import config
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
        "title": "Pink Neon",
        "accent": "#EC4899",
        "accent2": "#8B5CF6",
        "glow": "#EC4899",
        "bg_top": "#120C18",
        "bg_bottom": WINDOW_BG,
        "spheres": [
            ("#EC4899", 0.16, 0.22, 0.36, 0.10, 0.08, 0.21, 0.17, 0.0, 74),
            ("#F43F5E", 0.86, 0.70, 0.33, 0.08, 0.10, -0.18, 0.15, 1.9, 62),
            ("#8B5CF6", 0.52, 0.50, 0.42, 0.12, 0.10, 0.12, -0.14, 3.2, 58),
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
            ("#EC4899", 0.14, 0.24, 0.34, 0.09, 0.08, 0.20, 0.16, 0.4, 68),
            ("#06B6D4", 0.88, 0.72, 0.34, 0.08, 0.10, -0.17, 0.19, 2.3, 68),
            ("#7C3AED", 0.50, 0.50, 0.38, 0.10, 0.09, 0.11, -0.13, 4.0, 44),
        ],
    },
    "electric_purple": {
        "title": "Electric Purple",
        "accent": "#8B5CF6",
        "accent2": "#6366F1",
        "glow": "#8B5CF6",
        "bg_top": "#100C1B",
        "bg_bottom": WINDOW_BG,
        "spheres": [
            ("#8B5CF6", 0.20, 0.28, 0.38, 0.08, 0.09, 0.16, 0.14, 0.0, 72),
            ("#6366F1", 0.82, 0.72, 0.35, 0.09, 0.08, -0.14, 0.17, 2.1, 68),
            ("#A855F7", 0.58, 0.16, 0.28, 0.08, 0.06, 0.13, 0.12, 3.6, 40),
        ],
    },
    "emerald_matrix": {
        "title": "Emerald Matrix",
        "accent": "#10B981",
        "accent2": "#059669",
        "glow": "#10B981",
        "bg_top": "#0A1210",
        "bg_bottom": WINDOW_BG,
        "spheres": [
            ("#10B981", 0.22, 0.28, 0.35, 0.08, 0.08, 0.15, 0.13, 0.0, 58),
            ("#059669", 0.82, 0.74, 0.33, 0.09, 0.08, -0.13, 0.15, 2.4, 54),
            ("#34D399", 0.55, 0.50, 0.28, 0.09, 0.07, 0.10, -0.12, 4.1, 32),
        ],
    },
}

DEFAULT_THEME = "pink_neon"
THEME_ORDER = ["pink_neon", "cyber_synthwave", "electric_purple", "emerald_matrix"]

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

# Поля ИИ-Агента (сохраняются в тот же config.json)
AI_PROVIDERS = ("pollinations", "groq", "mistral", "openrouter", "gemini")
DEFAULT_AI_MODELS = {
    "pollinations": "openai",
    "groq": "llama-3.3-70b-versatile",
    "mistral": "mistral-small-latest",
    "openrouter": "openrouter/free",
    "gemini": "gemini-2.5-flash",
}
DEFAULT_AI_PROVIDER = "pollinations"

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
        "accent": "",
        "minimized": True,
        "font": DEFAULT_FONT,
        "font_size": DEFAULT_FONT_SIZE,
        "text_color": "",
        "ai_provider": DEFAULT_AI_PROVIDER,
        "ai_api_key": "",
        "ai_model": DEFAULT_AI_MODELS[DEFAULT_AI_PROVIDER],
    }


def _parse_bool(value, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "on", "yes", "вкл")
    return default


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
    provider = data.get("ai_provider")
    if provider in AI_PROVIDERS:
        result["ai_provider"] = provider
    key = data.get("ai_api_key")
    if isinstance(key, str):
        result["ai_api_key"] = key.strip()
    model = data.get("ai_model")
    if isinstance(model, str) and model.strip():
        result["ai_model"] = model.strip()
    else:
        result["ai_model"] = DEFAULT_AI_MODELS[result["ai_provider"]]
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

    provider = current("ai_provider", DEFAULT_AI_PROVIDER)
    provider = provider if provider in AI_PROVIDERS else DEFAULT_AI_PROVIDER
    api_key = current("ai_api_key", "")
    api_key = api_key.strip() if isinstance(api_key, str) else ""
    model = current("ai_model", "")
    model = model.strip() if isinstance(model, str) else ""
    if not model:
        model = DEFAULT_AI_MODELS[provider]

    payload = {
        "theme": theme_id,
        "theme_title": THEMES[theme_id]["title"],
        "animated": bool(data.get("animated", True)),
        "accent": accent,
        "minimized": bool(data.get("minimized", True)),
        "font": font,
        "font_size": font_size,
        "text_color": text_color,
        "ai_provider": provider,
        "ai_api_key": api_key,
        "ai_model": model,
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
    """Корневая панель окна: тёмный фон + движущиеся размытые неоновые сферы.

    QTimer с интервалом 30 мс (~33 FPS) увеличивает фазу t += 0.03 и по формулам
    sin/cos плавно перемещает центры трёх крупных радиальных градиентов.
    """

    RADIUS = 18
    FPS_INTERVAL_MS = 30
    PHASE_STEP = 0.03

    def __init__(self, theme_id: str = DEFAULT_THEME, animated: bool = True, parent=None, accent_override: str = ""):
        super().__init__(parent)
        self.setObjectName("root")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._theme_id = theme_id if theme_id in THEMES else DEFAULT_THEME
        self._animated = bool(animated)
        self._accent_override = accent_override or ""
        self._t = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(self.FPS_INTERVAL_MS)
        self._timer.timeout.connect(self._tick)
        self._sync_timer()

    # --- управление -----------------------------------------------------------
    def theme_id(self) -> str:
        return self._theme_id

    def set_visual(self, theme_id: str, animated: bool, accent_override: str = "") -> None:
        self._theme_id = theme_id if theme_id in THEMES else DEFAULT_THEME
        self._animated = bool(animated)
        self._accent_override = accent_override or ""
        self._sync_timer()
        self.update()

    def set_animated(self, animated: bool) -> None:
        self._animated = bool(animated)
        self._sync_timer()
        self.update()

    def _sync_timer(self) -> None:
        if self._animated and self.isVisible():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()

    def _tick(self) -> None:
        self._t += self.PHASE_STEP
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

        painter.setCompositionMode(QPainter.CompositionMode_Screen)
        painter.setPen(Qt.NoPen)
        t = self._t if self._animated else 0.0
        size = max(w, h)
        for (hex_color, x, y, radius, amp_x, amp_y, speed_x, speed_y, phase, alpha) in data["spheres"][:3]:
            color = QColor(hex_color)
            cx = (x + amp_x * math.sin(t * speed_x + phase)) * w
            cy = (y + amp_y * math.cos(t * speed_y + phase * 1.3)) * h
            r = radius * size * (1.0 + 0.05 * math.sin(t * 0.6 + phase))
            gradient = QRadialGradient(QPointF(cx, cy), r)
            gradient.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), alpha))
            gradient.setColorAt(0.34, QColor(color.red(), color.green(), color.blue(), int(alpha * 0.42)))
            gradient.setColorAt(0.68, QColor(color.red(), color.green(), color.blue(), int(alpha * 0.12)))
            gradient.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
            painter.setBrush(gradient)
            painter.drawEllipse(QPointF(cx, cy), r, r)

        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
        painter.setClipping(False)

        accent_hex = theme_colors(self._theme_id, self._accent_override)["accent"]
        accent = QColor(accent_hex)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 130), 1.2))
        painter.drawPath(path)
        painter.end()
