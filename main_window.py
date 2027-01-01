# -*- coding: utf-8 -*-
"""Главное окно Zapret Control: единое окно 880x640 с левой боковой панелью.

Основные вкладки (QStackedWidget): Главная, Пресеты, Оформление, Telegram.
Технические разделы (Списки и Стратегии, Диагностика и Сеть, Система и
Установка) находятся в модальном окне «Центр управления» под шестерёнкой (⚙).
Сворачиваемое левое меню, HUD-главная с Цензор-тян, живой пинг, Watchdog
службы, выбор стратегии из трея, автозапуск с Автонастройкой, два канала
обновлений (движок zapret и оболочка .exe).
"""

import os
import re
import time

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QParallelAnimationGroup,
    QPropertyAnimation,
    QSettings,
    QSize,
    QThread,
    QTimer,
    Qt,
    QUrl,
    Signal,
)
from PySide6.QtGui import QDesktopServices, QFontMetrics, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

import autostart
import autotest
import bat_parser
import config
import icons
import install_manager
import services
import theme
import updater
import visuals
from control_center import ControlCenterDialog
from diagnostics_page import PING_TARGETS, probe_service
from logger import log_event
from update_dialog import UpdateDialog
from visuals import NeonPanel
from widgets import AutostartSwitch, NeonProgressBar, PowerButton, TitleBar
from window_identity import apply_taskbar_identity


class Worker(QThread):
    """Фоновая операция с прогрессом и результатом."""

    succeeded = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            result = self._fn(self.progress.emit)
        except Exception as exc:  # noqa: BLE001 — текст ошибки показывается в UI
            self.failed.emit(str(exc))
        else:
            self.succeeded.emit(result)


