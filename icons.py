# -*- coding: utf-8 -*-
"""Векторные иконки через QPainter (без системных эмодзи).

Все иконки рисуются на сетке 24×24 с антиалиасингом и чёткой толщиной линии
1.8px (в лог. пикселях), тонируются в цвет текста/акцента напрямую.
"""

import math
import os
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

import config

_ICON_GRID = 24.0
_STROKE = 2.2
_DPR = 2

# Фирменные неоновые градиенты пунктов левого меню
NAV_ACCENTS = {
    "home": ("#00f5d4", "#00d2ff"),
    "presets": ("#a855f7", "#f59e0b"),
    "routes": ("#00f5d4", "#a3e635"),
    "visual": ("#ec4899", "#f43f5e"),
    "telegram": ("#29b6f6", "#38bdf8"),
    "hotkeys": ("#fb923c", "#facc15"),
}


def _pen(p, color, size):
    pen = QPen(QColor(color), _STROKE * _ICON_GRID / float(size))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)


def _circle(p, cx, cy, r, fill=False, color=None):
    if fill:
        p.setBrush(QColor(color) if color else p.pen().brush())
    else:
        p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(cx, cy), r, r)


def _line(p, x1, y1, x2, y2):
    p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def _polyline(p, points):
    path = QPainterPath()
    path.moveTo(QPointF(points[0][0], points[0][1]))
    for x, y in points[1:]:
        path.lineTo(QPointF(x, y))
    p.drawPath(path)


# --------------------------------------------------------------------------- #
#  Рисовальщики фигур (координаты — сетка 24×24)
# --------------------------------------------------------------------------- #

def _home(p):
    _polyline(p, [(3.5, 10.6), (12.0, 3.8), (20.5, 10.6)])
    path = QPainterPath()
    path.moveTo(QPointF(5.4, 9.6))
    path.lineTo(QPointF(5.4, 20.2))
    path.lineTo(QPointF(18.6, 20.2))
    path.lineTo(QPointF(18.6, 9.6))
    p.drawPath(path)
    _line(p, 10.0, 20.2, 10.0, 14.6)
    _line(p, 14.0, 20.2, 14.0, 14.6)
    _line(p, 10.0, 14.6, 14.0, 14.6)


def _diag(p):
    _polyline(p, [(3.0, 12.0), (7.4, 12.0), (9.6, 5.8), (14.2, 18.2), (16.2, 12.0), (21.0, 12.0)])


def _lists(p):
    for y in (6.4, 12.0, 17.6):
        _line(p, 8.8, y, 20.4, y)
    _circle(p, 4.6, 6.4, 1.15, fill=True, color=None)
    _circle(p, 4.6, 12.0, 1.15, fill=True, color=None)
    _circle(p, 4.6, 17.6, 1.15, fill=True, color=None)


def _presets(p):
    path = QPainterPath()
    path.moveTo(QPointF(12.0, 3.4))
    path.lineTo(QPointF(20.8, 8.0))
    path.lineTo(QPointF(12.0, 12.6))
    path.lineTo(QPointF(3.2, 8.0))
    path.closeSubpath()
    p.drawPath(path)
    _polyline(p, [(3.2, 12.4), (12.0, 17.0), (20.8, 12.4)])
    _polyline(p, [(3.2, 16.6), (12.0, 21.2), (20.8, 16.6)])


def _visual(p):
    for y, dot in ((6.6, 9.0), (12.0, 15.0), (17.4, 10.6)):
        _line(p, 3.6, y, 20.4, y)
        _circle(p, dot, y, 2.15, fill=True, color=None)


def _book(p):
    path = QPainterPath()
    path.moveTo(QPointF(12.0, 6.6))
    path.cubicTo(QPointF(10.2, 5.2), QPointF(7.2, 4.6), QPointF(3.8, 5.1))
    path.lineTo(QPointF(3.8, 18.6))
    path.cubicTo(QPointF(7.2, 18.1), QPointF(10.2, 18.7), QPointF(12.0, 20.1))
    path.cubicTo(QPointF(13.8, 18.7), QPointF(16.8, 18.1), QPointF(20.2, 18.6))
    path.lineTo(QPointF(20.2, 5.1))
    path.cubicTo(QPointF(16.8, 4.6), QPointF(13.8, 5.2), QPointF(12.0, 6.6))
    path.closeSubpath()
    p.drawPath(path)
    _line(p, 12.0, 6.6, 12.0, 20.1)


