# -*- coding: utf-8 -*-
"""Системные настройки Apex и вкладка «Система и Установка».

Содержит блоки «Автозапуск и трей», «Watchdog (автоконтроль службы)»,
«Резервная копия (ZIP)» и «Папка установки». Используется внутри окна
«Центр управления» как страница, а SystemSettingsDialog оставлен для
совместимости как отдельное модальное окно.
"""

import os

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import autostart
import backup_manager
import config
import install_manager
import theme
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


class SystemSettingsPage(QWidget):
    autostart_changed = Signal(bool)
    minimized_changed = Signal(bool)
    watchdog_changed = Signal(bool)
    connection_guard_changed = Signal(bool)
    guard_check_requested = Signal()
    settings_restored = Signal(dict)

    def __init__(self, settings: dict = None, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._settings = dict(settings or visuals.load_settings())
        self._busy = False
        self._guard_checking = False
        self._autostart_enabled = False
        self._workers = []
        self.relocated = False
        self._relocate_result = None

        self._build_ui()
        self._sync_autostart()
        self._refresh_install_path()

    # ------------------------------------------------------------------ UI ---
    def _build_ui(self) -> None:
        content = QVBoxLayout(self)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(8)

        # --- Карточка «Автозапуск и трей» -------------------------------------
        auto_card = QFrame()
        auto_card.setObjectName("card")
        auto_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        auto_layout = QVBoxLayout(auto_card)
        auto_layout.setContentsMargins(14, 10, 14, 10)
        auto_layout.setSpacing(7)

        auto_title = QLabel("Автозапуск и трей")
        auto_title.setObjectName("cardTitle")
        auto_layout.addWidget(auto_title)

        self.autostart_seg = self._add_row(
            auto_layout, "Автозапуск с Windows", [("off", "ВЫКЛ"), ("on", "ВКЛ")], width=150
        )
        self.minimized_seg = self._add_row(
            auto_layout, "Запускать свернутым в трей", [("off", "ВЫКЛ"), ("on", "ВКЛ")], width=150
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

        # --- Карточка «Watchdog» -----------------------------------------------
        wd_card = QFrame()
        wd_card.setObjectName("card")
        wd_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        wd_layout = QVBoxLayout(wd_card)
        wd_layout.setContentsMargins(14, 10, 14, 10)
        wd_layout.setSpacing(6)
        wd_title = QLabel("Watchdog (автоконтроль службы)")
        wd_title.setObjectName("cardTitle")
        wd_layout.addWidget(wd_title)
        self.watchdog_seg = self._add_row(
            wd_layout, "Перезапускать службу при падении winws2.exe",
            [("off", "ВЫКЛ"), ("on", "ВКЛ")], width=150
        )
        self.watchdog_seg.changed.connect(self._on_watchdog)
        wd_hint = QLabel(
            "Если процесс winws2.exe неожиданно завершился, приложение автоматически "
            "перезапустит службу zapret и запишет событие в журнал."
        )
        wd_hint.setObjectName("hintText")
        wd_hint.setWordWrap(True)
        wd_layout.addWidget(wd_hint)
        content.addWidget(wd_card)

        # --- Карточка «Страж подключения» -------------------------------------
        guard_card = QFrame()
        guard_card.setObjectName("card")
        guard_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        guard_layout = QVBoxLayout(guard_card)
        guard_layout.setContentsMargins(14, 10, 14, 10)
        guard_layout.setSpacing(6)

        guard_title = QLabel("Страж подключения")
        guard_title.setObjectName("cardTitle")
        guard_layout.addWidget(guard_title)

        guard_row = QHBoxLayout()
        guard_row.setSpacing(8)
        guard_label = QLabel("Страж подключения (проверка каждые 30 мин)")
        guard_label.setObjectName("rowTitle")
        guard_label.setWordWrap(True)
        self.guard_check_btn = QPushButton("Проверить сейчас")
        self.guard_check_btn.setObjectName("compactBtn")
        self.guard_check_btn.setCursor(Qt.PointingHandCursor)
        self.guard_check_btn.setFocusPolicy(Qt.NoFocus)
        self.guard_check_btn.setToolTip("Запустить проверку Стража подключения вручную")
        self.guard_check_btn.clicked.connect(self._on_guard_check_clicked)
        self.guard_seg = SegmentedControl([("off", "ВЫКЛ"), ("on", "ВКЛ")])
        self.guard_seg.setMinimumWidth(150)
        self.guard_seg.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.guard_seg.changed.connect(self._on_connection_guard)
        guard_row.addWidget(guard_label, 1)
        guard_row.addWidget(self.guard_check_btn)
        guard_row.addWidget(self.guard_seg)
        guard_layout.addLayout(guard_row)

        guard_hint = QLabel(
            "Автоматически запускает подбор рабочего профиля при потере доступа к сервисам."
        )
        guard_hint.setObjectName("hintText")
        guard_hint.setWordWrap(True)
        guard_layout.addWidget(guard_hint)

        self.guard_status_label = QLabel("")
        self.guard_status_label.setObjectName("hintText")
        self.guard_status_label.setWordWrap(True)
        guard_layout.addWidget(self.guard_status_label)
        content.addWidget(guard_card)

        # Горячие клавиши вынесены в отдельную вкладку «Клавиши» бокового меню.

        # --- Карточка «Резервная копия (ZIP)» ----------------------------------
        backup_card = QFrame()
        backup_card.setObjectName("card")
        backup_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        backup_layout = QVBoxLayout(backup_card)
        backup_layout.setContentsMargins(14, 10, 14, 10)
        backup_layout.setSpacing(6)
        backup_title = QLabel("Резервная копия и восстановление (ZIP)")
        backup_title.setObjectName("cardTitle")
        backup_layout.addWidget(backup_title)
        backup_hint = QLabel(
            "В архив попадают все пользовательские списки lists\\*.txt, config.json "
            "и секрет Telegram tools\\tglock.secret."
        )
        backup_hint.setObjectName("hintText")
        backup_hint.setWordWrap(True)
        backup_layout.addWidget(backup_hint)
        backup_buttons = QHBoxLayout()
        backup_buttons.setSpacing(8)
        self.backup_export_btn = QPushButton("Экспорт (ZIP)")
        self.backup_export_btn.setObjectName("secondary")
        self.backup_export_btn.setCursor(Qt.PointingHandCursor)
        self.backup_export_btn.clicked.connect(self._export_backup)
        self.backup_import_btn = QPushButton("Восстановить из ZIP")
        self.backup_import_btn.setObjectName("secondary")
        self.backup_import_btn.setCursor(Qt.PointingHandCursor)
        self.backup_import_btn.clicked.connect(self._import_backup)
        backup_buttons.addWidget(self.backup_export_btn)
        backup_buttons.addWidget(self.backup_import_btn)
        backup_layout.addLayout(backup_buttons)
        content.addWidget(backup_card)

        # --- Карточка «Папка установки» ---------------------------------------
        install_card = QFrame()
        install_card.setObjectName("card")
        install_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        install_card.setMinimumHeight(164)
        install_layout = QVBoxLayout(install_card)
        install_layout.setContentsMargins(14, 10, 14, 12)
        install_layout.setSpacing(6)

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
            f"{config.APP_NAME}. При переносе служба останавливается, файлы копируются, "
            "ярлыки обновляются, программа перезапускается."
        )
        install_hint.setObjectName("hintText")
        install_hint.setWordWrap(True)
        install_hint.setMinimumHeight(38)
        install_hint.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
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
        self.watchdog_seg.set_value(
            "on" if self._settings.get("watchdog", False) else "off", emit=False
        )
        self.sync_connection_guard()

    def sync_connection_guard(self) -> None:
        """Синхронизировать переключатель Стража с текущими настройками."""
        if hasattr(self, "guard_seg"):
            enabled = bool(self._settings.get("connection_guard", False))
            self.guard_seg.set_value("on" if enabled else "off", emit=False)

    def set_connection_guard(self, enabled: bool) -> None:
        """Обновить переключатель без повторной записи и эмита сигнала."""
        self._settings = dict(self._settings or visuals.load_settings())
        self._settings["connection_guard"] = bool(enabled)
        self.sync_connection_guard()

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
        # Берём свежие настройки, чтобы не перезаписать визуальные изменения из вкладки «Оформление».
        fresh = visuals.load_settings()
        self._settings = dict(fresh)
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

    # ------------------------------------------------------------- watchdog ---
    def _on_watchdog(self, value: str) -> None:
        enabled = value == "on"
        fresh = visuals.load_settings()
        self._settings = dict(fresh)
        self._settings["watchdog"] = enabled
        visuals.save_settings(self._settings)
        msg = "Watchdog службы: " + ("включён" if enabled else "выключен")
        log_event(msg, "info")
        self._set_message(msg)
        self.watchdog_changed.emit(enabled)

    # --------------------------------------------------- страж подключения ---
    def _on_connection_guard(self, value: str) -> None:
        if self._busy:
            self.sync_connection_guard()
            return
        enabled = value == "on"
        fresh = visuals.load_settings()
        self._settings = dict(fresh)
        self._settings["connection_guard"] = enabled
        visuals.save_settings(self._settings)
        msg = "Страж подключения: " + (
            "включён (проверка каждые 30 мин)" if enabled else "выключен"
        )
        log_event(msg, "info")
        self._set_message(msg)
        self.connection_guard_changed.emit(enabled)

    def _on_guard_check_clicked(self) -> None:
        if self._busy or self._guard_checking:
            return
        self._guard_checking = True
        self.guard_check_btn.setEnabled(False)
        self.guard_check_btn.setText("Проверка…")
        self._set_guard_status("Страж: проверка базового интернета…", theme.MUTED)
        self.guard_check_requested.emit()

    def _set_guard_status(self, text: str, color: str) -> None:
        if hasattr(self, "guard_status_label"):
            self.guard_status_label.setStyleSheet(f"color: {color};")
            self.guard_status_label.setText(text)

    def set_guard_check_state(self, busy: bool, text: str = "", error: bool = False) -> None:
        """Обновить индикацию ручной проверки Стража (из главного окна)."""
        self._guard_checking = bool(busy)
        if hasattr(self, "guard_check_btn"):
            self.guard_check_btn.setText("Проверка…" if busy else "Проверить сейчас")
            self.guard_check_btn.setEnabled((not busy) and (not self._busy))
        if text and hasattr(self, "guard_status_label"):
            if busy:
                color = theme.MUTED
            elif error:
                color = theme.DANGER
            else:
                color = "#34D399"
            self._set_guard_status(text, color)

    # ---------------------------------------------------------- бэкап ZIP ---
    def _export_backup(self) -> None:
        if self._busy:
            return
        default_dir = config.current_install_dir()
        if not os.path.isdir(default_dir):
            default_dir = os.path.expanduser("~")
        suggested = os.path.join(default_dir, backup_manager.suggested_backup_name())
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить резервную копию", suggested, "ZIP-архив (*.zip)"
        )
        if not path:
            return
        if not path.lower().endswith(".zip"):
            path += ".zip"
        self._run(
            "Создание резервной копии…",
            lambda _p: backup_manager.export_backup(path),
            self._after_export,
        )

    def _after_export(self, result: dict) -> None:
        msg = (
            f"Резервная копия сохранена: {os.path.basename(result.get('path', ''))} "
            f"(списков: {result.get('lists', 0)}"
            f"{', config.json' if result.get('has_config') else ''}"
            f"{', tglock.secret' if result.get('has_secret') else ''})"
        )
        self._set_message(msg)
        log_event(msg, "ok")

    def _import_backup(self) -> None:
        if self._busy:
            return
        start_dir = config.current_install_dir()
        if not os.path.isdir(start_dir):
            start_dir = os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(
            self, "Выбрать архив для восстановления", start_dir, "ZIP-архив (*.zip)"
        )
        if not path:
            return
        answer = QMessageBox.question(
            self,
            "Восстановление из архива",
            "Восстановить списки, config.json и секрет Telegram из выбранного архива?\n"
            "Текущие файлы будут заменены.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self._run(
            "Восстановление из архива…",
            lambda _p: backup_manager.import_backup(path),
            self._after_import,
        )

    def _after_import(self, result: dict) -> None:
        self._settings = visuals.load_settings()
        self._sync_autostart()
        msg = (
            f"Данные восстановлены из архива: файлов {len(result.get('files', []))} "
            f"(списков: {result.get('lists', 0)}). Настройки применены."
        )
        self._set_message(msg)
        log_event(msg, "ok")
        self.settings_restored.emit(dict(self._settings))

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
        QTimer.singleShot(500, self._after_relocate)

    def _after_relocate(self) -> None:
        parent_dialog = self.window()
        if isinstance(parent_dialog, QDialog):
            parent_dialog.accept()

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
        for name in ("autostart_seg", "minimized_seg", "watchdog_seg", "guard_seg"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setEnabled(enabled)
        for name in ("open_install_btn", "move_install_btn", "backup_export_btn", "backup_import_btn"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setEnabled(enabled)
        if hasattr(self, "guard_check_btn"):
            self.guard_check_btn.setEnabled(enabled and not self._guard_checking)

    def _set_message(self, text: str, error: bool = False) -> None:
        self.message_label.setStyleSheet(f"color: {theme.DANGER if error else theme.MUTED};")
        self.message_label.setText(text)

    def is_busy(self) -> bool:
        return self._busy


class SystemSettingsDialog(QDialog):
    """Совместимая обёртка: отдельное модальное окно «Системные настройки»."""

    autostart_changed = Signal(bool)
    minimized_changed = Signal(bool)
    watchdog_changed = Signal(bool)
    connection_guard_changed = Signal(bool)
    guard_check_requested = Signal()
    settings_restored = Signal(dict)
    settings_applied = Signal()

    def __init__(self, settings: dict = None, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(620, 640)
        self.setWindowTitle("Системные настройки")

        self._settings = dict(settings or visuals.load_settings())
        self._theme_id = self._settings.get("theme", visuals.DEFAULT_THEME)
        self._animated = bool(self._settings.get("animated", True))
        self._accent = self._settings.get("accent", "") or ""

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        root = NeonPanel(self._theme_id, self._animated, self, accent_override=self._accent,
                         background=self._settings.get("background", visuals.DEFAULT_BACKGROUND))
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

        holder = QVBoxLayout()
        holder.setContentsMargins(22, 8, 22, 16)
        root_layout.addLayout(holder, 1)
        self.page = SystemSettingsPage(self._settings, self)
        self.page.autostart_changed.connect(self.autostart_changed.emit)
        self.page.minimized_changed.connect(self.minimized_changed.emit)
        self.page.watchdog_changed.connect(self.watchdog_changed.emit)
        self.page.connection_guard_changed.connect(self.connection_guard_changed.emit)
        self.page.guard_check_requested.connect(self.guard_check_requested.emit)
        self.page.settings_restored.connect(self.settings_restored.emit)
        holder.addWidget(self.page)
        self._center_on_parent()

    def set_guard_check_state(self, busy: bool, text: str = "", error: bool = False) -> None:
        self.page.set_guard_check_state(busy, text, error)

    @property
    def relocated(self) -> bool:
        return self.page.relocated

    def _center_on_parent(self) -> None:
        parent = self.parentWidget()
        if parent is not None and parent.window() is not None:
            geo = parent.window().frameGeometry()
            self.move(geo.center().x() - self.width() // 2,
                      geo.center().y() - self.height() // 2)

    def reject(self) -> None:
        if self.page.is_busy():
            self.page._set_message("Дождитесь завершения операции…")
            return
        super().reject()
