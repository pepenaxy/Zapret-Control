# -*- coding: utf-8 -*-
"""Окно мастера установки Zapret Control (выбор диска/папки, движок, ярлык)."""

import os
import re

from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import config
import icons
import install_manager
import theme
import visuals
from logger import log_event
from visuals import NeonPanel
from widgets import TitleBar


class InstallWorker(QThread):
    progress = Signal(int, str)
    succeeded = Signal(dict)
    failed = Signal(str)

    def __init__(self, install_dir: str, create_shortcut: bool, add_exclusion: bool, parent=None):
        super().__init__(parent)
        self._install_dir = install_dir
        self._create_shortcut = create_shortcut
        self._add_exclusion = add_exclusion
        self._pct = 5

    def _emit_progress(self, message: str) -> None:
        match = re.search(r"(\d+)\s*%", message or "")
        if match:
            self._pct = max(self._pct, 10 + int(int(match.group(1)) * 0.6))
        else:
            self._pct = min(92, self._pct + 7)
        self.progress.emit(int(self._pct), message)

    def run(self):
        try:
            result = install_manager.perform_installation(
                self._install_dir,
                create_shortcut=self._create_shortcut,
                add_exclusion=self._add_exclusion,
                progress=self._emit_progress,
            )
            self.progress.emit(100, "Установка завершена.")
            self.succeeded.emit(result)
        except Exception as exc:  # noqa: BLE001 — ошибка показывается в окне установщика
            self.failed.emit(str(exc))