def _refresh(p):
    p.drawArc(QRectF(4.2, 4.2, 15.6, 15.6), 40 * 16, 280 * 16)
    # Стрелка в конце дуги (угол 320°, нижне-правый край)
    angle = math.radians(40 + 280)
    tip = QPointF(12.0 + 7.8 * math.cos(angle), 12.0 - 7.8 * math.sin(angle))
    # tangent ( counterclockwise) on screen: (-sin, -cos)
    tx, ty = -math.sin(angle), -math.cos(angle)
    # normalize already unit
    back_x, back_y = -tx * 3.4, -ty * 3.4
    perp_x, perp_y = ty * 2.6, -tx * 2.6
    _polyline(p, [(tip.x() + back_x + perp_x, tip.y() + back_y + perp_y),
                  (tip.x(), tip.y()),
                  (tip.x() + back_x - perp_x, tip.y() + back_y - perp_y)])


def _gear(p):
    _circle(p, 12.0, 12.0, 3.1)
    for i in range(8):
        angle = math.radians(i * 45.0)
        x1 = 12.0 + 5.1 * math.cos(angle)
        y1 = 12.0 - 5.1 * math.sin(angle)
        x2 = 12.0 + 8.0 * math.cos(angle)
        y2 = 12.0 - 8.0 * math.sin(angle)
        _line(p, x1, y1, x2, y2)


def _minimize(p):
    _line(p, 6.0, 12.0, 18.0, 12.0)


def _maximize(p):
    _polyline(p, [(5.2, 5.2), (18.8, 5.2), (18.8, 18.8), (5.2, 18.8), (5.2, 5.2)])


def _restore(p):
    _polyline(p, [(8.2, 8.2), (18.2, 8.2), (18.2, 18.2), (15.2, 18.2)])
    _polyline(p, [(8.2, 5.8), (5.8, 5.8), (5.8, 15.2), (15.8, 15.2), (15.8, 12.0)])


def _close(p):
    _line(p, 6.4, 6.4, 17.6, 17.6)
    _line(p, 17.6, 6.4, 6.4, 17.6)


def _download(p):
    _polyline(p, [(12.0, 4.2), (12.0, 15.2)])
    _polyline(p, [(7.6, 10.7), (12.0, 15.2), (16.4, 10.7)])
    _line(p, 4.8, 19.6, 19.2, 19.6)


def _send(p):
    path = QPainterPath()
    path.moveTo(QPointF(20.8, 3.4))
    path.lineTo(QPointF(3.6, 10.0))
    path.lineTo(QPointF(9.4, 12.8))
    path.lineTo(QPointF(12.4, 18.6))
    path.closeSubpath()
    p.drawPath(path)
    _line(p, 20.8, 3.4, 9.4, 12.8)


def _telegram(p):
    _polyline(p, [(3.6, 12.0), (20.4, 4.8), (15.6, 20.4), (10.8, 14.4), (20.4, 4.8)])
    _line(p, 10.8, 14.4, 10.8, 20.4)
    _line(p, 10.8, 14.4, 15.6, 12.0)




def _shield(p):
    """Щит Стража подключения (сетка 24×24)."""
    path = QPainterPath()
    path.moveTo(QPointF(12.0, 3.0))
    path.lineTo(QPointF(19.4, 5.7))
    path.lineTo(QPointF(19.0, 12.2))
    path.cubicTo(QPointF(18.7, 16.4), QPointF(15.9, 19.4), QPointF(12.0, 21.2))
    path.cubicTo(QPointF(8.1, 19.4), QPointF(5.3, 16.4), QPointF(5.0, 12.2))
    path.lineTo(QPointF(4.6, 5.7))
    path.closeSubpath()
    p.drawPath(path)
    _polyline(p, [(8.4, 12.2), (11.0, 14.8), (15.7, 9.6)])


