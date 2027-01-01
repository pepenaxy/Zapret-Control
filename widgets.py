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
from PySide6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QWidget,
)

import icons
import theme
from power_button import PowerButton
from visuals import THEME_ORDER, THEMES


class TitleBar(QWidget):
    """Перетаскиваемый заголовок окна с кнопками свернуть/закрыть (без лишних иконок)."""

    minimize_clicked = Signal()
    maximize_clicked = Signal()
    double_clicked = Signal()
    close_clicked = Signal()
    gear_clicked = Signal()
    diag_clicked = Signal()
    update_clicked = Signal()

    def __init__(self, title: str, version: str = "", with_gear: bool = False,
                 with_diag: bool = False, with_maximize: bool = False, parent=None):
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
        self.update_btn.setFocusPolicy(Qt.NoFocus)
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
            self.diag_btn.setFocusPolicy(Qt.NoFocus)
            self.diag_btn.clicked.connect(self.diag_clicked.emit)
            layout.addWidget(self.diag_btn)

        # Старая иконка настроек/шестерёнки в TitleBar удалена: в окне остаётся
        # только одна шестерёнка ⚙ в правой части HUD-плашки.
        self.gear_btn = None

        self.max_btn = None

        self.min_btn = QPushButton()
        self.min_btn.setObjectName("titleBtn")
        self.min_btn.setIcon(icons.icon("minimize", "#C9CEDB", 18))
        self.min_btn.setIconSize(QSize(18, 18))
        self.min_btn.setFixedSize(30, 30)
        self.min_btn.setCursor(Qt.PointingHandCursor)
        self.min_btn.setToolTip("Свернуть")
        self.min_btn.setFocusPolicy(Qt.NoFocus)
        self.min_btn.clicked.connect(self.minimize_clicked.emit)
        layout.addWidget(self.min_btn)

        if with_maximize:
            self.max_btn = QPushButton()
            self.max_btn.setObjectName("titleBtn")
            self.max_btn.setIcon(icons.icon("maximize", "#C9CEDB", 18))
            self.max_btn.setIconSize(QSize(18, 18))
            self.max_btn.setFixedSize(30, 30)
            self.max_btn.setCursor(Qt.PointingHandCursor)
            self.max_btn.setToolTip("Развернуть")
            self.max_btn.setFocusPolicy(Qt.NoFocus)
            self.max_btn.clicked.connect(self.maximize_clicked.emit)
            layout.addWidget(self.max_btn)

        self.close_btn = QPushButton()
        self.close_btn.setObjectName("closeBtn")
        self.close_btn.setIcon(icons.icon("close", "#C9CEDB", 18))
        self.close_btn.setIconSize(QSize(18, 18))
        self.close_btn.setFixedSize(30, 30)
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.setToolTip("Закрыть")
        self.close_btn.setFocusPolicy(Qt.NoFocus)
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
            win = self.window()
            if win.isMaximized() or win.isFullScreen() or getattr(win, "_custom_maximized", False):
                event.accept()
                return
            win.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.double_clicked.emit()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def set_maximized(self, maximized: bool) -> None:
        if self.max_btn is None:
            return
        self.max_btn.setIcon(icons.icon("restore" if maximized else "maximize", "#C9CEDB", 18))
        self.max_btn.setToolTip("Восстановить" if maximized else "Развернуть")

    def show_update(self, version: str) -> None:
        self.update_btn.setIcon(icons.icon("download", "#FFFFFF", 14))
        self.update_btn.setIconSize(QSize(14, 14))
        self.update_btn.setText(version)
        self.update_btn.setVisible(True)

    def hide_update(self) -> None:
        self.update_btn.setVisible(False)


