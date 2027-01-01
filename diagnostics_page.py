# -*- coding: utf-8 -*-
"""Страница «Диагностика и Логи» единого окна Apex.

  1. Доступность сервисов — YouTube, Discord, Discord CDN, Telegram (HTTP-отклик, мс).
  2. Умный hosts (Превью и медиа) и «Авто-Доктор сети».
  3. Журнал событий (Логи) в реальном времени + «Скопировать диагностику».
"""

import html
import re
import subprocess
import time
from urllib.parse import urlsplit

import requests
from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import bat_parser
import config
import flags
import guard_history
import hosts_manager
import icons
import logger as logger_mod
import services
import theme
import visuals
from widgets import SegmentedControl

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def _startupinfo():
    """Скрывать консольные окна дочерних процессов (powershell, ipconfig)."""
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 0
    return info

# Лёгкие эндпоинты: YouTube проверяем через generate_204 с корректным TLS/SNI.
SERVICES = [
    ("YouTube", ["https://www.youtube.com/generate_204", "https://i.ytimg.com/generate_204"]),
    ("Discord", ["https://discord.com"]),
    ("Discord CDN", ["https://cdn.discordapp.com"]),
    ("Telegram", ["https://core.telegram.org"]),
]

# Цели для живой полосы пинга на главном экране.
PING_TARGETS = [
    ("YouTube", ["https://www.youtube.com/generate_204", "https://i.ytimg.com/generate_204"]),
    ("Discord", ["https://discord.com"]),
    ("Telegram", ["https://core.telegram.org"]),
]
OK_STATUSES = (200, 204, 301, 302)

LEVEL_COLORS = {
    "info": "#8AB4F8",
    "ok": "#34D399",
    "warn": "#FBBF24",
    "error": "#F87171",
    "service": "#E879F9",
    "diag": "#C4B5FD",
}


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


# --------------------------------------------------------------------------- #
#  Проверка доступности сервисов
# --------------------------------------------------------------------------- #

def probe_service(url, timeout: float = 4.0, ok_statuses=OK_STATUSES):
    """Вернуть время отклика в мс или None при ошибке/таймауте.

    Поддерживает список резервных эндпоинтов. TLS/SNI проверяется штатно
    (requests/urllib3), редиректы не выполняются — статусы 200/204/301/302
    считаются рабочими.
    """
    urls = [url] if isinstance(url, str) else list(url or [])
    for item in urls:
        started = time.perf_counter()
        try:
            with requests.get(
                item,
                timeout=timeout,
                stream=True,
                allow_redirects=False,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Apex/2.3",
                    "Accept": "*/*",
                    "Connection": "close",
                },
            ) as response:
                status = response.status_code
                response.close()
            if status in ok_statuses or (200 <= status < 400):
                return int(round((time.perf_counter() - started) * 1000))
        except (requests.RequestException, OSError):
            continue
    return None


def probe_all(progress=None) -> list:
    results = []
    for name, urls in SERVICES:
        if progress:
            progress(f"Проверка {name}…")
        ms = probe_service(urls, timeout=4.0)
        results.append({"name": name, "url": urls[0] if urls else "", "ms": ms})
    return results


def normalize_domain(raw: str):
    """Извлечь домен из строки вида 'https://example.com/path' или 'example.com'."""
    text = (raw or "").strip()
    if not text:
        return "", ""
    if "://" not in text:
        text = "https://" + text
    try:
        parts = urlsplit(text)
    except ValueError:
        return "", ""
    host = (parts.hostname or "").strip().lower().rstrip(".")
    if not host:
        return "", ""
    if not re.fullmatch(r"[a-z0-9]([a-z0-9\-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9\-]{0,61}[a-z0-9])?)+", host):
        return "", ""
    url = f"{parts.scheme or 'https'}://{host}" + (f":{parts.port}" if parts.port else "")
    return host, url


