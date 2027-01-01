# -*- coding: utf-8 -*-
"""Встроенное модальное окно-памятка «Как заполнять список» (рисуется через QPainter)."""

import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QDialog, QFrame, QPushButton, QSizePolicy, QVBoxLayout

import config
import visuals
from visuals import NeonPanel
from widgets import TitleBar


class HelpCanvas(QFrame):
    """Схема-памятка: адресная строка браузера -> домен -> список -> сохранение."""

    def __init__(self, accent: str, parent=None):
        super().__init__(parent)
        self._accent = QColor(accent)
        self.setMinimumHeight(370)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def _accent_alpha(self, alpha: int) -> QColor:
        c = QColor(self._accent)
        c.setAlpha(alpha)
        return c

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        w = float(self.width())
        x0, x1 = 24.0, w - 24.0
        cw = x1 - x0
        mut = QColor("#8A90A0")
        txt = QColor("#E8EAF0")
        bad = QColor("#F87171")
        good = QColor("#34D399")
        y = 10.0

        f_step = QFont("Segoe UI", 10, QFont.DemiBold)
        f_small = QFont("Segoe UI", 8)
        f_bar = QFont("Segoe UI", 10)
        f_bar_bold = QFont("Segoe UI", 10, QFont.Bold)
        f_mono = QFont("Consolas")
        f_mono.setStyleHint(QFont.Monospace)
        f_mono.setPixelSize(13)
        f_btn = QFont("Segoe UI", 9, QFont.DemiBold)

        # --- Шаг 1: адресная строка браузера -----------------------------------
        painter.setFont(f_step)
        painter.setPen(txt)
        painter.drawText(
            QRectF(x0, y, cw, 22), Qt.AlignLeft | Qt.AlignVCenter,
            "1.  Скопируйте домен из адресной строки браузера",
        )
        y += 30.0

        bar = QRectF(x0, y, cw, 42.0)
        path = QPainterPath()
        path.addRoundedRect(bar, 12.0, 12.0)
        painter.setPen(QPen(QColor(255, 255, 255, 44), 1.0))
        painter.setBrush(QColor(12, 14, 20, 235))
        painter.drawPath(path)

        # Замок
        lx, ly = x0 + 20.0, y + 21.0
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(mut, 1.6))
        painter.drawArc(QRectF(lx - 5.0, ly - 12.0, 10.0, 12.0), 0, 180 * 16)
        painter.setPen(Qt.NoPen)
        painter.setBrush(mut)
        painter.drawRoundedRect(QRectF(lx - 6.0, ly - 6.0, 12.0, 10.0), 2.0, 2.0)

        # Сегменты адреса
        fm_bar = QFontMetrics(f_bar)
        cur = x0 + 38.0
        base_y = y + 27.0
        for text, kind in (("https://", "bad"), ("site.com", "good"), ("/watch?v=abc123&t=10s", "bad")):
            wseg = fm_bar.horizontalAdvance(text)
            if kind == "good":
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(16, 185, 129, 52))
                painter.drawRoundedRect(QRectF(cur - 4.0, y + 7.0, wseg + 8.0, 28.0), 7.0, 7.0)
                painter.setFont(f_bar_bold)
                painter.setPen(good)
                painter.drawText(QPointF(cur, base_y), text)
                painter.setFont(f_bar)
            else:
                painter.setPen(bad)
                painter.drawText(QPointF(cur, base_y), text)
                painter.setPen(QPen(bad, 1.5))
                painter.drawLine(QPointF(cur, base_y - 4.0), QPointF(cur + wseg, base_y - 4.0))
            cur += wseg
        y += 48.0

        painter.setFont(f_small)
        painter.setPen(mut)
        painter.drawText(
            QRectF(x0 + 2.0, y, cw, 18.0), Qt.AlignLeft | Qt.AlignVCenter,
            "Нужен только домен site.com — без https:// и без пути после «/»",
        )
        y += 24.0

        # Стрелка вниз
        cx = x0 + cw / 2.0
        painter.setPen(QPen(self._accent, 2.0))
        painter.drawLine(QPointF(cx, y), QPointF(cx, y + 16.0))
        painter.drawLine(QPointF(cx, y + 16.0), QPointF(cx - 5.0, y + 10.0))
        painter.drawLine(QPointF(cx, y + 16.0), QPointF(cx + 5.0, y + 10.0))
        y += 28.0

        # --- Шаг 2: список ------------------------------------------------------
        painter.setFont(f_step)
        painter.setPen(txt)
        painter.drawText(
            QRectF(x0, y, cw, 22.0), Qt.AlignLeft | Qt.AlignVCenter,
            "2.  Вставьте домен в список с новой строки",
        )
        y += 28.0

        lst = QRectF(x0, y, cw, 94.0)
        lpath = QPainterPath()
        lpath.addRoundedRect(lst, 10.0, 10.0)
        painter.setPen(QPen(QColor(255, 255, 255, 40), 1.0))
        painter.setBrush(QColor(14, 16, 22, 235))
        painter.drawPath(lpath)

        painter.setFont(f_mono)
        fm_mono = QFontMetrics(f_mono)
        lx2 = x0 + 16.0
        painter.setPen(mut)
        painter.drawText(QPointF(lx2, y + 24.0), "domain.example.abc")
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._accent_alpha(44))
        painter.drawRoundedRect(QRectF(x0 + 8.0, y + 34.0, cw - 16.0, 26.0), 6.0, 6.0)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(QPointF(lx2, y + 52.0), "site.com")
        cur_x = lx2 + fm_mono.horizontalAdvance("site.com") + 3.0
        painter.setPen(QPen(self._accent, 1.6))
        painter.drawLine(QPointF(cur_x, y + 38.0), QPointF(cur_x, y + 56.0))
        painter.setPen(mut)
        painter.drawText(QPointF(lx2, y + 78.0), "example.com")
        y += 104.0

        # --- Шаг 3: кнопка сохранения ------------------------------------------
        painter.setFont(f_step)
        painter.setPen(txt)
        painter.drawText(
            QRectF(x0, y, cw, 22.0), Qt.AlignLeft | Qt.AlignVCenter,
            "3.  Нажмите «Сохранить и перезапустить службу»",
        )
        y += 28.0

        btn = QRectF(x0, y, cw, 38.0)
        painter.setPen(QPen(self._accent_alpha(170), 1.2))
        painter.setBrush(self._accent_alpha(44))
        painter.drawRoundedRect(btn, 11.0, 11.0)
        painter.setFont(f_btn)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(btn, Qt.AlignCenter, "Сохранить и перезапустить службу")
        painter.end()


class HelpDialog(QDialog):
    """Модальное окно-справка «Как заполнять список»."""

    def __init__(self, accent: str, theme_id: str, animated: bool = True, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(440, 508)
        self.setWindowTitle(f"Как заполнять список — {config.APP_NAME}")
        if os.path.isfile(config.ICON_PATH):
            self.setWindowIcon(QIcon(config.ICON_PATH))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        root = NeonPanel(theme_id, animated, self)
        outer.addWidget(root)

        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        title_bar = TitleBar("Как заполнять список", "", with_gear=False)
        title_bar.close_clicked.connect(self.reject)
        root_layout.addWidget(title_bar)

        content = QVBoxLayout()
        content.setContentsMargins(18, 2, 18, 14)
        content.setSpacing(10)
        root_layout.addLayout(content, 1)

        self.canvas = HelpCanvas(accent)
        content.addWidget(self.canvas, 1)

        ok_btn = QPushButton("Понятно")
        ok_btn.setObjectName("accent")
        ok_btn.setCursor(Qt.PointingHandCursor)
        ok_btn.clicked.connect(self.accept)
        content.addWidget(ok_btn)
