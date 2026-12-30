# -*- coding: utf-8 -*-
"""Кастомные виджеты: заголовок, кнопка питания с неоновым ореолом, переключатели, выбор темы и акцента."""

import math

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QElapsedTimer,
    QEvent,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QWidget,
)

import icons
import theme
from visuals import THEME_ORDER, THEMES


class TitleBar(QWidget):
    """Перетаскиваемый заголовок окна с кнопками свернуть/закрыть, диагностики и настроек."""

    minimize_clicked = Signal()
    close_clicked = Signal()
    gear_clicked = Signal()
    diag_clicked = Signal()
    update_clicked = Signal()

    def __init__(self, title: str, version: str = "", with_gear: bool = False,
                 with_diag: bool = False, parent=None):
        super().__init__(parent)
        self.setFixedHeight(46)
        self._drag_offset = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 6, 10, 0)
        layout.setSpacing(8)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("appTitle")
        layout.addWidget(self.title_label)

        self.version_label = QLabel(version)
        self.version_label.setObjectName("versionChip")
        self.version_label.setVisible(bool(version))
        layout.addWidget(self.version_label)

        layout.addStretch(1)

        self.update_btn = QPushButton("")
        self.update_btn.setObjectName("updateChip")
        self.update_btn.setCursor(Qt.PointingHandCursor)
        self.update_btn.setToolTip("Доступно обновление — нажмите, чтобы установить")
        self.update_btn.setVisible(False)
        self.update_btn.clicked.connect(self.update_clicked.emit)
        layout.addWidget(self.update_btn)

        self.diag_btn = None
        if with_diag:
            self.diag_btn = QPushButton()
            self.diag_btn.setObjectName("diagBtn")
            self.diag_btn.setIcon(icons.icon("diag", "#C9CEDB", 18))
            self.diag_btn.setIconSize(QSize(18, 18))
            self.diag_btn.setFixedSize(30, 30)
            self.diag_btn.setCursor(Qt.PointingHandCursor)
            self.diag_btn.setToolTip("Диагностика и Логи")
            self.diag_btn.clicked.connect(self.diag_clicked.emit)
            layout.addWidget(self.diag_btn)

        self.gear_btn = None
        if with_gear:
            self.gear_btn = QPushButton()
            self.gear_btn.setObjectName("gearBtn")
            self.gear_btn.setIcon(icons.icon("gear", "#C9CEDB", 18))
            self.gear_btn.setIconSize(QSize(18, 18))
            self.gear_btn.setFixedSize(30, 30)
            self.gear_btn.setCursor(Qt.PointingHandCursor)
            self.gear_btn.setToolTip("Доп. настройки")
            self.gear_btn.clicked.connect(self.gear_clicked.emit)
            layout.addWidget(self.gear_btn)

        self.min_btn = QPushButton()
        self.min_btn.setObjectName("titleBtn")
        self.min_btn.setIcon(icons.icon("minimize", "#C9CEDB", 18))
        self.min_btn.setIconSize(QSize(18, 18))
        self.min_btn.setFixedSize(30, 30)
        self.min_btn.setCursor(Qt.PointingHandCursor)
        self.min_btn.setToolTip("Свернуть")
        self.min_btn.clicked.connect(self.minimize_clicked.emit)
        layout.addWidget(self.min_btn)

        self.close_btn = QPushButton()
        self.close_btn.setObjectName("closeBtn")
        self.close_btn.setIcon(icons.icon("close", "#C9CEDB", 17))
        self.close_btn.setIconSize(QSize(17, 17))
        self.close_btn.setFixedSize(30, 30)
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.setToolTip("Закрыть")
        self.close_btn.clicked.connect(self.close_clicked.emit)
        layout.addWidget(self.close_btn)

    # --- Перетаскивание окна -------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def show_update(self, version: str) -> None:
        self.update_btn.setIcon(icons.icon("download", "#FFFFFF", 14))
        self.update_btn.setIconSize(QSize(14, 14))
        self.update_btn.setText(version)
        self.update_btn.setVisible(True)

    def hide_update(self) -> None:
        self.update_btn.setVisible(False)


