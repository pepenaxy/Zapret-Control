# -*- coding: utf-8 -*-
"""Страница «Пресеты» единого окна Zapret Control.

Готовые тематические наборы доменов с тумблерами быстрого включения.
При включении/выключении блок доменов добавляется или удаляется в
lists\\list-general-user.txt с пометкой комментария «# PRESET: ...».
"""

from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import flags
import icons
import services
import theme
import visuals
from logger import log_event
from widgets import SegmentedControl

PRESET_MARK = "# PRESET:"
PRESET_END = "# END PRESET"

PRESETS = [
    {
        "id": "ai",
        "title": "ИИ и Нейросети",
        "icon": "ai",
        "desc": "API нейросетей и сервисы генерации ответов",
        "domains": [
            "googleapis.com",
            "generativelanguage.googleapis.com",
            "aistudio.google.com",
            "openrouter.ai",
            "api.openai.com",
            "claude.ai",
        ],
    },
    {
        "id": "dev",
        "title": "Разработка и Код",
        "icon": "visual",
        "desc": "GitHub, PyPI, Docker Hub и загрузка пакетов",
        "domains": [
            "github.com",
            "api.github.com",
            "raw.githubusercontent.com",
            "pypi.org",
            "files.pythonhosted.org",
            "hub.docker.com",
        ],
    },
    {
        "id": "games",
        "title": "Игры и Лаунчеры",
        "icon": "presets",
        "desc": "Steam, Epic Games, Riot Games и FACEIT",
        "domains": [
            "steampowered.com",
            "steamcommunity.com",
            "epicgames.com",
            "riotgames.com",
            "faceit.com",
        ],
    },
    {
        "id": "media",
        "title": "Медиа и Стриминг",
        "icon": "home",
        "desc": "YouTube, CDN видео и Twitch",
        "domains": [
            "youtube.com",
            "youtu.be",
            "googlevideo.com",
            "ytimg.com",
            "ggpht.com",
            "twitch.tv",
        ],
    },
]


class Worker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            result = self._fn()
        except Exception as exc:  # noqa: BLE001 — текст ошибки показывается в UI
            self.failed.emit(str(exc))
        else:
            self.succeeded.emit(result)


# --------------------------------------------------------------------------- #
#  Работа с пользовательским списком доменов
# --------------------------------------------------------------------------- #

def _clean_lines(lines: list) -> list:
    result = list(lines)
    while result and not result[-1].strip():
        result.pop()
    return result


def _marker_for(title: str) -> str:
    return f"{PRESET_MARK} {title}"


def _split_block(lines: list, title: str):
    """Вернуть (строки без блока пресета, количество удалённых доменов)."""
    marker = _marker_for(title)
    result = []
    removed = 0
    skipping = False
    for line in lines:
        stripped = line.strip()
        if stripped == marker:
            skipping = True
            continue
        if skipping:
            if stripped == PRESET_END:
                skipping = False
                continue
            if stripped.startswith(PRESET_MARK):
                skipping = False
                result.append(line)
                continue
            if stripped and not stripped.startswith("#"):
                removed += 1
            continue
        result.append(line)
    return result, removed


def is_preset_enabled(title: str) -> bool:
    marker = _marker_for(title)
    return any(line.strip() == marker for line in flags.read_user_list().splitlines())


def set_preset_in_list(title: str, domains: list, enable: bool):
    """Включить/выключить пресет. Возвращает (добавлено, удалено) доменов."""
    raw = flags.read_user_list().replace("\r\n", "\n").replace("\r", "\n")
    original = raw.split("\n")
    marker_present = any(line.strip() == _marker_for(title) for line in original)

    if not enable and not marker_present:
        return 0, 0

    lines, removed = _split_block(original, title)
    lines = _clean_lines(lines)
    added = 0

    if enable:
        existing = {
            line.strip().lower()
            for line in lines
            if line.strip() and not line.strip().startswith("#")
        }
        missing = [domain for domain in domains if domain.lower() not in existing]
        added = len(missing)
        block = [_marker_for(title)] + missing + [PRESET_END]
        if lines:
            lines.append("")
        lines.extend(block)
    else:
        # Убираем лишние пустые строки, оставшиеся после удалённого блока
        lines = _clean_lines(lines)

    content = "\n".join(lines)
    if content:
        content += "\n"
    flags.write_user_list(content)
    return added, removed


# --------------------------------------------------------------------------- #
#  Страница «Пресеты»
# --------------------------------------------------------------------------- #

