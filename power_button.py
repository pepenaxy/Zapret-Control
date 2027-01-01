# -*- coding: utf-8 -*-
"""Кнопка включения PowerButton с четырьмя визуальными стилями."""

import math
import os

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QElapsedTimer,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

import config
import theme
from visuals import DEFAULT_POWER_STYLE, POWER_STYLES

_VALID_STYLES = {key for key, _label in POWER_STYLES}

# Единая цветовая схема состояний для всех четырёх стилей PowerButton.
STATE_ON_COLOR = "#00E676"
STATE_ON_SECONDARY = "#10B981"
STATE_ON_TEXT = "#D1FAE5"
STATE_OFF_COLOR = "#FF1744"
STATE_OFF_SECONDARY = "#EF4444"
STATE_OFF_TEXT = "#FFE4E6"


class PowerButton(QWidget):
    """Крупная круглая кнопка ВКЛЮЧИТЬ/ВЫКЛЮЧИТЬ с выбором стиля анимации.

    Стили:
      * neon    — неоновое кольцо, искра, волны ripple (стандарт);
      * pulse   — кибер-радар: пульсирующие кольца и неоновое дыхание;
      * reactor — энергоядро: встречные дуги вращения и пульсирующее ядро;
      * anime   — аниме-маскот с хвостиками и ладошками над кнопкой БЛОК/ПУСК.
    """

    clicked = Signal()

    DIAMETER = 136
    GLOW_RADIUS = 90
    FPS_INTERVAL_MS = 33  # ~30 FPS
    RIPPLE_COUNT = 3

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(200, 200)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_Hover, True)

        self._running = False
        self._clickable = True
        self._hover = 0.0
        self._style = DEFAULT_POWER_STYLE
        self._anime_source = None
        self._anime_scaled = None
        self._anime_scaled_key = None
        self._press_clock = QElapsedTimer()
        self._press_clock.start()
        self._press_ms = 9999
        self._wave_ms = 9999

        self._accent = QColor(theme.DEFAULT_ACCENT)
        self._accent2 = QColor(theme.DEFAULT_ACCENT2)
        self._glow = QColor(theme.DEFAULT_ACCENT)

        self._hover_anim = QPropertyAnimation(self, b"hover", self)
        self._hover_anim.setDuration(180)
        self._hover_anim.setEasingCurve(QEasingCurve.OutCubic)

        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(self.FPS_INTERVAL_MS)
        self._timer.timeout.connect(self.update)
        self._timer.start()

    # --- Свойства анимации ----------------------------------------------------
    def _get_hover(self) -> float:
        return self._hover

    def _set_hover(self, value: float) -> None:
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    hover = Property(float, _get_hover, _set_hover)

    # --- Тема, состояние и стиль ----------------------------------------------
    def set_theme(self, theme_dict: dict) -> None:
        self._accent = QColor(theme_dict.get("accent", theme.DEFAULT_ACCENT))
        self._accent2 = QColor(theme_dict.get("accent2", theme.DEFAULT_ACCENT2))
        self._glow = QColor(theme_dict.get("glow", theme_dict.get("accent", theme.DEFAULT_ACCENT)))
        self.update()

    def set_running(self, running: bool) -> None:
        if self._running == running:
            return
        self._running = running
        self.update()

    def set_clickable(self, clickable: bool) -> None:
        self._clickable = clickable
        self.setCursor(Qt.PointingHandCursor if clickable else Qt.ArrowCursor)

    def set_style(self, style: str) -> None:
        style = style if style in _VALID_STYLES else DEFAULT_POWER_STYLE
        changed = style != self._style
        self._style = style
        if style == "anime":
            self.setFixedSize(420, 366)
            self._load_anime_sprite()
        else:
            self.setFixedSize(200, 200)
        if changed:
            self.updateGeometry()
            self.update()

    def _load_anime_sprite(self) -> None:
        if self._anime_source is not None:
            return
        path = getattr(config, "CENSOR_SPRITE", "")
        if path and os.path.isfile(path):
            pix = QPixmap(path)
            if not pix.isNull():
                self._anime_source = pix
        if self._anime_source is None:
            fallback = os.path.join(getattr(config, "ASSET_DIR", ""), "censor_girl.png")
            if fallback and os.path.isfile(fallback):
                pix = QPixmap(fallback)
                if not pix.isNull():
                    self._anime_source = pix

    def _scaled_anime(self, width: int) -> QPixmap:
        self._load_anime_sprite()
        if self._anime_source is None:
            return QPixmap()
        key = (width, self._anime_source.cacheKey())
        if self._anime_scaled is not None and self._anime_scaled_key == key:
            return self._anime_scaled
        scaled = self._anime_source.scaledToWidth(width, Qt.SmoothTransformation)
        self._anime_scaled = scaled
        self._anime_scaled_key = key
        return scaled

    def _trigger_press(self) -> None:
        self._press_ms = 0
        self._wave_ms = 0
        self._press_clock.restart()
        self.update()

    def style(self) -> str:
        return self._style

    # --- События ---------------------------------------------------------------
    def enterEvent(self, event):
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def _animate_hover(self, target: float) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._clickable and self.rect().contains(event.position().toPoint()):
            if self._style == "anime":
                self._trigger_press()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._clickable and self.rect().contains(event.position().toPoint()):
            if self._style == "anime":
                self._trigger_press()
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    # --- Отрисовка -------------------------------------------------------------
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0
        t = (self._clock.elapsed() / 1000.0) if self._clock.isValid() else 0.0
        hover = self._hover
        if self._press_clock.isValid() and self._press_ms < 9999:
            elapsed = self._press_clock.elapsed()
            self._press_ms = elapsed
            self._wave_ms = elapsed

        if self._running:
            base = QColor(STATE_ON_COLOR)
            base2 = QColor(STATE_ON_SECONDARY)
            glow = QColor(STATE_ON_COLOR)
        else:
            base = QColor(STATE_OFF_COLOR)
            base2 = QColor(STATE_OFF_SECONDARY)
            glow = QColor(STATE_OFF_COLOR)

        if self._style == "anime":
            self._paint_anime(painter, w, h, t, hover)
            painter.end()
            return

        scale = 1.0 + 0.055 * hover
        painter.save()
        painter.translate(cx, cy)
        painter.scale(scale, scale)
        painter.translate(-cx, -cy)

        if self._style == "pulse":
            self._paint_pulse(painter, cx, cy, t, hover, base, base2, glow)
        elif self._style == "reactor":
            self._paint_reactor(painter, cx, cy, t, hover, base, base2, glow)
        else:
            self._paint_neon(painter, cx, cy, t, hover, base, base2, glow)

        painter.restore()
        # Отдельный бейдж состояния: одинаково читается во всех стилях.
        self._draw_status_badge(painter, cx, h - 7.0, self._running, size=7, height=20.0)
        painter.end()

    def _draw_label(self, painter: QPainter, cx: float, cy: float, radius: float,
                    text: str, size: int = 13) -> None:
        font = QFont("Segoe UI", size, QFont.DemiBold)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 1.0)
        painter.setFont(font)
        rect = QRectF(cx - radius, cy - radius, radius * 2.0, radius * 2.0)
        painter.setPen(QColor(0, 0, 0, 105))
        painter.drawText(rect.translated(0.0, 1.3), Qt.AlignCenter, text)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(rect, Qt.AlignCenter, text)

    def _draw_status_badge(self, painter: QPainter, cx: float, bottom: float,
                           running: bool, size: int = 9, height: float = 26.0,
                           fixed_width: float = 0.0) -> None:
        """Зелёный/красный бейдж статуса для любого из четырёх стилей."""
        primary = QColor(STATE_ON_COLOR if running else STATE_OFF_COLOR)
        secondary = QColor(STATE_ON_SECONDARY if running else STATE_OFF_SECONDARY)
        text_color = QColor(STATE_ON_TEXT if running else STATE_OFF_TEXT)
        text = "ВКЛЮЧЕНО" if running else "ВЫКЛЮЧЕНО"
        font = QFont("Segoe UI", size, QFont.Bold)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 0.7)
        fm = QFontMetrics(font)
        width = fixed_width if fixed_width > 0 else max(84.0, float(fm.horizontalAdvance(text)) + 26.0)
        width = min(width, max(84.0, fm.horizontalAdvance(text) + 34.0))
        rect = QRectF(cx - width / 2.0, bottom - height, width, height)
        radius = height / 2.0

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        # Двухслойное неоновое свечение вокруг бейджа.
        painter.setPen(Qt.NoPen)
        for spread, alpha in ((5.0, 38), (2.5, 62)):
            painter.setBrush(QColor(primary.red(), primary.green(), primary.blue(), alpha))
            painter.drawRoundedRect(rect.adjusted(-spread, -spread, spread, spread),
                                    radius + spread, radius + spread)
        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        fill.setColorAt(0.0, QColor(primary.red(), primary.green(), primary.blue(), 82))
        fill.setColorAt(1.0, QColor(secondary.red(), secondary.green(), secondary.blue(), 42))
        painter.setBrush(fill)
        painter.setPen(QPen(QColor(primary.red(), primary.green(), primary.blue(), 240), 1.8))
        painter.drawRoundedRect(rect, radius, radius)
        painter.setFont(font)
        painter.setPen(text_color)
        painter.drawText(rect, Qt.AlignCenter, text)
        painter.restore()

    def _paint_neon(self, painter, cx, cy, t, hover, base, base2, glow) -> None:
        radius = self.DIAMETER / 2.0
        gr, gg, gb = glow.red(), glow.green(), glow.blue()
        light_boost = 146 if self._running else 132

        # 1) Пульсирующее внешнее свечение
        pulse = 0.5 + 0.5 * math.sin(t * 2.3)
        strength = (0.64 + 0.16 * pulse if self._running else 0.48 + 0.08 * pulse)
        strength = min(1.15, strength + 0.20 * hover)
        outer = QRadialGradient(QPointF(cx, cy), self.GLOW_RADIUS)
        outer.setColorAt(0.0, QColor(gr, gg, gb, int(155 * strength)))
        outer.setColorAt(0.48, QColor(gr, gg, gb, int(78 * strength)))
        outer.setColorAt(0.78, QColor(gr, gg, gb, int(28 * strength)))
        outer.setColorAt(1.0, QColor(gr, gg, gb, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(outer)
        painter.drawEllipse(QPointF(cx, cy), self.GLOW_RADIUS, self.GLOW_RADIUS)

        # 2) Расходящиеся волны-ripple при включённой службе
        if self._running:
            painter.setBrush(Qt.NoBrush)
            for index in range(self.RIPPLE_COUNT):
                phase = (t * 0.52 + index / float(self.RIPPLE_COUNT)) % 1.0
                ripple_r = radius + 4.0 + phase * 20.0
                alpha = int(135 * ((1.0 - phase) ** 2))
                if alpha < 3:
                    continue
                pen = QPen(QColor(gr, gg, gb, alpha), 1.8 + 1.2 * (1.0 - phase))
                painter.setPen(pen)
                painter.drawEllipse(QPointF(cx, cy), ripple_r, ripple_r)

        # 3) Вращающееся неоновое кольцо-дуга энергии
        if self._running:
            ring_r = radius + 9.0
            arc_rect = QRectF(cx - ring_r, cy - ring_r, ring_r * 2.0, ring_r * 2.0)
            spin = (t * 138.0) % 360.0
            core = QColor(base).lighter(122)
            painter.setBrush(Qt.NoBrush)
            for span, width, alpha, color, offset in (
                (150.0, 9.0, 48, QColor(gr, gg, gb), 0.0),
                (150.0, 3.4, 238, core, 0.0),
                (64.0, 2.6, 185, QColor(base2).lighter(135), 170.0),
            ):
                pen = QPen(QColor(color.red(), color.green(), color.blue(), alpha), width)
                pen.setCapStyle(Qt.RoundCap)
                painter.setPen(pen)
                start = spin + offset
                painter.drawArc(arc_rect, int(round(start * 16)), int(round(span * 16)))

            tip_angle = math.radians(spin + 150.0)
            tip_x = cx + ring_r * math.cos(tip_angle)
            tip_y = cy - ring_r * math.sin(tip_angle)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, 225))
            painter.drawEllipse(QPointF(tip_x, tip_y), 2.4, 2.4)

        # 4) Диск с переливающимся коническим градиентом
        conical_angle = (t * (118.0 if self._running else 42.0)) % 360.0
        disc = QConicalGradient(QPointF(cx, cy), conical_angle)
        disc.setColorAt(0.0, base.lighter(int(light_boost + 18 * hover)))
        disc.setColorAt(0.28, base)
        disc.setColorAt(0.55, base2)
        disc.setColorAt(0.80, base.lighter(122))
        disc.setColorAt(1.0, base.lighter(int(light_boost + 18 * hover)))
        painter.setPen(Qt.NoPen)
        painter.setBrush(disc)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        highlight = QRadialGradient(
            QPointF(cx - radius * 0.32, cy - radius * 0.36), radius * 1.45
        )
        highlight.setColorAt(0.0, QColor(255, 255, 255, int(82 + 28 * hover)))
        highlight.setColorAt(0.40, QColor(255, 255, 255, 0))
        highlight.setColorAt(1.0, QColor(0, 0, 0, 52))
        painter.setBrush(highlight)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(glow.red(), glow.green(), glow.blue(), 230), 2.0))
        painter.drawEllipse(QPointF(cx, cy), radius - 1.3, radius - 1.3)
        inner = base.lighter(150)
        painter.setPen(QPen(QColor(inner.red(), inner.green(), inner.blue(), 125), 1.0))
        painter.drawEllipse(QPointF(cx, cy), radius - 6.5, radius - 6.5)

        self._draw_label(painter, cx, cy, radius, "ВЫКЛЮЧИТЬ" if self._running else "ВКЛЮЧИТЬ")

    def _paint_pulse(self, painter, cx, cy, t, hover, base, base2, glow) -> None:
        radius = self.DIAMETER / 2.0
        gr, gg, gb = glow.red(), glow.green(), glow.blue()

        pulse = 0.5 + 0.5 * math.sin(t * 2.7)
        strength = (0.66 + 0.16 * pulse if self._running else 0.48 + 0.08 * pulse)
        strength = min(1.15, strength + 0.20 * hover)
        outer = QRadialGradient(QPointF(cx, cy), self.GLOW_RADIUS)
        outer.setColorAt(0.0, QColor(gr, gg, gb, int(145 * strength)))
        outer.setColorAt(0.50, QColor(gr, gg, gb, int(66 * strength)))
        outer.setColorAt(1.0, QColor(gr, gg, gb, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(outer)
        painter.drawEllipse(QPointF(cx, cy), self.GLOW_RADIUS, self.GLOW_RADIUS)

        # Концентрические пульсирующие кольца-радар.
        painter.setBrush(Qt.NoBrush)
        ring_count = 5
        for index in range(ring_count):
            phase = (t * 0.40 + index / float(ring_count)) % 1.0
            ring_r = radius * 0.55 + phase * (self.GLOW_RADIUS - radius * 0.15)
            alpha = int((175 if self._running else 125) * ((1.0 - phase) ** 2))
            if alpha < 3:
                continue
            pen = QPen(QColor(gr, gg, gb, alpha), 1.2 + 2.0 * (1.0 - phase))
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            painter.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

        # Дышащий диск.
        breath = radius * (1.0 + 0.028 * math.sin(t * 2.4))
        angle = (t * (74.0 if self._running else 32.0)) % 360.0
        disc = QConicalGradient(QPointF(cx, cy), angle)
        disc.setColorAt(0.0, base.lighter(int(152 + 20 * hover)))
        disc.setColorAt(0.35, base)
        disc.setColorAt(0.65, base2)
        disc.setColorAt(1.0, base.lighter(128))
        painter.setPen(Qt.NoPen)
        painter.setBrush(disc)
        painter.drawEllipse(QPointF(cx, cy), breath, breath)

        highlight = QRadialGradient(QPointF(cx - radius * 0.30, cy - radius * 0.34), radius * 1.4)
        highlight.setColorAt(0.0, QColor(255, 255, 255, int(84 + 26 * hover)))
        highlight.setColorAt(0.45, QColor(255, 255, 255, 0))
        highlight.setColorAt(1.0, QColor(0, 0, 0, 55))
        painter.setBrush(highlight)
        painter.drawEllipse(QPointF(cx, cy), breath, breath)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(glow.red(), glow.green(), glow.blue(), 225), 2.0))
        painter.drawEllipse(QPointF(cx, cy), breath - 1.2, breath - 1.2)
        inner = base.lighter(150)
        painter.setPen(QPen(QColor(inner.red(), inner.green(), inner.blue(), 105), 1.0))
        painter.drawEllipse(QPointF(cx, cy), max(4.0, breath - 6.5), max(4.0, breath - 6.5))
        self._draw_label(painter, cx, cy, radius, "ВЫКЛЮЧИТЬ" if self._running else "ВКЛЮЧИТЬ")

    def _paint_reactor(self, painter, cx, cy, t, hover, base, base2, glow) -> None:
        radius = self.DIAMETER / 2.0
        gr, gg, gb = glow.red(), glow.green(), glow.blue()
        glow_alpha = (
            int((0.66 + 0.16 * math.sin(t * 2.1)) * 150)
            if self._running
            else int((0.52 + 0.10 * math.sin(t * 2.1)) * 135)
        )
        outer = QRadialGradient(QPointF(cx, cy), self.GLOW_RADIUS)
        outer.setColorAt(0.0, QColor(gr, gg, gb, min(255, glow_alpha)))
        outer.setColorAt(0.55, QColor(gr, gg, gb, int(glow_alpha * 0.42)))
        outer.setColorAt(1.0, QColor(gr, gg, gb, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(outer)
        painter.drawEllipse(QPointF(cx, cy), self.GLOW_RADIUS, self.GLOW_RADIUS)

        # Двойные встречные дуги вращения.
        ring_r = radius + 10.0
        arc_rect = QRectF(cx - ring_r, cy - ring_r, ring_r * 2.0, ring_r * 2.0)
        spin = (t * 172.0) % 360.0
        core = QColor(base).lighter(138)
        painter.setBrush(Qt.NoBrush)
        for span, width, alpha, color, offset in (
            (150.0, 8.5, 40, QColor(gr, gg, gb), 0.0),
            (140.0, 3.4, 238, core, 0.0),
            (58.0, 2.4, 190, QColor(base2).lighter(145), 185.0),
        ):
            pen = QPen(QColor(color.red(), color.green(), color.blue(), alpha), width)
            pen.setCapStyle(Qt.RoundCap)
            painter.setPen(pen)
            painter.drawArc(arc_rect, int(round((spin + offset) * 16)), int(round(span * 16)))
        # Встречная дуга (против часовой стрелки).
        counter_rect = QRectF(cx - (ring_r - 6) , cy - (ring_r - 6), (ring_r - 6) * 2, (ring_r - 6) * 2)
        painter.setPen(QPen(QColor(base.lighter(135).red(), base.lighter(135).green(),
                                   base.lighter(135).blue(), 205), 2.8))
        painter.drawArc(counter_rect, int(round((-spin + 40.0) * 16)), int(round(118 * 16)))
        counter_color = base2.lighter(145)
        painter.setPen(QPen(QColor(counter_color.red(), counter_color.green(),
                                   counter_color.blue(), 175), 1.8))
        painter.drawArc(counter_rect, int(round((-spin + 200.0) * 16)), int(round(70 * 16)))

        # Диск.
        angle = (t * (96.0 if self._running else 32.0)) % 360.0
        disc = QConicalGradient(QPointF(cx, cy), angle)
        disc.setColorAt(0.0, base.lighter(int(150 + 22 * hover)))
        disc.setColorAt(0.45, base)
        disc.setColorAt(0.72, base2)
        disc.setColorAt(1.0, base.lighter(128))
        painter.setPen(Qt.NoPen)
        painter.setBrush(disc)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        # Пульсирующее энергоядро в центре.
        core_pulse = 0.5 + 0.5 * math.sin(t * 3.2)
        core_r = radius * (0.46 + 0.05 * core_pulse)
        core_grad = QRadialGradient(QPointF(cx, cy), core_r * 1.5)
        white = 220 if self._running else 125
        core_grad.setColorAt(0.0, QColor(255, 255, 255, int((white * (0.72 + 0.28 * core_pulse)))))
        core_grad.setColorAt(0.35, QColor(base.lighter(150).red(), base.lighter(150).green(),
                                          base.lighter(150).blue(), int(150 + 40 * core_pulse)))
        core_grad.setColorAt(1.0, QColor(base.red(), base.green(), base.blue(), 0))
        painter.setBrush(core_grad)
        painter.drawEllipse(QPointF(cx, cy), core_r * 1.35, core_r * 1.35)

        highlight = QRadialGradient(QPointF(cx - radius * 0.32, cy - radius * 0.36), radius * 1.45)
        highlight.setColorAt(0.0, QColor(255, 255, 255, int(80 + 28 * hover)))
        highlight.setColorAt(0.42, QColor(255, 255, 255, 0))
        highlight.setColorAt(1.0, QColor(0, 0, 0, 52))
        painter.setBrush(highlight)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(glow.red(), glow.green(), glow.blue(), 235), 2.2))
        painter.drawEllipse(QPointF(cx, cy), radius - 1.3, radius - 1.3)
        inner = base.lighter(150)
        painter.setPen(QPen(QColor(inner.red(), inner.green(), inner.blue(), 115), 1.0))
        painter.drawEllipse(QPointF(cx, cy), radius - 6.5, radius - 6.5)
        self._draw_label(painter, cx, cy, radius, "ВЫКЛЮЧИТЬ" if self._running else "ВКЛЮЧИТЬ")

    ANIME_ASPECT = 1074.0 / 720.0
    ANIME_DOME = (0.5268, 0.8038)  # центр красной кнопки на лампе в долях спрайта
    ANIME_DOME_RX = 0.1327

    def _paint_anime(self, painter: QPainter, w: float, h: float, t: float, hover: float) -> None:
        """Цензор-тян: растровый спрайт + послойная анимация и выпуклая кнопка на лампе."""
        running = self._running

        # Импульс нажатия (0..1) и расходящаяся волна.
        press_active = self._press_ms < 460
        press = 0.0
        if press_active:
            phase = max(0.0, min(1.0, self._press_ms / 460.0))
            if phase < 0.32:
                press = phase / 0.32
            else:
                press = max(0.0, 1.0 - (phase - 0.32) / 0.68)
            press = press * press * (3.0 - 2.0 * press)
        wave_active = self._wave_ms < 700
        wave_phase = max(0.0, min(1.0, self._wave_ms / 700.0)) if wave_active else 1.0

        # Дыхание и покачивание (живой персонаж).
        breath = math.sin(t * 1.75)
        sway = math.sin(t * 1.05)
        bob = breath * 2.2
        sway_deg = sway * 0.85
        breath_scale = 1.0 + 0.007 * breath
        if running:
            breath_scale += 0.004 * math.sin(t * 2.6)
        # Лёгкое напряжение при наведении.
        tension_scale = 1.0 + 0.022 * hover
        tension_deg = 0.55 * hover * math.sin(t * 3.4)
        tension_lift = -2.4 * hover

        primary = QColor(STATE_ON_COLOR if running else STATE_OFF_COLOR)
        secondary = QColor(STATE_ON_SECONDARY if running else STATE_OFF_SECONDARY)
        glow = QColor(primary)
        accent = QColor("#34D399") if running else QColor("#FF6B6B")

        # Спрайт вписываем по ширине; оставляем место для свечения и волны.
        sprite_w = int(round(w * 0.952))
        pix = self._scaled_anime(sprite_w)
        if pix.isNull():
            self._paint_anime_fallback(painter, w, h, t, hover)
            return
        sprite_h = pix.height()
        ox = (w - sprite_w) / 2.0
        oy = 8.0

        # Точка кнопки на лампе (в координатах виджета) для ореола/волны.
        dome_x = ox + float(pix.width()) * self.ANIME_DOME[0]
        dome_y = oy + float(pix.height()) * self.ANIME_DOME[1]
        button_r = max(42.0, float(pix.width()) * 0.145)

        # 1) Мягкая аура за персонажем.
        aura_center = QPointF(dome_x, dome_y)
        aura_r = max(w, h) * 0.58
        pulse = 0.5 + 0.5 * math.sin(t * (2.7 if running else 2.0))
        aura_alpha = int((150 if running else 88) * (0.72 + 0.28 * pulse) + 38 * hover)
        aura = QRadialGradient(aura_center, aura_r)
        aura.setColorAt(0.0, QColor(glow.red(), glow.green(), glow.blue(), max(0, min(255, aura_alpha))))
        aura.setColorAt(0.48, QColor(glow.red(), glow.green(), glow.blue(), int(aura_alpha * 0.40)))
        aura.setColorAt(1.0, QColor(glow.red(), glow.green(), glow.blue(), 0))
        painter.save()
        painter.setPen(Qt.NoPen)
        painter.setBrush(aura)
        painter.drawEllipse(aura_center, aura_r, aura_r)
        painter.restore()

        # 1.5) Рамка-подложка с зелёным/красным неоновым свечением.
        frame = QRectF(ox - 4.0, oy - 4.0, pix.width() + 8.0, pix.height() + 8.0)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setBrush(Qt.NoBrush)
        for spread, pen_width, alpha in ((11.0, 7.0, 32), (5.0, 4.0, 88), (0.0, 2.2, 235)):
            glow_rect = frame.adjusted(-spread, -spread, spread, spread)
            glow_color = QColor(primary.red(), primary.green(), primary.blue(), alpha)
            painter.setPen(QPen(glow_color, pen_width))
            painter.drawRoundedRect(glow_rect, 24.0 + spread, 24.0 + spread)
        plate = QLinearGradient(frame.topLeft(), frame.bottomRight())
        plate.setColorAt(0.0, QColor(primary.red(), primary.green(), primary.blue(), 42))
        plate.setColorAt(0.52, QColor(10, 14, 24, 74))
        plate.setColorAt(1.0, QColor(secondary.red(), secondary.green(), secondary.blue(), 28))
        painter.setPen(Qt.NoPen)
        painter.setBrush(plate)
        painter.drawRoundedRect(frame, 24.0, 24.0)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(primary.red(), primary.green(), primary.blue(), 220), 1.9))
        painter.drawRoundedRect(frame, 24.0, 24.0)
        painter.restore()

        # 2) Персонаж: покачивание, дыхание, наклон и импульс вниз.
        press_dy = press * 7.0
        cx_sprite = ox + pix.width() / 2.0
        base_y = oy + pix.height() * 0.86
        painter.save()
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.translate(cx_sprite, base_y)
        painter.rotate(sway_deg + tension_deg)
        painter.translate(0.0, bob + tension_lift + press_dy)
        painter.scale(breath_scale * tension_scale, breath_scale * tension_scale)
        # лёгкое сжатие при нажатии
        if press > 0.0:
            painter.scale(1.0, 1.0 - 0.012 * press)
        painter.translate(-cx_sprite, -base_y)
        painter.drawPixmap(int(ox), int(oy), pix)
        painter.restore()

        # 3) Волна от нажатия (расходящееся неоновое кольцо).
        if wave_active:
            wave_r = button_r + wave_phase * 96.0
            wave_alpha = int(215 * ((1.0 - wave_phase) ** 2))
            if wave_alpha > 2:
                painter.save()
                painter.setBrush(Qt.NoBrush)
                pen = QPen(QColor(glow.red(), glow.green(), glow.blue(), wave_alpha),
                           3.4 * (1.0 - wave_phase) + 1.0)
                pen.setCapStyle(Qt.RoundCap)
                painter.setPen(pen)
                painter.drawEllipse(QPointF(dome_x, dome_y + press_dy), wave_r, wave_r)
                painter.restore()

        # 4) Выпуклая интерактивная кнопка на золотой лампе.
        btn_cy = dome_y + press_dy + (2.0 if running else 0.0) + press * 4.0
        self._paint_censor_button(painter, QPointF(dome_x, btn_cy), button_r, t, hover,
                                  running, press, accent, glow)

        # 5) Бейдж состояния под персонажем (зелёный/красный).
        badge_bottom = min(h - 8.0, oy + pix.height() + 40.0)
        self._draw_status_badge(painter, w / 2.0, badge_bottom, running, size=10, height=28.0)

    def _paint_censor_button(self, painter: QPainter, center: QPointF, radius: float,
                             t: float, hover: float, running: bool, press: float,
                             accent: QColor, glow: QColor) -> None:
        """Объёмная круглая кнопка с неоновым свечением: «БАН ВСЕХ» / «РАЗБАН»."""
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        cx, cy = center.x(), center.y()
        scale = (0.94 if press > 0.0 else 1.0) * (1.0 + 0.025 * hover)
        if running:
            scale *= 0.965  # вдавленное состояние
        r = radius * scale

        # Внешний неоновый ореол.
        pulse = 0.5 + 0.5 * math.sin(t * (3.4 if running else 2.2))
        if running:
            halo_r = r * (2.05 + 0.32 * pulse)
            halo_alpha = int(150 + 60 * pulse + 30 * hover)
            for k, a_mul in ((1.0, 1.0), (0.72, 0.65), (0.5, 0.35)):
                grad = QRadialGradient(center, halo_r * k)
                grad.setColorAt(0.0, QColor(glow.red(), glow.green(), glow.blue(),
                                             max(0, min(255, int(halo_alpha * a_mul)))))
                grad.setColorAt(0.55, QColor(glow.red(), glow.green(), glow.blue(),
                                              max(0, min(255, int(halo_alpha * a_mul * 0.34)))))
                grad.setColorAt(1.0, QColor(glow.red(), glow.green(), glow.blue(), 0))
                painter.setPen(Qt.NoPen)
                painter.setBrush(grad)
                painter.drawEllipse(center, halo_r * k, halo_r * k)
            # Мягкие пульсирующие кольца ореола.
            painter.setBrush(Qt.NoBrush)
            for i in range(2):
                phase = (t * 0.55 + i * 0.5) % 1.0
                ring_r = r + 5.0 + phase * r * 0.95
                ring_alpha = int(120 * ((1.0 - phase) ** 2))
                if ring_alpha > 2:
                    pen = QPen(QColor(glow.red(), glow.green(), glow.blue(), ring_alpha),
                               1.8 * (1.0 - phase) + 0.8)
                    painter.setPen(pen)
                    painter.drawEllipse(center, ring_r, ring_r)
        else:
            halo_r = r * (1.85 + 0.22 * pulse + 0.22 * hover)
            halo_alpha = int((130 + 42 * pulse + 55 * hover))
            grad = QRadialGradient(center, halo_r)
            grad.setColorAt(0.0, QColor(glow.red(), glow.green(), glow.blue(), max(0, min(255, halo_alpha))))
            grad.setColorAt(0.5, QColor(glow.red(), glow.green(), glow.blue(), int(halo_alpha * 0.36)))
            grad.setColorAt(1.0, QColor(glow.red(), glow.green(), glow.blue(), 0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(grad)
            painter.drawEllipse(center, halo_r, halo_r)

        # Тёмная окантовка-гнездо.
        painter.setPen(QPen(QColor(20, 8, 18, 190), 2.4))
        painter.setBrush(QColor(28, 15, 22, 200))
        painter.drawEllipse(center, r + 3.4, r + 3.4)

        # Корпус кнопки с объёмным градиентом.
        if running:
            base_a = QColor("#6EE7B7")
            base_b = QColor(STATE_ON_SECONDARY)
            base_c = QColor("#047857")
        else:
            base_a = QColor("#FF6B6B")
            base_b = QColor(STATE_OFF_COLOR)
            base_c = QColor("#991B1B")
        body = QRadialGradient(QPointF(cx - r * 0.34, cy - r * 0.38), r * 1.85)
        body.setColorAt(0.0, base_a.lighter(118 if hover > 0.2 else 106))
        body.setColorAt(0.46, base_b)
        body.setColorAt(1.0, base_c)
        painter.setPen(QPen(QColor(255, 255, 255, 120 if not running else 90), 1.6))
        painter.setBrush(body)
        painter.drawEllipse(center, r, r)

        # Блик сверху и тень снизу (выпуклость); у включённой — эффект вдавленности.
        highlight = QRadialGradient(QPointF(cx - r * 0.30, cy - r * 0.38), r * 1.35)
        if running:
            highlight.setColorAt(0.0, QColor(255, 255, 255, 42))
            highlight.setColorAt(0.42, QColor(255, 255, 255, 0))
            highlight.setColorAt(1.0, QColor(0, 0, 0, 95))
            painter.setBrush(highlight)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(center, r, r)
            # Внутренняя тень сверху (кнопка вдавлена).
            shadow = QRadialGradient(QPointF(cx, cy - r * 0.12), r * 1.15)
            shadow.setColorAt(0.0, QColor(0, 0, 0, 0))
            shadow.setColorAt(0.72, QColor(0, 0, 0, 0))
            shadow.setColorAt(1.0, QColor(0, 0, 0, 110))
            painter.setBrush(shadow)
            painter.drawEllipse(center, r, r)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(6, 78, 59, 190), 2.2))
            painter.drawEllipse(center, r - 4.0, r - 4.0)
            painter.setPen(QPen(QColor(167, 243, 208, 100), 1.1))
            painter.drawEllipse(center, r - 1.2, r - 1.2)
        else:
            highlight.setColorAt(0.0, QColor(255, 255, 255, int(122 + 34 * hover)))
            highlight.setColorAt(0.40, QColor(255, 255, 255, 0))
            highlight.setColorAt(1.0, QColor(0, 0, 0, 82))
            painter.setBrush(highlight)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(center, r, r)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, int(64 + 34 * hover)), 1.3))
            painter.drawEllipse(center, r - 1.4, r - 1.4)
            painter.setPen(QPen(QColor(0, 0, 0, 70), 1.2))
            painter.drawEllipse(center, r - 5.0, r - 5.0)

        # Надпись.
        if running:
            text = "РАЗБАН"
            font_size = max(9, int(round(r * 0.30)))
        else:
            text = "БАН\nВСЕХ"
            font_size = max(9, int(round(r * 0.34)))
        font = QFont("Segoe UI", font_size, QFont.ExtraBold)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 0.8 if running else 0.4)
        painter.setFont(font)
        text_rect = QRectF(cx - r, cy - r, r * 2.0, r * 2.0)
        if running:
            painter.setPen(QColor(2, 44, 34, 170))
            painter.drawText(text_rect.translated(0.0, 1.4), Qt.AlignCenter, text)
            painter.setPen(QColor("#F0FFF9"))
            painter.drawText(text_rect, Qt.AlignCenter, text)
        else:
            painter.setPen(QColor(60, 0, 14, 175))
            painter.drawText(text_rect.translated(0.0, 1.4), Qt.AlignCenter, text)
            painter.setPen(QColor("#FFF5F5"))
            painter.drawText(text_rect, Qt.AlignCenter, text)
        painter.restore()

    def _paint_anime_fallback(self, painter: QPainter, w: float, h: float, t: float, hover: float) -> None:
        """Простой фоллбэк, если спрайт не найден."""
        cx, cy = w / 2.0, h / 2.0
        running = self._running
        color = QColor(STATE_ON_COLOR if running else STATE_OFF_COLOR)
        painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 220), 4.0))
        painter.setBrush(color)
        painter.drawEllipse(QPointF(cx, cy - 10), 82, 82)
        painter.setPen(QColor("#FFFFFF"))
        font = QFont("Segoe UI", 14, QFont.ExtraBold)
        painter.setFont(font)
        painter.drawText(QRectF(cx - 82, cy - 92, 164, 164), Qt.AlignCenter,
                         "РАЗБАН" if running else "БАН ВСЕХ")
        self._draw_status_badge(painter, cx, h - 8.0, running, size=10, height=28.0)

    def sizeHint(self) -> QSize:
        return QSize(200, 200)
