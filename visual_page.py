# -*- coding: utf-8 -*-
"""Страница «Визуал и Система» единого окна Zapret Control.

  * Визуал: переливающийся фон (вкл/выкл), пресеты темы фона, цвет акцента;
  * Шрифт и цвет текста: семейство, размер, цвет основного текста (пресеты + свой);
  * Автозапуск с Windows и «Запускать свернутым в трей» (schtasks, /RL HIGHEST).
"""

import os

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import autostart
import config
import install_manager
import visuals
from logger import log_event
from widgets import AccentPicker, SegmentedControl, ThemePicker


class Worker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            result = self._fn(self.progress.emit)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
        else:
            self.succeeded.emit(result)


class VisualPage(QWidget):
    visual_changed = Signal(dict)
    restart_requested = Signal()

    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self._data = dict(settings)
        self._busy = False
        self._workers = []
        self._autostart_enabled = False

        self._build_ui()
        self.set_data(self._data)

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
        self._scroll = scroll
        outer.addWidget(scroll, 1)

        # --- Карточка «Визуал и тема оформления» -----------------------------
        visual_card = QFrame()
        visual_card.setObjectName("card")
        visual_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        visual_layout = QVBoxLayout(visual_card)
        visual_layout.setContentsMargins(14, 12, 14, 12)
        visual_layout.setSpacing(10)

        visual_title = QLabel("Визуал и тема оформления")
        visual_title.setObjectName("cardTitle")
        visual_layout.addWidget(visual_title)

        self.anim_seg = self._add_row(
            visual_layout, "Переливающийся фон", [("on", "вкл"), ("off", "выкл")], width=150
        )
        self.anim_seg.changed.connect(self._on_animated)

        theme_label = QLabel("Тема оформления")
        theme_label.setObjectName("rowTitle")
        visual_layout.addWidget(theme_label)
        self.theme_picker = ThemePicker(self._data.get("theme"))
        self.theme_picker.changed.connect(self._on_theme)
        visual_layout.addWidget(self.theme_picker)

        accent_label = QLabel("Цвет акцента")
        accent_label.setObjectName("rowTitle")
        visual_layout.addWidget(accent_label)
        self.accent_picker = AccentPicker(visuals.ACCENT_PRESETS, "Свой цвет")
        self.accent_picker.changed.connect(self._on_accent)
        self.accent_picker.custom_clicked.connect(self._on_custom_accent)
        visual_layout.addWidget(self.accent_picker)
        content.addWidget(visual_card)

        # --- Карточка «Шрифт и цвет текста» ------------------------------------
        font_card = QFrame()
        font_card.setObjectName("card")
        font_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        font_layout = QVBoxLayout(font_card)
        font_layout.setContentsMargins(14, 12, 14, 12)
        font_layout.setSpacing(10)

        font_title = QLabel("Шрифт и цвет текста")
        font_title.setObjectName("cardTitle")
        font_layout.addWidget(font_title)

        font_row = QHBoxLayout()
        font_row.setSpacing(10)
        font_label = QLabel("Шрифт")
        font_label.setObjectName("rowTitle")
        self.font_combo = QComboBox()
        self.font_combo.setObjectName("fontCombo")
        self.font_combo.setCursor(Qt.PointingHandCursor)
        self.font_combo.addItems(visuals.FONT_FAMILIES)
        self.font_combo.setFixedWidth(210)
        self.font_combo.currentTextChanged.connect(self._on_font)
        font_row.addWidget(font_label)
        font_row.addStretch(1)
        font_row.addWidget(self.font_combo)
        font_layout.addLayout(font_row)

        self.size_seg = self._add_row(
            font_layout, "Размер шрифта",
            [(key, label) for key, label in visuals.FONT_SIZE_OPTIONS], width=230
        )
        self.size_seg.changed.connect(self._on_font_size)

        text_color_label = QLabel("Цвет текста")
        text_color_label.setObjectName("rowTitle")
        font_layout.addWidget(text_color_label)
        self.text_picker = AccentPicker(visuals.TEXT_COLOR_PRESETS, "Свой цвет текста")
        self.text_picker.changed.connect(self._on_text_color)
        self.text_picker.custom_clicked.connect(self._on_custom_text_color)
        font_layout.addWidget(self.text_picker)
        content.addWidget(font_card)

        # --- Карточка «Автозапуск и трей» --------------------------------------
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
            "При переносе служба останавливается, файлы копируются в новую папку, "
            "после чего программа перезапускается."
        )
        install_hint.setObjectName("hintText")
        install_hint.setWordWrap(True)
        install_layout.addWidget(install_hint)
        content.addWidget(install_card)
        self._refresh_install_path()

        content.addStretch(1)

        # Сообщения страницы (всегда видимы под прокруткой)
        self.message_label = QLabel("")
        self.message_label.setObjectName("message")
        self.message_label.setWordWrap(True)
        self.message_label.setContentsMargins(24, 2, 24, 10)
        outer.addWidget(self.message_label)

    def _add_row(self, parent_layout, title: str, options: list, width: int = 208) -> SegmentedControl:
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

    # ------------------------------------------------------------- данные ---
    def set_data(self, settings: dict) -> None:
        """Синхронизировать контролы со словарём настроек."""
        data = dict(settings)
        self._data = {
            "theme": data.get("theme", visuals.DEFAULT_THEME),
            "animated": bool(data.get("animated", True)),
            "accent": data.get("accent", "") or "",
            "minimized": bool(data.get("minimized", True)),
            "font": data.get("font", visuals.DEFAULT_FONT),
            "font_size": data.get("font_size", visuals.DEFAULT_FONT_SIZE),
            "text_color": data.get("text_color", "") or "",
        }
        self.anim_seg.set_value("on" if self._data["animated"] else "off", emit=False)
        self.theme_picker.set_value(self._data["theme"], emit=False)
        self._sync_accent_picker()
        self.font_combo.blockSignals(True)
        self.font_combo.setCurrentText(self._data["font"])
        self.font_combo.blockSignals(False)
        self.size_seg.set_value(self._data["font_size"], emit=False)
        self._sync_text_picker()
        self.minimized_seg.set_value("on" if self._data["minimized"] else "off", emit=False)
        self._sync_autostart()

    def _sync_autostart(self) -> None:
        try:
            self._autostart_enabled = autostart.is_enabled()
        except Exception:  # noqa: BLE001
            self._autostart_enabled = False
        self.autostart_seg.set_value("on" if self._autostart_enabled else "off", emit=False)

    def _effective_accent(self) -> str:
        return visuals.theme_colors(self._data["theme"], self._data.get("accent", ""))["accent"]

    def _sync_accent_picker(self) -> None:
        self.accent_picker.set_value(self._effective_accent())

    def _sync_text_picker(self) -> None:
        self.text_picker.set_value(visuals.effective_text_color(self._data))

    def _save(self) -> None:
        visuals.save_settings(self._data)
        self.visual_changed.emit(dict(self._data))

    # ------------------------------------------------------- визуал/акцент ---
    def _on_animated(self, value: str) -> None:
        self._data["animated"] = value == "on"
        self._save()

    def _on_theme(self, theme_id: str) -> None:
        if theme_id not in visuals.THEMES:
            return
        self._data["theme"] = theme_id
        self._sync_accent_picker()
        self._save()

    def _on_accent(self, color_hex: str) -> None:
        accent = (color_hex or "").strip().upper()
        if accent and not visuals.is_hex_color(accent):
            return
        self._data["accent"] = accent
        self._sync_accent_picker()
        self._save()
        log_event(f"Цвет акцента: {self._effective_accent()}", "info")

    def _on_custom_accent(self) -> None:
        color = visuals.pick_color(self, self._effective_accent(), "Свой цвет акцента")
        if color:
            self._on_accent(color)

    # ----------------------------------------------------- шрифт/текст ---
    def _on_font(self, name: str) -> None:
        if name not in visuals.FONT_FAMILIES:
            return
        self._data["font"] = name
        self._save()
        log_event(f"Шрифт приложения: {name}", "info")

    def _on_font_size(self, key: str) -> None:
        if key not in ("small", "normal", "large"):
            return
        self._data["font_size"] = key
        self._save()
        log_event(f"Размер шрифта: {key}", "info")

    def _on_text_color(self, color_hex: str) -> None:
        color = (color_hex or "").strip().upper()
        if color and not visuals.is_hex_color(color):
            return
        self._data["text_color"] = color
        self._sync_text_picker()
        self._save()
        log_event(f"Цвет текста: {visuals.effective_text_color(self._data)}", "info")

    def _on_custom_text_color(self) -> None:
        current = visuals.effective_text_color(self._data)
        color = visuals.pick_color(self, current, "Свой цвет текста")
        if color:
            self._on_text_color(color)

    # ---------------------------------------------------------- автозапуск ---
    def _on_autostart(self, value: str) -> None:
        enable = value == "on"
        minimized = bool(self._data.get("minimized", True))
        prev = "on" if self._autostart_enabled else "off"
        if self._busy:
            self.autostart_seg.set_value(prev, emit=False)
            return

        def job(_p):
            if enable:
                autostart.enable(minimized)
            else:
                autostart.disable()
            return autostart.is_enabled()

        self._run(
            "Настройка автозапуска…",
            job,
            lambda result: self._after_autostart(bool(result)),
            on_fail=lambda _m: self.autostart_seg.set_value(prev, emit=False),
        )

    def _after_autostart(self, enabled: bool) -> None:
        self._autostart_enabled = enabled
        self.autostart_seg.set_value("on" if enabled else "off", emit=False)
        if enabled:
            mode = "свернутым в трей (--minimized)" if self._data.get("minimized", True) else "с обычным окном"
            msg = f"Автозапуск с Windows включён (задача {autostart.TASK_NAME}, {mode}, --autostart: Автонастройка при старте)"
            log_event(msg, "ok")
        else:
            msg = "Автозапуск с Windows выключен"
            log_event(msg, "info")
        self._show_message(msg)

    def _on_minimized(self, value: str) -> None:
        minimized = value == "on"
        self._data["minimized"] = minimized
        visuals.save_settings(self._data)
        if self._busy:
            return
        if self._autostart_enabled:
            def job(_p):
                autostart.enable(minimized)
                return autostart.is_enabled()

            self._run(
                "Обновление задачи автозапуска…",
                job,
                lambda _res: self._after_minimized(minimized),
            )
        else:
            self._show_message(
                "Сохранено: при автозапуске "
                + ("окно будет свёрнуто в трей" if minimized else "откроется окно")
            )

    def _after_minimized(self, minimized: bool) -> None:
        msg = "Режим автозапуска обновлён: " + (
            "свернутым в трей (--minimized) с Автонастройкой при старте"
            if minimized
            else "с обычным окном и Автонастройкой при старте"
        )
        log_event(msg, "info")
        self._show_message(msg)

    # -------------------------------------------------- папка установки ---
    def _refresh_install_path(self) -> None:
        if hasattr(self, "install_path_label"):
            self.install_path_label.setText(config.current_install_dir())

    def _open_install_folder(self) -> None:
        path = config.current_install_dir()
        if not os.path.isdir(path):
            self._show_message(f"Папка установки не найдена: {path}", error=True)
            return
        try:
            os.startfile(path)
        except OSError as exc:
            self._show_message(f"Не удалось открыть папку: {exc}", error=True)

    def _move_install_folder(self) -> None:
        if self._busy:
            return
        current = config.current_install_dir()
        start = current if os.path.isdir(current) else (os.path.dirname(current) or "C:\\")
        new_dir = QFileDialog.getExistingDirectory(
            self, "Выберите новую папку установки", start
        )
        if not new_dir:
            return
        try:
            target = install_manager.validate_install_dir(new_dir)
        except ValueError as exc:
            self._show_message(str(exc), error=True)
            return
        if os.path.normcase(os.path.normpath(target)) == os.path.normcase(os.path.normpath(current)):
            self._show_message("Выбрана текущая папка установки.", error=True)
            return
        log_event(f"Перенос установки: {current} → {target}", "info")

        def job(progress):
            return install_manager.relocate_installation(
                target, old_dir=current, progress=progress
            )

        self._run(
            "Перенос установки…",
            job,
            self._after_move,
            on_fail=lambda _m: self._refresh_install_path(),
        )

    def _after_move(self, result) -> None:
        new_dir = result.get("new_dir", "") if isinstance(result, dict) else ""
        self._refresh_install_path()
        msg = f"Установка перенесена в {new_dir}. Программа перезапускается…"
        self._show_message(msg)
        log_event(msg, "ok")
        QTimer.singleShot(500, self.restart_requested.emit)

    # ------------------------------------------------------------ утилиты ---
    def _run(self, message: str, fn, on_success, on_fail=None) -> None:
        self._busy = True
        self.autostart_seg.setEnabled(False)
        self.minimized_seg.setEnabled(False)
        if hasattr(self, "open_install_btn"):
            self.open_install_btn.setEnabled(False)
            self.move_install_btn.setEnabled(False)
        self._show_message(message)
        worker = Worker(fn, self)
        worker.progress.connect(self._show_message)
        worker.succeeded.connect(lambda result: self._on_worker_success(result, on_success))
        worker.failed.connect(lambda msg: self._on_worker_failed(msg, on_fail))
        self._track(worker)
        worker.start()

    def _on_worker_success(self, result, on_success) -> None:
        self._busy = False
        self.autostart_seg.setEnabled(True)
        self.minimized_seg.setEnabled(True)
        if hasattr(self, "open_install_btn"):
            self.open_install_btn.setEnabled(True)
            self.move_install_btn.setEnabled(True)
        self._refresh_install_path()
        on_success(result)

    def _on_worker_failed(self, message: str, on_fail=None) -> None:
        self._busy = False
        self.autostart_seg.setEnabled(True)
        self.minimized_seg.setEnabled(True)
        if hasattr(self, "open_install_btn"):
            self.open_install_btn.setEnabled(True)
            self.move_install_btn.setEnabled(True)
        self._refresh_install_path()
        self._show_message(message, error=True)
        log_event(f"Ошибка: {message}", "error")
        if on_fail:
            on_fail(message)

    def _show_message(self, text: str, error: bool = False) -> None:
        self.message_label.setStyleSheet(f"color: {'#F87171' if error else '#8A90A0'};")
        self.message_label.setText(text)

    def _track(self, worker: Worker) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda w=worker: self._workers.remove(w) if w in self._workers else None)

    # ------------------------------------------------------------ события ---
    def showEvent(self, event):
        super().showEvent(event)
        self._sync_autostart()
        self._refresh_install_path()
        QTimer.singleShot(0, lambda: self._scroll.verticalScrollBar().setValue(0))
