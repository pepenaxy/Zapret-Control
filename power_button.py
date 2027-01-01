# -*- coding: utf-8 -*-
"""Кнопка включения PowerButton с четырьмя визуальными стилями."""

import math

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
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

import theme
from visuals import DEFAULT_POWER_STYLE, POWER_STYLES

_VALID_STYLES = {key for key, _label in POWER_STYLES}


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
        if style != self._style:
            self._style = style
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

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._clickable and self.rect().contains(event.position().toPoint()):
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

        if self._running:
            base = QColor("#34D399")
            base2 = QColor("#059669")
            glow = QColor("#10B981")
        else:
            base = QColor(self._accent)
            base2 = QColor(self._accent2)
            glow = QColor(self._glow)
        if not base.isValid():
            base = QColor(theme.DEFAULT_ACCENT)
        if not base2.isValid():
            base2 = QColor(theme.DEFAULT_ACCENT2)
        if not glow.isValid():
            glow = QColor(base)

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

    def _paint_neon(self, painter, cx, cy, t, hover, base, base2, glow) -> None:
        radius = self.DIAMETER / 2.0
        gr, gg, gb = glow.red(), glow.green(), glow.blue()
        light_boost = 146 if self._running else 132

        # 1) Пульсирующее внешнее свечение
        pulse = 0.5 + 0.5 * math.sin(t * 2.3)
        strength = (0.60 + 0.16 * pulse if self._running else 0.36 + 0.05 * pulse)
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
        painter.setPen(QPen(QColor(255, 255, 255, int(42 + 34 * hover)), 1.3))
        painter.drawEllipse(QPointF(cx, cy), radius - 1.0, radius - 1.0)
        painter.setPen(QPen(QColor(255, 255, 255, int(22 + 18 * hover)), 1.0))
        painter.drawEllipse(QPointF(cx, cy), radius - 6.5, radius - 6.5)

        self._draw_label(painter, cx, cy, radius, "ВЫКЛЮЧИТЬ" if self._running else "ВКЛЮЧИТЬ")

    def _paint_pulse(self, painter, cx, cy, t, hover, base, base2, glow) -> None:
        radius = self.DIAMETER / 2.0
        gr, gg, gb = glow.red(), glow.green(), glow.blue()

        pulse = 0.5 + 0.5 * math.sin(t * 2.7)
        strength = (0.62 + 0.18 * pulse if self._running else 0.36 + 0.06 * pulse)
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
        painter.setPen(QPen(QColor(255, 255, 255, int(44 + 34 * hover)), 1.3))
        painter.drawEllipse(QPointF(cx, cy), breath - 1.0, breath - 1.0)
        self._draw_label(painter, cx, cy, radius, "ВЫКЛЮЧИТЬ" if self._running else "ВКЛЮЧИТЬ")

    def _paint_reactor(self, painter, cx, cy, t, hover, base, base2, glow) -> None:
        radius = self.DIAMETER / 2.0
        gr, gg, gb = glow.red(), glow.green(), glow.blue()
        glow_alpha = int((0.62 + 0.16 * math.sin(t * 2.1)) * 150) if self._running else 88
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
        painter.setPen(QPen(QColor(255, 255, 255, int(52 + 34 * hover)), 1.4))
        painter.drawEllipse(QPointF(cx, cy), radius - 1.0, radius - 1.0)
        self._draw_label(painter, cx, cy, radius, "ВЫКЛЮЧИТЬ" if self._running else "ВКЛЮЧИТЬ")

    def _paint_anime(self, painter: QPainter, w: float, h: float, t: float, hover: float) -> None:
        """Аниме-кнопка: маскот с хвостиками и ладошками над кнопкой БЛОК/ПУСК."""
        cx, cy = w / 2.0, h / 2.0
        painter.save()
        scale = 1.0 + 0.045 * hover
        painter.translate(cx, cy)
        painter.scale(scale, scale)
        painter.translate(-cx, -cy)

        running = self._running
        if running:
            hue_a, hue_b, hue_c = QColor("#6EE7B7"), QColor("#10B981"), QColor("#047857")
            glow = QColor("#10B981")
            label = "ПУСК"
        else:
            hue_a, hue_b, hue_c = QColor("#FF6B81"), QColor("#E11D48"), QColor("#9F1239")
            glow = QColor("#F43F5E")
            label = "БЛОК"

        # Мягкое свечение вокруг кнопки.
        aura = QRadialGradient(QPointF(100, 132), 88)
        aura_alpha = (118 if running else 58) + int(20 * hover)
        aura.setColorAt(0.0, QColor(glow.red(), glow.green(), glow.blue(), aura_alpha))
        aura.setColorAt(0.55, QColor(glow.red(), glow.green(), glow.blue(), int(aura_alpha * 0.35)))
        aura.setColorAt(1.0, QColor(glow.red(), glow.green(), glow.blue(), 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(aura)
        painter.drawEllipse(QPointF(100, 132), 88, 88)

        outline = QPen(QColor("#1B102C"), 1.6)
        outline.setJoinStyle(Qt.RoundJoin)
        hair_grad = QLinearGradient(36, 30, 164, 120)
        hair_grad.setColorAt(0.0, QColor("#A855F7"))
        hair_grad.setColorAt(0.55, QColor("#8B5CF6"))
        hair_grad.setColorAt(1.0, QColor("#EC4899"))

        # Хвостики (pig tails) за головой.
        left_tail = QPainterPath()
        left_tail.moveTo(82, 40)
        left_tail.cubicTo(58, 27, 34, 42, 38, 76)
        left_tail.cubicTo(40, 94, 54, 101, 61, 90)
        left_tail.cubicTo(56, 72, 67, 54, 88, 50)
        left_tail.closeSubpath()
        right_tail = QPainterPath()
        right_tail.moveTo(118, 40)
        right_tail.cubicTo(142, 27, 166, 42, 162, 76)
        right_tail.cubicTo(160, 94, 146, 101, 139, 90)
        right_tail.cubicTo(144, 72, 133, 54, 112, 50)
        right_tail.closeSubpath()
        painter.setPen(outline)
        painter.setBrush(hair_grad)
        painter.drawPath(left_tail)
        painter.drawPath(right_tail)

        # Бантики на хвостиках.
        for bx in (74, 126):
            painter.setPen(QPen(QColor("#FFFFFF"), 1.0))
            painter.setBrush(QColor("#FDE68A"))
            painter.drawEllipse(QPointF(bx, 44), 5.0, 4.0)

        # Голова и лицо.
        face_rect = QRectF(77, 38, 46, 45)
        face_grad = QRadialGradient(QPointF(92, 50), 36)
        face_grad.setColorAt(0.0, QColor("#FFF3EA"))
        face_grad.setColorAt(1.0, QColor("#FFD7C4"))
        painter.setPen(outline)
        painter.setBrush(face_grad)
        painter.drawEllipse(face_rect)

        # Волосы-чёлка.
        bangs = QPainterPath()
        bangs.moveTo(75, 58)
        bangs.cubicTo(76, 33, 124, 33, 125, 58)
        bangs.lineTo(119, 49)
        bangs.lineTo(112, 60)
        bangs.lineTo(105, 47)
        bangs.lineTo(100, 60)
        bangs.lineTo(95, 47)
        bangs.lineTo(88, 60)
        bangs.lineTo(81, 49)
        bangs.closeSubpath()
        painter.setPen(outline)
        painter.setBrush(hair_grad)
        painter.drawPath(bangs)

        # Глаза и выражение лица.
        if running:
            for ex in (90.0, 110.0):
                painter.setPen(outline)
                painter.setBrush(QColor("#FFFFFF"))
                painter.drawEllipse(QPointF(ex, 63), 5.4, 6.2)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#6366F1"))
                painter.drawEllipse(QPointF(ex, 64), 3.2, 3.8)
                painter.setBrush(QColor("#1E1B4B"))
                painter.drawEllipse(QPointF(ex, 64.5), 1.6, 2.0)
                painter.setBrush(QColor(255, 255, 255, 235))
                painter.drawEllipse(QPointF(ex - 1.2, 61.8), 1.25, 1.5)
            # Довольная улыбка.
            painter.setPen(outline)
            painter.setBrush(QColor("#B91C53"))
            smile = QPainterPath()
            smile.moveTo(93.5, 74.5)
            smile.quadTo(100, 83.5, 106.5, 74.5)
            smile.closeSubpath()
            painter.drawPath(smile)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#FB7185"))
            painter.drawEllipse(QPointF(100, 79), 3.1, 1.8)
            # Неоновый блик на щеках и волосах.
            painter.setBrush(QColor(236, 72, 153, 100))
            painter.drawEllipse(QPointF(83, 72), 4.0, 2.2)
            painter.drawEllipse(QPointF(117, 72), 4.0, 2.2)
            painter.setBrush(QColor(255, 255, 255, 190))
            painter.drawEllipse(QPointF(86, 42), 2.1, 1.4)
            # Искорка.
            painter.setPen(QPen(QColor("#A7F3D0"), 1.4))
            for angle in (0.0, math.pi / 2.0):
                dx, dy = 4.0 * math.cos(angle), 4.0 * math.sin(angle)
                painter.drawLine(QPointF(151 - dx, 31 - dy), QPointF(151 + dx, 31 + dy))
        else:
            # Прищуренные глаза, готовится нажать.
            painter.setPen(QPen(QColor("#241533"), 2.2, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(QPointF(84, 62), QPointF(94, 65))
            painter.drawLine(QPointF(116, 62), QPointF(106, 65))
            painter.setPen(QPen(QColor("#241533"), 1.4, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(QPointF(96.5, 76), QPointF(103.5, 76))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(244, 114, 182, 80))
            painter.drawEllipse(QPointF(83, 71), 3.2, 1.8)
            painter.drawEllipse(QPointF(117, 71), 3.2, 1.8)

        button_cy = 135.0 if running else 132.0
        button_r = 50.0
        hand_y = 84.0 if running else 82.0

        # Руки, уходящие за кнопку.
        painter.setPen(QPen(QColor("#F4B8A0"), 5.4, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(82, 74), QPointF(74, hand_y + 2.0))
        painter.drawLine(QPointF(118, 74), QPointF(126, hand_y + 2.0))

        # Большая кнопка.
        button_grad = QRadialGradient(QPointF(100 - button_r * 0.30, button_cy - button_r * 0.34),
                                      button_r * 1.5)
        button_grad.setColorAt(0.0, hue_a)
        button_grad.setColorAt(0.55, hue_b)
        button_grad.setColorAt(1.0, hue_c)
        painter.setPen(QPen(QColor(255, 255, 255, 96), 1.6))
        painter.setBrush(button_grad)
        painter.drawEllipse(QPointF(100, button_cy), button_r, button_r)

        # Внутренний контур и эффект нажатия.
        painter.setBrush(Qt.NoBrush)
        if running:
            painter.setPen(QPen(QColor(255, 255, 255, 110), 2.0))
            painter.drawEllipse(QPointF(100, button_cy + 1.5), button_r - 6.0, button_r - 7.0)
            painter.setPen(QPen(QColor(0, 0, 0, 55), 2.4))
            painter.drawArc(QRectF(100 - button_r + 4, button_cy - button_r + 3,
                                   (button_r - 4) * 2, (button_r - 4) * 2),
                            200 * 16, 140 * 16)
        else:
            painter.setPen(QPen(QColor(0, 0, 0, 64), 2.0))
            painter.drawEllipse(QPointF(100, button_cy), button_r - 6.0, button_r - 6.0)
            painter.setPen(QPen(QColor(255, 255, 255, 85), 1.2))
            painter.drawEllipse(QPointF(100, button_cy), button_r - 1.5, button_r - 1.5)

        # Надпись БЛОК / ПУСК.
        font = QFont("Segoe UI", 16, QFont.ExtraBold)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 1.8)
        painter.setFont(font)
        text_rect = QRectF(100 - button_r, button_cy - button_r, button_r * 2.0, button_r * 2.0)
        painter.setPen(QColor(0, 0, 0, 95))
        painter.drawText(text_rect.translated(0.0, 1.6), Qt.AlignCenter, label)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(text_rect, Qt.AlignCenter, label)

        # Ладошки, занесённые над кнопкой.
        for hx in (74.0, 126.0):
            palm_rect = QRectF(hx - 10.0, hand_y - 7.0, 20.0, 13.5)
            painter.setPen(QPen(QColor("#C98E7B"), 1.3))
            painter.setBrush(QColor("#FFE7D9"))
            painter.drawRoundedRect(palm_rect, 6.0, 6.0)
            painter.setPen(QPen(QColor("#D9A18E"), 1.0))
            painter.drawLine(QPointF(hx - 3.0, hand_y - 2.0), QPointF(hx - 3.0, hand_y + 4.0))
            painter.drawLine(QPointF(hx + 2.0, hand_y - 2.0), QPointF(hx + 2.0, hand_y + 4.0))

        painter.restore()

    def sizeHint(self) -> QSize:
        return QSize(200, 200)