def check_site_https(raw: str, timeout: float = 4.0) -> dict:
    """Проверить доступность сайта по HTTPS. Возвращает dict с результатом."""
    domain, url = normalize_domain(raw)
    if not domain:
        return {"ok": False, "domain": "", "url": "", "status": None, "ms": None,
                "error": "Укажите корректный домен или URL (например, example.com)"}
    started = time.perf_counter()
    try:
        with requests.get(
            url,
            timeout=timeout,
            stream=True,
            allow_redirects=False,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Apex/2.3",
                "Accept": "*/*",
                "Connection": "close",
            },
        ) as response:
            status = response.status_code
            response.close()
        ms = int(round((time.perf_counter() - started) * 1000))
        ok = status in OK_STATUSES or (200 <= status < 400) or status in (401, 403, 404, 405)
        return {"ok": bool(ok), "domain": domain, "url": url, "status": status, "ms": ms,
                "error": "" if ok else f"HTTP {status}"}
    except requests.RequestException as exc:
        return {"ok": False, "domain": domain, "url": url, "status": None, "ms": None,
                "error": str(exc.__class__.__name__)}


# --------------------------------------------------------------------------- #
#  Авто-Доктор сети
# --------------------------------------------------------------------------- #

def _ps(command: str, timeout: int = 30) -> str:
    try:
        res = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-Command",
                command,
            ],
            capture_output=True,
            encoding="oem",
            errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW,
            startupinfo=_startupinfo(),
            timeout=timeout,
        )
        return res.stdout or ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _exe(args, timeout: int = 20):
    try:
        return subprocess.run(
            args,
            capture_output=True,
            encoding="oem",
            errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW,
            startupinfo=_startupinfo(),
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def run_network_doctor(report_cb=None) -> list:
    """Диагностика сети; каждая строка отчёта пишется в лог через report_cb(text, level)."""
    lines = []

    def emit(level: str, text: str) -> None:
        lines.append((level, text))
        if report_cb:
            report_cb(text, level)

    out = _ps(
        "Get-Process -Name 'AdguardSvc','Adguard','KillerNetworkService',"
        "'SmartByteNetworkService' -ErrorAction SilentlyContinue | "
        "Select-Object -ExpandProperty ProcessName"
    )
    found = sorted({x.strip() for x in out.splitlines() if x.strip()})
    if found:
        emit("warn", "Авто-Доктор: найдены конфликтующие процессы: " + ", ".join(found))
    else:
        emit("ok", "Авто-Доктор: конфликтующих процессов не найдено")

    out = _ps(
        "Get-Service | Where-Object { $_.Name -match '(?i)killer|smartbyte' -or "
        "$_.DisplayName -match '(?i)intel.*connectivity' } | "
        "ForEach-Object { $_.Name + ' [' + $_.Status + ']' }"
    )
    found_services = [x.strip() for x in out.splitlines() if x.strip()]
    if found_services:
        emit("warn", "Авто-Доктор: конфликтующие службы: " + "; ".join(found_services))
    else:
        emit("ok", "Авто-Доктор: конфликтующих служб не найдено")

    res = _exe(["ipconfig.exe", "/flushdns"], timeout=30)
    if res is not None and res.returncode == 0:
        emit("ok", "Авто-Доктор: кэш DNS очищен (ipconfig /flushdns)")
    else:
        emit("warn", "Авто-Доктор: не удалось очистить кэш DNS")

    out = _ps(
        "Get-NetIPInterface -AddressFamily IPv4 | "
        "Where-Object { $_.ConnectionState -eq 'Connected' } | "
        "ForEach-Object { $_.InterfaceAlias + '|' + $_.InterfaceMetric }"
    )
    metrics = {}
    for line in out.splitlines():
        if "|" not in line:
            continue
        name, _, value = line.partition("|")
        name = name.strip()
        value = value.strip()
        if name and value.isdigit():
            metrics[name] = int(value)

    eth_name = None
    for name in metrics:
        if name.lower() == "ethernet":
            eth_name = name
            break
    if eth_name is None:
        for name in metrics:
            if "ethernet" in name.lower():
                eth_name = name
                break
    if eth_name:
        value = metrics[eth_name]
        if value == 10:
            emit("ok", f"Авто-Доктор: метрика {eth_name} = 10 — норма")
        else:
            emit("warn", f"Авто-Доктор: метрика {eth_name} = {value} (рекомендуется 10 — кнопка «Оптимизировать сеть Windows»)")
    else:
        emit("warn", "Авто-Доктор: адаптер Ethernet не найден среди подключённых")

    radmin_name = None
    for name in metrics:
        if "radmin" in name.lower():
            radmin_name = name
            break
    if radmin_name:
        value = metrics[radmin_name]
        if value == 500:
            emit("ok", f"Авто-Доктор: метрика {radmin_name} = 500 — норма")
        else:
            emit("warn", f"Авто-Доктор: метрика {radmin_name} = {value} (рекомендуется 500)")
    else:
        emit("info", "Авто-Доктор: адаптер Radmin VPN не найден — пропущено")

    state = services.query_state()
    if state == "RUNNING":
        emit("ok", "Авто-Доктор: служба zapret запущена")
    else:
        emit("info", f"Авто-Доктор: служба zapret — {state}")

    return lines


# --------------------------------------------------------------------------- #
#  Быстрый тест и добавление сайта в список
# --------------------------------------------------------------------------- #

class QuickSiteTest(QWidget):
    """Поле домена/URL: проверка HTTPS и добавление в list-general-user.txt в 1 клик."""

    added = Signal(str)
    settings_applied = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._busy = False
        self._workers = []
        self._last_domain = ""
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.input = QLineEdit()
        self.input.setObjectName("quickSiteInput")
        self.input.setPlaceholderText("Домен или URL: например, rutracker.org или https://example.com/page")
        self.input.setClearButtonEnabled(True)
        self.input.returnPressed.connect(self._on_check)
        self.check_btn = QPushButton("Проверить HTTPS")
        self.check_btn.setObjectName("compactBtn")
        self.check_btn.setCursor(Qt.PointingHandCursor)
        self.check_btn.setToolTip("Проверить доступность сайта по HTTPS (таймаут 4 сек)")
        self.check_btn.clicked.connect(self._on_check)
        self.add_btn = QPushButton("Добавить в список")
        self.add_btn.setObjectName("compactAccent")
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.setToolTip("Добавить домен в list-general-user.txt и перезапустить службу")
        self.add_btn.clicked.connect(self._on_add)
        row.addWidget(self.input, 1)
        row.addWidget(self.check_btn)
        row.addWidget(self.add_btn)
        layout.addLayout(row)
        self.result = QLabel("Введите домен и нажмите «Проверить HTTPS» или «Добавить в список».")
        self.result.setObjectName("quickSiteResult")
        self.result.setWordWrap(True)
        layout.addWidget(self.result)

    def _set_result(self, text: str, color: str = "") -> None:
        self.result.setText(text)
        self.result.setStyleSheet(f"color: {color};" if color else "")

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.input.setEnabled(not busy)
        self.check_btn.setEnabled(not busy)
        self.add_btn.setEnabled(not busy)

    def _on_check(self) -> None:
        if self._busy:
            return
        raw = self.input.text().strip()
        domain, _url = normalize_domain(raw)
        if not domain:
            self._set_result("Укажите корректный домен или URL.", theme.DANGER)
            return
        self._last_domain = domain
        self._set_busy(True)
        self._set_result(f"Проверка {domain}…", theme.MUTED)
        worker = Worker(lambda _p: check_site_https(raw), self)
        worker.succeeded.connect(self._on_check_done)
        worker.failed.connect(self._on_check_failed)
        self._track(worker)
        worker.start()

    def _on_check_done(self, result: dict) -> None:
        self._set_busy(False)
        if result.get("ok"):
            self._set_result(
                f"{result['domain']} — доступен · HTTPS {result['status']} · {result['ms']} мс",
                "#34D399",
            )
            logger_mod.log_event(
                f"Быстрый тест: {result['domain']} доступен ({result['ms']} мс, HTTP {result['status']})",
                "diag",
            )
        else:
            self._set_result(
                f"{result.get('domain') or self.input.text().strip()} — нет отклика: {result.get('error', 'ошибка')}",
                theme.DANGER,
            )
            logger_mod.log_event(
                f"Быстрый тест: {result.get('domain') or self.input.text().strip()} недоступен", "warn"
            )

    def _on_check_failed(self, message: str) -> None:
        self._set_busy(False)
        self._set_result(f"Ошибка проверки: {message}", theme.DANGER)

    def _on_add(self) -> None:
        if self._busy:
            return
        raw = self.input.text().strip()
        domain, _url = normalize_domain(raw)
        if not domain:
            self._set_result("Укажите корректный домен или URL.", theme.DANGER)
            return
        self._last_domain = domain
        self._set_busy(True)
        self._set_result(f"Добавляю {domain} в list-general-user.txt…", theme.MUTED)

        def job(_progress):
            text = flags.read_user_list()
            existing = {line.strip().lower() for line in text.splitlines() if line.strip()}
            added = False
            if domain.lower() not in existing:
                normalized = text.replace("\r\n", "\n").replace("\r", "\n")
                lines = normalized.splitlines()
                while lines and not lines[-1].strip():
                    lines.pop()
                lines.append(domain)
                flags.write_user_list("\n".join(lines) + "\n")
                added = True
            restarted = False
            if services.service_exists():
                services.restart_service()
                restarted = True
            return {"domain": domain, "added": added, "restarted": restarted}

        worker = Worker(job, self)
        worker.succeeded.connect(self._on_add_done)
        worker.failed.connect(self._on_add_failed)
        self._track(worker)
        worker.start()

    def _on_add_done(self, result: dict) -> None:
        self._set_busy(False)
        domain = result.get("domain", "")
        added = result.get("added")
        restarted = result.get("restarted")
        if added:
            msg = f"Домен {domain} добавлен в list-general-user.txt"
        else:
            msg = f"Домен {domain} уже есть в list-general-user.txt"
        if restarted:
            msg += " · служба перезапущена"
        self._set_result(msg, "#34D399")
        logger_mod.log_event(msg, "ok")
        self.added.emit(domain)
        if restarted:
            self.settings_applied.emit()

    def _on_add_failed(self, message: str) -> None:
        self._set_busy(False)
        self._set_result(f"Не удалось добавить домен: {message}", theme.DANGER)
        logger_mod.log_event(f"Не удалось добавить домен: {message}", "error")

    def _track(self, worker: Worker) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda w=worker: self._workers.remove(w) if w in self._workers else None)