class PresetsPage(QWidget):
    settings_applied = Signal()

    def __init__(self, parent=None, embedded: bool = False):
        super().__init__(parent)
        self.setObjectName("page")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._embedded = bool(embedded)

        self._busy = False
        self._loading = False
        self._workers = []
        self._icon_labels = []
        self._toggles = {}
        self._build_ui()
        self._sync_all()

    # ------------------------------------------------------------------ UI ---
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)

        container = QWidget()
        container.setObjectName("pageScrollContent")
        container.setAttribute(Qt.WA_TranslucentBackground, True)
        content = QVBoxLayout(container)
        if self._embedded:
            content.setContentsMargins(0, 0, 0, 0)
        else:
            content.setContentsMargins(22, 8, 22, 10)
        content.setSpacing(10)

        settings = visuals.load_settings()
        self._accent = visuals.theme_colors(settings["theme"], settings.get("accent", ""))["accent"]

        for preset in PRESETS:
            content.addWidget(self._build_preset_card(preset))

        if self._embedded:
            outer.addWidget(container, 1)
            self._scroll = None
        else:
            content.addStretch(1)
            scroll = QScrollArea(self)
            scroll.setObjectName("pageScroll")
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroll.viewport().setAutoFillBackground(False)
            scroll.setWidget(container)
            self._scroll = scroll
            outer.addWidget(scroll, 1)

        bottom = QWidget()
        bottom.setAttribute(Qt.WA_TranslucentBackground, True)
        bottom_layout = QVBoxLayout(bottom)
        if self._embedded:
            bottom_layout.setContentsMargins(0, 2, 0, 0)
        else:
            bottom_layout.setContentsMargins(22, 2, 22, 14)
        bottom_layout.setSpacing(8)

        self.message_label = QLabel("")
        self.message_label.setObjectName("message")
        self.message_label.setWordWrap(True)
        bottom_layout.addWidget(self.message_label)

        self.apply_btn = QPushButton("Применить и перезапустить службу")
        self.apply_btn.setObjectName("accent")
        self.apply_btn.setCursor(Qt.PointingHandCursor)
        self.apply_btn.setToolTip("Перезапустить службу zapret с обновлённым list-general-user.txt")
        self.apply_btn.clicked.connect(self._on_apply)
        bottom_layout.addWidget(self.apply_btn)

        outer.addWidget(bottom, 0)

    def _build_preset_card(self, preset: dict) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(7)

        header = QHBoxLayout()
        header.setSpacing(8)

        icon_label = QLabel()
        icon_label.setFixedSize(20, 20)
        icon_label.setPixmap(icons.pixmap(preset["icon"], self._accent, 18))
        self._icon_labels.append((icon_label, preset["icon"]))
        header.addWidget(icon_label)

        title_label = QLabel(preset["title"])
        title_label.setObjectName("rowTitle")
        header.addWidget(title_label)
        header.addStretch(1)

        toggle = SegmentedControl([("off", "ВЫКЛ"), ("on", "ВКЛ")])
        toggle.setMinimumWidth(136)
        toggle.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        toggle.changed.connect(
            lambda value, p=preset: self._on_toggle(p, value)
        )
        self._toggles[preset["id"]] = toggle
        header.addWidget(toggle)
        layout.addLayout(header)

        desc_label = QLabel(preset["desc"])
        desc_label.setObjectName("hintText")
        desc_label.setWordWrap(True)
        layout.addWidget(desc_label)

        domains_label = QLabel("Домены: " + ", ".join(preset["domains"]))
        domains_label.setObjectName("presetDomains")
        domains_label.setWordWrap(True)
        layout.addWidget(domains_label)

        return card

    # ------------------------------------------------------------- данные ---
    def _sync_all(self) -> None:
        self._loading = True
        try:
            for preset in PRESETS:
                toggle = self._toggles.get(preset["id"])
                if toggle is None:
                    continue
                enabled = is_preset_enabled(preset["title"])
                toggle.set_value("on" if enabled else "off", emit=False)
        finally:
            self._loading = False

    def update_accent(self, accent: str) -> None:
        if not accent:
            return
        self._accent = accent
        for label, icon_name in self._icon_labels:
            label.setPixmap(icons.pixmap(icon_name, accent, 18))

    def _on_toggle(self, preset: dict, value: str) -> None:
        if self._loading:
            return
        if self._busy:
            self._sync_all()
            return
        enable = value == "on"
        try:
            added, removed = set_preset_in_list(preset["title"], preset["domains"], enable)
        except OSError as exc:
            self._show_message(f"Не удалось изменить список: {exc}", error=True)
            log_event(f"Не удалось изменить список: {exc}", "error")
            self._sync_all()
            return

        if enable:
            if added:
                msg = (
                    f"Пресет «{preset['title']}» включён: добавлено доменов — {added}. "
                    "Нажмите «Применить и перезапустить службу»."
                )
            else:
                msg = (
                    f"Пресет «{preset['title']}» включён: все домены уже были в списке. "
                    "При необходимости перезапустите службу."
                )
            log_event(f"Пресет «{preset['title']}» включён (+{added})", "info")
        else:
            msg = f"Пресет «{preset['title']}» выключен: удалено доменов — {removed}."
            log_event(f"Пресет «{preset['title']}» выключен (-{removed})", "info")
        self._sync_all()
        self._show_message(msg)

    # ----------------------------------------------------------- действия ---
    def _on_apply(self) -> None:
        if self._busy:
            return
        if not services.service_exists():
            msg = "Пресеты сохранены в list-general-user.txt. Служба не установлена."
            self._show_message(msg)
            log_event(msg, "info")
            self.settings_applied.emit()
            return

        self._set_busy(True)
        self._show_message("Применение пресетов: перезапуск службы…")
        worker = Worker(services.restart_service, self)
        worker.succeeded.connect(self._on_apply_success)
        worker.failed.connect(self._on_apply_failed)
        self._track(worker)
        worker.start()

    def _on_apply_success(self, _result) -> None:
        self._set_busy(False)
        msg = "Пресеты применены, служба zapret перезапущена."
        self._show_message(msg)
        log_event(msg, "ok")
        self.settings_applied.emit()

    def _on_apply_failed(self, message: str) -> None:
        self._set_busy(False)
        self._show_message(message, error=True)
        log_event(f"Ошибка применения пресетов: {message}", "error")

    def _set_busy(self, busy: bool) -> None:
        self._busy = bool(busy)
        self.apply_btn.setEnabled(not busy)
        for toggle in self._toggles.values():
            toggle.setEnabled(not busy)

    def refresh(self) -> None:
        if not self._busy:
            self._sync_all()

    # ------------------------------------------------------------ утилиты ---
    def _show_message(self, text: str, error: bool = False) -> None:
        self.message_label.setStyleSheet(f"color: {theme.DANGER if error else theme.MUTED};")
        self.message_label.setText(text)

    def _track(self, worker: Worker) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda w=worker: self._workers.remove(w) if w in self._workers else None)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()
