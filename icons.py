# -*- coding: utf-8 -*-
"""Векторные иконки через QPainter (без системных эмодзи).

Все иконки рисуются на сетке 24×24 с антиалиасингом и чёткой толщиной линии
1.8px (в лог. пикселях), тонируются в цвет текста/акцента напрямую.
"""

import math
import os
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

import config

_ICON_GRID = 24.0
_STROKE = 1.8


def _pen(p, color, size):
    pen = QPen(QColor(color), _STROKE * _ICON_GRID / float(size))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)


def _circle(p, cx, cy, r, fill=False, color=None):
    if fill:
        p.setBrush(QColor(color) if color else QColor(p.pen().color()))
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


def _ai(p):
    path = QPainterPath()
    path.addRoundedRect(QRectF(3.4, 4.6, 17.2, 12.6), 4.0, 4.0)
    p.drawPath(path)
    _polyline(p, [(8.2, 17.2), (7.6, 20.8), (11.2, 17.2)])
    star = QPainterPath()
    star.moveTo(QPointF(12.0, 7.8))
    star.lineTo(QPointF(12.8, 9.9))
    star.lineTo(QPointF(14.9, 10.7))
    star.lineTo(QPointF(12.8, 11.5))
    star.lineTo(QPointF(12.0, 13.6))
    star.lineTo(QPointF(11.2, 11.5))
    star.lineTo(QPointF(9.1, 10.7))
    star.lineTo(QPointF(11.2, 9.9))
    star.closeSubpath()
    p.drawPath(star)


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


_DRAWERS = {
    "home": _home,
    "diag": _diag,
    "lists": _lists,
    "presets": _presets,
    "ai": _ai,
    "visual": _visual,
    "book": _book,
    "refresh": _refresh,
    "gear": _gear,
    "minimize": _minimize,
    "close": _close,
    "download": _download,
    "send": _send,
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
