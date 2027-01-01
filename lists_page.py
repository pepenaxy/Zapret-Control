# -*- coding: utf-8 -*-
"""Страница «Списки и Фильтры» единого окна Zapret Control.

  * переключатели IPSet Filter / Game Filter / WS Mode;
  * кнопка «Оптимизировать сеть Windows»;
  * редактор lists\\list-general-user.txt: подсказка, теги быстрого добавления,
    кнопка «Как заполнять (Примеры)» и «Сохранить и перезапустить службу».
"""

import os

from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import config
import flags
import icons
import network_optimizer
import services
import theme
import visuals
from diagnostics_page import QuickSiteTest
from help_dialog import HelpDialog
from logger import log_event
from widgets import SegmentedControl

# Быстрые наборы доменов для пользовательского списка
LIST_PRESETS = [
    ("+ AI & API", ["googleapis.com", "generativelanguage.googleapis.com", "aistudio.google.com", "openrouter.ai"]),
    ("+ GitHub", ["github.com", "api.github.com", "raw.githubusercontent.com"]),
    ("+ Медиа / CDN", ["googlevideo.com", "ytimg.com", "ggpht.com"]),
]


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


class ListsPage(QWidget):
    settings_applied = Signal()

    def __init__(self, selected_profile: str, parent=None, embedded: bool = False):
        super().__init__(parent)
        self.setObjectName("page")
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self._selected_profile = selected_profile
        self._embedded = bool(embedded)
        self._busy = False
        self._workers = []

        self._build_ui()
        self._load_values()

    # ------------------------------------------------------------------ UI ---
    def _build_ui(self) -> None:
        content = QVBoxLayout(self)
        if self._embedded:
            content.setContentsMargins(0, 0, 0, 0)
        else:
            content.setContentsMargins(22, 8, 22, 16)
        content.setSpacing(10)

        # --- Карточка с переключателями фильтров -----------------------------
        modes_card = QFrame()
        modes_card.setObjectName("card")
        modes_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        modes_layout = QVBoxLayout(modes_card)
        modes_layout.setContentsMargins(14, 12, 14, 12)
        modes_layout.setSpacing(10)

        card_title = QLabel("Фильтры и режимы")
        card_title.setObjectName("cardTitle")
        modes_layout.addWidget(card_title)

        self.ipset_seg = self._add_row(
            modes_layout, "IPSet Filter", [("none", "none"), ("loaded", "loaded")]
        )
        self.game_seg = self._add_row(
            modes_layout, "Game Filter", [("disabled", "disabled"), ("enabled", "enabled")]
        )
        self.ws_seg = self._add_row(
            modes_layout,
            "WS Mode",
            [("ws-disorder", "ws-disorder"), ("ws-disorder2", "ws-disorder2")],
        )

        self.ipset_seg.changed.connect(self._on_ipset)
        self.game_seg.changed.connect(self._on_game)
        self.ws_seg.changed.connect(self._on_ws)
        content.addWidget(modes_card)

        self.optimize_btn = QPushButton("Оптимизировать сеть Windows")
        self.optimize_btn.setObjectName("accent")
        self.optimize_btn.setCursor(Qt.PointingHandCursor)
        self.optimize_btn.setToolTip(
            "DNS 1.1.1.1/1.0.0.1, метрики Ethernet=10 и Radmin=500, "
            "QuicAllowed=0 в Chrome/Edge, ipconfig /flushdns"
        )
        self.optimize_btn.clicked.connect(self._on_optimize)
        content.addWidget(self.optimize_btn)

        # --- Карточка редактора списка ----------------------------------------
        editor_card = QFrame()
        editor_card.setObjectName("card")
        editor_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        editor_layout = QVBoxLayout(editor_card)
        editor_layout.setContentsMargins(14, 12, 14, 12)
        editor_layout.setSpacing(8)

        editor_header = QHBoxLayout()
        editor_header.setSpacing(8)
        editor_title = QLabel("Пользовательский список · list-general-user.txt")
        editor_title.setObjectName("cardTitle")
        editor_title.setWordWrap(True)
        settings = visuals.load_settings()
        accent_hex = visuals.theme_colors(settings["theme"], settings.get("accent", ""))["accent"]
        self.help_btn = QPushButton("Как заполнять (Примеры)")
        self.help_btn.setObjectName("linkBtn")
        self.help_btn.setIcon(icons.icon("book", accent_hex, 16))
        self.help_btn.setIconSize(QSize(16, 16))
        self.help_btn.setCursor(Qt.PointingHandCursor)
        self.help_btn.setToolTip("Показать памятку: где взять домен и как его вставить")
        self.help_btn.clicked.connect(self._open_help)
        editor_header.addWidget(editor_title, 1)
        editor_header.addWidget(self.help_btn, 0, Qt.AlignTop)
        editor_layout.addLayout(editor_header)

        editor_hint = QLabel(
            "Указывайте по одному домену на строку без https:// и путей (например: example.com)"
        )
        editor_hint.setObjectName("hintText")
        editor_hint.setWordWrap(True)
        editor_layout.addWidget(editor_hint)

        tags_row = QHBoxLayout()
        tags_row.setSpacing(6)
        self._tag_buttons = []
        for label, domains in LIST_PRESETS:
            btn = QPushButton(label)
            btn.setObjectName("tagBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip("Добавить: " + ", ".join(domains))
            btn.clicked.connect(lambda _checked=False, l=label, d=domains: self._add_preset(l, d))
            tags_row.addWidget(btn)
            self._tag_buttons.append(btn)
        tags_row.addStretch(1)
        editor_layout.addLayout(tags_row)

        self.editor = QPlainTextEdit()
        self.editor.setObjectName("editor")
        self.editor.setFixedHeight(96)
        editor_layout.addWidget(self.editor)

        self.save_btn = QPushButton("Сохранить и перезапустить службу")
        self.save_btn.setObjectName("accent")
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.clicked.connect(self._on_save_list)
        editor_layout.addWidget(self.save_btn)

        content.addWidget(editor_card)

        # --- Быстрый тест и добавление сайта в 1 клик ------------------------
        quick_card = QFrame()
        quick_card.setObjectName("card")
        quick_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        quick_layout = QVBoxLayout(quick_card)
        quick_layout.setContentsMargins(14, 12, 14, 12)
        quick_layout.setSpacing(8)
        quick_title = QLabel("Быстрое добавление сайта")
        quick_title.setObjectName("cardTitle")
        quick_layout.addWidget(quick_title)
        self.quick_site = QuickSiteTest()
        self.quick_site.added.connect(self._on_site_added)
        self.quick_site.settings_applied.connect(self.settings_applied.emit)
        quick_layout.addWidget(self.quick_site)
        content.addWidget(quick_card)

        if not self._embedded:
            content.addStretch(1)

        self.message_label = QLabel("")
        self.message_label.setObjectName("message")
        self.message_label.setWordWrap(True)
        content.addWidget(self.message_label)

    def _add_row(self, parent_layout, title: str, options: list) -> SegmentedControl:
        row = QHBoxLayout()
        row.setSpacing(10)
        label = QLabel(title)
        label.setObjectName("rowTitle")
        seg = SegmentedControl(options)
        seg.setMinimumWidth(208)
        seg.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        row.addWidget(label)
        row.addStretch(1)
        row.addWidget(seg)
        parent_layout.addLayout(row)
        return seg

    def _load_values(self) -> None:
        current_ipset = flags.read_ipset_mode()
        self.ipset_seg.set_value("loaded" if current_ipset == "loaded" else "none", emit=False)

        current_game = flags.read_game_filter()
        self.game_seg.set_value("enabled" if current_game["enabled"] else "disabled", emit=False)

        current_ws = flags.read_youtube_ws().get("mode", "ws-disorder")
        ws_value = current_ws if current_ws in ("ws-disorder", "ws-disorder2") else "ws-disorder"
        self.ws_seg.set_value(ws_value, emit=False)

        self.editor.setPlainText(flags.read_user_list())

    def _on_site_added(self, domain: str) -> None:
        """Синхронизировать редактор после добавления домена кнопкой быстрого теста."""
        text = self.editor.toPlainText()
        existing = {line.strip().lower() for line in text.splitlines() if line.strip()}
        if domain.lower() in existing:
            return
        lines = text.splitlines()
        while lines and not lines[-1].strip():
            lines.pop()
        lines.append(domain)
        self.editor.setPlainText("\n".join(lines) + "\n")

    # ---------------------------------------------------- список: пресеты ---
    def _add_preset(self, label: str, domains: list) -> None:
        text = self.editor.toPlainText()
        lines = text.splitlines()
        existing = {line.strip().lower() for line in lines if line.strip()}
        added = [d for d in domains if d.lower() not in existing]
        if not added:
            self._show_message(f"Пресет {label}: все домены уже в списке")
            return
        while lines and not lines[-1].strip():
            lines.pop()
        lines.extend(added)
        self.editor.setPlainText("\n".join(lines) + "\n")
        log_event(f"Пресет {label}: добавлены домены {', '.join(added)}", "info")
        self._show_message(f"Пресет {label}: добавлено {len(added)} — не забудьте сохранить")

    def _open_help(self) -> None:
        data = visuals.load_settings()
        accent = visuals.theme_colors(data["theme"], data.get("accent", ""))["accent"]
        dialog = HelpDialog(accent, data["theme"], bool(data["animated"]), self.window())
        dialog.exec()

    # ---------------------------------------------------------- обработчики ---
    def _on_ipset(self, value: str) -> None:
        old_mode = flags.read_ipset_mode()
        revert = "loaded" if old_mode == "loaded" else "none"
        self._apply_change(
            change_fn=lambda: flags.set_ipset_mode(value),
            success_text=f"IPSet Filter: {value}",
            seg=self.ipset_seg,
            revert_value=revert,
        )

    def _on_game(self, value: str) -> None:
        enabled = value == "enabled"
        self._apply_change(
            change_fn=lambda: flags.write_game_filter_enabled(enabled),
            success_text=f"Game Filter: {value}",
            seg=self.game_seg,
            revert_value="enabled" if enabled else "disabled",
        )

    def _on_ws(self, value: str) -> None:
        self._apply_change(
            change_fn=lambda: flags.write_youtube_ws_mode(value),
            success_text=f"WS Mode: {value}",
            seg=self.ws_seg,
            revert_value=value,
        )

    def _apply_change(self, change_fn, success_text: str, seg: SegmentedControl, revert_value: str) -> None:
        if self._busy:
            seg.set_value(revert_value, emit=False)
            return
        try:
            change_fn()
        except Exception as exc:  # noqa: BLE001
            self._show_message(str(exc), error=True)
            seg.set_value(revert_value, emit=False)
            return

        profile = services.read_active_profile() or self._selected_profile
        bat = os.path.join(config.ROOT_DIR, profile) if profile else ""
        if services.service_exists() and bat and os.path.isfile(bat):
            self._run(
                "Применение настроек…",
                lambda _p: services.install_and_start(bat),
                lambda _r: self._after_apply(success_text),
            )
        else:
            self._show_message(f"{success_text} · служба не установлена")
            log_event(f"Настройка: {success_text} (служба не установлена)", "info")

    def _after_apply(self, success_text: str) -> None:
        self._show_message(success_text)
        log_event(success_text, "ok")
        self.settings_applied.emit()

    # ------------------------------------------------------- действия кнопок ---
    def _on_optimize(self) -> None:
        if self._busy:
            return
        log_event("Оптимизация сети Windows запущена", "info")
        self._run(
            "Оптимизация сети…",
            lambda progress: network_optimizer.optimize_network(progress),
            lambda _r: self._after_optimize(),
        )

    def _after_optimize(self) -> None:
        msg = "Сеть оптимизирована: DNS 1.1.1.1/1.0.0.1, метрики, QuicAllowed=0, кэш DNS сброшен."
        self._show_message(msg)
        log_event(msg, "ok")

    def _on_save_list(self) -> None:
        if self._busy:
            return
        text = self.editor.toPlainText()
        try:
            flags.write_user_list(text)
        except OSError as exc:
            self._show_message(f"Не удалось сохранить список: {exc}", error=True)
            log_event(f"Не удалось сохранить список: {exc}", "error")
            return
        if services.service_exists():
            self._run(
                "Сохранение списка…",
                lambda _p: services.restart_service(),
                lambda _r: self._after_apply_list("Список сохранён, служба перезапущена."),
            )
        else:
            self._show_message("Список сохранён. Служба не установлена.")
            log_event("Пользовательский список сохранён (служба не установлена)", "info")

    def _after_apply_list(self, text: str) -> None:
        self._show_message(text)
        log_event("Пользовательский список сохранён, служба перезапущена", "ok")
        self.settings_applied.emit()

    # ------------------------------------------------------------ утилиты ---
    def _set_controls_enabled(self, enabled: bool) -> None:
        self.optimize_btn.setEnabled(enabled)
        self.save_btn.setEnabled(enabled)
        self.ipset_seg.setEnabled(enabled)
        self.game_seg.setEnabled(enabled)
        self.ws_seg.setEnabled(enabled)
        for btn in self._tag_buttons:
            btn.setEnabled(enabled)

    def _run(self, message: str, fn, on_success, on_fail=None) -> None:
        self._busy = True
        self._set_controls_enabled(False)
        self._show_message(message)
        worker = Worker(fn, self)
        worker.progress.connect(self._show_message)
        worker.succeeded.connect(lambda result: self._on_worker_success(result, on_success))
        worker.failed.connect(lambda msg: self._on_worker_failed(msg, on_fail))
        self._track(worker)
        worker.start()

    def _on_worker_success(self, result, on_success) -> None:
        self._busy = False
        self._set_controls_enabled(True)
        on_success(result)

    def _on_worker_failed(self, message: str, on_fail=None) -> None:
        self._busy = False
        self._set_controls_enabled(True)
        self._show_message(message, error=True)
        log_event(f"Ошибка: {message}", "error")
        if on_fail:
            on_fail(message)

    def _show_message(self, text: str, error: bool = False) -> None:
        self.message_label.setStyleSheet(f"color: {theme.DANGER if error else theme.MUTED};")
        self.message_label.setText(text)

    def _track(self, worker: Worker) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda w=worker: self._workers.remove(w) if w in self._workers else None)

    def refresh(self) -> None:
        """Перечитать флаги и список при переходе на страницу."""
        if not self._busy:
            self._load_values()

    def set_selected_profile(self, name: str) -> None:
        self._selected_profile = name
