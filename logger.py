# -*- coding: utf-8 -*-
"""Глобальный журнал событий Zapret Control.

Любое действие приложения пишется через log_event(); окно «Диагностика и Логи»
подписывается на сигнал entry_added и показывает записи в реальном времени.
Записи также дублируются в файл config.LOG_FILE (рядом с приложением/.exe).
"""

from datetime import datetime

from PySide6.QtCore import QObject, Signal

import config

LEVELS = ("info", "ok", "warn", "error", "service", "diag")


class EventLogger(QObject):
    entry_added = Signal(dict)  # {"time": "15:06:02", "level": "info", "message": "..."}

    def __init__(self):
        super().__init__()
        self._entries = []
        self._max_entries = 2000

    def log(self, message: str, level: str = "info") -> None:
        if level not in LEVELS:
            level = "info"
        now = datetime.now()
        entry = {
            "time": now.strftime("%H:%M:%S"),
            "level": level,
            "message": str(message),
        }
        self._entries.append(entry)
        if len(self._entries) > self._max_entries:
            del self._entries[: self._max_entries // 2]
        self._write_file(now, level, entry["message"])
        self.entry_added.emit(entry)

    def _write_file(self, now: datetime, level: str, message: str) -> None:
        try:
            with open(config.LOG_FILE, "a", encoding="utf-8") as fh:
                fh.write(f"[{now.strftime('%Y-%m-%d %H:%M:%S')}] [{level}] {message}\n")
        except OSError:
            pass

    def entries(self) -> list:
        return list(self._entries)

    def text(self) -> str:
        return "\n".join(f"[{e['time']}] • {e['message']}" for e in self._entries)

    def clear(self) -> None:
        self._entries.clear()


logger = EventLogger()


def log_event(message: str, level: str = "info") -> None:
    logger.log(message, level)