class GlowButton(QWidget):
    """Крупная круглая кнопка ВКЛЮЧИТЬ/ВЫКЛЮЧИТЬ с пульсирующим неоновым ореолом.

    Ореол — QGraphicsDropShadowEffect; радиус размытия плавно пульсирует
    через QPropertyAnimation, цвет берётся из активной темы/акцента.
    """

    clicked = Signal()

    DIAMETER = 136
    GLOW_RADIUS = 96
    HALO_DURATION_MS = 2400

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(200, 200)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self._running = False
        self._clickable = True
        self._hover = 0.0
        self._pulse = 0.0

        self._accent = QColor(theme.DEFAULT_ACCENT)
        self._accent2 = QColor(theme.DEFAULT_ACCENT2)
        self._glow = QColor(theme.DEFAULT_ACCENT)

        self._halo = QGraphicsDropShadowEffect(self)
        self._halo.setOffset(0.0, 0.0)
        self._halo.setBlurRadius(30.0)
        self._halo.setColor(QColor(self._glow))
        self.setGraphicsEffect(self._halo)

        self._halo_anim = QPropertyAnimation(self._halo, b"blurRadius", self)
        self._halo_anim.setDuration(self.HALO_DURATION_MS)
        self._halo_anim.setLoopCount(-1)
        self._halo_anim.setEasingCurve(QEasingCurve.InOutSine)

        self._hover_anim = QPropertyAnimation(self, b"hover", self)
        self._hover_anim.setDuration(180)
        self._hover_anim.setEasingCurve(QEasingCurve.OutCubic)

        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(40)
        self._pulse_timer.timeout.connect(self._tick_pulse)
        self._clock = QElapsedTimer()

        self._restart_halo()

    # --- Свойства анимации ----------------------------------------------------
    def _get_hover(self) -> float:
        return self._hover

    def _set_hover(self, value: float) -> None:
        self._hover = float(value)
        self.update()

    hover = Property(float, _get_hover, _set_hover)

    # --- Тема -----------------------------------------------------------------
    def set_theme(self, theme_dict: dict) -> None:
        self._accent = QColor(theme_dict.get("accent", theme.DEFAULT_ACCENT))
        self._accent2 = QColor(theme_dict.get("accent2", theme.DEFAULT_ACCENT2))
        self._glow = QColor(theme_dict.get("glow", theme_dict.get("accent", theme.DEFAULT_ACCENT)))
        self._restart_halo()
        self.update()

    def _halo_color(self) -> QColor:
        color = QColor(self._glow)
        color.setAlpha(235 if self._running else 115)
        return color

    def _restart_halo(self) -> None:
        self._halo.setColor(self._halo_color())
        low, high = (46.0, 88.0) if self._running else (14.0, 30.0)
        self._halo_anim.stop()
        self._halo_anim.setStartValue(low)
        self._halo_anim.setKeyValueAt(0.5, high)
        self._halo_anim.setEndValue(low)
        self._halo_anim.start()

    # --- Состояние -------------------------------------------------------------
    def set_running(self, running: bool) -> None:
        if self._running == running:
            return
        self._running = running
        if running:
            self._clock.start()
            self._pulse_timer.start()
        else:
            self._pulse_timer.stop()
            self._pulse = 0.0
        self._restart_halo()
        self.update()

    def set_clickable(self, clickable: bool) -> None:
        self._clickable = clickable
        self.setCursor(Qt.PointingHandCursor if clickable else Qt.ArrowCursor)

    def _tick_pulse(self) -> None:
        if not self._clock.isValid():
            self._clock.start()
        phase = (self._clock.elapsed() % 2600) / 2600.0
        self._pulse = 0.5 + 0.5 * math.sin(phase * 2.0 * math.pi)
        self.update()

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
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        if self._running:
            base = QColor(self._accent)
            base2 = QColor(self._accent2)
            glow_strength = 0.56 + 0.20 * self._pulse
        else:
            base = QColor(theme.BLUE)
            base2 = QColor("#1E40AF")
            glow_strength = 0.42
        glow_strength = min(1.0, glow_strength + 0.16 * self._hover)

        outer = QRadialGradient(QPointF(cx, cy), self.GLOW_RADIUS)
        outer.setColorAt(0.0, QColor(base.red(), base.green(), base.blue(), int(150 * glow_strength)))
        outer.setColorAt(0.55, QColor(base.red(), base.green(), base.blue(), int(72 * glow_strength)))
        outer.setColorAt(0.82, QColor(base.red(), base.green(), base.blue(), int(26 * glow_strength)))
        outer.setColorAt(1.0, QColor(base.red(), base.green(), base.blue(), 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(outer)
        painter.drawEllipse(QPointF(cx, cy), self.GLOW_RADIUS, self.GLOW_RADIUS)

        radius = self.DIAMETER / 2.0
        disc = QRadialGradient(QPointF(cx - 20, cy - 26), radius * 1.9)
        light = base.lighter(int(132 + 16 * self._hover))
        dark = base2.darker(int(112 + 8 * self._hover))
        disc.setColorAt(0.0, light)
        disc.setColorAt(0.55, base)
        disc.setColorAt(1.0, dark)
        painter.setBrush(disc)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        ring = QColor(255, 255, 255, int(40 + 30 * self._hover))
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(ring, 1.2))
        painter.drawEllipse(QPointF(cx, cy), radius - 1.2, radius - 1.2)

        font = QFont("Segoe UI", 13, QFont.DemiBold)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 1.0)
        painter.setFont(font)
        painter.setPen(QColor("#FFFFFF"))
        text = "ВЫКЛЮЧИТЬ" if self._running else "ВКЛЮЧИТЬ"
        painter.drawText(
            QRectF(cx - radius, cy - radius, radius * 2, radius * 2),
            Qt.AlignCenter,
            text,
        )
        painter.end()

    def sizeHint(self) -> QSize:
        return QSize(200, 200)


