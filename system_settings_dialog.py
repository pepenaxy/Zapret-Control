# -*- coding: utf-8 -*-
"""Модальное окно «Системные настройки» Zapret Control.

Содержит блоки «Автозапуск и трей» и «Папка установки», перенесённые из
страницы «Оформление».
"""

import os

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

import autostart
import config
import install_manager
import visuals
from logger import log_event
from visuals import NeonPanel
from widgets import SegmentedControl, TitleBar


class SettingsWorker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            result = self._fn(self.progress.emit)
        except Exception as exc:  # noqa: BLE001 — ошибка показывается в диалоге
            self.failed.emit(str(exc))
        else:
            self.succeeded.emit(result)


class SystemSettingsDialog(QDialog):
    autostart_changed = Signal(bool)
    minimized_changed = Signal(bool)

    def __init__(self, settings: dict = None, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(540, 470)
        self.setWindowTitle("Системные настройки")

        self._settings = dict(settings or visuals.load_settings())
        self._theme_id = self._settings.get("theme", visuals.DEFAULT_THEME)
        self._animated = bool(self._settings.get("animated", True))
        self._accent = self._settings.get("accent", "") or ""
        self._busy = False
        self._autostart_enabled = False
        self._workers = []
        self.relocated = False
        self._relocate_result = None

        self._build_ui()
        self._sync_autostart()
        self._refresh_install_path()
        self._center_on_parent()

    # ------------------------------------------------------------------ UI ---
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        root = NeonPanel(self._theme_id, self._animated, self, accent_override=self._accent)
        outer.addWidget(root)

        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        title_bar = TitleBar(
            "Системные настройки", f"v{config.SHELL_VERSION}",
            with_gear=False, with_diag=False,
        )
        title_bar.minimize_clicked.connect(self.showMinimized)
        title_bar.close_clicked.connect(self.reject)
        root_layout.addWidget(title_bar)

        content = QVBoxLayout()
        content.setContentsMargins(22, 8, 22, 16)
        content.setSpacing(12)
        root_layout.addLayout(content, 1)

        # --- Карточка «Автозапуск и трей» -------------------------------------
        auto_card = QFrame()
        auto_card.setObjectName("card")
        auto_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        auto_layout = QVBoxLayout(auto_card)
        auto_layout.setContentsMargins(14, 12, 14, 12)
        auto_layout.setSpacing(10)

        auto_title = QLabel("Автозапуск и трей")
        auto_title.setObjectName("cardTitle")
        auto_layout.addWidget(auto_title)

        self.autostart_seg = self._add_row(
            auto_layout, "Автозапуск с Windows", [("on", "вкл"), ("off", "выкл")], width=150
        )
        self.minimized_seg = self._add_row(
            auto_layout, "Запускать свернутым в трей", [("on", "вкл"), ("off", "выкл")], width=150
        )
        self.autostart_seg.changed.connect(self._on_autostart)
        self.minimized_seg.changed.connect(self._on_minimized)

        auto_hint = QLabel(
            "Автозапуск создаёт задачу Планировщика Windows с правами администратора "
            "и запускает приложение с Автонастройкой при входе в систему."
        )
        auto_hint.setObjectName("hintText")
        auto_hint.setWordWrap(True)
        auto_layout.addWidget(auto_hint)
        content.addWidget(auto_card)

        # --- Карточка «Папка установки» ---------------------------------------
        install_card = QFrame()
        install_card.setObjectName("card")
        install_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        install_layout = QVBoxLayout(install_card)
        install_layout.setContentsMargins(14, 12, 14, 12)
        install_layout.setSpacing(8)

        install_title = QLabel("Папка установки")
        install_title.setObjectName("cardTitle")
        install_layout.addWidget(install_title)

        self.install_path_label = QLabel("")
        self.install_path_label.setObjectName("hintText")
        self.install_path_label.setWordWrap(True)
        self.install_path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        install_layout.addWidget(self.install_path_label)

        install_buttons = QHBoxLayout()
        install_buttons.setSpacing(8)
        self.open_install_btn = QPushButton("Открыть")
        self.open_install_btn.setObjectName("secondary")
        self.open_install_btn.setCursor(Qt.PointingHandCursor)
        self.open_install_btn.clicked.connect(self._open_install_folder)
        self.move_install_btn = QPushButton("Перенести в другую папку...")
        self.move_install_btn.setObjectName("secondary")
        self.move_install_btn.setCursor(Qt.PointingHandCursor)
        self.move_install_btn.clicked.connect(self._move_install_folder)
        install_buttons.addWidget(self.open_install_btn)
        install_buttons.addWidget(self.move_install_btn, 1)
        install_layout.addLayout(install_buttons)

        install_hint = QLabel(
            "При выборе папки или диска автоматически используется вложенная папка "
            "ZapretControl. При переносе служба останавливается, файлы копируются, "
            "ярлыки обновляются, программа перезапускается."
        )
        install_hint.setObjectName("hintText")
        install_hint.setWordWrap(True)
        install_layout.addWidget(install_hint)
        content.addWidget(install_card)

        content.addStretch(1)

        self.message_label = QLabel("")
        self.message_label.setObjectName("message")
        self.message_label.setWordWrap(True)
        content.addWidget(self.message_label)

    def _add_row(self, parent_layout, title: str, options: list, width: int = 150) -> SegmentedControl:
        row = QHBoxLayout()
        row.setSpacing(10)
        label = QLabel(title)
        label.setObjectName("rowTitle")
        seg = SegmentedControl(options)
        seg.setMinimumWidth(width)
        seg.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        row.addWidget(label)
        row.addStretch(1)
        row.addWidget(seg)
        parent_layout.addLayout(row)
        return seg

    def _center_on_parent(self) -> None:
        parent = self.parentWidget()
        if parent is not None and parent.window() is not None:
            geo = parent.window().frameGeometry()
            self.move(geo.center().x() - self.width() // 2,
                      geo.center().y() - self.height() // 2)

    # ------------------------------------------------------------ автозапуск ---
    def _sync_autostart(self) -> None:
        try:
            self._autostart_enabled = autostart.is_enabled()
        except Exception:  # noqa: BLE001
            self._autostart_enabled = False
        self.autostart_seg.set_value("on" if self._autostart_enabled else "off", emit=False)
        self.minimized_seg.set_value(
            "on" if self._settings.get("minimized", True) else "off", emit=False
        )

    def _on_autostart(self, value: str) -> None:
        enable = value == "on"
        minimized = bool(self._settings.get("minimized", True))
        prev = "on" if self._autostart_enabled else "off"
        if self._busy:
            self.autostart_seg.set_value(prev, emit=False)
            return

        def job(_progress):
            if enable:
                autostart.enable(minimized)
            else:
                autostart.disable()
            return autostart.is_enabled()

        self._run(
            "Настройка автозапуска…",
            job,
            lambda result: self._after_autostart(bool(result)),
            on_fail=lambda _msg: self.autostart_seg.set_value(prev, emit=False),
        )

    def _after_autostart(self, enabled: bool) -> None:
        self._autostart_enabled = enabled
        self.autostart_seg.set_value("on" if enabled else "off", emit=False)
        if enabled:
            mode = "свернутым в трей (--minimized)" if self._settings.get("minimized", True) else "с обычным окном"
            msg = f"Автозапуск с Windows включён (задача {autostart.TASK_NAME}, {mode}, --autostart при старте)"
            log_event(msg, "ok")
        else:
            msg = "Автозапуск с Windows выключен"
            log_event(msg, "info")
        self._set_message(msg)
        self.autostart_changed.emit(enabled)

    def _on_minimized(self, value: str) -> None:
        minimized = value == "on"
        self._settings["minimized"] = minimized
        visuals.save_settings(self._settings)
        self.minimized_changed.emit(minimized)
        if self._busy:
            return
        if self._autostart_enabled:
            def job(_progress):
                autostart.enable(minimized)
                return autostart.is_enabled()

            self._run(
                "Обновление задачи автозапуска…",
                job,
                lambda _res: self._after_minimized(minimized),
            )
        else:
            self._after_minimized(minimized)

    def _after_minimized(self, minimized: bool) -> None:
        msg = "Режим автозапуска обновлён: " + (
            "свернутым в трей (--minimized) с Автонастройкой при старте"
            if minimized
            else "с обычным окном и Автонастройкой при старте"
        )
        log_event(msg, "info")
        self._set_message(msg)

    # ------------------------------------------------------------ папка ---
    def _refresh_install_path(self) -> None:
        if hasattr(self, "install_path_label"):
            self.install_path_label.setText(config.current_install_dir())

    def _open_install_folder(self) -> None:
        path = config.current_install_dir()
        if not os.path.isdir(path):
            self._set_message(f"Папка установки не найдена: {path}", error=True)
            return
        try:
            os.startfile(path)
        except OSError as exc:
            self._set_message(f"Не удалось открыть папку: {exc}", error=True)

    def _move_install_folder(self) -> None:
        if self._busy:
            return
        current = config.current_install_dir()
        start = current if os.path.isdir(current) else (os.path.dirname(current) or "C:\\")
        selected = QFileDialog.getExistingDirectory(self, "Выберите новую папку установки", start)
        if not selected:
            return
        try:
            target = install_manager.validate_install_dir(selected)
        except ValueError as exc:
            self._set_message(str(exc), error=True)
            return
        if target != selected:
            self._set_message(f"Выбрана вложенная папка установки: {target}")
            log_event(f"Перенос установки: автоматически выбрана папка {target}", "info")
        if os.path.normcase(os.path.normpath(target)) == os.path.normcase(os.path.normpath(current)):
            self._set_message("Выбрана текущая папка установки.", error=True)
            return
        log_event(f"Перенос установки: {current} → {target}", "info")

        def job(progress):
            return install_manager.relocate_installation(target, old_dir=current, progress=progress)

        self._run("Перенос установки…", job, self._after_move)

    def _after_move(self, result) -> None:
        self._relocate_result = result
        self.relocated = True
        new_dir = result.get("new_dir", "") if isinstance(result, dict) else ""
        msg = f"Установка перенесена в {new_dir}. Программа перезапускается…"
        self._set_message(msg)
        log_event(msg, "ok")
        QTimer.singleShot(500, self.accept)

    # ------------------------------------------------------------ утилиты ---
    def _run(self, message: str, fn, on_success, on_fail=None) -> None:
        self._busy = True
        self._set_controls_enabled(False)
        self._set_message(message)
        worker = SettingsWorker(fn, self)
        worker.progress.connect(self._set_message)
        worker.succeeded.connect(lambda result: self._on_worker_success(result, on_success))
        worker.failed.connect(lambda msg: self._on_worker_failed(msg, on_fail))
        self._workers.append(worker)
        worker.finished.connect(lambda w=worker: self._workers.remove(w) if w in self._workers else None)
        worker.start()

    def _on_worker_success(self, result, on_success) -> None:
        self._busy = False
        self._set_controls_enabled(True)
        self._refresh_install_path()
        if on_success:
            on_success(result)

    def _on_worker_failed(self, message: str, on_fail=None) -> None:
        self._busy = False
        self._set_controls_enabled(True)
        self._refresh_install_path()
        self._set_message(message, error=True)
        log_event(f"Ошибка: {message}", "error")
        if on_fail:
            on_fail(message)

    def _set_controls_enabled(self, enabled: bool) -> None:
        self.autostart_seg.setEnabled(enabled)
        self.minimized_seg.setEnabled(enabled)
        if hasattr(self, "open_install_btn"):
            self.open_install_btn.setEnabled(enabled)
            self.move_install_btn.setEnabled(enabled)

    def _set_message(self, text: str, error: bool = False) -> None:
        from PySide6.QtWidgets import QApplication
        # Цвет берём из глобальной темы через стандартную палитру/константы theme.
        import theme
        self.message_label.setStyleSheet(f"color: {theme.DANGER if error else theme.MUTED};")
        self.message_label.setText(text)

    def reject(self) -> None:
        if self._busy:
            self._set_message("Дождитесь завершения операции…")
            return
        super().reject()
