# -*- coding: utf-8 -*-
"""Модальное окно «Центр управления» Zapret Control.

Единое окно с тремя вкладками:
  * «Списки и Стратегии» — выбор стратегии (Стратегия 1, 2, ...), фильтры,
    редактор list-general-user.txt и пресеты доменов;
  * «Диагностика и Сеть» — доступность сервисов, быстрый тест сайта,
    умный hosts, Авто-Доктор и журнал событий;
  * «Система и Установка» — автозапуск, трей, Watchdog, бэкап ZIP и папка установки.
"""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

import bat_parser
import config
import icons
import theme
import visuals
from diagnostics_page import DiagnosticsPage
from lists_page import ListsPage
from logger import log_event
from presets_page import PresetsPage
from system_settings_dialog import SystemSettingsPage
from visuals import NeonPanel
from widgets import TitleBar


class ControlCenterDialog(QDialog):
    profile_selected = Signal(str)
    settings_applied = Signal()
    settings_restored = Signal(dict)
    autostart_changed = Signal(bool)
    minimized_changed = Signal(bool)
    watchdog_changed = Signal(bool)

    TABS = [
        ("Списки и Стратегии", "lists"),
        ("Диагностика и Сеть", "diag"),
        ("Система и Установка", "system"),
    ]

    def __init__(self, settings: dict, profiles: list, selected_profile: str, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(920, 680)
        self.setWindowTitle("Центр управления")

        self._settings = dict(settings or visuals.load_settings())
        self._theme_id = self._settings.get("theme", visuals.DEFAULT_THEME)
        self._animated = bool(self._settings.get("animated", True))
        self._accent = self._settings.get("accent", "") or ""
        self._profiles = bat_parser.strategy_profiles(profiles)
        self._selected_profile = selected_profile or (self._profiles[0] if self._profiles else "")
        self.relocated = False

        self._build_ui()
        self.set_profiles(self._profiles, self._selected_profile)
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
            "Центр управления", f"v{config.SHELL_VERSION}",
            with_gear=False, with_diag=False,
        )
        self.title_bar.minimize_clicked.connect(self.showMinimized)
        self.title_bar.close_clicked.connect(self.accept)
        root_layout.addWidget(self.title_bar)

        body = QVBoxLayout()
        body.setContentsMargins(20, 6, 20, 16)
        body.setSpacing(10)
        root_layout.addLayout(body, 1)

        # --- Вкладки -----------------------------------------------------------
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

        # --- Вкладка 1: Списки и Стратегии -------------------------------------
        self.lists_page = ListsPage(self._selected_profile, embedded=True)
        self.lists_page.settings_applied.connect(self.settings_applied.emit)

        tab_lists_scroll = QScrollArea()
        tab_lists_scroll.setObjectName("pageScroll")
        tab_lists_scroll.setWidgetResizable(True)
        tab_lists_scroll.setFrameShape(QFrame.Shape.NoFrame)
        tab_lists_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        tab_lists_scroll.viewport().setAutoFillBackground(False)
        lists_container = QWidget()
        lists_container.setObjectName("pageScrollContent")
        lists_container.setAttribute(Qt.WA_TranslucentBackground, True)
        lists_layout = QVBoxLayout(lists_container)
        lists_layout.setContentsMargins(2, 4, 8, 6)
        lists_layout.setSpacing(10)

        lists_layout.addWidget(self._build_strategy_card())
        lists_layout.addWidget(self.lists_page)

        self.presets_page = PresetsPage(embedded=True)
        self.presets_page.settings_applied.connect(self.settings_applied.emit)
        lists_layout.addWidget(self.presets_page)
        lists_layout.addStretch(1)
        tab_lists_scroll.setWidget(lists_container)
        self.lists_scroll = tab_lists_scroll
        self.stack.addWidget(tab_lists_scroll)

        # --- Вкладка 2: Диагностика и Сеть -------------------------------------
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

        # --- Вкладка 3: Система и Установка ------------------------------------
        self.system_page = SystemSettingsPage(self._settings)
        self.system_page.autostart_changed.connect(self.autostart_changed.emit)
        self.system_page.minimized_changed.connect(self.minimized_changed.emit)
        self.system_page.watchdog_changed.connect(self.watchdog_changed.emit)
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
        sys_layout.setContentsMargins(2, 4, 8, 6)
        sys_layout.addWidget(self.system_page)
        tab_sys_scroll.setWidget(sys_container)
        self.sys_scroll = tab_sys_scroll
        self.stack.addWidget(tab_sys_scroll)

        self.show_tab(0)

    def _build_strategy_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        title = QLabel("Стратегия zapret")
        title.setObjectName("cardTitle")
        layout.addWidget(title)

        row = QHBoxLayout()
        row.setSpacing(10)
        label = QLabel("Стратегия")
        label.setObjectName("rowTitle")
        self.strategy_combo = QComboBox()
        self.strategy_combo.setObjectName("profileCombo")
        self.strategy_combo.setCursor(Qt.PointingHandCursor)
        self.strategy_combo.setMinimumWidth(260)
        self.strategy_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.strategy_combo.setToolTip("Выберите стратегию (файл general*.bat)")
        self.strategy_combo.currentIndexChanged.connect(self._on_strategy_changed)
        row.addWidget(label)
        row.addStretch(1)
        row.addWidget(self.strategy_combo, 2)
        layout.addLayout(row)

        self.strategy_original_label = QLabel("")
        self.strategy_original_label.setObjectName("strategyOriginal")
        self.strategy_original_label.setWordWrap(True)
        layout.addWidget(self.strategy_original_label)

        hint = QLabel(
            "Стратегия применяется при следующем включении службы или сразу через "
            "иконку в системном трее. Выбор также доступен в подменю трея."
        )
        hint.setObjectName("hintText")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _center_on_parent(self) -> None:
        parent = self.parentWidget()
        if parent is not None and parent.window() is not None:
            geo = parent.window().frameGeometry()
            self.move(geo.center().x() - self.width() // 2,
                      geo.center().y() - self.height() // 2)

    # ------------------------------------------------------------ данные ---
    def set_profiles(self, profiles: list, selected: str = "") -> None:
        self._profiles = bat_parser.strategy_profiles(profiles)
        if selected in self._profiles:
            self._selected_profile = selected
        elif self._selected_profile not in self._profiles:
            self._selected_profile = self._profiles[0] if self._profiles else ""
        labels = bat_parser.strategy_labels(self._profiles)
        self.strategy_combo.blockSignals(True)
        self.strategy_combo.clear()
        for name in self._profiles:
            self.strategy_combo.addItem(labels.get(name, name), name)
            index = self.strategy_combo.count() - 1
            self.strategy_combo.setItemData(index, name, Qt.ToolTipRole)
            self.strategy_combo.setItemData(
                index, f"{labels.get(name, name)} · {name}", Qt.ToolTipRole
            )
        if self._selected_profile in self._profiles:
            self.strategy_combo.setCurrentIndex(self._profiles.index(self._selected_profile))
        self.strategy_combo.blockSignals(False)
        self.lists_page.set_selected_profile(self._selected_profile)
        self._update_strategy_original()

    def set_selected_profile(self, name: str) -> None:
        if name not in self._profiles:
            self._profiles = bat_parser.strategy_profiles()
            self.set_profiles(self._profiles, name)
            return
        self._selected_profile = name
        self.strategy_combo.blockSignals(True)
        index = self.strategy_combo.findData(name)
        if index >= 0:
            self.strategy_combo.setCurrentIndex(index)
        self.strategy_combo.blockSignals(False)
        self.lists_page.set_selected_profile(name)
        self._update_strategy_original()

    def _update_strategy_original(self) -> None:
        name = self._selected_profile
        if name:
            label = bat_parser.strategy_label(name, self._profiles)
            self.strategy_original_label.setText(f"Файл: {name}  ·  {label}")
        else:
            self.strategy_original_label.setText("Стратегии general*.bat не найдены")

    def _on_strategy_changed(self, index: int) -> None:
        if index < 0:
            return
        name = self.strategy_combo.itemData(index)
        if not name or name == self._selected_profile:
            return
        self._selected_profile = name
        self.lists_page.set_selected_profile(name)
        self._update_strategy_original()
        label = bat_parser.strategy_label(name, self._profiles)
        log_event(f"Выбрана {label} ({name})", "info")
        self.profile_selected.emit(name)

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
        self.root_panel.set_visual(
            theme_id, self._animated, self._accent,
            snow=bool(data.get("snow", False)),
            background=data.get("background", visuals.DEFAULT_BACKGROUND),
        )
        self.diagnostics_page.set_theme(theme_id, self._animated, self._accent)
        try:
            colors = visuals.theme_colors(theme_id, self._accent)
            self.presets_page.update_accent(colors["accent"])
        except Exception:  # noqa: BLE001
            pass

    def show_tab(self, index: int) -> None:
        if index < 0 or index >= self.stack.count():
            return
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self._tab_buttons):
            btn.setChecked(i == index)
        if index == 0:
            self.lists_page.refresh()
        elif index == 1:
            self.diagnostics_page.refresh_if_needed()
        elif index == 2:
            self.system_page._refresh_install_path()

    def refresh_pages(self) -> None:
        self.lists_page.refresh()
        self.presets_page.refresh()
        self.diagnostics_page.refresh_if_needed()