def _routes(p):
    """Маршруты: сетевой граф из узлов и связей (сетка 24×24)."""
    _circle(p, 5.0, 6.3, 2.15, fill=False)
    _circle(p, 5.0, 17.7, 2.15, fill=False)
    _circle(p, 19.0, 12.0, 2.35, fill=False)
    _polyline(p, [(7.1, 6.7), (11.0, 8.7), (16.8, 10.9)])
    _polyline(p, [(7.1, 17.3), (11.0, 15.3), (16.7, 13.1)])
    _line(p, 5.0, 8.5, 5.0, 15.5)
    _line(p, 9.8, 12.0, 15.8, 12.0)


def _rocket(p):
    """Ракета обновления (сетка 24×24)."""
    body = QPainterPath()
    body.moveTo(QPointF(12.0, 2.6))
    body.cubicTo(QPointF(15.4, 5.0), QPointF(16.8, 8.6), QPointF(16.6, 13.0))
    body.lineTo(QPointF(15.2, 16.2))
    body.lineTo(QPointF(8.8, 16.2))
    body.lineTo(QPointF(7.4, 13.0))
    body.cubicTo(QPointF(7.2, 8.6), QPointF(8.6, 5.0), QPointF(12.0, 2.6))
    body.closeSubpath()
    p.drawPath(body)
    _polyline(p, [(8.4, 11.4), (4.8, 14.6), (5.2, 17.6), (8.8, 16.0)])
    _polyline(p, [(15.6, 11.4), (19.2, 14.6), (18.8, 17.6), (15.2, 16.0)])
    _circle(p, 12.0, 9.2, 1.75)
    _polyline(p, [(10.2, 17.4), (12.0, 21.4), (13.8, 17.4)])


def _keyboard(p):
    """Клавиатура / горячие клавиши: контур клавиатуры, ряд клавиш и пробел (24×24)."""
    body = QPainterPath()
    body.addRoundedRect(QRectF(2.6, 6.4, 18.8, 11.2), 2.6, 2.6)
    p.drawPath(body)
    # верхний ряд клавиш
    for x in (6.2, 9.0, 11.8, 14.6, 17.4):
        _circle(p, x, 10.1, 0.62, fill=True, color=None)
    # второй ряд: короткие штрихи-клавиши
    for x in (7.4, 12.0, 16.6):
        _line(p, x, 13.0, x + 2.1, 13.0)
    # пробел
    _line(p, 8.0, 15.6, 16.0, 15.6)


_DRAWERS = {
    "home": _home,
    "diag": _diag,
    "lists": _lists,
    "presets": _presets,
    "visual": _visual,
    "book": _book,
    "refresh": _refresh,
    "gear": _gear,
    "minimize": _minimize,
    "maximize": _maximize,
    "restore": _restore,
    "close": _close,
    "download": _download,
    "send": _send,
    "telegram": _telegram,
    "shield": _shield,
    "routes": _routes,
    "rocket": _rocket,
    "hotkeys": _keyboard,
}


def app_icon_pixmap(size: int = 32, icon_path: str = None) -> QPixmap:
    """Загрузить максимальный слой app_icon.ico (256×256) и плавно уменьшить до size."""
    path = icon_path or config.ICON_PATH
    if not path or not os.path.isfile(path):
        return QPixmap()
    icon = QIcon(path)
    pixmap = icon.pixmap(256, 256)
    if pixmap.isNull():
        return QPixmap()
    return pixmap.scaled(int(size), int(size), Qt.KeepAspectRatio, Qt.SmoothTransformation)


@lru_cache(maxsize=256)
def pixmap(name, color="#E8EAF0", size=20):
    """Создать векторную иконку как QPixmap (2× DPR для чёткости)."""
    dpr = 2
    px = int(size * dpr)
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    drawer = _DRAWERS.get(name)
    if drawer is not None:
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        p.scale(px / _ICON_GRID, px / _ICON_GRID)
        _pen(p, color, size)
        drawer(p)
        p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def icon(name, color="#E8EAF0", size=20, active_color=None):
    """QIcon с нормировкой на off/on (выбранные кнопки — белой заливкой)."""
    active_color = active_color or color
    ic = QIcon()
    pm = pixmap(name, color, size)
    ic.addPixmap(pm, QIcon.Mode.Normal, QIcon.State.Off)
    pm_on = pixmap(name, active_color, size)
    ic.addPixmap(pm_on, QIcon.Mode.Normal, QIcon.State.On)
    ic.addPixmap(pm, QIcon.Mode.Active, QIcon.State.Off)
    ic.addPixmap(pm_on, QIcon.Mode.Active, QIcon.State.On)
    return ic


