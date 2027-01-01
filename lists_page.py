# -*- coding: utf-8 -*-
"""Страница «Маршруты» (бывший раздел «Списки и Стратегии»).

Содержит:
  * выбор стратегии zapret (профили general*.bat);
  * фильтры IPSet / Game / WS и оптимизацию сети;
  * умный менеджер доменов list-general-user.txt (вставка ссылки/домена,
    готовые пакеты сервисов, поиск, удаление);
  * ручной редактор списка.
"""

import os
import re
from urllib.parse import urlsplit

from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import bat_parser
import config
import flags
import guard_history
import icons
import network_optimizer
import services
import theme
import visuals
from help_dialog import HelpDialog
from logger import log_event
from widgets import SegmentedControl

# Быстрые наборы доменов для ручного редактора
LIST_PRESETS = [
    ("+ AI & API", ["googleapis.com", "generativelanguage.googleapis.com", "aistudio.google.com", "openrouter.ai"]),
    ("+ GitHub", ["github.com", "api.github.com", "raw.githubusercontent.com"]),
    ("+ Медиа / CDN", ["googlevideo.com", "ytimg.com", "ggpht.com"]),
]

SERVICE_PACKAGES = [
    {
        "id": "ai",
        "title": "AI-сервисы",
        "domains": [
            "openai.com",
            "chatgpt.com",
            "claude.ai",
            "anthropic.com",
            "midjourney.com",
            "perplexity.ai",
            "gemini.google.com",
        ],
    },
    {
        "id": "games",
        "title": "Игровые сервисы",
        "domains": [
            "steampowered.com",
            "steamcommunity.com",
            "epicgames.com",
            "ea.com",
            "ubisoft.com",
            "riotgames.com",
            "faceit.com",
        ],
    },
    {
        "id": "media",
        "title": "Медиа и Стриминг",
        "domains": [
            "twitch.tv",
            "soundcloud.com",
            "spotify.com",
            "netflix.com",
            "rutracker.org",
        ],
    },
]

_DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"
)


def normalize_domain_input(raw: str) -> str:
    """Очистить ссылку/домен до hostname: без протокола, путей, параметров и www."""
    text = str(raw or "").strip()
    if not text:
        return ""
    if "://" not in text:
        text = "https://" + text
    try:
        parts = urlsplit(text)
        host = parts.hostname or ""
    except ValueError:
        return ""
    host = host.strip().strip(".").lower()
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return ""
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        pass
    if not _DOMAIN_RE.match(host):
        return ""
    return host


def read_user_domains() -> list:
    """Уникальные домены из list-general-user.txt в порядке появления."""
    raw = flags.read_user_list().replace("\r\n", "\n").replace("\r", "\n")
    result = []
    seen = set()
    for line in raw.split("\n"):
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        low = text.lower()
        if low not in seen:
            seen.add(low)
            result.append(text)
    return result


def _append_domains(domains: list) -> list:
    raw = flags.read_user_list().replace("\r\n", "\n").replace("\r", "\n")
    lines = raw.split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    existing = {
        line.strip().lower()
        for line in lines
        if line.strip() and not line.strip().startswith("#")
    }
    added = []
    for domain in domains:
        low = str(domain).strip().lower()
        if low and low not in existing:
            existing.add(low)
            added.append(low)
    if added:
        lines.extend(added)
        flags.write_user_list("\n".join(lines) + "\n")
    return added


def _remove_domains(domains: list) -> list:
    targets = {str(d).strip().lower() for d in domains if str(d).strip()}
    raw = flags.read_user_list().replace("\r\n", "\n").replace("\r", "\n")
    lines = raw.split("\n")
    new_lines = []
    removed = []
    for line in lines:
        text = line.strip()
        low = text.lower()
        if text and not text.startswith("#") and low in targets:
            removed.append(low)
            continue
        new_lines.append(line)
    while new_lines and not new_lines[-1].strip():
        new_lines.pop()
    if removed:
        flags.write_user_list(("\n".join(new_lines) + "\n") if new_lines else "")
    return removed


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