class MainWindow(QWidget):
    NAV_ITEMS = [
        ("Главная", "home"),
        ("Пресеты", "presets"),
        ("Оформление", "visual"),
        ("Telegram", "telegram"),
    ]

    SIDEBAR_EXPANDED_WIDTH = 225
    SIDEBAR_COLLAPSED_WIDTH = 78

    def __init__(self, start_minimized: bool = False, start_autostart: bool = False):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedSize(880, 640)
        self.setWindowTitle(config.APP_NAME)
        if os.path.isfile(config.ICON_PATH):
            self.setWindowIcon(QIcon(config.ICON_PATH))

        self._settings = QSettings("MultiTool", "ZapretControl")
        self._migrate_old_settings()
        self._local_version = config.read_local_version()
        self._profiles = config.find_profiles()
        self._selected_profile = self._initial_profile()
        self._active_profile = ""
        self._running = False
        self._busy = False
        self._polling = False
        self._engine_update = None
        self._shell_update = None
        self._workers = []
        self._message_token = 0
        self._allow_close = False
        self._start_autostart = bool(start_autostart)
        self._tray_notified = False
        self._tray = None
        self._tray_menu = None
        self._tray_strategy_menu = None
        self._hide_anim = None
        self._control_center = None
        self._watchdog_failures = 0
        self._watchdog_restart_at = 0.0
        self._ping_busy = False
        self._ping_worker = None
        self._telegram_connect_pending = False
        self._autotest_percent = 0
        self._autotest_anim = None
        self._nav_hover = {}

        try:
            updater.cleanup_stale_update()
        except Exception:  # noqa: BLE001 — остаточный файл не должен мешать запуску
            pass

        self._visual = visuals.load_settings()
        self._theme_id = self._visual["theme"]
        self._animated = bool(self._visual["animated"])
        self._accent = self._visual.get("accent", "")
        self._sidebar_collapsed = bool(self._visual.get("sidebar_collapsed", False))
        self._sidebar_anim = None
        self._autostart_enabled = False
        self._autostart_busy = False

        self._build_ui()
        self._apply_state(False, initial=True)
        self._setup_tray()
        self._apply_app_theme()
        self._sync_hud_metrics()

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(2000)
        self._poll_timer.timeout.connect(self._poll_status)
        self._poll_timer.start()

        self._ping_timer = QTimer(self)
        self._ping_timer.setInterval(15000)
        self._ping_timer.timeout.connect(self._refresh_ping)
        self._ping_timer.start()

        QTimer.singleShot(200, self._poll_status)
        QTimer.singleShot(900, self._refresh_ping)
        QTimer.singleShot(400, self._refresh_autostart_state)
        QTimer.singleShot(600, self._check_updates_async)
        QTimer.singleShot(1200, self._ensure_engine_async)
        QTimer.singleShot(1500, self._refresh_shortcuts_async)
        if self._start_autostart:
            # Даём сетевой карте подняться после входа в Windows.
            QTimer.singleShot(3000, self._start_autostart_autotune)

        # Иконка в панели задач: окно объявляет свой AppUserModelID и RelaunchIconResource.
        apply_taskbar_identity(int(self.winId()))

    def _migrate_old_settings(self) -> None:
        if self._settings.value("profile", ""):
            return
        old = QSettings("MultiTool", "ServiceControl")
        old_profile = str(old.value("profile", "") or "")
        if old_profile:
            self._settings.setValue("profile", old_profile)

    # ------------------------------------------------------------------ UI ---
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        root = NeonPanel(
            self._theme_id, self._animated, self,
            accent_override=self._accent,
            snow=bool(self._visual.get("snow", False)),
        )
        self.root_panel = root
        outer.addWidget(root)

        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # --- Левая боковая панель (сворачиваемая) ---------------------------------
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        self.sidebar = sidebar
        side = QVBoxLayout(sidebar)
        self._side_layout = side
        side.setContentsMargins(14, 16, 14, 14)
        side.setSpacing(8)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(8)
        self._brand_row = brand_row
        self.brand_icon = QLabel()
        self.brand_icon.setFixedSize(30, 30)
        self.brand_icon.setAlignment(Qt.AlignCenter)
        pixmap = icons.app_icon_pixmap(28)
        if not pixmap.isNull():
            self.brand_icon.setPixmap(pixmap)
        self.brand_text = QWidget()
        self.brand_text.setAttribute(Qt.WA_TranslucentBackground, True)
        brand_text_layout = QVBoxLayout(self.brand_text)
        brand_text_layout.setContentsMargins(0, 0, 0, 0)
        brand_text_layout.setSpacing(0)
        self.brand_title = QLabel(config.APP_NAME)
        self.brand_title.setObjectName("sideTitle")
        self.brand_version = QLabel(f"v{config.SHELL_VERSION}")
        self.brand_version.setObjectName("sideVersion")
        brand_text_layout.addWidget(self.brand_title)
        brand_text_layout.addWidget(self.brand_version)
        self.sidebar_toggle_btn = QPushButton("◀")
        self.sidebar_toggle_btn.setObjectName("sidebarToggle")
        self.sidebar_toggle_btn.setFixedSize(28, 28)
        self.sidebar_toggle_btn.setCursor(Qt.PointingHandCursor)
        self.sidebar_toggle_btn.setToolTip("Свернуть меню")
        self.sidebar_toggle_btn.clicked.connect(self._toggle_sidebar)
        brand_row.addWidget(self.brand_icon)
        brand_row.addWidget(self.brand_text, 1)
        brand_row.addWidget(self.sidebar_toggle_btn)
        side.addLayout(brand_row)
        side.addSpacing(10)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons = []
        for index, (label, key) in enumerate(self.NAV_ITEMS):
            btn = QPushButton(label)
            btn.setObjectName("navBtn")
            btn.setCheckable(True)
            btn.setProperty("navKey", key)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setIcon(icons.nav_pixmap(key, 20, False, False))
            btn.setIconSize(QSize(20, 20))
            btn.installEventFilter(self)
            btn.clicked.connect(lambda _checked=False, idx=index: self.show_page(idx))
            self._nav_group.addButton(btn, index)
            side.addWidget(btn)
            self._nav_buttons.append(btn)
            self._nav_hover[index] = False

        side.addStretch(1)
        self.sign_label = QLabel("by Hussein")
        self.sign_label.setObjectName("sidebarSign")
        side.addWidget(self.sign_label)

        root_layout.addWidget(sidebar)

        # --- Правая часть: верхняя панель + страницы -------------------------------
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)

        self.title_bar = TitleBar(self.NAV_ITEMS[0][0], "", with_gear=False, with_diag=False)
        self.title_bar.minimize_clicked.connect(self.showMinimized)
        self.title_bar.close_clicked.connect(self._quit)
        self.title_bar.update_clicked.connect(self._install_update)
        right.addWidget(self.title_bar)

        self.stack = QStackedWidget()
        self.stack.setObjectName("pages")
        self.stack.setAttribute(Qt.WA_TranslucentBackground, True)
        right.addWidget(self.stack, 1)
        root_layout.addLayout(right, 1)

        # Страницы: 4 основные вкладки; технические разделы — в «Центре управления»
        from presets_page import PresetsPage
        from telegram_page import TelegramPage
        from visual_page import VisualPage

        self.home_page = self._build_home_page()
        self.presets_page = PresetsPage()
        self.presets_page.settings_applied.connect(self._poll_status)
        self.visual_page = VisualPage(self._visual)
        self.visual_page.visual_changed.connect(self._on_visual_changed)
        self.telegram_page = TelegramPage()
        self.telegram_page.manager.status_changed.connect(self._on_telegram_status_changed)
        self.telegram_page.manager.link_updated.connect(self._on_telegram_link_updated)
        self.telegram_page.manager.download_finished.connect(self._on_telegram_download_finished)

        self.stack.addWidget(self.home_page)
        self.stack.addWidget(self.presets_page)
        self.stack.addWidget(self.visual_page)
        self.stack.addWidget(self.telegram_page)
        self._update_telegram_indicator()

        self._nav_buttons[0].setChecked(True)
        self.stack.setCurrentIndex(0)
        self._set_sidebar_collapsed(self._sidebar_collapsed, animate=False, save=False)
        self._refresh_nav_icons()

    def eventFilter(self, obj, event):
        if obj in self._nav_buttons:
            index = self._nav_buttons.index(obj)
            if event.type() == QEvent.Type.Enter:
                self._nav_hover[index] = True
                self._refresh_nav_icons()
            elif event.type() == QEvent.Type.Leave:
                self._nav_hover[index] = False
                self._refresh_nav_icons()
        return super().eventFilter(obj, event)

    def _refresh_nav_icons(self) -> None:
        for index, btn in enumerate(self._nav_buttons):
            if index >= len(self.NAV_ITEMS):
                break
            key = self.NAV_ITEMS[index][1]
            active = btn.isChecked() or self._nav_hover.get(index, False)
            btn.setIcon(QIcon(icons.nav_pixmap(key, 20, active, active)))

    def _base_theme_colors(self) -> dict:
        return visuals.theme_colors(self._theme_id, self._accent)

    def _build_home_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("page")
        page.setAttribute(Qt.WA_TranslucentBackground, True)
        content = QVBoxLayout(page)
        content.setContentsMargins(22, 6, 22, 18)
        content.setSpacing(10)

        colors = self._base_theme_colors()

        # --- Верхняя панель HUD -------------------------------------------------
        hud = QFrame()
        hud.setObjectName("hudBar")
        hud.setFixedHeight(58)
        hud_layout = QHBoxLayout(hud)
        hud_layout.setContentsMargins(8, 8, 6, 8)
        hud_layout.setSpacing(5)

        self.strategy_badge = QLabel("Стратегия —")
        self.strategy_badge.setObjectName("hudBadge")
        self.strategy_badge.setFixedHeight(28)
        self.strategy_badge.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        hud_layout.addWidget(self.strategy_badge)

        self.hud_status = QLabel("● Проверка…")
        self.hud_status.setObjectName("hudStatus")
        self.hud_status.setFixedHeight(28)
        self.hud_status.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        self.hud_status.setProperty("state", "off")
        hud_layout.addWidget(self.hud_status)

        hud_layout.addStretch(1)

        self.autostart_switch = AutostartSwitch(False)
        self.autostart_switch.set_accent(colors["accent"])
        self.autostart_switch.setEnabled(False)
        self.autostart_switch.setToolTip("Автозапуск с Windows: НЕТ")
        self.autostart_switch.toggled.connect(self._on_home_autostart_toggled)
        hud_layout.addWidget(self.autostart_switch)

        divider = QFrame()
        divider.setFixedSize(1, 26)
        divider.setStyleSheet("background: rgba(255,255,255,28); border: none;")
        hud_layout.addWidget(divider)

        self.telegram_dot = QLabel("●")
        self.telegram_dot.setObjectName("telegramDot")
        self.telegram_dot.setStyleSheet(f"color: {theme.DANGER};")
        hud_layout.addWidget(self.telegram_dot)
        self.telegram_hud_label = QLabel("Telegram")
        self.telegram_hud_label.setObjectName("hintText")
        self.telegram_hud_label.setToolTip("Локальный прокси Telegram: остановлен")
        hud_layout.addWidget(self.telegram_hud_label)

        self.hud_tg_btn = QPushButton("ВКЛ")
        self.hud_tg_btn.setObjectName("hudTgBtn")
        self.hud_tg_btn.setProperty("state", "off")
        self.hud_tg_btn.setFixedSize(50, 28)
        self.hud_tg_btn.setCursor(Qt.PointingHandCursor)
        self.hud_tg_btn.setFocusPolicy(Qt.NoFocus)
        self.hud_tg_btn.setToolTip("Быстрое подключение Telegram через локальный прокси tglock")
        self.hud_tg_btn.clicked.connect(self._on_hud_telegram_clicked)
        hud_layout.addWidget(self.hud_tg_btn)

        self.hud_gear_btn = QPushButton("⚙")
        self.hud_gear_btn.setObjectName("hudGear")
        self.hud_gear_btn.setFixedSize(34, 34)
        self.hud_gear_btn.setCursor(Qt.PointingHandCursor)
        self.hud_gear_btn.setFocusPolicy(Qt.NoFocus)
        self.hud_gear_btn.setToolTip("Центр управления: Списки и Стратегии, Диагностика, Система")
        self.hud_gear_btn.clicked.connect(lambda: self._open_control_center(0))
        hud_layout.addWidget(self.hud_gear_btn)
        content.addWidget(hud)

        # --- Центральная сцена --------------------------------------------------
        center = QVBoxLayout()
        center.setContentsMargins(0, 0, 0, 0)
        center.setSpacing(4)
        center.addStretch(1)

        self.power_btn = PowerButton()
        self.power_btn.set_theme(colors)
        self.power_btn.set_style(self._visual.get("power_style", visuals.DEFAULT_POWER_STYLE))
        self.power_btn.clicked.connect(self._on_toggle)
        center.addWidget(self.power_btn, 0, Qt.AlignHCenter)
        center.addStretch(1)
        content.addLayout(center, 1)

        # --- Анимированная неоновая полоса прогресса Автонастройки (30 FPS) ---
        self.autotest_progress = NeonProgressBar(colors["accent"], colors["accent2"])
        self.autotest_progress.setObjectName("autotestBar")
        self.autotest_progress.setMinimumHeight(0)
        self.autotest_progress.setMaximumHeight(0)
        self.autotest_progress.setVisible(False)
        content.addWidget(self.autotest_progress)

        # --- Нижняя панель: Автонастройка + живой пинг --------------------------
        bar = QFrame()
        bar.setObjectName("telemetryBar")
        bar.setFixedHeight(58)
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(12, 8, 12, 8)
        bar_layout.setSpacing(12)

        self.test_btn = QPushButton("Автонастройка")
        self.test_btn.setObjectName("compactBtn")
        self.test_btn.setCursor(Qt.PointingHandCursor)
        self.test_btn.setFocusPolicy(Qt.NoFocus)
        self.test_btn.setToolTip("Автоматически подобрать и применить лучшую стратегию")
        self.test_btn.clicked.connect(self._on_autotest)
        bar_layout.addWidget(self.test_btn)

        bar_layout.addStretch(1)

        ping_frame = QFrame()
        ping_frame.setObjectName("pingBar")
        ping_layout = QHBoxLayout(ping_frame)
        ping_layout.setContentsMargins(12, 4, 12, 4)
        ping_layout.setSpacing(16)
        self.ping_labels = {}
        for name, _urls in PING_TARGETS:
            item = QHBoxLayout()
            item.setSpacing(5)
            dot = QLabel("●")
            dot.setObjectName("telegramDot")
            dot.setStyleSheet(f"color: {theme.MUTED};")
            name_label = QLabel(name)
            name_label.setObjectName("pingName")
            value_label = QLabel("— мс")
            value_label.setObjectName("pingValue")
            value_label.setProperty("state", "idle")
            item.addWidget(dot)
            item.addWidget(name_label)
            item.addWidget(value_label)
            ping_layout.addLayout(item)
            self.ping_labels[name] = (dot, value_label)
        bar_layout.addWidget(ping_frame)
        content.addWidget(bar)

        return page

    # ------------------------------------------------------- HUD / стратегии ---
    def _set_hud_status(self, running: bool, text: str = None) -> None:
        state = "on" if running else "off"
        label_text = text if text is not None else ("● Работает" if running else "● Остановлена")
        if hasattr(self, "hud_status") and self.hud_status.width() > 30:
            label_text = self._elide_hud_text(label_text)
        self.hud_status.setText(label_text)
        self.hud_status.setProperty("state", state)
        self.hud_status.setToolTip("Служба zapret: " + ("работает" if running else "остановлена"))
        self.hud_status.style().unpolish(self.hud_status)
        self.hud_status.style().polish(self.hud_status)
        self.hud_status.update()

    def _set_autostart_visual(self, enabled: bool) -> None:
        self._autostart_enabled = bool(enabled)
        self.autostart_switch.blockSignals(True)
        self.autostart_switch.setChecked(self._autostart_enabled, emit=False)
        self.autostart_switch.blockSignals(False)
        self.autostart_switch.setToolTip(
            "Автозапуск с Windows: " + ("ДА" if self._autostart_enabled else "НЕТ")
        )

    # ------------------------------------------------------------- сайдбар ---
    def _toggle_sidebar(self) -> None:
        self._set_sidebar_collapsed(not self._sidebar_collapsed, animate=True, save=True)

    def _set_sidebar_collapsed(self, collapsed: bool, animate: bool = True,
                               save: bool = True) -> None:
        collapsed = bool(collapsed)
        self._sidebar_collapsed = collapsed
        target = self.SIDEBAR_COLLAPSED_WIDTH if collapsed else self.SIDEBAR_EXPANDED_WIDTH
        self.brand_text.setVisible(not collapsed)
        self.sign_label.setVisible(not collapsed)
        self._brand_row.setSpacing(4 if collapsed else 8)
        if collapsed:
            self._side_layout.setContentsMargins(8, 14, 8, 12)
        else:
            self._side_layout.setContentsMargins(14, 16, 14, 14)
        self.sidebar_toggle_btn.setText("☰" if collapsed else "◀")
        self.sidebar_toggle_btn.setToolTip("Развернуть меню" if collapsed else "Свернуть меню")
        for btn, (label, _key) in zip(self._nav_buttons, self.NAV_ITEMS):
            btn.setText("" if collapsed else label)
            btn.setToolTip(label if collapsed else "")
            btn.setProperty("collapsed", "true" if collapsed else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            btn.update()

        if animate and self.isVisible():
            if self._sidebar_anim is not None:
                self._sidebar_anim.stop()
            group = QParallelAnimationGroup(self)
            start_width = self.sidebar.width()
            for prop in (b"minimumWidth", b"maximumWidth"):
                anim = QPropertyAnimation(self.sidebar, prop, self)
                anim.setDuration(220)
                anim.setStartValue(start_width)
                anim.setEndValue(target)
                anim.setEasingCurve(QEasingCurve.InOutCubic)
                group.addAnimation(anim)
            self._sidebar_anim = group
            group.start()
        else:
            self.sidebar.setMinimumWidth(target)
            self.sidebar.setMaximumWidth(target)

        if save:
            self._visual["sidebar_collapsed"] = collapsed
            visuals.save_settings(dict(self._visual))
            log_event("Боковое меню " + ("свёрнуто" if collapsed else "развёрнуто"), "info")

    def show_page(self, index: int) -> None:
        if index < 0 or index >= self.stack.count():
            return
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self._nav_buttons):
            btn.setChecked(i == index)
        self._refresh_nav_icons()
        self.title_bar.title_label.setText(self.NAV_ITEMS[index][0])
        if index == 1:
            self.presets_page.refresh()
        elif index == 3:
            self.telegram_page.refresh_local_ip()
            self._update_telegram_indicator()

    def center_on_screen(self) -> None:
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.move(geo.center().x() - self.width() // 2, geo.center().y() - self.height() // 2)

    # ---------------------------------------------------------------- трей ---
    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self._tray = None
            return
        icon = QIcon(config.ICON_PATH) if os.path.isfile(config.ICON_PATH) else self.windowIcon()
        tray = QSystemTrayIcon(icon, self)
        tray.setToolTip(config.APP_NAME)

        menu = QMenu(self)
        act_open = menu.addAction("Открыть Zapret Control")
        act_open.triggered.connect(self.show_from_tray)
        act_toggle = menu.addAction("Включить / Выключить службу")
        act_toggle.triggered.connect(self._on_toggle)
        self._tray_strategy_menu = menu.addMenu("Стратегия")
        self._rebuild_tray_strategy_menu()
        act_diag = menu.addAction("Диагностика и Сеть")
        act_diag.triggered.connect(self._open_diagnostics)
        menu.addSeparator()
        act_quit = menu.addAction("Полный выход")
        act_quit.triggered.connect(self._real_quit)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()

        self._tray = tray
        self._tray_menu = menu
        self._sync_tray_strategy_menu()

    def _rebuild_tray_strategy_menu(self) -> None:
        submenu = self._tray_strategy_menu
        if submenu is None:
            return
        submenu.clear()
        labels = bat_parser.strategy_labels(self._profiles)
        for name in self._profiles:
            action = submenu.addAction(labels.get(name, name))
            action.setCheckable(True)
            action.setData(name)
            action.setToolTip(name)
            action.triggered.connect(lambda _checked=False, p=name: self._on_tray_strategy_selected(p))
        if not self._profiles:
            action = submenu.addAction("Стратегии не найдены")
            action.setEnabled(False)
        self._sync_tray_strategy_menu()

    def _sync_tray_strategy_menu(self) -> None:
        submenu = self._tray_strategy_menu
        if submenu is None:
            return
        for action in submenu.actions():
            name = action.data()
            if name:
                action.setChecked(name == self._selected_profile)

    def _on_tray_strategy_selected(self, name: str) -> None:
        self._switch_strategy(name, apply_if_running=True, notify=True)

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.isVisible():
                self._hide_to_tray(animate=True)
            else:
                self.show_from_tray()

    def show_from_tray(self) -> None:
        if self._hide_anim is not None:
            self._hide_anim.stop()
            self._hide_anim = None
        self.setWindowOpacity(1.0)
        self.show()
        self.raise_()
        self.activateWindow()

    def _hide_to_tray(self, animate: bool = True) -> None:
        if self._tray is None:
            self.hide()
            return
        if animate and self.isVisible():
            anim = QPropertyAnimation(self, b"windowOpacity", self)
            anim.setDuration(150)
            anim.setStartValue(1.0)
            anim.setEndValue(0.0)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.finished.connect(self._finish_hide_to_tray)
            self._hide_anim = anim
            anim.start()
        else:
            self._finish_hide_to_tray()

    def _finish_hide_to_tray(self) -> None:
        self._hide_anim = None
        self.hide()
        self.setWindowOpacity(1.0)
        if self._tray is not None and not self._tray_notified:
            self._tray_notified = True
            self._tray.showMessage(
                config.APP_NAME,
                "Zapret Control свернут в трей и продолжает работу",
                QSystemTrayIcon.MessageIcon.Information,
                3500,
            )
            log_event("Свернуто в трей", "info")

    def start_in_tray(self) -> None:
        """Запуск с флагом --minimized: окно не показывается, остаётся иконка в трее."""
        self.hide()
        log_event("Запуск в трее (--minimized)", "info")

    def _open_diagnostics(self) -> None:
        self.show_from_tray()
        self._open_control_center(1)

    # -------------------------------------------------------------- helpers ---
    def _initial_profile(self) -> str:
        saved = str(self._settings.value("profile", "") or "")
        if saved in self._profiles:
            return saved
        if config.DEFAULT_PROFILE in self._profiles:
            return config.DEFAULT_PROFILE
        return self._profiles[0] if self._profiles else ""

    def _reload_profiles(self) -> None:
        self._profiles = config.find_profiles()
        if self._selected_profile not in self._profiles:
            self._selected_profile = self._initial_profile()
        if self._control_center is not None:
            self._control_center.set_profiles(self._profiles, self._selected_profile)
        self._rebuild_tray_strategy_menu()
        self._update_sub_label()

    def _track(self, worker: Worker) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda w=worker: self._workers.remove(w) if w in self._workers else None)

    def _apply_state(self, running: bool, initial: bool = False) -> None:
        if not initial and running == self._running:
            self._update_sub_label()
            return
        self._running = running
        self.power_btn.set_running(running)
        self._set_hud_status(running)
        self._update_sub_label()

    def _update_sub_label(self) -> None:
        shown = self._active_profile if (self._running and self._active_profile) else self._selected_profile
        label = bat_parser.strategy_label(shown, self._profiles) if shown else "—"
        original = bat_parser.strategy_original(shown, self._profiles) if shown else ""
        if hasattr(self, "strategy_badge"):
            self.strategy_badge.setText(label)
            self.strategy_badge.setToolTip(
                f"Активная стратегия: {label} ({original})" if shown else "Стратегия не выбрана"
            )

    def _sync_hud_metrics(self) -> None:
        """Зафиксировать ширину бейджа статуса, чтобы длинные сообщения не сдвигали HUD."""
        if not hasattr(self, "hud_status"):
            return
        self.hud_status.ensurePolished()
        fm = QFontMetrics(self.hud_status.font())
        candidates = ("● Остановлена", "● Работает", "● Выполняется…")
        text_w = max(fm.horizontalAdvance(t) for t in candidates)
        width = max(108, text_w + 26)
        # Не даём бейджу разрастаться сверх разумного даже при крупном шрифте.
        width = min(width, 150)
        self.hud_status.setFixedWidth(width)
        self.hud_status.updateGeometry()

    def _elide_hud_text(self, text: str) -> str:
        self.hud_status.ensurePolished()
        fm = QFontMetrics(self.hud_status.font())
        avail = max(24, self.hud_status.width() - 24)
        return fm.elidedText(text, Qt.ElideRight, avail)

    def _show_message(self, text: str, error: bool = False) -> None:
        """Короткое всплывающее уведомление в HUD (под персонажем текста нет)."""
        self._message_token += 1
        token = self._message_token
        full = " ".join(str(text or "").split())
        self.hud_status.setText(self._elide_hud_text("● " + full))
        state = "off" if error else ("on" if self._running else "off")
        self.hud_status.setProperty("state", state)
        self.hud_status.setToolTip(full)
        self.hud_status.style().unpolish(self.hud_status)
        self.hud_status.style().polish(self.hud_status)
        self.hud_status.update()
        if not error:
            QTimer.singleShot(7000, lambda: self._clear_message(token))

    def _clear_message(self, token: int) -> None:
        if token == self._message_token and not self._busy:
            self._set_hud_status(self._running)

    def _notify(self, text: str, error: bool = False) -> None:
        """Показать сообщение на домашней странице и в трее (если окно скрыто)."""
        self._show_message(text, error)
        if self._tray is not None and not self.isVisible():
            self._tray.showMessage(
                config.APP_NAME, text, QSystemTrayIcon.MessageIcon.Information, 4000
            )

    def _set_busy(self, busy: bool, status_text: str = "", message: str = "") -> None:
        self._busy = busy
        self.power_btn.set_clickable(not busy)
        self.test_btn.setEnabled(not busy)
        if busy:
            self._set_hud_status(self._running, "● Выполняется…")
            self.hud_status.setToolTip(status_text or "Выполняется…")
            if message:
                self._show_message(message)
        else:
            self._apply_state(self._running, initial=True)

    def _run_task(self, status_text: str, message: str, fn, on_success=None, done_text: str = "") -> None:
        self._set_busy(True, status_text, message)
        worker = Worker(fn, self)
        worker.progress.connect(self._show_message)
        worker.succeeded.connect(lambda result: self._on_task_success(result, on_success, done_text))
        worker.failed.connect(self._on_task_failed)
        self._track(worker)
        worker.start()

    def _on_task_success(self, result, on_success, done_text: str) -> None:
        self._set_busy(False)
        if on_success:
            on_success(result)
        if done_text:
            self._show_message(done_text)
            log_event(done_text, "ok")
        self._poll_status()

    def _on_task_failed(self, message: str) -> None:
        self._set_busy(False)
        self._show_message(message, error=True)
        log_event(f"Ошибка: {message}", "error")
        self._poll_status()

    # ------------------------------------------------------------ статус ---
    def _poll_status(self) -> None:
        if self._busy or self._polling:
            return
        self._polling = True

        def job(_progress):
            return services.query_state(), services.read_active_profile()

        worker = Worker(job, self)
        worker.succeeded.connect(self._on_poll_ok)
        worker.failed.connect(lambda _msg: self._on_poll_done())
        worker.finished.connect(self._on_poll_done)
        self._track(worker)
        worker.start()

    def _on_poll_ok(self, result) -> None:
        if self._busy:
            return
        state, active = result
        self._active_profile = active
        running = state == "RUNNING"
        self._apply_state(running)
        self._update_telegram_indicator()
        self._check_watchdog(running)

    def _on_poll_done(self) -> None:
        self._polling = False

    # ------------------------------------------------------------ watchdog ---
    def _check_watchdog(self, running: bool) -> None:
        if not self._visual.get("watchdog", False) or self._busy:
            self._watchdog_failures = 0
            return
        if not running:
            self._watchdog_failures = 0
            return
        if getattr(services, "psutil", None) is None:
            return
        try:
            alive = services.winws_running()
        except Exception:  # noqa: BLE001
            alive = True
        if alive:
            self._watchdog_failures = 0
            return
        self._watchdog_failures += 1
        if self._watchdog_failures < 2:
            return
        now = time.monotonic()
        if now - self._watchdog_restart_at < 30.0:
            return
        self._watchdog_restart_at = now
        self._watchdog_failures = 0
        log_event("Watchdog: winws2.exe не найден при запущенной службе — перезапуск", "warn")
        self._run_task(
            "Watchdog: перезапуск службы…",
            "Watchdog: winws2.exe завершился — перезапускаю службу zapret…",
            lambda _p: services.restart_service(),
            on_success=lambda _r: None,
            done_text="Watchdog: служба zapret перезапущена",
        )

    def _update_telegram_indicator(self) -> None:
        if not hasattr(self, "telegram_dot"):
            return
        running = False
        try:
            running = bool(self.telegram_page.manager.is_running())
        except Exception:  # noqa: BLE001
            running = False
        color = "#34D399" if running else theme.DANGER
        self.telegram_dot.setStyleSheet(f"color: {color};")
        tip = "Локальный прокси Telegram: " + ("запущен" if running else "остановлен")
        self.telegram_dot.setToolTip(tip)
        self.telegram_hud_label.setToolTip(tip)
        if hasattr(self, "hud_tg_btn"):
            self.hud_tg_btn.setText("ВЫКЛ" if running else "ВКЛ")
            self.hud_tg_btn.setProperty("state", "on" if running else "off")
            self.hud_tg_btn.setToolTip(
                "Остановить локальный прокси Telegram" if running
                else "Включить прокси Telegram и открыть Telegram в 1 клик"
            )
            self.hud_tg_btn.style().unpolish(self.hud_tg_btn)
            self.hud_tg_btn.style().polish(self.hud_tg_btn)
            self.hud_tg_btn.update()

    def _on_telegram_status_changed(self, running: bool) -> None:
        self._update_telegram_indicator()
        if not running and self._telegram_connect_pending:
            try:
                downloading = self.telegram_page.manager.is_downloading()
            except Exception:  # noqa: BLE001
                downloading = False
            if not downloading:
                self._telegram_connect_pending = False

    def _on_telegram_download_finished(self, success: bool, message: str) -> None:
        if not success and self._telegram_connect_pending:
            self._telegram_connect_pending = False
            self._show_message("Telegram: не удалось загрузить tglock", error=True)
        self._update_telegram_indicator()

    def _on_telegram_link_updated(self, local_link: str, lan_link: str) -> None:
        if self._telegram_connect_pending and local_link:
            self._telegram_connect_pending = False
            try:
                link = self.telegram_page.current_link() or local_link
            except Exception:  # noqa: BLE001
                link = local_link
            QTimer.singleShot(0, lambda l=link: self._open_telegram_proxy_link(l))

    def _on_hud_telegram_clicked(self) -> None:
        manager = self.telegram_page.manager
        if manager.is_running():
            self._telegram_connect_pending = False
            try:
                self.telegram_page._save_current_settings()
            except Exception:  # noqa: BLE001
                pass
            manager.stop()
            log_event("Telegram-прокси остановлен из HUD", "info")
            self._update_telegram_indicator()
            return

        # Если ссылка уже готова — открываем Telegram сразу.
        try:
            self.telegram_page._save_current_settings()
            link = self.telegram_page.current_link() if manager.local_link else ""
        except Exception:  # noqa: BLE001
            link = ""
        if link:
            self._open_telegram_proxy_link(link)
            return

        self._telegram_connect_pending = True
        try:
            self.telegram_page.start_proxy()
        except Exception as exc:  # noqa: BLE001
            self._telegram_connect_pending = False
            self._show_message(f"Telegram: {exc}", error=True)
            return
        log_event("Быстрое подключение Telegram: запуск прокси…", "info")
        self._update_telegram_indicator()
        QTimer.singleShot(600, self._try_open_telegram_link)

    def _try_open_telegram_link(self) -> None:
        if not self._telegram_connect_pending:
            return
        manager = self.telegram_page.manager
        if manager.is_running() and manager.local_link:
            self._telegram_connect_pending = False
            link = self.telegram_page.current_link() or manager.local_link
            self._open_telegram_proxy_link(link)

    def _open_telegram_proxy_link(self, link: str) -> None:
        if not link or not link.startswith("tg://"):
            self._show_message("Ссылка Telegram ещё не готова", error=True)
            return
        if QDesktopServices.openUrl(QUrl(link)):
            log_event("Открыт Telegram с локальным прокси (tg://proxy)", "ok")
            self._show_message("Telegram подключён")
        else:
            log_event("Не удалось открыть Telegram по ссылке tg://proxy", "warn")
            self._show_message("Не удалось открыть Telegram", error=True)

    # ------------------------------------------------------------ живой пинг ---
    def _refresh_ping(self) -> None:
        if self._ping_busy:
            return
        self._ping_busy = True

        def job(_progress):
            result = {}
            for name, urls in PING_TARGETS:
                result[name] = probe_service(urls, timeout=4.0)
            return result

        worker = Worker(job, self)
        worker.succeeded.connect(self._on_ping_result)
        worker.failed.connect(lambda _msg: self._on_ping_failed())
        worker.finished.connect(self._on_ping_done)
        self._ping_worker = worker
        self._track(worker)
        worker.start()

    def _on_ping_done(self) -> None:
        self._ping_busy = False
        self._ping_worker = None
        self._telegram_connect_pending = False
        self._autotest_percent = 0
        self._autotest_anim = None
        self._nav_hover = {}

    def _on_ping_failed(self) -> None:
        for dot, value in getattr(self, "ping_labels", {}).values():
            dot.setStyleSheet(f"color: {theme.DANGER};")
            value.setText("— мс")
            value.setProperty("state", "bad")
            value.style().unpolish(value)
            value.style().polish(value)

    def _on_ping_result(self, result: dict) -> None:
        for name, (dot, value) in getattr(self, "ping_labels", {}).items():
            ms = result.get(name)
            if ms is None:
                state = "bad"
                color = theme.DANGER
                text = "нет"
            elif ms < 350:
                state = "ok"
                color = "#34D399"
                text = f"{ms} мс"
            elif ms < 900:
                state = "warn"
                color = "#FBBF24"
                text = f"{ms} мс"
            else:
                state = "bad"
                color = "#F87171"
                text = f"{ms} мс"
            dot.setStyleSheet(f"color: {color};")
            value.setText(text)
            value.setProperty("state", state)
            value.style().unpolish(value)
            value.style().polish(value)
            value.update()

    # ------------------------------------------------------------ служба ---
    def _on_toggle(self) -> None:
        if self._busy:
            return
        if self._running:
            log_event("Остановка службы zapret", "service")
            self._run_task(
                "Остановка службы…",
                "Останавливаю и удаляю службу zapret…",
                lambda _p: services.stop_and_delete(),
                on_success=lambda _r: self._apply_state(False, initial=True),
                done_text="Служба остановлена",
            )
            return

        profile = self._selected_profile
        if not profile:
            self._show_message("Не найдено ни одного профиля general*.bat", error=True)
            return
        bat = os.path.join(config.ROOT_DIR, profile)
        if not os.path.isfile(bat):
            self._show_message(f"Профиль не найден: {profile}", error=True)
            return
        label = bat_parser.strategy_label(profile, self._profiles)
        log_event(f"Запуск службы zapret: {label} ({profile})", "service")
        self._run_task(
            "Запуск службы…",
            f"Устанавливаю службу: {label} ({profile})…",
            lambda _p: services.install_and_start(bat),
            on_success=lambda _r: self._after_start(profile),
            done_text=f"Служба запущена · {label}",
        )

    def _after_start(self, profile: str) -> None:
        self._active_profile = profile
        self._apply_state(True, initial=True)

    def _on_profile_changed(self, name: str) -> None:
        if not name:
            return
        self._selected_profile = name
        self._settings.setValue("profile", name)
        if self._control_center is not None:
            self._control_center.lists_page.set_selected_profile(name)
        self._sync_tray_strategy_menu()
        self._update_sub_label()
        label = bat_parser.strategy_label(name, self._profiles)
        log_event(f"Выбрана стратегия: {label} ({name})", "info")
        if self._running and not self._busy and self._active_profile and name != self._active_profile:
            self._show_message(f"{label}: применится при переключении или следующем включении службы")

    def _switch_strategy(self, name: str, apply_if_running: bool = True, notify: bool = False) -> None:
        if not name or name not in self._profiles:
            return
        if name != self._selected_profile:
            self._on_profile_changed(name)
        if self._control_center is not None:
            self._control_center.set_selected_profile(name)
        if not (apply_if_running and self._running and not self._busy):
            if notify:
                label = bat_parser.strategy_label(name, self._profiles)
                self._notify(f"Стратегия переключена: {label}" if not self._running else "Стратегия изменится при следующем включении")
            return
        bat = os.path.join(config.ROOT_DIR, name)
        if not os.path.isfile(bat):
            self._show_message(f"Файл стратегии не найден: {name}", error=True)
            return
        label = bat_parser.strategy_label(name, self._profiles)
        log_event(f"Переключение стратегии из трея: {label} ({name})", "service")
        self._run_task(
            "Переключение стратегии…",
            f"Применяю {label} и перезапускаю службу…",
            lambda _p: services.install_and_start(bat),
            on_success=lambda _r: self._after_start(name),
            done_text=f"Стратегия переключена · {label}",
        )

    def _start_autostart_autotune(self) -> None:
        """Запуск с --autostart: через 3 секунды выполнить Автонастройку в фоне."""
        if self._busy:
            QTimer.singleShot(3000, self._start_autostart_autotune)
            return
        log_event("Автозапуск с Windows: старт Автонастройки", "info")
        self._on_autotest()

    def _animate_autotest_bar(self, visible: bool) -> None:
        bar = self.autotest_progress
        if self._autotest_anim is not None:
            try:
                self._autotest_anim.stop()
            except Exception:  # noqa: BLE001
                pass
        anim = QPropertyAnimation(bar, b"maximumHeight", self)
        anim.setDuration(240 if visible else 520)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        if visible:
            bar.setVisible(True)
            anim.setStartValue(bar.maximumHeight() if bar.maximumHeight() > 0 else 0)
            anim.setEndValue(22)
        else:
            anim.setStartValue(bar.maximumHeight() if bar.maximumHeight() > 0 else 22)
            anim.setEndValue(0)
            anim.finished.connect(lambda: bar.setVisible(False))
        anim.valueChanged.connect(lambda _v: self._relayout_autotest_bar())
        self._autotest_anim = anim
        anim.start()

    def _relayout_autotest_bar(self) -> None:
        bar = self.autotest_progress
        bar.updateGeometry()
        parent = bar.parentWidget()
        if parent is not None and parent.layout() is not None:
            parent.layout().activate()

    def _set_autotest_percent(self, value: int) -> None:
        value = max(0, min(100, int(value)))
        if value >= self._autotest_percent or value == 0:
            self._autotest_percent = value
            self.autotest_progress.set_target(value)

    def _on_autotest(self) -> None:
        if self._busy:
            return
        log_event("Автонастройка запущена", "info")
        self._autotest_percent = 0
        self.autotest_progress.reset()
        self._animate_autotest_bar(True)
        self._set_busy(True, "Автонастройка…", "")
        worker = Worker(lambda progress: autotest.run_autotest(progress), self)
        worker.progress.connect(self._on_autotest_progress)
        worker.succeeded.connect(self._on_autotest_success)
        worker.failed.connect(self._on_autotest_failed)
        self._track(worker)
        worker.start()

    def _on_autotest_progress(self, message: str) -> None:
        if not message:
            return
        msg = str(message)
        pct = None
        match = re.search(r"\((\d+)\s*/\s*(\d+)\)", msg)
        if match:
            num, total = int(match.group(1)), int(match.group(2))
            if total > 0:
                pct = 12 + int(70 * min(num, total) / total)
        if pct is None:
            low = msg.lower()
            if "подготовка" in low:
                pct = 3
            elif "остановка службы" in low:
                pct = 6
            elif "служба остановлена" in low:
                pct = 9
            elif "запуск utils" in low:
                pct = 12
            elif "встроенный фоллбэк" in low:
                pct = 14
            elif "отчёт получен" in low:
                pct = 86
            elif "встроенный тестер завершён" in low:
                pct = 90
            elif "лучший профиль" in low:
                pct = 94
            elif "применён" in low:
                pct = 98
        if pct is not None:
            self._set_autotest_percent(pct)

    def _on_autotest_failed(self, message: str) -> None:
        self._set_busy(False)
        self._notify(f"Автонастройка не удалась: {message}", error=True)
        log_event(f"Автонастройка не удалась: {message}", "error")
        QTimer.singleShot(700, lambda: self._animate_autotest_bar(False))
        self._poll_status()

    def _on_autotest_success(self, result) -> None:
        self._set_busy(False)
        self._set_autotest_percent(100)
        QTimer.singleShot(900, lambda: self._animate_autotest_bar(False))
        profile = result.get("profile") or ""
        self._reload_profiles()
        if profile and profile in self._profiles:
            self._selected_profile = profile
            if self._control_center is not None:
                self._control_center.set_selected_profile(profile)
            self._settings.setValue("profile", profile)
            self._sync_tray_strategy_menu()
        self._active_profile = profile
        ok = result.get("scores", {}).get(profile)
        detail = f" · {ok} OK" if ok is not None else ""
        source = " (встроенный тестер)" if result.get("fallback") else ""
        label = bat_parser.strategy_label(profile, self._profiles) if profile else "—"
        text = f"Автонастройка: лучшая {label}{detail}{source}"
        self._apply_state(True, initial=True)
        self._notify(text)
        log_event(f"Автонастройка завершена: лучшая {label} ({profile}){detail}{source}", "ok")
        self._poll_status()

    # --------------------------------------------------- два канала обновлений ---
    def _check_updates_async(self) -> None:
        has_shell = bool((config.APP_REPO_API_URL or "").strip())
        has_engine = bool((config.REPO_API_URL or "").strip())
        if not has_shell and not has_engine:
            return

        def job(_progress):
            result = {"shell": None, "engine": None}
            if has_shell:
                try:
                    result["shell"] = updater.check_shell_update()
                except Exception:  # noqa: BLE001 — ошибки проверки не мешают работе
                    result["shell"] = None
            if has_engine:
                try:
                    result["engine"] = updater.check_for_update()
                except Exception:  # noqa: BLE001
                    result["engine"] = None
            return result

        worker = Worker(job, self)
        worker.succeeded.connect(self._on_updates_checked)
        worker.failed.connect(lambda _msg: None)
        self._track(worker)
        worker.start()

    def _on_updates_checked(self, result: dict) -> None:
        self._shell_update = result.get("shell")
        self._engine_update = result.get("engine")
        if self._shell_update is not None:
            self.title_bar.show_update(f"Оболочка {self._shell_update.version}")
            self._notify("Доступно обновление оболочки")
            log_event(f"Доступно обновление оболочки v{self._shell_update.version}", "info")
        elif self._engine_update is not None:
            self.title_bar.show_update(f"v{self._engine_update.version}")
            self._notify(f"Доступно обновление v{self._engine_update.version}")
            log_event(f"Доступно обновление движка v{self._engine_update.version}", "info")

    def _install_update(self) -> None:
        if self._busy:
            return
        if self._shell_update is not None:
            self._install_shell_update()
            return
        if self._engine_update is not None:
            self._install_engine_update()

    def _install_shell_update(self) -> None:
        info = self._shell_update
        if info is None:
            return
        log_event(f"Открыто окно обновления оболочки v{info.version}", "info")
        dialog = UpdateDialog(info, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._on_shell_update_ready(True)

    def _on_shell_update_ready(self, _result) -> None:
        log_event("Обновление оболочки загружено — перезапуск для подмены .exe", "ok")
        self._real_quit()

    def _install_engine_update(self) -> None:
        info = self._engine_update
        if info is None:
            return
        notes = (info.notes or "").strip()
        if len(notes) > 400:
            notes = notes[:400] + "…"
        text = f"Установить обновление движка v{info.version}?"
        if notes:
            text += "\n\n" + notes
        answer = QMessageBox.question(
            self, "Обновление", text, QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes
        )
        if answer != QMessageBox.Yes:
            return
        log_event(f"Установка обновления движка v{info.version}", "info")
        self._set_busy(True, "Установка обновления…", "Скачивание обновления…")
        worker = Worker(lambda progress: updater.apply_update(info, progress), self)
        worker.progress.connect(self._show_message)
        worker.succeeded.connect(self._on_engine_update_applied)
        worker.failed.connect(self._on_task_failed)
        self._track(worker)
        worker.start()

    def _on_engine_update_applied(self, _result) -> None:
        self._set_busy(False)
        applied = self._engine_update.version if self._engine_update else ""
        self._engine_update = None
        if self._shell_update is None:
            self.title_bar.hide_update()
        self._local_version = config.read_local_version()
        self._show_message(f"Обновление установлено: v{applied}")
        log_event(f"Обновление движка установлено: v{applied}", "ok")
        self._reload_profiles()
        self._poll_status()

    def _ensure_engine_async(self) -> None:
        """Первый запуск .exe без файлов движка — скачать релиз движка с GitHub рядом с .exe."""
        if config.engine_installed():
            return
        if not (config.REPO_API_URL or "").strip():
            self._show_message("Движок zapret не найден, а REPO_API_URL не задан", error=True)
            return
        log_event("Файлы движка zapret не найдены — скачиваю релиз с GitHub", "warn")
        self._set_busy(True, "Загрузка движка…", "Скачиваю движок zapret с GitHub…")
        worker = Worker(lambda progress: updater.install_engine(progress), self)
        worker.progress.connect(self._show_message)
        worker.succeeded.connect(self._on_engine_installed)
        worker.failed.connect(self._on_task_failed)
        self._track(worker)
        worker.start()

    def _on_engine_installed(self, info) -> None:
        self._set_busy(False)
        version = getattr(info, "version", "")
        self._reload_profiles()
        msg = f"Движок zapret установлен{f' v{version}' if version else ''}"
        self._show_message(msg)
        log_event(msg, "ok")
        self._poll_status()

    # --------------------------------------------------- системные настройки ---
    def _refresh_autostart_state(self) -> None:
        if self._autostart_busy:
            return

        def job(_progress):
            return autostart.is_enabled()

        worker = Worker(job, self)
        worker.succeeded.connect(self._on_autostart_state_checked)
        worker.failed.connect(lambda _msg: None)
        self._track(worker)
        worker.start()

    def _on_autostart_state_checked(self, enabled) -> None:
        if self._autostart_busy:
            return
        self._set_autostart_visual(bool(enabled))
        self.autostart_switch.setEnabled(True)

    def _on_home_autostart_toggled(self, checked: bool) -> None:
        if self._autostart_busy:
            return
        enable = bool(checked)
        minimized = bool(self._visual.get("minimized", True))
        self._autostart_busy = True
        self.autostart_switch.setEnabled(False)
        self._show_message("Настройка автозапуска…")

        def job(_progress):
            if enable:
                autostart.enable(minimized)
            else:
                autostart.disable()
            return autostart.is_enabled()

        worker = Worker(job, self)
        worker.succeeded.connect(self._after_home_autostart)
        worker.failed.connect(self._on_home_autostart_failed)
        self._track(worker)
        worker.start()

    def _after_home_autostart(self, enabled) -> None:
        self._autostart_busy = False
        self._set_autostart_visual(bool(enabled))
        self.autostart_switch.setEnabled(True)
        if self._autostart_enabled:
            mode = "свернутым в трей (--minimized)" if self._visual.get("minimized", True) else "с обычным окном"
            msg = f"Автозапуск с Windows включён (задача {autostart.TASK_NAME}, {mode}, --autostart: Автонастройка при старте)"
            log_event(msg, "ok")
        else:
            msg = "Автозапуск с Windows выключен"
            log_event(msg, "info")
        self._show_message(msg)

    def _on_home_autostart_failed(self, message: str) -> None:
        self._autostart_busy = False
        self._set_autostart_visual(self._autostart_enabled)
        self.autostart_switch.setEnabled(True)
        self._show_message(message, error=True)
        log_event(f"Ошибка автозапуска: {message}", "error")

    # ------------------------------------------------------- Центр управления ---
    def _open_control_center(self, tab_index: int = 0) -> None:
        if self._busy:
            return
        if self._control_center is None:
            dialog = ControlCenterDialog(self._visual, self._profiles, self._selected_profile, self)
            dialog.profile_selected.connect(self._on_profile_changed)
            dialog.settings_applied.connect(self._on_control_center_applied)
            dialog.settings_restored.connect(self._on_settings_restored)
            dialog.autostart_changed.connect(self._on_dialog_autostart_changed)
            dialog.minimized_changed.connect(self._on_dialog_minimized_changed)
            dialog.watchdog_changed.connect(self._on_watchdog_changed)
            self._control_center = dialog
        else:
            dialog = self._control_center
            dialog.set_profiles(self._profiles, self._selected_profile)
            dialog.set_theme(self._theme_id, self._animated, self._accent, self._visual)
        dialog.show_tab(tab_index)
        dialog.exec()
        if dialog.relocated:
            self._real_quit()

    def _open_system_settings(self) -> None:
        self._open_control_center(2)

    def _on_control_center_applied(self) -> None:
        self._poll_status()

    def _on_dialog_autostart_changed(self, enabled: bool) -> None:
        self._set_autostart_visual(bool(enabled))
        self.autostart_switch.setEnabled(True)

    def _on_dialog_minimized_changed(self, minimized: bool) -> None:
        self._visual["minimized"] = bool(minimized)

    def _on_watchdog_changed(self, enabled: bool) -> None:
        self._visual["watchdog"] = bool(enabled)
        visuals.save_settings(dict(self._visual))
        self._watchdog_failures = 0
        log_event("Watchdog службы: " + ("включён" if enabled else "выключен"), "info")

    def _on_settings_restored(self, settings: dict) -> None:
        data = dict(settings or {})
        collapsed = self._visual.get("sidebar_collapsed", self._sidebar_collapsed)
        data["sidebar_collapsed"] = collapsed
        self._apply_visual_data(data, save=False)
        self.visual_page.set_data(dict(self._visual))
        self._poll_status()
        log_event("Настройки восстановлены из ZIP-архива", "ok")

    def _refresh_shortcuts_async(self) -> None:
        def job(_progress):
            try:
                return install_manager.refresh_existing_shortcuts()
            except Exception:  # noqa: BLE001 — ярлыки не должны мешать запуску
                return []

        worker = Worker(job, self)
        worker.failed.connect(lambda _msg: None)
        self._track(worker)
        worker.start()

    # ------------------------------------------------------------- визуал ---
    def _apply_app_theme(self) -> None:
        visuals.apply_app_theme(
            QApplication.instance(),
            self._theme_id,
            self._accent,
            visuals.effective_text_color(self._visual),
            self._visual.get("font", visuals.DEFAULT_FONT),
            self._visual.get("font_size", visuals.DEFAULT_FONT_SIZE),
        )

    def _on_visual_changed(self, data: dict) -> None:
        collapsed = self._visual.get("sidebar_collapsed", self._sidebar_collapsed)
        minimized = self._visual.get("minimized", True)
        watchdog = self._visual.get("watchdog", False)
        merged = dict(data)
        merged["sidebar_collapsed"] = collapsed
        merged["minimized"] = minimized
        merged.setdefault("watchdog", watchdog)
        self._apply_visual_data(merged, save=False)

    def _apply_visual_data(self, data: dict, save: bool = False) -> None:
        self._visual = dict(data)
        self._theme_id = data.get("theme", visuals.DEFAULT_THEME)
        self._animated = bool(data.get("animated", True))
        self._accent = data.get("accent", "") or ""
        if save:
            visuals.save_settings(dict(self._visual))
        self.root_panel.set_visual(
            self._theme_id, self._animated, self._accent,
            snow=data.get("snow", False),
            background=data.get("background", visuals.DEFAULT_BACKGROUND),
        )
        colors = visuals.theme_colors(self._theme_id, self._accent)
        self.power_btn.set_theme(colors)
        self.power_btn.set_style(data.get("power_style", visuals.DEFAULT_POWER_STYLE))
        self.autostart_switch.set_accent(colors["accent"])
        if hasattr(self, "autotest_progress"):
            self.autotest_progress.set_colors(colors["accent"], colors["accent2"])
        self._apply_app_theme()
        self._sync_hud_metrics()
        if hasattr(self, "presets_page"):
            self.presets_page.update_accent(colors["accent"])
        if self._control_center is not None:
            self._control_center.set_theme(self._theme_id, self._animated, self._accent, self._visual)

    # ------------------------------------------------------------ закрытие ---
    def _quit(self) -> None:
        self.close()

    def _stop_telegram(self) -> None:
        """Остановить локальный прокси tglock-cli при выходе из приложения."""
        if hasattr(self, "telegram_page"):
            self.telegram_page.manager.stop()

    def _real_quit(self) -> None:
        """Полный выход из программы (только пункт меню трея «Полный выход»)."""
        self._allow_close = True
        self._poll_timer.stop()
        self._ping_timer.stop()
        self._stop_telegram()
        if self._tray is not None:
            self._tray.hide()
        log_event("Полный выход из приложения", "info")
        QApplication.quit()

    def closeEvent(self, event):
        if self._allow_close:
            self._stop_telegram()
            event.accept()
            return
        if self._tray is None:
            self._stop_telegram()
            event.accept()
            QApplication.quit()
            return
        event.ignore()
        self._hide_to_tray(animate=True)