class SegmentedControl(QFrame):
    """Переключатель-«капсула»: сегменты делят ширину поровну, активный залит акцентом."""

    changed = Signal(str)

    def __init__(self, options: list, parent=None):
        """options: [(value, label), ...]"""
        super().__init__(parent)
        self.setObjectName("seg")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._buttons = {}
        self._labels = {}
        self._value = options[0][0] if options else ""

        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        for value, label in options:
            btn = QPushButton(label)
            btn.setObjectName("segBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            btn.setMinimumHeight(30)
            btn.clicked.connect(lambda _checked=False, v=value: self._on_click(v))
            layout.addWidget(btn)
            self._buttons[value] = btn
            self._labels[value] = label
        self._sync_button_widths()
        self.set_value(self._value, emit=False)

    def _sync_button_widths(self) -> None:
        """Равная минимальная ширина сегментов с запасом под «Обычный» и масштаб шрифта."""
        if not self._buttons:
            return
        self.ensurePolished()
        max_text = 0
        for btn in self._buttons.values():
            btn.ensurePolished()
            fm = QFontMetrics(btn.font())
            max_text = max(max_text, fm.horizontalAdvance(btn.text()))
        seg_width = max_text + 34
        for btn in self._buttons.values():
            btn.setMinimumWidth(seg_width)
        count = len(self._buttons)
        total = seg_width * count + 2 * (count - 1) + 8
        self.setMinimumWidth(max(total, self.minimumWidth()))

    def _on_click(self, value: str) -> None:
        if value == self._value:
            self.set_value(value, emit=False)
            return
        self.set_value(value, emit=True)

    def set_value(self, value: str, emit: bool = False) -> None:
        if value not in self._buttons:
            return
        changed = value != self._value
        self._value = value
        for key, btn in self._buttons.items():
            btn.setChecked(key == value)
        if emit and changed:
            self.changed.emit(value)

    def value(self) -> str:
        return self._value

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_button_widths()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.StyleChange, QEvent.FontChange, QEvent.Polish):
            QTimer.singleShot(0, self._sync_button_widths)

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        return QSize(max(hint.width(), self.minimumWidth()), max(hint.height(), 36))


class ThemeOption(QWidget):
    """Кнопка-пресет темы: градиентная точка + название, с подсветкой выбора."""

    clicked = Signal(str)

    def __init__(self, theme_id: str, title: str, color_a: str, color_b: str, parent=None):
        super().__init__(parent)
        self._id = theme_id
        self._title = title
        self._c1 = QColor(color_a)
        self._c2 = QColor(color_b)
        self._checked = False
        self._hover = False
        self.setFixedHeight(36)
        self.setMinimumWidth(120)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)

    def theme_id(self) -> str:
        return self._id

    def set_checked(self, checked: bool) -> None:
        if self._checked != checked:
            self._checked = checked
            self.update()

    def is_checked(self) -> bool:
        return self._checked

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self._id)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)

        if self._checked:
            bg = QColor(self._c1)
            bg.setAlpha(46)
            border = QColor(self._c1)
            border.setAlpha(235)
        elif self._hover:
            bg = QColor(self._c1)
            bg.setAlpha(24)
            border = QColor(self._c1)
            border.setAlpha(120)
        else:
            bg = QColor(14, 16, 22, 185)
            border = QColor(theme.BORDER)

        painter.setBrush(bg)
        painter.setPen(QPen(border, 1.3 if self._checked else 1.0))
        painter.drawRoundedRect(rect, 10.0, 10.0)

        cy = h / 2.0
        dot = QLinearGradient(11.0, cy - 6.0, 23.0, cy + 6.0)
        dot.setColorAt(0.0, self._c1)
        dot.setColorAt(1.0, self._c2)
        painter.setPen(Qt.NoPen)
        painter.setBrush(dot)
        painter.drawEllipse(QPointF(17.0, cy), 6.5, 6.5)

        font = QFont("Segoe UI", 9, QFont.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor("#FFFFFF") if self._checked else QColor("#C9CEDB"))
        painter.drawText(
            QRectF(32.0, 0.0, w - 36.0, h),
            Qt.AlignVCenter | Qt.AlignLeft,
            self._title,
        )
        painter.end()


