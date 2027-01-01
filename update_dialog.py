# -*- coding: utf-8 -*-
"""Кастомный тёмный диалог обновления оболочки Zapret Control."""

import re

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
)

import theme
import updater
from widgets import TitleBar

_IMAGE_MD_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_IMAGE_HTML_RE = re.compile(r"<img\b[^>]*>", re.IGNORECASE)


def clean_release_markdown(text: str) -> str:
    """Убрать markdown-картинки из тела релиза и лишние пустые строки."""
    cleaned = _IMAGE_MD_RE.sub("", text or "")
    cleaned = _IMAGE_HTML_RE.sub("", cleaned)
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def format_megabytes(value) -> str:
    try:
        size = float(value or 0)
    except (TypeError, ValueError):
        return "0,0 МБ"
    return f"{size / (1024 * 1024):.1f} МБ".replace(".", ",")


class ShellUpdateThread(QThread):
    stage = Signal(str)
    progress = Signal(int, int, int)
    succeeded = Signal()
    failed = Signal(str)

    def __init__(self, info, parent=None):
        super().__init__(parent)
        self._info = info

    def run(self):
        try:
            updater.apply_shell_update(
                self._info,
                progress=self.stage.emit,
                progress_info=self.progress.emit,
            )
        except Exception as exc:  # noqa: BLE001 — ошибка показывается в диалоге
            self.failed.emit(str(exc))
        else:
            self.succeeded.emit()


class UpdateDialog(QDialog):
    """Модальное окно обновления в единой тёмной теме с прогресс-баром загрузки."""

    def __init__(self, info: updater.ShellUpdateInfo, parent=None):
        super().__init__(parent)
        self._info = info
        self._worker = None
        self._busy = False

        self.setObjectName("updateDialog")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(600, 570)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        card = QFrame()
        card.setObjectName("updateCard")
        outer.addWidget(card)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)

        self.title_bar = TitleBar(
            f"Доступно обновление Zapret Control v{info.version}",
            "",
            with_gear=False,
            with_diag=False,
        )
        self.title_bar.minimize_clicked.connect(self.showMinimized)
        self.title_bar.close_clicked.connect(self.reject)
        card_layout.addWidget(self.title_bar)

        content = QVBoxLayout()
        content.setContentsMargins(20, 4, 20, 18)
        content.setSpacing(10)

        subtitle = QLabel(
            f"Новая версия оболочки: v{info.version}. "
            "Приложение закроется, заменит исполняемый файл и перезапустится автоматически."
        )
        subtitle.setObjectName("hintText")
        subtitle.setWordWrap(True)
        content.addWidget(subtitle)

        self.notes_view = QTextBrowser()
        self.notes_view.setObjectName("releaseNotes")
        self.notes_view.setOpenExternalLinks(True)
        self.notes_view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.notes_view.setMinimumHeight(250)
        self.notes_view.document().setDefaultStyleSheet(
            "body { color: #E8EAF0; font-family: 'Segoe UI'; font-size: 10pt; }"
            "h1, h2, h3 { color: #FFFFFF; }"
            "a { color: #60A5FA; }"
            "code { color: #F9A8D4; background-color: #171B24; }"
            "li { margin-bottom: 6px; }"
        )
        notes = clean_release_markdown(info.notes)
        if notes:
            self.notes_view.setMarkdown(notes)
        else:
            self.notes_view.setMarkdown(
                f"## Zapret Control v{info.version}\n\nДоступно новое обновление приложения."
            )
        content.addWidget(self.notes_view, 1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(10)
        content.addWidget(self.progress_bar)

        size_hint = ""
        if info.asset_size:
            size_hint = f" · размер файла {format_megabytes(info.asset_size)}"
        self.status_label = QLabel(f"Готово к загрузке{size_hint}")
        self.status_label.setObjectName("hintText")
        self.status_label.setWordWrap(True)
        self.status_label.setMinimumHeight(18)
        content.addWidget(self.status_label)

        buttons_row = QHBoxLayout()
        buttons_row.setSpacing(10)
        buttons_row.addStretch(1)

        self.later_btn = QPushButton("Позже")
        self.later_btn.setObjectName("secondary")
        self.later_btn.setCursor(Qt.PointingHandCursor)
        self.later_btn.setMinimumWidth(110)
        self.later_btn.clicked.connect(self.reject)
        buttons_row.addWidget(self.later_btn)

        self.install_btn = QPushButton("Скачать и установить")
        self.install_btn.setObjectName("accent")
        self.install_btn.setCursor(Qt.PointingHandCursor)
        self.install_btn.setMinimumWidth(190)
        self.install_btn.clicked.connect(self._start_install)
        buttons_row.addWidget(self.install_btn)
        content.addLayout(buttons_row)

        card_layout.addLayout(content, 1)

    def _start_install(self):
        if self._busy:
            return
        self._busy = True
        self._set_buttons_enabled(False)
        self.progress_bar.setValue(0)
        self._set_status("Подготовка к загрузке…")
        self._worker = ShellUpdateThread(self._info, self)
        self._worker.stage.connect(self._on_stage)
        self._worker.progress.connect(self._on_progress)
        self._worker.succeeded.connect(self._on_succeeded)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _set_buttons_enabled(self, enabled: bool) -> None:
        self.install_btn.setEnabled(enabled)
        self.later_btn.setEnabled(enabled)

    def _set_status(self, text: str, error: bool = False) -> None:
        color = theme.DANGER if error else theme.MUTED
        self.status_label.setStyleSheet(f"color: {color};")
        self.status_label.setText(text)

    def _on_stage(self, text: str) -> None:
        if text:
            self._set_status(text)

    def _on_progress(self, pct: int, done: int, total: int) -> None:
        total = int(total or getattr(self._info, "asset_size", 0) or 0)
        pct = max(0, min(100, int(pct)))
        self.progress_bar.setValue(pct)
        done_mb = format_megabytes(done)
        if total:
            total_mb = format_megabytes(total)
            self._set_status(f"Загрузка обновления… {pct}% · {done_mb} / {total_mb}")
        else:
            self._set_status(f"Загрузка обновления… {pct}% · {done_mb}")

    def _on_succeeded(self) -> None:
        self.progress_bar.setValue(100)
        self._set_status("Обновление скачано. Перезапуск приложения…")
        QTimer.singleShot(500, self.accept)

    def _on_failed(self, message: str) -> None:
        self._busy = False
        self._set_buttons_enabled(True)
        self._set_status(f"Ошибка обновления: {message}", error=True)
        self._worker = None

    def reject(self) -> None:
        if self._busy:
            return
        super().reject()
