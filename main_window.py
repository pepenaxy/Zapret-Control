# -*- coding: utf-8 -*-
"""Главное окно Zapret Control: единое окно 880x640 с левой боковой панелью.

Страницы (QStackedWidget): Главная, Диагностика и Логи, Списки и Фильтры,
Пресеты, Визуал и Система, Telegram.
Сворачивание в трей, автозапуск с Автонастройкой, два канала обновлений
(движок zapret и оболочка .exe).
"""

import os

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSettings, QSize, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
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

import autotest
import config
import icons
import services
import theme
import updater
import visuals
from logger import log_event
from visuals import NeonPanel
from widgets import PowerButton, TitleBar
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
        ("Диагностика и Логи", "diag"),
        ("Списки и Фильтры", "lists"),
        ("Пресеты", "presets"),
        ("Визуал и Система", "visual"),
        ("Telegram", "telegram"),
    ]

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
        self._hide_anim = None

        self._visual = visuals.load_settings()
        self._theme_id = self._visual["theme"]
        self._animated = bool(self._visual["animated"])
        self._accent = self._visual.get("accent", "")

        self._build_ui()
        self._apply_state(False, initial=True)
        self._setup_tray()
        self._apply_app_theme()

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(2000)
        self._poll_timer.timeout.connect(self._poll_status)
        self._poll_timer.start()

        QTimer.singleShot(200, self._poll_status)
        QTimer.singleShot(600, self._check_updates_async)
        QTimer.singleShot(1200, self._ensure_engine_async)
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

        root = NeonPanel(self._theme_id, self._animated, self, accent_override=self._accent)
        self.root_panel = root
        outer.addWidget(root)

        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # --- Левая боковая панель (225px) -----------------------------------------
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(225)
        self.sidebar = sidebar
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(14, 16, 14, 14)
        side.setSpacing(8)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(8)
        icon_label = QLabel()
        icon_label.setFixedSize(34, 34)
        icon_label.setAlignment(Qt.AlignCenter)
        pixmap = icons.app_icon_pixmap(30)
        if not pixmap.isNull():
            icon_label.setPixmap(pixmap)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        brand_title = QLabel(config.APP_NAME)
        brand_title.setObjectName("sideTitle")
        brand_version = QLabel(f"v{config.SHELL_VERSION}")
        brand_version.setObjectName("sideVersion")
        brand_text.addWidget(brand_title)
        brand_text.addWidget(brand_version)
        brand_row.addWidget(icon_label)
        brand_row.addLayout(brand_text, 1)
        side.addLayout(brand_row)
        side.addSpacing(10)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons = []
        for index, (label, key) in enumerate(self.NAV_ITEMS):
            btn = QPushButton(label)
            btn.setObjectName("navBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setIcon(icons.nav_icon(key, "#8A90A0", "#FFFFFF", 18))
            btn.setIconSize(QSize(18, 18))
            btn.clicked.connect(lambda _checked=False, idx=index: self.show_page(idx))
            self._nav_group.addButton(btn, index)
            side.addWidget(btn)
            self._nav_buttons.append(btn)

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

        # Страницы
        from diagnostics_page import DiagnosticsPage
        from lists_page import ListsPage
        from presets_page import PresetsPage
        from telegram_page import TelegramPage
        from visual_page import VisualPage

        self.home_page = self._build_home_page()
        self.diagnostics_page = DiagnosticsPage(self._theme_id, self._animated, self._accent)
        self.lists_page = ListsPage(self._selected_profile)
        self.lists_page.settings_applied.connect(self._poll_status)
        self.presets_page = PresetsPage()
        self.presets_page.settings_applied.connect(self._poll_status)
        self.visual_page = VisualPage(self._visual)
        self.visual_page.visual_changed.connect(self._on_visual_changed)
        self.visual_page.restart_requested.connect(self._real_quit)
        self.telegram_page = TelegramPage()

        self.stack.addWidget(self.home_page)
        self.stack.addWidget(self.diagnostics_page)
        self.stack.addWidget(self.lists_page)
        self.stack.addWidget(self.presets_page)
        self.stack.addWidget(self.visual_page)
        self.stack.addWidget(self.telegram_page)

        self._nav_buttons[0].setChecked(True)
        self.stack.setCurrentIndex(0)

    def _build_home_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("page")
        page.setAttribute(Qt.WA_TranslucentBackground, True)
        content = QVBoxLayout(page)
        content.setContentsMargins(28, 6, 28, 24)
        content.setSpacing(6)

        content.addStretch(1)

        self.power_btn = PowerButton()
        self.power_btn.set_theme(visuals.theme_colors(self._theme_id, self._accent))
        self.power_btn.clicked.connect(self._on_toggle)
        content.addWidget(self.power_btn, 0, Qt.AlignHCenter)

        self.status_label = QLabel("Проверка службы…")
        self.status_label.setObjectName("statusText")
        self.status_label.setAlignment(Qt.AlignCenter)
        content.addWidget(self.status_label)

        self.sub_label = QLabel("")
        self.sub_label.setObjectName("subText")
        self.sub_label.setAlignment(Qt.AlignCenter)
        content.addWidget(self.sub_label)

        self.message_label = QLabel("")
        self.message_label.setObjectName("message")
        self.message_label.setAlignment(Qt.AlignCenter)
        self.message_label.setWordWrap(True)
        self.message_label.setFixedHeight(20)
        content.addWidget(self.message_label)

        content.addStretch(1)

        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 12, 12, 12)
        card_layout.setSpacing(10)

        self.profile_combo = QComboBox()
        self.profile_combo.setObjectName("profileCombo")
        self.profile_combo.setCursor(Qt.PointingHandCursor)
        self.profile_combo.addItems(self._profiles)
        if self._selected_profile in self._profiles:
            self.profile_combo.setCurrentText(self._selected_profile)
        self.profile_combo.currentTextChanged.connect(self._on_profile_changed)
        card_layout.addWidget(self.profile_combo)

        self.test_btn = QPushButton("Автонастройка")
        self.test_btn.setObjectName("secondary")
        self.test_btn.setCursor(Qt.PointingHandCursor)
        self.test_btn.setToolTip("Автоматически подобрать и применить лучший профиль")
        self.test_btn.clicked.connect(self._on_autotest)
        card_layout.addWidget(self.test_btn)

        content.addWidget(card)
        return page

    def show_page(self, index: int) -> None:
        if index < 0 or index >= self.stack.count():
            return
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self._nav_buttons):
            btn.setChecked(i == index)
        self.title_bar.title_label.setText(self.NAV_ITEMS[index][0])
        if index == 1:
            self.diagnostics_page.refresh_if_needed()
        elif index == 2:
            self.lists_page.refresh()
        elif index == 3:
            self.presets_page.refresh()
        elif index == 5:
            self.telegram_page.refresh_local_ip()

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
        act_diag = menu.addAction("Диагностика и Логи")
        act_diag.triggered.connect(self._open_diagnostics)
        menu.addSeparator()
        act_quit = menu.addAction("Полный выход")
        act_quit.triggered.connect(self._real_quit)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()

        self._tray = tray
        self._tray_menu = menu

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
        self.show_page(1)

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
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        self.profile_combo.addItems(self._profiles)
        if self._selected_profile not in self._profiles:
            self._selected_profile = self._initial_profile()
        if self._selected_profile in self._profiles:
            self.profile_combo.setCurrentText(self._selected_profile)
        self.profile_combo.blockSignals(False)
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
        self.status_label.setText("Служба запущена" if running else "Служба остановлена")
        self._update_sub_label()

    def _update_sub_label(self) -> None:
        shown = self._active_profile if (self._running and self._active_profile) else self._selected_profile
        self.sub_label.setText(f"Профиль: {shown or '—'}")

    def _show_message(self, text: str, error: bool = False) -> None:
        self._message_token += 1
        token = self._message_token
        self.message_label.setStyleSheet(f"color: {theme.DANGER if error else theme.MUTED};")
        self.message_label.setText(text)
        if not error:
            QTimer.singleShot(8000, lambda: self._clear_message(token))

    def _clear_message(self, token: int) -> None:
        if token == self._message_token and not self._busy:
            self.message_label.setText("")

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
        self.profile_combo.setEnabled(not busy)
        self.test_btn.setEnabled(not busy)
        if busy:
            self.status_label.setText(status_text or "Выполняется…")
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
        self._apply_state(state == "RUNNING")

    def _on_poll_done(self) -> None:
        self._polling = False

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
        log_event(f"Запуск службы zapret с профилем: {profile}", "service")
        self._run_task(
            "Запуск службы…",
            f"Устанавливаю службу с профилем {profile}…",
            lambda _p: services.install_and_start(bat),
            on_success=lambda _r: self._after_start(profile),
            done_text=f"Служба запущена · {profile}",
        )

    def _after_start(self, profile: str) -> None:
        self._active_profile = profile
        self._apply_state(True, initial=True)

    def _on_profile_changed(self, name: str) -> None:
        if not name:
            return
        self._selected_profile = name
        self._settings.setValue("profile", name)
        self.lists_page.set_selected_profile(name)
        self._update_sub_label()
        log_event(f"Выбран профиль: {name}", "info")
        if self._running and not self._busy and self._active_profile and name != self._active_profile:
            self._show_message("Профиль применится при следующем включении службы")

    def _start_autostart_autotune(self) -> None:
        """Запуск с --autostart: через 3 секунды выполнить Автонастройку в фоне."""
        if self._busy:
            QTimer.singleShot(3000, self._start_autostart_autotune)
            return
        log_event("Автозапуск с Windows: старт Автонастройки", "info")
        self._on_autotest()

    def _on_autotest(self) -> None:
        if self._busy:
            return
        log_event("Автонастройка запущена", "info")
        self._set_busy(True, "Автонастройка…", "Подготовка автонастройки профилей…")
        worker = Worker(lambda progress: autotest.run_autotest(progress), self)
        worker.progress.connect(self._on_autotest_progress)
        worker.succeeded.connect(self._on_autotest_success)
        worker.failed.connect(self._on_autotest_failed)
        self._track(worker)
        worker.start()

    def _on_autotest_progress(self, message: str) -> None:
        if not message:
            return
        self._show_message(message)
        short = message if len(message) <= 64 else message[:61].rstrip() + "…"
        if message.startswith("Тестирование:") or any(
            key in message
            for key in ("Остановка службы", "Запуск", "Встроенный", "Лучший профиль", "Профиль ")
        ):
            self.status_label.setText(f"Автонастройка: {short}")

    def _on_autotest_failed(self, message: str) -> None:
        self._set_busy(False)
        self._notify(f"Автонастройка не удалась: {message}", error=True)
        log_event(f"Автонастройка не удалась: {message}", "error")
        self._poll_status()

    def _on_autotest_success(self, result) -> None:
        self._set_busy(False)
        profile = result.get("profile") or ""
        self._reload_profiles()
        if profile and profile in self._profiles:
            self.profile_combo.blockSignals(True)
            self.profile_combo.setCurrentText(profile)
            self.profile_combo.blockSignals(False)
            self._selected_profile = profile
            self.lists_page.set_selected_profile(profile)
            self._settings.setValue("profile", profile)
        self._active_profile = profile
        ok = result.get("scores", {}).get(profile)
        detail = f" · {ok} OK" if ok is not None else ""
        source = " (встроенный тестер)" if result.get("fallback") else ""
        text = f"Автонастройка: лучший профиль {profile}{detail}{source}"
        self._apply_state(True, initial=True)
        self._notify(text)
        log_event(f"Автонастройка завершена: лучший профиль {profile}{detail}{source}", "ok")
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
        notes = (info.notes or "").strip()
        if len(notes) > 400:
            notes = notes[:400] + "…"
        text = (
            f"Доступно обновление оболочки v{info.version}.\n"
            "Скачать и установить сейчас? Приложение закроется и перезапустится."
        )
        if notes:
            text += "\n\n" + notes
        answer = QMessageBox.question(
            self, "Обновление оболочки", text, QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes
        )
        if answer != QMessageBox.Yes:
            return
        log_event(f"Загрузка обновления оболочки v{info.version}", "info")
        self._set_busy(True, "Обновление оболочки…", "Скачиваю новый ZapretControl.exe…")
        worker = Worker(lambda progress: updater.apply_shell_update(info, progress), self)
        worker.progress.connect(self._show_message)
        worker.succeeded.connect(self._on_shell_update_ready)
        worker.failed.connect(self._on_task_failed)
        self._track(worker)
        worker.start()

    def _on_shell_update_ready(self, _result) -> None:
        self._set_busy(False)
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
        self._visual = dict(data)
        self._theme_id = data.get("theme", visuals.DEFAULT_THEME)
        self._animated = bool(data.get("animated", True))
        self._accent = data.get("accent", "") or ""
        self.root_panel.set_visual(self._theme_id, self._animated, self._accent)
        self.power_btn.set_theme(visuals.theme_colors(self._theme_id, self._accent))
        self._apply_app_theme()
        self.diagnostics_page.set_theme(self._theme_id, self._animated, self._accent)
        self.presets_page.update_accent(
            visuals.theme_colors(self._theme_id, self._accent)["accent"]
        )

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