class InstallerDialog(QDialog):
    """Компактный тёмно-неоновый установщик 520×380."""

    def __init__(self, settings: dict = None, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(520, 380)
        self.setWindowTitle("Установка Zapret Control")
        if os.path.isfile(config.ICON_PATH):
            self.setWindowIcon(QIcon(config.ICON_PATH))

        self._settings = dict(settings or visuals.load_settings())
        self._theme_id = self._settings.get("theme", visuals.DEFAULT_THEME)
        self._animated = bool(self._settings.get("animated", True))
        self._accent = self._settings.get("accent", "") or ""
        self._drives = install_manager.list_local_drives()
        self._disk_buttons = {}
        self._disk_group = QButtonGroup(self)
        self._disk_group.setExclusive(True)
        self._worker = None
        self._busy = False

        self._build_ui()
        self._populate_drives()
        self.path_edit.setText("C:\\ZapretControl")
        self._on_path_changed(self.path_edit.text())
        self._center_on_screen()

    # ------------------------------------------------------------------ UI ---
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        root = NeonPanel(self._theme_id, self._animated, self)
        outer.addWidget(root)

        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        title_bar = TitleBar("Установка Zapret Control", f"v{config.SHELL_VERSION}",
                             with_gear=False, with_diag=False)
        title_bar.close_clicked.connect(self.reject)
        root_layout.addWidget(title_bar)

        content = QVBoxLayout()
        content.setContentsMargins(18, 2, 18, 12)
        content.setSpacing(6)
        root_layout.addLayout(content, 1)

        header = QHBoxLayout()
        header.setSpacing(10)
        icon_label = QLabel()
        icon_label.setFixedSize(40, 40)
        icon_label.setAlignment(Qt.AlignCenter)
        pix = icons.app_icon_pixmap(40)
        if not pix.isNull():
            icon_label.setPixmap(pix)
        desc = QLabel(
            "Выберите диск и папку, куда будут установлены программа и файлы движка"
        )
        desc.setObjectName("subText")
        desc.setWordWrap(True)
        header.addWidget(icon_label)
        header.addWidget(desc, 1)
        content.addLayout(header)

        disk_row = QHBoxLayout()
        disk_row.setSpacing(6)
        disk_label = QLabel("Диск:")
        disk_label.setObjectName("rowTitle")
        disk_row.addWidget(disk_label)
        self._disk_layout = QHBoxLayout()
        self._disk_layout.setSpacing(6)
        disk_row.addLayout(self._disk_layout)
        disk_row.addStretch(1)
        content.addLayout(disk_row)

        path_row = QHBoxLayout()
        path_row.setSpacing(6)
        path_label = QLabel("Папка:")
        path_label.setObjectName("rowTitle")
        self.path_edit = QLineEdit()
        self.path_edit.setObjectName("field")
        self.path_edit.setPlaceholderText("Например, C:\\Games\\ZapretControl")
        self.path_edit.textChanged.connect(self._on_path_changed)
        self.path_edit.editingFinished.connect(self._normalize_path)
        self.browse_btn = QPushButton("Обзор...")
        self.browse_btn.setObjectName("secondary")
        self.browse_btn.setCursor(Qt.PointingHandCursor)
        self.browse_btn.setFixedWidth(92)
        self.browse_btn.clicked.connect(self._browse)
        path_row.addWidget(path_label)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(self.browse_btn)
        content.addLayout(path_row)

        self.free_label = QLabel("")
        self.free_label.setObjectName("hintText")
        content.addWidget(self.free_label)

        self.shortcut_check = QCheckBox("Создать ярлык на Рабочем столе")
        self.shortcut_check.setChecked(True)
        self.defender_check = QCheckBox("Добавить в исключения Защитника Windows")
        self.defender_check.setChecked(True)
        content.addWidget(self.shortcut_check)
        content.addWidget(self.defender_check)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(8)
        content.addWidget(self.progress_bar)

        self.status_label = QLabel("Готово к установке")
        self.status_label.setObjectName("hintText")
        self.status_label.setMinimumHeight(16)
        content.addWidget(self.status_label)

        self.install_btn = QPushButton("Установить")
        self.install_btn.setObjectName("accent")
        self.install_btn.setCursor(Qt.PointingHandCursor)
        self.install_btn.setFixedHeight(38)
        self.install_btn.clicked.connect(self._on_install)
        content.addWidget(self.install_btn)

    def _center_on_screen(self) -> None:
        try:
            from PySide6.QtWidgets import QApplication
            screen = QApplication.primaryScreen()
            if screen is not None:
                geo = screen.availableGeometry()
                self.move(geo.center().x() - self.width() // 2,
                          geo.center().y() - self.height() // 2)
        except Exception:  # noqa: BLE001
            pass

    def _populate_drives(self) -> None:
        for drive in self._drives:
            btn = QPushButton(f"[ {drive} ]")
            btn.setObjectName("diskBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, d=drive: self._on_drive_clicked(d))
            self._disk_group.addButton(btn)
            self._disk_layout.addWidget(btn)
            self._disk_buttons[drive.upper()] = btn

    # ------------------------------------------------------------- действия ---
    def _on_drive_clicked(self, drive: str) -> None:
        if self._busy:
            return
        self.path_edit.setText(install_manager.default_install_path(drive))
        self._sync_disk_selection(self.path_edit.text())

    def _on_path_changed(self, text: str) -> None:
        self.free_label.setText(install_manager.free_space_text(text))
        self._sync_disk_selection(text)

    def _normalize_path(self) -> None:
        """После выбора/ввода папки сразу подставить вложенную папку ZapretControl."""
        if self._busy:
            return
        current = self.path_edit.text().strip().strip('"')
        if not current:
            return
        try:
            final_path = install_manager.ensure_install_subdir(current)
        except (OSError, ValueError):
            return
        if final_path and final_path != current:
            self.path_edit.setText(final_path)
            self.free_label.setText(install_manager.free_space_text(final_path))
            self._sync_disk_selection(final_path)

    def _sync_disk_selection(self, path: str) -> None:
        raw = (path or "C:\\").strip().strip('"') or "C:\\"
        try:
            drive, _ = os.path.splitdrive(os.path.abspath(raw))
            root = (drive + "\\").upper() if drive else ""
        except (OSError, ValueError):
            root = ""
        for drive, btn in self._disk_buttons.items():
            btn.setChecked(drive.upper() == root)

    def _browse(self) -> None:
        if self._busy:
            return
        current = self.path_edit.text().strip() or "C:\\"
        start = current if os.path.isdir(current) else (os.path.dirname(current) or "C:\\")
        directory = QFileDialog.getExistingDirectory(self, "Выберите папку установки", start)
        if directory:
            final_path = install_manager.ensure_install_subdir(directory)
            self.path_edit.setText(final_path)
            self.free_label.setText(install_manager.free_space_text(final_path))
            self._sync_disk_selection(final_path)

    def _set_controls_enabled(self, enabled: bool) -> None:
        for btn in self._disk_buttons.values():
            btn.setEnabled(enabled)
        self.path_edit.setEnabled(enabled)
        self.browse_btn.setEnabled(enabled)
        self.shortcut_check.setEnabled(enabled)
        self.defender_check.setEnabled(enabled)
        self.install_btn.setEnabled(enabled)

    def _set_status(self, text: str, error: bool = False, ok: bool = False) -> None:
        color = theme.DANGER if error else ("#34D399" if ok else theme.MUTED)
        self.status_label.setStyleSheet(f"color: {color};")
        self.status_label.setText(text)

    def _on_install(self) -> None:
        if self._busy:
            return
        try:
            target = install_manager.validate_install_dir(self.path_edit.text())
        except ValueError as exc:
            self._set_status(str(exc), error=True)
            return
        if target != self.path_edit.text().strip():
            self.path_edit.setText(target)
            self.free_label.setText(install_manager.free_space_text(target))
            self._sync_disk_selection(target)

        self._busy = True
        self._set_controls_enabled(False)
        self.progress_bar.setValue(0)
        self._set_status("Подготовка к установке…")
        log_event(f"Установщик: начало установки в {target}", "info")

        worker = InstallWorker(
            target,
            self.shortcut_check.isChecked(),
            self.defender_check.isChecked(),
            self,
        )
        worker.progress.connect(self._on_progress)
        worker.succeeded.connect(self._on_success)
        worker.failed.connect(self._on_failed)
        self._worker = worker
        worker.start()

    def _on_progress(self, pct: int, message: str) -> None:
        self.progress_bar.setValue(max(0, min(100, int(pct))))
        self._set_status(message or "Установка…")

    def _on_success(self, result: dict) -> None:
        self._busy = False
        self.progress_bar.setValue(100)
        self._set_status("Установка завершена. Запускаю Zapret Control…", ok=True)
        log_event(
            f"Установщик: установка завершена в {result.get('install_dir', '')}",
            "ok",
        )
        QTimer.singleShot(800, self.accept)

    def _on_failed(self, message: str) -> None:
        self._busy = False
        self._set_controls_enabled(True)
        self._set_status(f"Ошибка: {message}", error=True)
        log_event(f"Установщик: ошибка установки — {message}", "error")

    def reject(self) -> None:
        if self._busy:
            self._set_status("Дождитесь завершения установки…")
            return
        super().reject()
