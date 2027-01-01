# -*- coding: utf-8 -*-
"""Страница «Telegram» — управление локальным прокси tglock-cli для Telegram."""

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import theme
from logger import log_event
from tglock_manager import TglockManager, get_local_ipv4


class TelegramPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self.manager = TglockManager(self)
        self.manager.status_changed.connect(self._on_status_changed)
        self.manager.link_updated.connect(self._on_link_updated)
        self.manager.log_received.connect(self._on_log_received)
        self.manager.download_finished.connect(self._on_download_finished)

        self._build_ui()
        self._load_from_manager()

        # Автозапуск прокси, если включено в настройках и бинарник на месте.
        if self.manager.autostart and self.manager.is_binary_ready():
            self.manager.start(
                port=self.port_spin.value(),
                lan_enabled=self.lan_chk.isChecked(),
            )

    # ------------------------------------------------------------------ UI ---
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea(self)
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)

        container = QWidget()
        container.setObjectName("pageScrollContent")
        container.setAttribute(Qt.WA_TranslucentBackground, True)
        content = QVBoxLayout(container)
        content.setContentsMargins(22, 8, 22, 14)
        content.setSpacing(10)
        scroll.setWidget(container)
        outer.addWidget(scroll, 1)

        # --- Карточка управления прокси ---
        ctrl_card = QFrame()
        ctrl_card.setObjectName("card")
        ctrl_layout = QVBoxLayout(ctrl_card)
        ctrl_layout.setContentsMargins(14, 12, 14, 12)
        ctrl_layout.setSpacing(12)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_label = QLabel("Прокси для Telegram (tglock-cli)")
        title_label.setObjectName("cardTitle")
        title_row.addWidget(title_label)
        title_row.addStretch(1)

        self.status_dot = QLabel("●")
        self.status_dot.setStyleSheet(f"color: {theme.DANGER}; font-size: 14px;")
        self.status_text_lbl = QLabel("Остановлен")
        self.status_text_lbl.setObjectName("hintText")
        title_row.addWidget(self.status_dot)
        title_row.addWidget(self.status_text_lbl)
        ctrl_layout.addLayout(title_row)

        # Настройки (порт, LAN)
        settings_row = QHBoxLayout()
        settings_row.setSpacing(10)

        port_label = QLabel("Порт:")
        settings_row.addWidget(port_label)

        self.port_spin = QSpinBox()
        self.port_spin.setObjectName("portSpin")
        self.port_spin.setRange(1024, 65535)
        self.port_spin.setValue(1080)
        self.port_spin.setFixedWidth(96)
        self.port_spin.setToolTip("Локальный порт прокси tglock-cli (по умолчанию 1080)")
        self.port_spin.valueChanged.connect(self._on_settings_changed)
        settings_row.addWidget(self.port_spin)

        self.lan_chk = QCheckBox("Режим LAN (доступ из сети)")
        self.lan_chk.setToolTip("Разрешить подключение к прокси с других устройств домашней сети (--lan)")
        self.lan_chk.toggled.connect(self._on_lan_toggled)
        settings_row.addWidget(self.lan_chk)

        self.ip_lbl = QLabel(f"IPv4: {get_local_ipv4()}")
        self.ip_lbl.setObjectName("hintText")
        settings_row.addWidget(self.ip_lbl)
        settings_row.addStretch(1)
        ctrl_layout.addLayout(settings_row)

        self.autostart_chk = QCheckBox("Запускать прокси автоматически вместе с приложением")
        self.autostart_chk.toggled.connect(self._on_settings_changed)
        ctrl_layout.addWidget(self.autostart_chk)

        # Кнопки действий
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.toggle_btn = QPushButton("Запустить")
        self.toggle_btn.setObjectName("accent")
        self.toggle_btn.setCursor(Qt.PointingHandCursor)
        self.toggle_btn.clicked.connect(self._on_toggle_clicked)
        btn_row.addWidget(self.toggle_btn)

        self.connect_btn = QPushButton("Подключить Telegram")
        self.connect_btn.setObjectName("secondary")
        self.connect_btn.setCursor(Qt.PointingHandCursor)
        self.connect_btn.setEnabled(False)
        self.connect_btn.clicked.connect(self._on_connect_telegram)
        btn_row.addWidget(self.connect_btn)

        self.update_bin_btn = QPushButton("Обновить бинарник")
        self.update_bin_btn.setObjectName("secondary")
        self.update_bin_btn.setCursor(Qt.PointingHandCursor)
        self.update_bin_btn.setToolTip("Скачать последнюю Windows x64 сборку tglock-cli с GitHub")
        self.update_bin_btn.clicked.connect(self._on_update_binary)
        btn_row.addWidget(self.update_bin_btn)

        btn_row.addStretch(1)
        ctrl_layout.addLayout(btn_row)
        content.addWidget(ctrl_card)

        # --- Карточка ссылки ---
        link_card = QFrame()
        link_card.setObjectName("card")
        link_layout = QVBoxLayout(link_card)
        link_layout.setContentsMargins(14, 12, 14, 12)
        link_layout.setSpacing(8)

        link_title = QLabel("Ссылка подключения (tg://proxy)")
        link_title.setObjectName("cardTitle")
        link_layout.addWidget(link_title)

        link_sub_row = QHBoxLayout()
        link_sub_row.setSpacing(8)
        self.link_input = QLineEdit()
        self.link_input.setObjectName("field")
        self.link_input.setReadOnly(True)
        self.link_input.setPlaceholderText("Ссылка появится после запуска прокси...")
        link_sub_row.addWidget(self.link_input, 1)

        self.copy_btn = QPushButton("Копировать")
        self.copy_btn.setObjectName("secondary")
        self.copy_btn.setCursor(Qt.PointingHandCursor)
        self.copy_btn.clicked.connect(self._on_copy_link)
        link_sub_row.addWidget(self.copy_btn)
        link_layout.addLayout(link_sub_row)

        self.link_hint = QLabel("Локальная ссылка: 127.0.0.1. При включённом LAN в поле показывается адрес в сети.")
        self.link_hint.setObjectName("hintText")
        self.link_hint.setWordWrap(True)
        link_layout.addWidget(self.link_hint)
        content.addWidget(link_card)

        # --- Карточка логов ---
        log_card = QFrame()
        log_card.setObjectName("card")
        log_layout = QVBoxLayout(log_card)
        log_layout.setContentsMargins(14, 12, 14, 12)
        log_layout.setSpacing(8)

        log_title_row = QHBoxLayout()
        log_title = QLabel("Логи tglock-cli")
        log_title.setObjectName("cardTitle")
        log_title_row.addWidget(log_title)
        log_title_row.addStretch(1)

        self.clear_log_btn = QPushButton("Очистить")
        self.clear_log_btn.setObjectName("secondary")
        self.clear_log_btn.setCursor(Qt.PointingHandCursor)
        self.clear_log_btn.clicked.connect(self._clear_log)
        log_title_row.addWidget(self.clear_log_btn)
        log_layout.addLayout(log_title_row)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setFixedHeight(160)
        self.log_view.setMaximumBlockCount(500)
        log_layout.addWidget(self.log_view)
        content.addWidget(log_card)

        content.addStretch(1)

    # ------------------------------------------------------------ состояние ---
    def _load_from_manager(self):
        self.port_spin.blockSignals(True)
        self.lan_chk.blockSignals(True)
        self.autostart_chk.blockSignals(True)
        self.port_spin.setValue(self.manager.port)
        self.lan_chk.setChecked(self.manager.lan_enabled)
        self.autostart_chk.setChecked(self.manager.autostart)
        self.port_spin.blockSignals(False)
        self.lan_chk.blockSignals(False)
        self.autostart_chk.blockSignals(False)
        self._update_link_view()
        self._on_status_changed(self.manager.is_running())

    def _save_current_settings(self):
        self.manager.save_settings(
            port=self.port_spin.value(),
            lan_enabled=self.lan_chk.isChecked(),
            autostart=self.autostart_chk.isChecked(),
        )

    def _on_settings_changed(self, *_args):
        self._save_current_settings()

    def _on_lan_toggled(self, _checked: bool):
        self._save_current_settings()
        self._update_link_view()

    def refresh_local_ip(self) -> None:
        self.ip_lbl.setText(f"IPv4: {get_local_ipv4()}")

    def _active_link(self) -> str:
        if self.lan_chk.isChecked() and self.manager.lan_link:
            return self.manager.lan_link
        return self.manager.local_link

    def current_link(self) -> str:
        """Публичный доступ к актуальной ссылке tg://proxy для HUD-подключения."""
        return self._active_link()

    def start_proxy(self) -> None:
        """Сохранить настройки и запустить локальный прокси tglock-cli."""
        self._save_current_settings()
        self.manager.start(
            port=self.port_spin.value(),
            lan_enabled=self.lan_chk.isChecked(),
        )

    def _update_link_view(self):
        self.link_input.setText(self._active_link())

    # ------------------------------------------------------------- кнопки ---
    def _on_toggle_clicked(self):
        self._save_current_settings()
        if self.manager.is_running():
            self.manager.stop()
        else:
            self.manager.start(
                port=self.port_spin.value(),
                lan_enabled=self.lan_chk.isChecked(),
            )

    def _on_status_changed(self, running: bool):
        if running:
            self.status_dot.setStyleSheet(f"color: {theme.GREEN}; font-size: 14px;")
            self.status_text_lbl.setText(f"Запущен (порт {self.manager.port})")
            self.toggle_btn.setText("Остановить")
            self.connect_btn.setEnabled(True)
        else:
            self.status_dot.setStyleSheet(f"color: {theme.DANGER}; font-size: 14px;")
            self.status_text_lbl.setText("Остановлен")
            self.toggle_btn.setText("Запустить")
            self.connect_btn.setEnabled(False)
            self.link_input.clear()
        # Порт и LAN применяются при следующем запуске.
        self.port_spin.setEnabled(not running)
        self.lan_chk.setEnabled(not running)

    def _on_link_updated(self, local_link: str, lan_link: str):
        self._update_link_view()

    def _on_log_received(self, text: str):
        self.log_view.appendPlainText(text)
        bar = self.log_view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _on_download_finished(self, success: bool, msg: str):
        self.update_bin_btn.setEnabled(True)
        self.update_bin_btn.setText("Обновить бинарник")
        if success:
            log_event(f"tglock-cli успешно скачан: {msg}", "info")
        else:
            log_event(f"Ошибка скачивания tglock-cli: {msg}", "error")

    def _on_connect_telegram(self):
        link = self.manager.local_link or self.link_input.text().strip()
        if not link:
            link = f"tg://proxy?server=127.0.0.1&port={self.port_spin.value()}&secret="
        if not QDesktopServices.openUrl(QUrl(link)):
            self._on_log_received("[ERR] Не удалось открыть ссылку в клиенте Telegram.")
            return
        log_event("Открыта ссылка подключения Telegram в клиенте", "info")

    def _on_update_binary(self):
        self.update_bin_btn.setEnabled(False)
        self.update_bin_btn.setText("Загрузка...")
        self._on_log_received("[INFO] Запуск обновления tglock-cli...")
        self.manager.download_binary()

    def _on_copy_link(self):
        link = self.link_input.text().strip()
        if not link:
            self._on_log_received("[INFO] Ссылка пока не сформирована — сначала запустите прокси.")
            return
        QApplication.clipboard().setText(link)
        log_event("Ссылка подключения скопирована в буфер обмена", "info")
        self._on_log_received("[INFO] Ссылка скопирована в буфер обмена.")

    def _clear_log(self):
        self.log_view.clear()