def nav_icon(name, normal_color="#8A90A0", active_color="#FFFFFF", size=18):
    """Иконка пункта бокового меню."""
    return icon(name, normal_color, size, active_color)

# --------------------------------------------------------------------------- #
#  Цветные неоновые иконки навигации (градиент + свечение)
# --------------------------------------------------------------------------- #

@lru_cache(maxsize=128)
def nav_pixmap(name, size=20, glow=False, boost=False):
    """Яркая фирменная иконка вкладки с градиентом и неоновым свечением."""
    accent = NAV_ACCENTS.get(name)
    if not accent:
        return pixmap(name, "#E8EAF0", size)
    drawer = _DRAWERS.get(name)
    if drawer is None:
        return QPixmap()
    px = int(size * _DPR)
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.TextAntialiasing, True)
    p.scale(px / _ICON_GRID, px / _ICON_GRID)

    col_a = QColor(accent[0])
    col_b = QColor(accent[1])
    if boost:
        col_a = col_a.lighter(118)
        col_b = col_b.lighter(118)

    # Мягкое неоновое свечение вокруг линий (несколько полупрозрачных слоёв).
    if glow:
        glow_color = QColor(accent[1])
        for width_px, alpha in ((7.0, 24), (4.8, 48), (3.2, 88)):
            gc = QColor(glow_color)
            gc.setAlpha(alpha)
            pen = QPen(gc, width_px * _ICON_GRID / float(size))
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            drawer(p)

    # Основной контур с фирменным градиентом и увеличенной толщиной.
    grad = QLinearGradient(3.0, 3.0, 21.0, 21.0)
    grad.setColorAt(0.0, col_a)
    grad.setColorAt(0.55, col_a.lighter(108))
    grad.setColorAt(1.0, col_b)
    stroke_px = 2.65 if (glow or boost) else 2.35
    pen = QPen(QBrush(grad), stroke_px * _ICON_GRID / float(size))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    drawer(p)
    p.end()
    pm.setDevicePixelRatio(_DPR)
    return pm


def tray_icon(active: bool = False, autotuning: bool = False) -> QIcon:
    """Иконка трея с цветным индикатором: зелёный/красный/янтарный."""
    color = QColor("#FFC400" if autotuning else ("#00E676" if active else "#FF1744"))
    result = QIcon()
    for size in (16, 20, 24, 32, 48, 64, 128, 256):
        base = app_icon_pixmap(size)
        if base.isNull():
            base = QPixmap(size, size)
            base.fill(Qt.transparent)
        else:
            base = base.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if base.width() != size or base.height() != size:
            canvas = QPixmap(size, size)
            canvas.fill(Qt.transparent)
            cp = QPainter(canvas)
            cp.drawPixmap((size - base.width()) // 2, (size - base.height()) // 2, base)
            cp.end()
            base = canvas
        painter = QPainter(base)
        painter.setRenderHint(QPainter.Antialiasing, True)
        radius = max(2.8, size * 0.245)
        margin = max(0.8, size * 0.045)
        cx = size - radius - margin
        cy = size - radius - margin
        border = max(1.0, size * 0.075)
        painter.setPen(QPen(QColor("#0B0D12"), border))
        painter.setBrush(color)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 95))
        painter.drawEllipse(QPointF(cx - radius * 0.28, cy - radius * 0.30), radius * 0.28, radius * 0.28)
        painter.end()
        result.addPixmap(base)
    return result


def nav_icon(name, normal_color="#8A90A0", active_color="#FFFFFF", size=18, glow=False, boost=False):
    """QIcon пункта меню: цветной неоновый градиент вместо серого контура."""
    if name in NAV_ACCENTS:
        ic = QIcon()
        normal = nav_pixmap(name, size, glow, boost)
        hovered = nav_pixmap(name, size, True, True)
        ic.addPixmap(normal, QIcon.Mode.Normal, QIcon.State.Off)
        ic.addPixmap(hovered, QIcon.Mode.Active, QIcon.State.Off)
        ic.addPixmap(hovered, QIcon.Mode.Normal, QIcon.State.On)
        ic.addPixmap(hovered, QIcon.Mode.Active, QIcon.State.On)
        return ic
    return icon(name, normal_color, size, active_color)