class RoutesPage(QWidget):
    settings_applied = Signal()
    profile_selected = Signal(str)

    def __init__(self, profiles: list = None, selected_profile: str = "",
                 parent=None, embedded: bool = False):
        super().__init__(parent)
        self.setObjectName("page")
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self._profiles = bat_parser.strategy_profiles(profiles) if profiles is not None else config.find_profiles()
        self._selected_profile = selected_profile or (self._profiles[0] if self._profiles else "")
        self._embedded = bool(embedded)
        self._busy = False
        self._workers = []
        self._domain_rows = []
        self._tag_buttons = []
        self._package_segs = {}

        self._build_ui()
        self._load_values()

    # ------------------------------------------------------------------ UI ---
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)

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
        if self._embedded:
            content.setContentsMargins(0, 0, 0, 0)
        else:
            content.setContentsMargins(22, 8, 22, 10)
        content.setSpacing(10)

        content.addWidget(self._build_strategy_card())
        content.addWidget(self._build_modes_card())
        content.addWidget(self._build_domain_manager_card())
        content.addWidget(self._build_packages_card())
        content.addWidget(self._build_domains_list_card())
        content.addWidget(self._build_editor_card())
        content.addStretch(1)
        scroll.setWidget(container)
        outer.addWidget(scroll, 1)

        bottom = QWidget()
        bottom.setAttribute(Qt.WA_TranslucentBackground, True)
        bottom_layout = QVBoxLayout(bottom)
        bottom_layout.setContentsMargins(0 if self._embedded else 22, 2, 0 if self._embedded else 22, 10)
        bottom_layout.setSpacing(4)
        self.message_label = QLabel("")
        self.message_label.setObjectName("message")
        self.message_label.setWordWrap(True)
        bottom_layout.addWidget(self.message_label)
        outer.addWidget(bottom, 0)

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

    def _build_modes_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)

        title = QLabel("Фильтры и режимы")
        title.setObjectName("cardTitle")
        layout.addWidget(title)

        self.ipset_seg = self._add_row(layout, "IPSet Filter", [("none", "none"), ("loaded", "loaded")])
        self.game_seg = self._add_row(layout, "Game Filter", [("disabled", "disabled"), ("enabled", "enabled")])
        self.ws_seg = self._add_row(
            layout, "WS Mode",
            [("ws-disorder", "ws-disorder"), ("ws-disorder2", "ws-disorder2")],
        )
        self.ipset_seg.changed.connect(self._on_ipset)
        self.game_seg.changed.connect(self._on_game)
        self.ws_seg.changed.connect(self._on_ws)

        self.optimize_btn = QPushButton("Оптимизировать сеть Windows")
        self.optimize_btn.setObjectName("accent")
        self.optimize_btn.setCursor(Qt.PointingHandCursor)
        self.optimize_btn.setToolTip(
            "DNS 1.1.1.1/1.0.0.1, метрики Ethernet=10 и Radmin=500, "
            "QuicAllowed=0 в Chrome/Edge, ipconfig /flushdns"
        )
        self.optimize_btn.clicked.connect(self._on_optimize)
        layout.addWidget(self.optimize_btn)
        return card

    def _build_domain_manager_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        title = QLabel("Умный менеджер доменов · list-general-user.txt")
        title.setObjectName("cardTitle")
        layout.addWidget(title)

        hint = QLabel(
            "Вставьте ссылку или домен — протокол, путь и параметры будут удалены автоматически. "
            "После добавления активный профиль будет перезапущен."
        )
        hint.setObjectName("hintText")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.domain_input = QLineEdit()
        self.domain_input.setObjectName("quickSiteInput")
        self.domain_input.setPlaceholderText("https://example.com/page?id=1 или example.com")
        self.domain_input.setClearButtonEnabled(True)
        self.domain_input.returnPressed.connect(self._on_add_domain)
        self.add_domain_btn = QPushButton("Добавить и применить")
        self.add_domain_btn.setObjectName("compactAccent")
        self.add_domain_btn.setCursor(Qt.PointingHandCursor)
        self.add_domain_btn.setFocusPolicy(Qt.NoFocus)
        self.add_domain_btn.clicked.connect(self._on_add_domain)
        row.addWidget(self.domain_input, 1)
        row.addWidget(self.add_domain_btn)
        layout.addLayout(row)
        return card

    def _build_packages_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        title = QLabel("Готовые пакеты сервисов")
        title.setObjectName("cardTitle")
        layout.addWidget(title)

        for pkg in SERVICE_PACKAGES:
            row = QHBoxLayout()
            row.setSpacing(10)
            text_col = QVBoxLayout()
            text_col.setContentsMargins(0, 0, 0, 0)
            text_col.setSpacing(2)
            name = QLabel(pkg["title"])
            name.setObjectName("rowTitle")
            domains_hint = QLabel(", ".join(pkg["domains"]))
            domains_hint.setObjectName("hintText")
            domains_hint.setWordWrap(True)
            text_col.addWidget(name)
            text_col.addWidget(domains_hint)
            seg = SegmentedControl([("off", "ВЫКЛ"), ("on", "ВКЛ")])
            seg.setMinimumWidth(136)
            seg.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            seg.changed.connect(lambda value, p=pkg: self._on_package_toggle(p, value))
            self._package_segs[pkg["id"]] = seg
            row.addLayout(text_col, 1)
            row.addWidget(seg)
            layout.addLayout(row)
        return card

    def _build_domains_list_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("Добавленные домены")
        title.setObjectName("cardTitle")
        self.domain_count_label = QLabel("")
        self.domain_count_label.setObjectName("hintText")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.domain_count_label)
        layout.addLayout(header)

        self.domain_search = QLineEdit()
        self.domain_search.setObjectName("quickSiteInput")
        self.domain_search.setPlaceholderText("Поиск по доменам…")
        self.domain_search.setClearButtonEnabled(True)
        self.domain_search.textChanged.connect(self._refresh_domain_rows)
        layout.addWidget(self.domain_search)

        # Вложенный QScrollArea убран: при прозрачном окне (WA_TranslucentBackground)
        # он давал артефакты обрезки/наезда верхних карточек при прокрутке.
        # Контейнер списка размещается прямо в вертикальном layout карточки под
        # полем поиска (зазор 10 px — spacing карточки), строки с интервалом 6 px,
        # а прокрутку выполняет единый внешний скролл страницы.
        self.domain_container = QWidget()
        self.domain_container.setObjectName("pageScrollContent")
        self.domain_container.setAttribute(Qt.WA_TranslucentBackground, True)
        self.domain_container.setAutoFillBackground(False)
        self.domain_rows_layout = QVBoxLayout(self.domain_container)
        # Симметричные боковые отступы (без запаса под внутренний скроллбар):
        # кнопки «Удалить» выравниваются точно по правому краю под счётчиком.
        self.domain_rows_layout.setContentsMargins(0, 0, 0, 0)
        self.domain_rows_layout.setSpacing(6)
        layout.addWidget(self.domain_container)
        return card

    def _build_editor_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("Ручной редактор · list-general-user.txt")
        title.setObjectName("cardTitle")
        title.setWordWrap(True)
        settings = visuals.load_settings()
        accent_hex = visuals.theme_colors(settings["theme"], settings.get("accent", ""))["accent"]
        self.help_btn = QPushButton("Как заполнять (Примеры)")
        self.help_btn.setObjectName("linkBtn")
        self.help_btn.setIcon(icons.icon("book", accent_hex, 16))
        self.help_btn.setIconSize(QSize(16, 16))
        self.help_btn.setCursor(Qt.PointingHandCursor)
        self.help_btn.setToolTip("Показать памятку: где взять домен и как его вставить")
        self.help_btn.clicked.connect(self._open_help)
        header.addWidget(title, 1)
        header.addWidget(self.help_btn, 0, Qt.AlignTop)
        layout.addLayout(header)

        hint = QLabel(
            "Указывайте по одному домену на строку без https:// и путей (например: example.com)"
        )
        hint.setObjectName("hintText")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        tags_row = QHBoxLayout()
        tags_row.setSpacing(6)
        for label, domains in LIST_PRESETS:
            btn = QPushButton(label)
            btn.setObjectName("tagBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip("Добавить: " + ", ".join(domains))
            btn.clicked.connect(lambda _checked=False, l=label, d=domains: self._add_preset(l, d))
            tags_row.addWidget(btn)
            self._tag_buttons.append(btn)
        tags_row.addStretch(1)
        layout.addLayout(tags_row)

        self.editor = QPlainTextEdit()
        self.editor.setObjectName("editor")
        self.editor.setFixedHeight(92)
        layout.addWidget(self.editor)

        self.save_btn = QPushButton("Сохранить и перезапустить службу")
        self.save_btn.setObjectName("accent")
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.clicked.connect(self._on_save_list)
        layout.addWidget(self.save_btn)
        return card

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

    # ---------------------------------------------------------- стратегия ---
    def _strategy_labels(self) -> dict:
        labels = bat_parser.strategy_labels(self._profiles)
        best = guard_history.best_profile()
        result = {}
        for name in self._profiles:
            text = labels.get(name, name)
            if best and name == best:
                text = f"★ {text}"
            result[name] = text
        return result

    def set_profiles(self, profiles: list, selected: str = "") -> None:
        self._profiles = bat_parser.strategy_profiles(profiles)
        if selected in self._profiles:
            self._selected_profile = selected
        elif self._selected_profile not in self._profiles:
            self._selected_profile = self._profiles[0] if self._profiles else ""
        labels = self._strategy_labels()
        self.strategy_combo.blockSignals(True)
        self.strategy_combo.clear()
        for name in self._profiles:
            self.strategy_combo.addItem(labels.get(name, name), name)
            index = self.strategy_combo.count() - 1
            self.strategy_combo.setItemData(index, f"{labels.get(name, name)} · {name}", Qt.ToolTipRole)
        if self._selected_profile in self._profiles:
            self.strategy_combo.setCurrentIndex(self._profiles.index(self._selected_profile))
        self.strategy_combo.blockSignals(False)
        self._update_strategy_original()

    def set_selected_profile(self, name: str) -> None:
        if name and name not in self._profiles:
            self._profiles = bat_parser.strategy_profiles()
            self.set_profiles(self._profiles, name)
            return
        self._selected_profile = name
        self.strategy_combo.blockSignals(True)
        index = self.strategy_combo.findData(name)
        if index >= 0:
            self.strategy_combo.setCurrentIndex(index)
        self.strategy_combo.blockSignals(False)
        self._update_strategy_original()

    def _update_strategy_original(self) -> None:
        name = self._selected_profile
        if name:
            label = bat_parser.strategy_label(name, self._profiles)
            best = guard_history.best_profile() == name
            mark = " ★" if best else ""
            self.strategy_original_label.setText(f"Файл: {name}  ·  {label}{mark}")
        else:
            self.strategy_original_label.setText("Стратегии general*.bat не найдены")

    def _on_strategy_changed(self, index: int) -> None:
        if index < 0:
            return
        name = self.strategy_combo.itemData(index)
        if not name or name == self._selected_profile:
            return
        self._selected_profile = name
        self._update_strategy_original()
        self.profile_selected.emit(name)

    # ------------------------------------------------------------- данные ---
    def _load_values(self) -> None:
        self.ipset_seg.blockSignals(True)
        current_ipset = flags.read_ipset_mode()
        self.ipset_seg.set_value("loaded" if current_ipset == "loaded" else "none", emit=False)
        self.ipset_seg.blockSignals(False)

        self.game_seg.blockSignals(True)
        current_game = flags.read_game_filter()
        self.game_seg.set_value("enabled" if current_game["enabled"] else "disabled", emit=False)
        self.game_seg.blockSignals(False)

        self.ws_seg.blockSignals(True)
        current_ws = flags.read_youtube_ws().get("mode", "ws-disorder")
        ws_value = current_ws if current_ws in ("ws-disorder", "ws-disorder2") else "ws-disorder"
        self.ws_seg.set_value(ws_value, emit=False)
        self.ws_seg.blockSignals(False)

        self.editor.setPlainText(flags.read_user_list())
        self._refresh_package_states()
        self._refresh_domain_rows()

    def _refresh_package_states(self) -> None:
        existing = {d.lower() for d in read_user_domains()}
        for pkg in SERVICE_PACKAGES:
            seg = self._package_segs.get(pkg["id"])
            if seg is None:
                continue
            enabled = all(d.lower() in existing for d in pkg["domains"])
            seg.blockSignals(True)
            seg.set_value("on" if enabled else "off", emit=False)
            seg.blockSignals(False)

    def _refresh_domain_rows(self) -> None:
        while self.domain_rows_layout.count():
            item = self.domain_rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # Сначала скрываем и отвязываем от контейнера, чтобы прежние
                # строки не оставались видимыми до обработки очереди удаления.
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        domains = read_user_domains()
        query = self.domain_search.text().strip().lower() if hasattr(self, "domain_search") else ""
        filtered = [d for d in domains if query in d.lower()] if query else domains
        if hasattr(self, "domain_count_label"):
            if query:
                self.domain_count_label.setText(f"Найдено: {len(filtered)} из {len(domains)}")
            else:
                self.domain_count_label.setText(f"Всего: {len(domains)}")
        if not domains:
            empty = QLabel("Список пуст — добавьте домен или включите готовый пакет")
            empty.setObjectName("hintText")
            empty.setWordWrap(True)
            self.domain_rows_layout.addWidget(empty)
            self.domain_rows_layout.addStretch(1)
            return
        if not filtered:
            empty = QLabel("По запросу ничего не найдено")
            empty.setObjectName("hintText")
            self.domain_rows_layout.addWidget(empty)
            self.domain_rows_layout.addStretch(1)
            return
        for domain in filtered:
            # Строка списка: карточка с доменом + кнопка «Удалить» отдельной
            # колонкой справа. Правый край кнопки совпадает с правым краем
            # счётчика «Всего: N» и поля поиска (контент карточки без отступа).
            item = QWidget()
            item.setAttribute(Qt.WA_TranslucentBackground, True)
            item_layout = QHBoxLayout(item)
            item_layout.setContentsMargins(0, 0, 0, 0)
            item_layout.setSpacing(8)

            row = QFrame()
            row.setObjectName("domainRow")
            row.setFixedHeight(40)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(10, 4, 10, 4)
            row_layout.setSpacing(8)
            label = QLabel(domain)
            label.setObjectName("rowTitle")
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            row_layout.addWidget(label, 1)

            btn = QPushButton("Удалить")
            btn.setObjectName("deleteBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setFixedHeight(32)
            btn.clicked.connect(lambda _checked=False, d=domain: self._delete_domain(d))

            item_layout.addWidget(row, 1)
            item_layout.addWidget(btn, 0, Qt.AlignVCenter)
            self.domain_rows_layout.addWidget(item)
        self.domain_rows_layout.addStretch(1)

    def _reload_list_views(self) -> None:
        self.editor.setPlainText(flags.read_user_list())
        self._refresh_package_states()
        self._refresh_domain_rows()

    # ------------------------------------------------------ менеджер доменов ---
    def _on_add_domain(self) -> None:
        if self._busy:
            return
        domain = normalize_domain_input(self.domain_input.text())
        if not domain:
            self._show_message("Введите корректный домен или ссылку (например, https://example.com/page)", error=True)
            return
        existing = {d.lower() for d in read_user_domains()}
        if domain in existing:
            self._show_message(f"Домен {domain} уже есть в списке — дубликат не добавлен")
            return
        try:
            added = _append_domains([domain])
        except OSError as exc:
            self._show_message(f"Не удалось сохранить список: {exc}", error=True)
            log_event(f"Не удалось сохранить список: {exc}", "error")
            return
        if not added:
            self._show_message(f"Домен {domain} уже есть в списке")
            return
        self.domain_input.clear()
        self._reload_list_views()
        log_event(f"Домен добавлен в маршруты: {domain}", "ok")
        self._apply_list_and_restart(f"Домен {domain} добавлен")

    def _delete_domain(self, domain: str) -> None:
        if self._busy:
            return
        try:
            removed = _remove_domains([domain])
        except OSError as exc:
            self._show_message(f"Не удалось сохранить список: {exc}", error=True)
            return
        if not removed:
            self._show_message(f"Домен {domain} не найден в списке")
            self._refresh_domain_rows()
            return
        self._reload_list_views()
        log_event(f"Домен удалён из маршрутов: {domain}", "info")
        self._apply_list_and_restart(f"Домен {domain} удалён")

    def _on_package_toggle(self, pkg: dict, value: str) -> None:
        if self._busy:
            self._refresh_package_states()
            return
        enable = value == "on"
        try:
            if enable:
                changed = _append_domains(pkg["domains"])
                if not changed:
                    self._show_message(f"Пакет «{pkg['title']}»: все домены уже в списке")
                    self._refresh_package_states()
                    return
                text = f"Пакет «{pkg['title']}» включён: добавлено {len(changed)} доменов"
            else:
                changed = _remove_domains(pkg["domains"])
                if not changed:
                    self._show_message(f"Пакет «{pkg['title']}»: в списке не было его доменов")
                    self._refresh_package_states()
                    return
                text = f"Пакет «{pkg['title']}» выключен: удалено {len(changed)} доменов"
        except OSError as exc:
            self._show_message(f"Не удалось сохранить список: {exc}", error=True)
            self._refresh_package_states()
            return
        self._reload_list_views()
        log_event(text, "ok")
        self._apply_list_and_restart(text)

    def _apply_list_and_restart(self, success_text: str) -> None:
        if not services.service_exists():
            self._show_message(f"{success_text} · служба не установлена")
            log_event(f"{success_text} (служба не установлена)", "info")
            self.settings_applied.emit()
            return
        profile = services.read_active_profile() or self._selected_profile
        bat = os.path.join(config.ROOT_DIR, profile) if profile else ""

        def job(_progress):
            if bat and os.path.isfile(bat):
                return services.install_and_start(bat)
            return services.restart_service()

        self._run("Применение списка…", job, lambda _r: self._after_apply(success_text))

    # -------------------------------------------------------- редактор/пресеты ---
    def _add_preset(self, label: str, domains: list) -> None:
        text = self.editor.toPlainText()
        lines = text.splitlines()
        existing = {line.strip().lower() for line in lines if line.strip() and not line.strip().startswith("#")}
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
        self._reload_list_views()
        if services.service_exists():
            self._run(
                "Сохранение списка…",
                lambda _p: services.restart_service(),
                lambda _r: self._after_apply("Список сохранён, служба перезапущена."),
            )
        else:
            self._show_message("Список сохранён. Служба не установлена.")
            log_event("Пользовательский список сохранён (служба не установлена)", "info")

    # ----------------------------------------------------- фильтры/оптимизация ---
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

    def _after_apply(self, text: str) -> None:
        self._show_message(text)
        log_event(text, "ok")
        self.settings_applied.emit()

    def _on_optimize(self) -> None:
        if self._busy:
            return
        log_event("Оптимизация сети Windows запущена", "info")

        def finish(_r):
            msg = "Сеть оптимизирована: DNS 1.1.1.1/1.0.0.1, метрики, QuicAllowed=0, кэш DNS сброшен."
            self._show_message(msg)
            log_event(msg, "ok")

        self._run(
            "Оптимизация сети…",
            lambda progress: network_optimizer.optimize_network(progress),
            finish,
        )

    # ------------------------------------------------------------ утилиты ---
    def _set_controls_enabled(self, enabled: bool) -> None:
        for name in (
            "optimize_btn", "save_btn", "add_domain_btn", "domain_input",
            "ipset_seg", "game_seg", "ws_seg", "domain_search",
        ):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setEnabled(enabled)
        for btn in self._tag_buttons:
            btn.setEnabled(enabled)
        for seg in self._package_segs.values():
            seg.setEnabled(enabled)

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
        self._reload_list_views()
        if on_fail:
            on_fail(message)

    def _show_message(self, text: str, error: bool = False) -> None:
        self.message_label.setStyleSheet(f"color: {theme.DANGER if error else theme.MUTED};")
        self.message_label.setText(text)

    def _track(self, worker: Worker) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda w=worker: self._workers.remove(w) if w in self._workers else None)

    def refresh(self) -> None:
        """Перечитать флаги, список и обновить звёздочку стабильной стратегии."""
        if self._busy:
            return
        self.set_profiles(self._profiles, self._selected_profile)
        self._load_values()


# Совместимое имя для старых импортов.
ListsPage = RoutesPage