class _LegacyPowerButton(QWidget):
    """Устаревшая реализация (оставлена для совместимости исходников).

    Отрисовка идёт через QPainter с частотой ~30 FPS (QTimer, 33 мс). Слои:
      * мягкое пульсирующее свечение вокруг кнопки;
      * при включённой службе — расходящиеся круговые волны (ripple) и
        вращающееся неоновое кольцо-дуга энергии;
      * переливающийся конический градиент диска + радиальный блик и рамка;
      * при наведении — плавное увеличение масштаба и яркости свечения.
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

    # --- Тема и состояние -----------------------------------------------------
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
            light_boost = 146
        else:
            base = QColor(self._accent)
            base2 = QColor(self._accent2)
            glow = QColor(self._glow)
            light_boost = 132
        if not base.isValid():
            base = QColor(theme.DEFAULT_ACCENT)
        if not base2.isValid():
            base2 = QColor(theme.DEFAULT_ACCENT2)
        if not glow.isValid():
            glow = QColor(base)

        radius = self.DIAMETER / 2.0
        gr, gg, gb = glow.red(), glow.green(), glow.blue()

        # При наведении вся композиция плавно увеличивается вокруг центра.
        scale = 1.0 + 0.055 * hover
        painter.save()
        painter.translate(cx, cy)
        painter.scale(scale, scale)
        painter.translate(-cx, -cy)

        # 1) Пульсирующее внешнее свечение -------------------------------------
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

        # 2) Расходящиеся волны-ripple при включённой службе --------------------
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

        # 3) Вращающееся неоновое кольцо-дуга энергии ---------------------------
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

            # Светящаяся точка-искра на конце основной дуги.
            tip_angle = math.radians(spin + 150.0)
            tip_x = cx + ring_r * math.cos(tip_angle)
            tip_y = cy - ring_r * math.sin(tip_angle)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, 225))
            painter.drawEllipse(QPointF(tip_x, tip_y), 2.4, 2.4)

        # 4) Диск с переливающимся коническим градиентом ------------------------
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

        # Объёмный радиальный блик поверх диска.
        highlight = QRadialGradient(
            QPointF(cx - radius * 0.32, cy - radius * 0.36), radius * 1.45
        )
        highlight.setColorAt(0.0, QColor(255, 255, 255, int(82 + 28 * hover)))
        highlight.setColorAt(0.40, QColor(255, 255, 255, 0))
        highlight.setColorAt(1.0, QColor(0, 0, 0, 52))
        painter.setBrush(highlight)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        # Тонкая светлая рамка и внутренний контур.
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, int(42 + 34 * hover)), 1.3))
        painter.drawEllipse(QPointF(cx, cy), radius - 1.0, radius - 1.0)
        painter.setPen(QPen(QColor(255, 255, 255, int(22 + 18 * hover)), 1.0))
        painter.drawEllipse(QPointF(cx, cy), radius - 6.5, radius - 6.5)

        # 5) Подпись -------------------------------------------------------------
        font = QFont("Segoe UI", 13, QFont.DemiBold)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 1.0)
        painter.setFont(font)
        text = "ВЫКЛЮЧИТЬ" if self._running else "ВКЛЮЧИТЬ"
        text_rect = QRectF(cx - radius, cy - radius, radius * 2.0, radius * 2.0)
        painter.setPen(QColor(0, 0, 0, 105))
        painter.drawText(text_rect.translated(0.0, 1.3), Qt.AlignCenter, text)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(text_rect, Qt.AlignCenter, text)

        painter.restore()
        painter.end()

    def sizeHint(self) -> QSize:
        return QSize(200, 200)


# Совместимое имя для старых импортов.
GlowButton = PowerButton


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
        on_values = {"on", "вкл", "да", "yes", "true", "enabled", "loaded", "включено"}
        off_values = {"off", "выкл", "нет", "no", "false", "disabled", "none", "выключено"}
        for value, label in options:
            btn = QPushButton(label)
            btn.setObjectName("segBtn")
            btn.setCheckable(True)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            btn.setMinimumHeight(30)
            low_value = str(value).strip().lower()
            low_label = str(label).strip().lower()
            if low_value in on_values or low_label in on_values or low_label == "да":
                btn.setProperty("stateRole", "on")
            elif low_value in off_values or low_label in off_values or low_label == "нет":
                btn.setProperty("stateRole", "off")
            else:
                btn.setProperty("stateRole", "")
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


class ToggleSwitch(QWidget):
    """Компактный анимированный тумблер (ползунок) для главного экрана."""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setFixedSize(46, 24)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self._checked = bool(checked)
        self._offset = 1.0 if checked else 0.0
        self._hover = False
        self._accent = QColor(theme.DEFAULT_ACCENT)
        self._off_color = QColor(theme.DANGER)
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def _get_offset(self) -> float:
        return self._offset

    def _set_offset(self, value: float) -> None:
        self._offset = max(0.0, min(1.0, float(value)))
        self.update()

    offset = Property(float, _get_offset, _set_offset)

    def set_accent(self, color_hex: str) -> None:
        color = QColor(color_hex or "")
        if color.isValid():
            self._accent = color
            self.update()

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool, emit: bool = False) -> None:
        checked = bool(checked)
        changed = checked != self._checked
        self._checked = checked
        target = 1.0 if checked else 0.0
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(target)
        self._anim.start()
        if emit and changed:
            self.toggled.emit(checked)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.setChecked(not self._checked, emit=True)
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        radius = rect.height() / 2.0

        if self._checked:
            track = QColor(self._accent)
            track.setAlpha(200)
            border = QColor(255, 255, 255, 140 if self._hover else 100)
        else:
            track = QColor(self._off_color)
            track.setAlpha(150)
            border = QColor(255, 220, 220, 135 if self._hover else 85)

        painter.setBrush(track)
        painter.setPen(QPen(border, 1.2))
        painter.drawRoundedRect(rect, radius, radius)

        knob_r = radius - 3.0
        x = knob_r + 3.0 + self._offset * (w - 2.0 * (knob_r + 3.0))
        cy = h / 2.0
        glow_color = self._accent if self._checked else self._off_color
        glow = QRadialGradient(QPointF(x, cy), knob_r * 2.1)
        glow.setColorAt(0.0, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), 110))
        glow.setColorAt(1.0, QColor(glow_color.red(), glow_color.green(), glow_color.blue(), 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(x, cy), knob_r * 2.0, knob_r * 2.0)
        painter.setPen(QPen(QColor(0, 0, 0, 70), 1.0))
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QPointF(x, cy), knob_r, knob_r)
        painter.end()

class AutostartSwitch(QWidget):
    """Тумблер «Автозапуск» с надписями ВКЛ/ВЫКЛ прямо внутри ползунка.

    Слева — подпись «Автозапуск», справа — овальный трек с бегунком.
    Во включённом состоянии трек зелёный, бегунок справа, а в свободной
    левой части трека горит «ВКЛ»; в выключенном — бегунок слева и
    «ВЫКЛ» в правой части трека. Ширина подписи считается по метрикам
    шрифта, поэтому текст никогда не наезжает на переключатель.
    """

    toggled = Signal(bool)

    TRACK_W = 66
    TRACK_H = 24
    KNOB = 18
    PAD = 3
    CAPTION = "Автозапуск"

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self._checked = bool(checked)
        self._accent = QColor(theme.DEFAULT_ACCENT)
        self._caption_font = QFont("Segoe UI", 8, QFont.DemiBold)
        self._track_font = QFont("Segoe UI", 7, QFont.ExtraBold)
        self._hover = False
        self._knob_pos = 1.0 if self._checked else 0.0

        self.setFixedHeight(28)
        self._fit_width()
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self._anim = QPropertyAnimation(self, b"knobPos", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.InOutCubic)

    # --- размеры и геометрия --------------------------------------------------
    def _caption_width(self) -> int:
        return QFontMetrics(self._caption_font).horizontalAdvance(self.CAPTION)

    def _fit_width(self) -> None:
        width = 2 + self._caption_width() + 8 + self.TRACK_W + 2
        self.setFixedSize(width, 28)

    def _track_rect(self) -> QRectF:
        return QRectF(self.width() - 2 - self.TRACK_W, (self.height() - self.TRACK_H) / 2.0,
                      float(self.TRACK_W), float(self.TRACK_H))

    # --- анимация бегунка -----------------------------------------------------
    def _get_knob_pos(self) -> float:
        return self._knob_pos

    def _set_knob_pos(self, value: float) -> None:
        self._knob_pos = max(0.0, min(1.0, float(value)))
        self.update()

    knobPos = Property(float, _get_knob_pos, _set_knob_pos)

    def set_accent(self, color_hex: str) -> None:
        color = QColor(color_hex or "")
        if color.isValid():
            self._accent = color
            self.update()

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool, emit: bool = False) -> None:
        checked = bool(checked)
        changed = checked != self._checked
        self._checked = checked
        target = 1.0 if checked else 0.0
        if self.isVisible() and changed:
            self._anim.stop()
            self._anim.setStartValue(self._knob_pos)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._knob_pos = target
        self.update()
        if emit and changed:
            self.toggled.emit(checked)

    # --- мышь -----------------------------------------------------------------
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.isEnabled() and self.rect().contains(event.position().toPoint()):
            self.setChecked(not self._checked, emit=True)
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    # --- отрисовка ------------------------------------------------------------
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        enabled = self.isEnabled()
        pos = self._get_knob_pos()
        on = pos > 0.5

        # Подпись слева (по реальной ширине текста — без наезда на трек).
        painter.setFont(self._caption_font)
        painter.setPen(QColor("#C9CEDB") if enabled else QColor("#646B7A"))
        cap_rect = QRectF(2.0, 0.0, float(self._caption_width()) + 1.0, h)
        painter.drawText(cap_rect, Qt.AlignVCenter | Qt.AlignLeft, self.CAPTION)

        track = self._track_rect()
        radius = track.height() / 2.0

        # Трек: зелёный градиент во включённом состоянии, тёмное стекло — в выключенном.
        if on:
            grad = QLinearGradient(track.topLeft(), track.bottomRight())
            top = QColor("#34D399") if enabled else QColor("#1F6E5A")
            bottom = QColor("#059669") if enabled else QColor("#175245")
            if pos < 1.0:
                mix = 1.0 - pos
                top = QColor(int(34 + (40 - 34) * mix), int(211 + (46 - 211) * mix), int(153 + (58 - 153) * mix))
                bottom = QColor(int(5 + (16 - 5) * mix), int(150 + (22 - 150) * mix), int(105 + (32 - 105) * mix))
            grad.setColorAt(0.0, top)
            grad.setColorAt(1.0, bottom)
            if enabled:
                glow = QRadialGradient(track.center(), track.width() * 0.58)
                glow.setColorAt(0.0, QColor(16, 185, 129, 60))
                glow.setColorAt(1.0, QColor(16, 185, 129, 0))
                painter.setPen(Qt.NoPen)
                painter.setBrush(glow)
                painter.drawEllipse(track.center(), track.width() * 0.56, track.height() * 0.82)
            painter.setPen(QPen(QColor(110, 231, 183, 200 if enabled else 110), 1.0))
            painter.setBrush(grad)
        else:
            fill_alpha = 26 if enabled else 14
            border_alpha = (78 if self._hover else 40) if enabled else 22
            painter.setPen(QPen(QColor(255, 255, 255, border_alpha), 1.0))
            painter.setBrush(QColor(255, 255, 255, fill_alpha))
        painter.drawRoundedRect(track, radius, radius)

        # Надпись внутри трека — в свободной от бегунка части.
        free_x = track.left() + self.PAD
        free_w = track.width() - self.PAD * 2 - self.KNOB
        text_rect = QRectF(free_x + self.KNOB, track.top(), free_w, track.height()) if not on else \
            QRectF(free_x, track.top(), free_w, track.height())
        painter.setFont(self._track_font)
        if on:
            text_color = QColor("#04231A") if enabled else QColor("#0D3B2E")
            painter.setPen(text_color)
            painter.drawText(text_rect, Qt.AlignCenter, "ВКЛ")
        else:
            text_color = QColor("#C9CEDB") if enabled else QColor("#5A6170")
            painter.setPen(text_color)
            painter.drawText(text_rect, Qt.AlignCenter, "ВЫКЛ")

        # Бегунок.
        knob_d = float(self.KNOB)
        knob_x = track.left() + self.PAD + pos * (track.width() - self.PAD * 2 - knob_d)
        knob_rect = QRectF(knob_x, track.top() + (track.height() - knob_d) / 2.0, knob_d, knob_d)
        knob_grad = QLinearGradient(knob_rect.topLeft(), knob_rect.bottomRight())
        if enabled:
            knob_grad.setColorAt(0.0, QColor("#FFFFFF"))
            knob_grad.setColorAt(1.0, QColor("#D7DEEA"))
        else:
            knob_grad.setColorAt(0.0, QColor("#8B93A3"))
            knob_grad.setColorAt(1.0, QColor("#6B7280"))
        painter.setPen(QPen(QColor(6, 30, 24, 70), 1.0))
        painter.setBrush(knob_grad)
        painter.drawEllipse(knob_rect.adjusted(0.5, 0.5, -0.5, -0.5))
        painter.end()

class NeonProgressBar(QWidget):
    """Анимированная неоновая полоса прогресса (30 FPS) с shimmer-бликом.

    * плавная интерполяция заполнения между целевыми значениями;
    * бегущий световой блик вдоль заполненной части;
    * мягкое свечение по краям и подпись с процентами 0–100%.
    """

    def __init__(self, accent: str = "#00f5d4", accent2: str = "#00d2ff", parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumHeight(0)
        self.setMaximumHeight(0)
        self.setVisible(False)
        self._accent = QColor(accent)
        self._accent2 = QColor(accent2)
        self._value = 0.0
        self._target = 0.0
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 FPS
        self._timer.timeout.connect(self._tick)

    def sizeHint(self) -> QSize:
        return QSize(200, 22)

    def set_colors(self, accent: str, accent2: str) -> None:
        c1, c2 = QColor(accent or ""), QColor(accent2 or "")
        if c1.isValid():
            self._accent = c1
        if c2.isValid():
            self._accent2 = c2
        self.update()

    def reset(self) -> None:
        self._value = 0.0
        self._target = 0.0
        self._phase = 0.0
        self.update()

    def set_target(self, value: int, animate: bool = True) -> None:
        self._target = max(0.0, min(100.0, float(value)))
        if not animate:
            self._value = self._target
        if self.isVisible() and not self._timer.isActive():
            self._timer.start()
        self.update()

    def value(self) -> float:
        return self._value

    def showEvent(self, event):
        super().showEvent(event)
        if not self._timer.isActive():
            self._timer.start()
        self.update()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def _tick(self) -> None:
        diff = self._target - self._value
        if abs(diff) < 0.35 or (self._target >= 100.0 and self._value >= 98.4):
            self._value = self._target
        else:
            self._value += diff * 0.16
        self._phase = (self._phase + 0.022) % 1.0
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        w, h = float(self.width()), float(self.height())
        if w <= 4 or h <= 2:
            painter.end()
            return
        bar_h = min(14.0, max(6.0, h - 8.0))
        top = (h - bar_h) / 2.0
        track = QRectF(3.0, top, w - 6.0, bar_h)
        radius = bar_h / 2.0

        # Дорожка.
        painter.setPen(QPen(QColor(self._accent.red(), self._accent.green(), self._accent.blue(), 135), 1.0))
        painter.setBrush(QColor(8, 11, 18, 225))
        painter.drawRoundedRect(track, radius, radius)

        value = max(0.0, min(100.0, self._value))
        if value > 0.0:
            fill_w = track.width() * value / 100.0
            fill_w = max(fill_w, bar_h)
            fill = QRectF(track.x(), track.y(), min(fill_w, track.width()), track.height())

            # Мягкое свечение вокруг заполненной части.
            painter.setBrush(Qt.NoBrush)
            for extra, alpha in ((4.0, 22), (2.6, 46), (1.2, 86)):
                gc = QColor(self._accent2)
                gc.setAlpha(alpha)
                pen = QPen(gc, extra * 2.0)
                pen.setCapStyle(Qt.RoundCap)
                painter.setPen(pen)
                painter.drawRoundedRect(fill, radius, radius)

            clip = QPainterPath()
            clip.addRoundedRect(fill, radius, radius)
            painter.save()
            painter.setClipPath(clip)
            grad = QLinearGradient(track.left(), 0.0, track.right(), 0.0)
            grad.setColorAt(0.0, self._accent.lighter(110))
            grad.setColorAt(0.55, self._accent2)
            grad.setColorAt(1.0, QColor("#34D399"))
            painter.fillRect(fill, QBrush(grad))

            # Бегущий светящийся блик (shimmer) вдоль заполненной части.
            band_w = max(46.0, track.width() * 0.18)
            band_x = fill.left() - band_w + (fill.width() + band_w * 2.0) * self._phase
            shimmer = QLinearGradient(band_x, 0.0, band_x + band_w, 0.0)
            shimmer.setColorAt(0.0, QColor(255, 255, 255, 0))
            shimmer.setColorAt(0.45, QColor(255, 255, 255, 120))
            shimmer.setColorAt(0.5, QColor(255, 255, 255, 215))
            shimmer.setColorAt(0.55, QColor(255, 255, 255, 120))
            shimmer.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.fillRect(QRectF(band_x, fill.top(), band_w, fill.height()), QBrush(shimmer))

            # Пульсирующее свечение на переднем крае заполнения.
            pulse = 0.55 + 0.45 * math.sin(self._phase * math.tau * 2.0)
            edge_x = fill.right()
            edge = QRadialGradient(QPointF(edge_x, track.center().y()), bar_h * 1.6)
            ec = QColor(self._accent2).lighter(150)
            edge.setColorAt(0.0, QColor(ec.red(), ec.green(), ec.blue(), int(180 * pulse)))
            edge.setColorAt(0.5, QColor(ec.red(), ec.green(), ec.blue(), int(70 * pulse)))
            edge.setColorAt(1.0, QColor(ec.red(), ec.green(), ec.blue(), 0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(edge))
            painter.drawEllipse(QPointF(edge_x, track.center().y()), bar_h * 1.6, bar_h * 1.6)
            painter.restore()

            painter.setPen(QPen(QColor(255, 255, 255, 60), 1.0))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(fill.adjusted(0.5, 0.5, -0.5, -0.5), max(1.0, radius - 0.5), max(1.0, radius - 0.5))

        # Подпись с процентами.
        text = f"{int(round(value))}%"
        font = QFont("Segoe UI", max(7, int(round(bar_h * 0.58))), QFont.ExtraBold)
        painter.setFont(font)
        painter.setPen(QColor(0, 0, 0, 150))
        painter.drawText(track.translated(0.0, 1.0), Qt.AlignCenter, text)
        painter.setPen(QColor(255, 255, 255, 238))
        painter.drawText(track, Qt.AlignCenter, text)
        painter.end()