class ThemePicker(QWidget):
    """Сетка 2x2 из четырёх цветовых пресетов фона."""

    changed = Signal(str)

    def __init__(self, theme_id: str = None, parent=None):
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self._options = {}
        for index, tid in enumerate(THEME_ORDER):
            data = THEMES[tid]
            option = ThemeOption(tid, data["title"], data["accent"], data["accent2"])
            option.clicked.connect(self._on_click)
            grid.addWidget(option, index // 2, index % 2)
            self._options[tid] = option
        self._value = theme_id if theme_id in self._options else THEME_ORDER[0]
        self.set_value(self._value, emit=False)

    def _on_click(self, theme_id: str) -> None:
        if theme_id == self._value:
            return
        self.set_value(theme_id, emit=True)

    def set_value(self, theme_id: str, emit: bool = False) -> None:
        if theme_id not in self._options:
            return
        changed = theme_id != self._value
        self._value = theme_id
        for key, option in self._options.items():
            option.set_checked(key == theme_id)
        if emit and changed:
            self.changed.emit(theme_id)

    def value(self) -> str:
        return self._value


class AccentDot(QWidget):
    """Круглая кнопка выбора цвета акцента."""

    clicked = Signal(str)

    def __init__(self, color_hex: str, name: str = "", parent=None):
        super().__init__(parent)
        self._hex = color_hex.upper()
        self._color = QColor(color_hex)
        self._name = name
        self._selected = False
        self._hover = False
        self.setFixedSize(26, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(name)
        self.setAttribute(Qt.WA_Hover, True)

    def hex_color(self) -> str:
        return self._hex

    def set_selected(self, selected: bool) -> None:
        if self._selected != selected:
            self._selected = selected
            self.update()

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self._hex)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        cx, cy = self.width() / 2.0, self.height() / 2.0

        if self._selected:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 235), 1.6))
            painter.drawEllipse(QPointF(cx, cy), 12.3, 12.3)
        elif self._hover:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 90), 1.2))
            painter.drawEllipse(QPointF(cx, cy), 12.0, 12.0)

        # Круг цвета с лёгким градиентом объёма
        grad = QRadialGradient(QPointF(cx - 3.0, cy - 3.5), 14.0)
        grad.setColorAt(0.0, self._color.lighter(135))
        grad.setColorAt(0.6, self._color)
        grad.setColorAt(1.0, self._color.darker(120))
        painter.setPen(Qt.NoPen)
        painter.setBrush(grad)
        painter.drawEllipse(QPointF(cx, cy), 9.4, 9.4)
        painter.end()


class AccentPicker(QWidget):
    """Ряд круглых кнопок-пресетов цвета + кнопка выбора своего цвета."""

    changed = Signal(str)
    custom_clicked = Signal()

    def __init__(self, presets: list, button_text: str = "Свой цвет", parent=None):
        """presets: [(name, hex), ...]"""
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self._dots = {}
        for name, color_hex in presets:
            dot = AccentDot(color_hex, name)
            dot.clicked.connect(self._on_dot)
            layout.addWidget(dot)
            self._dots[color_hex.upper()] = dot
        layout.addStretch(1)
        self.custom_btn = QPushButton(button_text)
        self.custom_btn.setObjectName("chipBtn")
        self.custom_btn.setCursor(Qt.PointingHandCursor)
        self.custom_btn.setToolTip("Выбрать любой оттенок через системный диалог")
        self.custom_btn.clicked.connect(self.custom_clicked.emit)
        layout.addWidget(self.custom_btn)
        self._value = ""

    def _on_dot(self, color_hex: str) -> None:
        self.changed.emit(color_hex)

    def set_value(self, effective_hex: str) -> None:
        """Подсветить пресет, совпадающий с эффективным цветом акцента."""
        self._value = (effective_hex or "").upper()
        for hex_key, dot in self._dots.items():
            dot.set_selected(hex_key == self._value)
        is_custom = bool(self._value) and self._value not in self._dots
        self.custom_btn.setProperty("customActive", is_custom)
        self.custom_btn.style().unpolish(self.custom_btn)
        self.custom_btn.style().polish(self.custom_btn)

    def value(self) -> str:
        return self._value
