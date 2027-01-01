# -*- coding: utf-8 -*-
"""Модальное окно «Центр управления» Apex (2 вкладки).

  * «Диагностика и Сеть» — доступность сервисов, быстрый тест сайта,
    умный hosts, Авто-Доктор, журнал Стража и лог событий;
  * «Система и Установка» — автозапуск, трей, Watchdog, Страж подключения,
    горячие клавиши, бэкап ZIP и папка установки.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

import config
import theme
import visuals
from diagnostics_page import DiagnosticsPage
from system_settings_dialog import SystemSettingsPage
from visuals import NeonPanel
from widgets import TitleBar


class ControlCenterDialog(QDialog):
    settings_applied = Signal()
    settings_restored = Signal(dict)
    autostart_changed = Signal(bool)
    minimized_changed = Signal(bool)
    watchdog_changed = Signal(bool)
    connection_guard_changed = Signal(bool)
    guard_check_requested = Signal()

    TABS = [
        ("Диагностика и Сеть", "diag"),
        ("Система и Установка", "system"),
    ]

    def __init__(self, settings: dict, profiles: list, selected_profile: str, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(920, 680)
        self.setWindowTitle(f"{config.APP_NAME} — Центр управления")

        self._settings = dict(settings or visuals.load_settings())
        self._theme_id = self._settings.get("theme", visuals.DEFAULT_THEME)
        self._animated = bool(self._settings.get("animated", True))
        self._accent = self._settings.get("accent", "") or ""
        self.relocated = False

        self._build_ui()
        self._center_on_parent()

    # ------------------------------------------------------------------ UI ---
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        root = NeonPanel(
            self._theme_id, self._animated, self,
            accent_override=self._accent,
            snow=bool(self._settings.get("snow", False)),
            background=self._settings.get("background", visuals.DEFAULT_BACKGROUND),
        )
        self.root_panel = root
        outer.addWidget(root)

        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.title_bar = TitleBar(
            f"{config.APP_NAME} — Центр управления", f"v{config.SHELL_VERSION}",
            with_gear=False, with_diag=False,
        )
        self.title_bar.minimize_clicked.connect(self.showMinimized)
        self.title_bar.close_clicked.connect(self.accept)
        root_layout.addWidget(self.title_bar)

        body = QVBoxLayout()
        body.setContentsMargins(20, 4, 20, 12)
        body.setSpacing(8)
        root_layout.addLayout(body, 1)

        tab_bar_frame = QFrame()
        tab_bar_frame.setObjectName("ccTabBar")
        tab_bar_layout = QHBoxLayout(tab_bar_frame)
        tab_bar_layout.setContentsMargins(4, 4, 4, 4)
        tab_bar_layout.setSpacing(4)
        self._tab_group = QButtonGroup(self)
        self._tab_group.setExclusive(True)
        self._tab_buttons = []
        for index, (label, _key) in enumerate(self.TABS):
            btn = QPushButton(label)
            btn.setObjectName("ccTab")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            btn.setMinimumHeight(32)
            btn.clicked.connect(lambda _checked=False, i=index: self.show_tab(i))
            self._tab_group.addButton(btn, index)
            tab_bar_layout.addWidget(btn, 1)
            self._tab_buttons.append(btn)
        body.addWidget(tab_bar_frame)

        self.stack = QStackedWidget()
        self.stack.setObjectName("pages")
        self.stack.setAttribute(Qt.WA_TranslucentBackground, True)
        body.addWidget(self.stack, 1)

        # --- Вкладка 1: Диагностика и Сеть -------------------------------------
        self.diagnostics_page = DiagnosticsPage(self._theme_id, self._animated, self._accent)
        self.diagnostics_page.settings_applied.connect(self.settings_applied.emit)
        tab_diag_scroll = QScrollArea()
        tab_diag_scroll.setObjectName("pageScroll")
        tab_diag_scroll.setWidgetResizable(True)
        tab_diag_scroll.setFrameShape(QFrame.Shape.NoFrame)
        tab_diag_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        tab_diag_scroll.viewport().setAutoFillBackground(False)
        diag_holder = QWidget()
        diag_holder.setAttribute(Qt.WA_TranslucentBackground, True)
        diag_holder.setObjectName("pageScrollContent")
        diag_layout = QVBoxLayout(diag_holder)
        diag_layout.setContentsMargins(0, 0, 0, 0)
        diag_layout.addWidget(self.diagnostics_page)
        tab_diag_scroll.setWidget(diag_holder)
        self.stack.addWidget(tab_diag_scroll)

        # --- Вкладка 2: Система и Установка ------------------------------------
        self.system_page = SystemSettingsPage(self._settings)
        self.system_page.autostart_changed.connect(self.autostart_changed.emit)
        self.system_page.minimized_changed.connect(self.minimized_changed.emit)
        self.system_page.watchdog_changed.connect(self.watchdog_changed.emit)
        self.system_page.connection_guard_changed.connect(self.connection_guard_changed.emit)
        self.system_page.guard_check_requested.connect(self.guard_check_requested.emit)
        self.system_page.settings_restored.connect(self._on_settings_restored)
        tab_sys_scroll = QScrollArea()
        tab_sys_scroll.setObjectName("pageScroll")
        tab_sys_scroll.setWidgetResizable(True)
        tab_sys_scroll.setFrameShape(QFrame.Shape.NoFrame)
        tab_sys_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        tab_sys_scroll.viewport().setAutoFillBackground(False)
        sys_container = QWidget()
        sys_container.setObjectName("pageScrollContent")
        sys_container.setAttribute(Qt.WA_TranslucentBackground, True)
        sys_layout = QVBoxLayout(sys_container)
        sys_layout.setContentsMargins(2, 4, 8, 14)
        sys_layout.addWidget(self.system_page)
        tab_sys_scroll.setWidget(sys_container)
        self.sys_scroll = tab_sys_scroll
        self.stack.addWidget(tab_sys_scroll)

        self.show_tab(0)

    def _center_on_parent(self) -> None:
        parent = self.parentWidget()
        if parent is not None and parent.window() is not None:
            geo = parent.window().frameGeometry()
            self.move(geo.center().x() - self.width() // 2,
                      geo.center().y() - self.height() // 2)

    def _on_settings_restored(self, settings: dict) -> None:
        self._settings = dict(settings)
        self.settings_restored.emit(dict(settings))

    # ------------------------------------------------------------- тема ---
    def set_theme(self, theme_id: str, animated: bool, accent: str, settings: dict = None) -> None:
        self._theme_id = theme_id
        self._animated = bool(animated)
        self._accent = accent or ""
        data = dict(settings or self._settings)
        self._settings = data
        if hasattr(self, "system_page"):
            self.system_page._settings = dict(data)
            self.system_page.sync_connection_guard()
        self.root_panel.set_visual(
            theme_id, self._animated, self._accent,
            snow=bool(data.get("snow", False)),
            background=data.get("background", visuals.DEFAULT_BACKGROUND),
        )
        self.diagnostics_page.set_theme(theme_id, self._animated, self._accent)

    def set_connection_guard(self, enabled: bool) -> None:
        self._settings["connection_guard"] = bool(enabled)
        if hasattr(self, "system_page"):
            self.system_page.set_connection_guard(enabled)

    def set_guard_check_state(self, busy: bool, text: str = "", error: bool = False) -> None:
        if hasattr(self, "system_page"):
            self.system_page.set_guard_check_state(busy, text, error)

    def show_tab(self, index: int) -> None:
        if index < 0 or index >= self.stack.count():
            return
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self._tab_buttons):
            btn.setChecked(i == index)
        if index == 0:
            self.diagnostics_page.refresh_if_needed()
            self.diagnostics_page.refresh_guard_history()
        elif index == 1:
            self.system_page._refresh_install_path()

    def refresh_pages(self) -> None:
        self.diagnostics_page.refresh_if_needed()
        self.diagnostics_page.refresh_guard_history()