# --------------------------------------------------------------------------- #
#  Страница «Диагностика и Логи»
# --------------------------------------------------------------------------- #

class DiagnosticsPage(QWidget):
    settings_applied = Signal()

    def __init__(self, theme_id: str, animated: bool = True, accent: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        self._theme_id = theme_id
        self._animated = bool(animated)
        self._accent = accent or ""
        self._workers = []
        self._busy = False
        self._refreshed_once = False

        self._build_ui()

        logger_mod.logger.entry_added.connect(self._on_log_entry)
        for entry in logger_mod.logger.entries():
            self._append_entry(entry)

    # ------------------------------------------------------------------ UI ---
    def _build_ui(self) -> None:
        content = QVBoxLayout(self)
        content.setContentsMargins(22, 8, 22, 16)
        content.setSpacing(8)

        # --- Секция 1: Доступность сервисов -----------------------------------
        header1 = QHBoxLayout()
        header1.setSpacing(8)
        title1 = QLabel("Доступность сервисов")
        title1.setObjectName("sectionTitle")
        self.refresh_btn = QPushButton("Обновить")
        self.refresh_btn.setObjectName("chipBtn")
        self.refresh_btn.setIconSize(QSize(14, 14))
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.setToolTip("Проверить доступность сервисов снова")
        self.refresh_btn.clicked.connect(self.refresh_services)
        self._update_icons()
        header1.addWidget(title1)
        header1.addStretch(1)
        header1.addWidget(self.refresh_btn)
        content.addLayout(header1)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(10)
        self.service_cards = {}
        for name, _url in SERVICES:
            card = QFrame()
            card.setObjectName("miniCard")
            card.setFixedHeight(88)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(14, 10, 14, 10)
            card_layout.setSpacing(2)

            name_label = QLabel(name)
            name_label.setObjectName("serviceName")
            value_label = QLabel("—")
            value_label.setObjectName("serviceValue")
            status_label = QLabel("• Проверка…")
            status_label.setObjectName("serviceStatus")
            status_label.setStyleSheet(f"color: {LEVEL_COLORS['info']};")

            card_layout.addWidget(name_label)
            card_layout.addWidget(value_label)
            card_layout.addWidget(status_label)
            cards_row.addWidget(card, 1)
            self.service_cards[name] = (value_label, status_label)
        content.addLayout(cards_row)

        # --- Секция 1.5: Быстрый тест и добавление сайта ------------------------
        quick_card = QFrame()
        quick_card.setObjectName("miniCard")
        quick_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        quick_layout = QVBoxLayout(quick_card)
        quick_layout.setContentsMargins(14, 10, 14, 10)
        quick_layout.setSpacing(6)
        quick_title = QLabel("Быстрый тест и добавление сайта")
        quick_title.setObjectName("rowTitle")
        quick_layout.addWidget(quick_title)
        self.quick_site = QuickSiteTest()
        self.quick_site.settings_applied.connect(self.settings_applied.emit)
        quick_layout.addWidget(self.quick_site)
        content.addWidget(quick_card)

        # --- Секция 2: Умный hosts и починка сети ------------------------------
        title2 = QLabel("Умный hosts и починка сети")
        title2.setObjectName("sectionTitle")
        content.addWidget(title2)

        net_row = QHBoxLayout()
        net_row.setSpacing(10)

        hosts_card = QFrame()
        hosts_card.setObjectName("miniCard")
        hosts_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        hosts_layout = QVBoxLayout(hosts_card)
        hosts_layout.setContentsMargins(14, 10, 14, 10)
        hosts_layout.setSpacing(6)

        hosts_head = QHBoxLayout()
        hosts_title = QLabel("Умный hosts")
        hosts_title.setObjectName("rowTitle")
        self.hosts_seg = SegmentedControl([("on", "Вкл"), ("off", "Выкл")])
        self.hosts_seg.setMinimumWidth(122)
        self.hosts_seg.changed.connect(self._on_hosts_changed)
        hosts_head.addWidget(hosts_title)
        hosts_head.addStretch(1)
        hosts_head.addWidget(self.hosts_seg)
        hosts_layout.addLayout(hosts_head)

        hosts_hint = QLabel(
            "Записи yt3.ggpht.com и i.ytimg.com в hosts (блок # BEGIN ZAPRET CONTROL, бэкап hosts.bak)"
        )
        hosts_hint.setObjectName("hintText")
        hosts_hint.setWordWrap(True)
        hosts_layout.addWidget(hosts_hint)
        net_row.addWidget(hosts_card, 1)

        doctor_card = QFrame()
        doctor_card.setObjectName("miniCard")
        doctor_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        doctor_layout = QVBoxLayout(doctor_card)
        doctor_layout.setContentsMargins(14, 10, 14, 10)
        doctor_layout.setSpacing(6)

        doctor_title = QLabel("Авто-Доктор сети")
        doctor_title.setObjectName("rowTitle")
        doctor_layout.addWidget(doctor_title)

        doctor_hint = QLabel("Конфликты, кэш DNS, метрики Ethernet / Radmin")
        doctor_hint.setObjectName("hintText")
        doctor_hint.setWordWrap(True)
        doctor_layout.addWidget(doctor_hint)

        self.doctor_btn = QPushButton("Запустить Авто-Доктор")
        self.doctor_btn.setObjectName("secondary")
        self.doctor_btn.setCursor(Qt.PointingHandCursor)
        self.doctor_btn.clicked.connect(self._on_doctor)
        doctor_layout.addWidget(self.doctor_btn)
        net_row.addWidget(doctor_card, 1)

        content.addLayout(net_row)

        # --- Секция 2.5: Журнал Стража и аптайм --------------------------------
        guard_head = QHBoxLayout()
        guard_head.setSpacing(8)
        guard_title = QLabel("Журнал Стража и аптайм")
        guard_title.setObjectName("sectionTitle")
        self.guard_clear_btn = QPushButton("Очистить журнал")
        self.guard_clear_btn.setObjectName("chipBtn")
        self.guard_clear_btn.setCursor(Qt.PointingHandCursor)
        self.guard_clear_btn.clicked.connect(self._clear_guard_history)
        guard_head.addWidget(guard_title)
        guard_head.addStretch(1)
        guard_head.addWidget(self.guard_clear_btn)
        content.addLayout(guard_head)

        guard_card = QFrame()
        guard_card.setObjectName("miniCard")
        guard_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        guard_layout = QVBoxLayout(guard_card)
        guard_layout.setContentsMargins(14, 10, 14, 10)
        guard_layout.setSpacing(6)
        self.guard_summary_label = QLabel("")
        self.guard_summary_label.setObjectName("rowTitle")
        self.guard_summary_label.setWordWrap(True)
        guard_layout.addWidget(self.guard_summary_label)
        self.guard_history_view = QPlainTextEdit()
        self.guard_history_view.setObjectName("logView")
        self.guard_history_view.setReadOnly(True)
        self.guard_history_view.setFixedHeight(120)
        mono_guard = QFont("Consolas")
        mono_guard.setStyleHint(QFont.Monospace)
        mono_guard.setPixelSize(11)
        self.guard_history_view.setFont(mono_guard)
        guard_layout.addWidget(self.guard_history_view)
        content.addWidget(guard_card)
        self.refresh_guard_history()

        # --- Секция 3: Журнал событий --------------------------------------------
        header3 = QHBoxLayout()
        header3.setSpacing(8)
        title3 = QLabel("Журнал событий (Логи)")
        title3.setObjectName("sectionTitle")
        self.copy_btn = QPushButton("Скопировать диагностику")
        self.copy_btn.setObjectName("chipBtn")
        self.copy_btn.setCursor(Qt.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy_diagnostics)
        header3.addWidget(title3)
        header3.addStretch(1)
        header3.addWidget(self.copy_btn)
        content.addLayout(header3)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(110)
        self.log_view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.Monospace)
        mono.setPixelSize(12)
        self.log_view.setFont(mono)
        content.addWidget(self.log_view, 1)

    # ------------------------------------------------------------- визуал ---
    def _accent_hex(self) -> str:
        try:
            return visuals.theme_colors(self._theme_id, self._accent)["accent"]
        except Exception:  # noqa: BLE001
            return theme.DEFAULT_ACCENT

    def _update_icons(self) -> None:
        if getattr(self, "refresh_btn", None) is not None:
            self.refresh_btn.setIcon(icons.icon("refresh", self._accent_hex(), 14))

    def set_theme(self, theme_id: str, animated: bool, accent: str) -> None:
        self._theme_id = theme_id
        self._animated = bool(animated)
        self._accent = accent or ""
        self._update_icons()

    # ------------------------------------------------------------- сервисы ---
    def refresh_if_needed(self) -> None:
        self.refresh_guard_history()
        if not self._refreshed_once:
            self.refresh_services()

    def refresh_guard_history(self) -> None:
        """Обновить блок «Журнал Стража и аптайм» из guard_history.json."""
        if not hasattr(self, "guard_summary_label"):
            return
        events = guard_history.get_events()
        table = guard_history.get_stability_table()
        profiles = config.find_profiles()
        labels = bat_parser.strategy_labels(profiles)
        best = guard_history.best_profile()
        if best:
            best_row = next((r for r in table if r["profile"] == best), None)
            best_label = labels.get(best, bat_parser.strategy_label(best, profiles))
            if best_row:
                self.guard_summary_label.setText(
                    f"★ Лидер стабильности: {best_label} · успешных проверок: "
                    f"{best_row['successful_checks']} · аптайм: "
                    f"{guard_history.format_uptime(best_row['uptime_seconds'])} · сбоев: {best_row['failures']}"
                )
            else:
                self.guard_summary_label.setText(f"★ Лидер стабильности: {best_label}")
        else:
            self.guard_summary_label.setText("★ Лидер стабильности: данных пока нет")
        lines = []
        for entry in reversed(events[-50:]):
            lines.append(guard_history.format_event(entry))
        self.guard_history_view.setPlainText("\n".join(lines) if lines else "Пока нет событий Стража.")
        self.guard_history_view.verticalScrollBar().setValue(0)

    def _clear_guard_history(self) -> None:
        guard_history.clear_events()
        logger_mod.log_event("Журнал Стража очищен", "info")
        self.refresh_guard_history()

    def refresh_services(self) -> None:
        if self._busy:
            return
        self._busy = True
        self._refreshed_once = True
        self.refresh_btn.setEnabled(False)
        for value_label, status_label in self.service_cards.values():
            value_label.setText("…")
            status_label.setText("• Проверка…")
            status_label.setStyleSheet(f"color: {LEVEL_COLORS['info']};")

        worker = Worker(lambda progress: probe_all(progress), self)
        worker.succeeded.connect(self._on_probe_done)
        worker.failed.connect(self._on_probe_failed)
        self._track(worker)
        worker.start()

    def _on_probe_done(self, results) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        parts = []
        for item in results:
            name = item["name"]
            ms = item["ms"]
            labels = self.service_cards.get(name)
            if not labels:
                continue
            value_label, status_label = labels
            if ms is not None:
                value_label.setText(f"{ms} мс")
                status_label.setText("• Есть отклик")
                status_label.setStyleSheet(f"color: {LEVEL_COLORS['ok']};")
                parts.append(f"{name} {ms} мс")
            else:
                value_label.setText("—")
                status_label.setText("• Нет отклика")
                status_label.setStyleSheet(f"color: {LEVEL_COLORS['error']};")
                parts.append(f"{name} —")
        logger_mod.log_event("Проверка доступности: " + ", ".join(parts), "diag")

    def _on_probe_failed(self, message: str) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        for value_label, status_label in self.service_cards.values():
            value_label.setText("—")
            status_label.setText("• Нет отклика")
            status_label.setStyleSheet(f"color: {LEVEL_COLORS['error']};")
        logger_mod.log_event(f"Проверка доступности не удалась: {message}", "error")

    # -------------------------------------------------------- умный hosts ---
    def _sync_hosts_control(self) -> None:
        try:
            enabled = hosts_manager.is_enabled()
        except Exception:  # noqa: BLE001
            enabled = False
        self.hosts_seg.set_value("on" if enabled else "off", emit=False)

    def _on_hosts_changed(self, value: str) -> None:
        if self._busy:
            self._sync_hosts_control()
            return
        enable = value == "on"
        self._run(
            "Применение hosts…",
            lambda _p: hosts_manager.enable() if enable else hosts_manager.disable(),
            lambda _r: self._after_hosts(enable),
            on_fail=lambda _m: self._sync_hosts_control(),
        )

    def _after_hosts(self, enable: bool) -> None:
        self._sync_hosts_control()
        if enable:
            logger_mod.log_event(
                "Умный hosts включён: добавлены записи yt3.ggpht.com, i.ytimg.com (бэкап hosts.bak)", "ok"
            )
        else:
            logger_mod.log_event(f"Умный hosts выключен: блок {config.APP_NAME} удалён из hosts", "info")

    # ----------------------------------------------------------- авто-доктор ---
    def _on_doctor(self) -> None:
        if self._busy:
            return
        self._run(
            "Авто-Доктор сети…",
            lambda _p: run_network_doctor(logger_mod.log_event),
            lambda _r: logger_mod.log_event("Авто-Доктор сети завершён", "diag"),
        )

    # ---------------------------------------------------------------- лог ---
    def _on_log_entry(self, entry: dict) -> None:
        self._append_entry(entry)

    def _append_entry(self, entry: dict) -> None:
        level = entry.get("level", "info")
        color = self._level_color(level)
        when = html.escape(entry.get("time", ""))
        message = html.escape(entry.get("message", ""))
        line = (
            f'<span style="color:#6B7280;">[{when}]</span> '
            f'<span style="color:{color};">•</span> '
            f'<span style="color:{color};">{message}</span>'
        )
        self.log_view.appendHtml(line)

    def _level_color(self, level: str) -> str:
        if level == "service":
            try:
                return visuals.theme_colors(self._theme_id, self._accent)["accent"]
            except Exception:  # noqa: BLE001
                return LEVEL_COLORS["service"]
        return LEVEL_COLORS.get(level, LEVEL_COLORS["info"])

    def _copy_diagnostics(self) -> None:
        try:
            state = services.query_state()
            profile = services.read_active_profile() or "—"
        except Exception:  # noqa: BLE001
            state = "UNKNOWN"
            profile = "—"
        text = (
            f"{config.APP_NAME} — диагностика\n"
            f"Служба zapret: {state}\n"
            f"Активный профиль: {profile}\n"
            f"Тема: {self._theme_id}\n\n"
            + logger_mod.logger.text()
        )
        QApplication.clipboard().setText(text)
        logger_mod.log_event("Диагностика скопирована в буфер обмена", "info")

    # ------------------------------------------------------------ утилиты ---
    def _run(self, message: str, fn, on_success, on_fail=None) -> None:
        self._busy = True
        self.doctor_btn.setEnabled(False)
        self.refresh_btn.setEnabled(False)
        self.copy_btn.setEnabled(False)
        worker = Worker(fn, self)
        worker.succeeded.connect(lambda result: self._on_worker_success(result, on_success))
        worker.failed.connect(lambda msg: self._on_worker_failed(msg, on_fail))
        self._track(worker)
        worker.start()

    def _on_worker_success(self, result, on_success) -> None:
        self._busy = False
        self.doctor_btn.setEnabled(True)
        self.refresh_btn.setEnabled(True)
        self.copy_btn.setEnabled(True)
        on_success(result)

    def _on_worker_failed(self, message: str, on_fail) -> None:
        self._busy = False
        self.doctor_btn.setEnabled(True)
        self.refresh_btn.setEnabled(True)
        self.copy_btn.setEnabled(True)
        logger_mod.log_event(f"Ошибка: {message}", "error")
        if on_fail:
            on_fail(message)

    def _track(self, worker: Worker) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda w=worker: self._workers.remove(w) if w in self._workers else None)

    # ------------------------------------------------------------ события ---
    def showEvent(self, event):
        super().showEvent(event)
        self._sync_hosts_control()
        self.refresh_guard_history()
        self.refresh_if_needed()
