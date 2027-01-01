# -*- coding: utf-8 -*-
"""Журнал Стража подключения и рейтинг стабильности стратегий.

Файл guard_history.json хранится рядом с config.json (config.BASE_DIR).
Формат:
  {
    "events": [{"time": "...", "kind": "...", "message": "...", ...}, ...],
    "stability": {
      "<имя general-профиля>": {
        "successful_checks": int,
        "uptime_seconds": float,
        "failures": int,
        "last_success": "...",
        "last_failure": "..."
      }
    }
  }
"""

import json
import os
import threading
import time
from datetime import datetime

import config

EVENTS_LIMIT = 50
_LOCK = threading.RLock()


def _now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def history_path() -> str:
    path = getattr(config, "GUARD_HISTORY_FILE", "")
    if not path:
        path = os.path.join(config.BASE_DIR, "guard_history.json")
    return path


def _empty_data() -> dict:
    return {"events": [], "stability": {}}


def _normalize_data(data) -> dict:
    if not isinstance(data, dict):
        return _empty_data()
    events = data.get("events")
    if not isinstance(events, list):
        events = []
    clean_events = [entry for entry in events if isinstance(entry, dict)]
    stability = data.get("stability")
    if not isinstance(stability, dict):
        stability = {}
    clean_stability = {}
    for profile, entry in stability.items():
        if not isinstance(profile, str) or not isinstance(entry, dict):
            continue
        clean_stability[profile] = {
            "successful_checks": int(entry.get("successful_checks", 0) or 0),
            "uptime_seconds": float(entry.get("uptime_seconds", 0.0) or 0.0),
            "failures": int(entry.get("failures", 0) or 0),
            "last_success": str(entry.get("last_success", "") or ""),
            "last_failure": str(entry.get("last_failure", "") or ""),
        }
    return {"events": clean_events[-EVENTS_LIMIT:], "stability": clean_stability}


def load_history() -> dict:
    """Прочитать историю; при ошибке/повреждении вернуть пустую структуру."""
    path = history_path()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError, TypeError):
        return _empty_data()
    return _normalize_data(raw)


def save_history(data: dict) -> bool:
    """Атомарно сохранить историю. Возвращает True при успехе."""
    path = history_path()
    try:
        directory = os.path.dirname(os.path.abspath(path))
        if directory:
            os.makedirs(directory, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(_normalize_data(data), fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def add_event(kind: str, message: str, **details) -> dict:
    """Добавить событие журнала (хранятся последние 50 записей)."""
    entry = {"time": _now_text(), "kind": str(kind or "event"), "message": str(message or "")}
    for key, value in details.items():
        if value is not None:
            entry[str(key)] = value
    with _LOCK:
        data = load_history()
        data["events"].append(entry)
        data["events"] = data["events"][-EVENTS_LIMIT:]
        save_history(data)
    return entry


def get_events() -> list:
    """События в хронологическом порядке (от старых к новым)."""
    with _LOCK:
        return list(load_history()["events"])


def clear_events() -> bool:
    """Очистить только журнал событий; статистика стабильности сохраняется."""
    with _LOCK:
        data = load_history()
        data["events"] = []
        return save_history(data)


def _stability_entry(data: dict, profile: str) -> dict:
    stability = data.setdefault("stability", {})
    entry = stability.get(profile)
    if not isinstance(entry, dict):
        entry = {
            "successful_checks": 0,
            "uptime_seconds": 0.0,
            "failures": 0,
            "last_success": "",
            "last_failure": "",
        }
        stability[profile] = entry
    entry.setdefault("successful_checks", 0)
    entry.setdefault("uptime_seconds", 0.0)
    entry.setdefault("failures", 0)
    entry.setdefault("last_success", "")
    entry.setdefault("last_failure", "")
    return entry


def record_guard_ok(profile: str) -> None:
    """Успешная проверка Стража для стратегии."""
    if not profile:
        return
    with _LOCK:
        data = load_history()
        entry = _stability_entry(data, profile)
        entry["successful_checks"] = int(entry.get("successful_checks", 0)) + 1
        entry["last_success"] = _now_text()
        save_history(data)


def record_failure(profile: str, reason: str = "") -> None:
    """Зафиксировать сбой/недоступность сервисов под стратегией."""
    if not profile:
        return
    with _LOCK:
        data = load_history()
        entry = _stability_entry(data, profile)
        entry["failures"] = int(entry.get("failures", 0)) + 1
        entry["last_failure"] = _now_text()
        if reason:
            entry["last_failure_reason"] = str(reason)
        save_history(data)


def add_uptime(profile: str, seconds: float) -> None:
    """Добавить часы/секунды аптайма стратегии."""
    if not profile:
        return
    try:
        seconds = float(seconds)
    except (TypeError, ValueError):
        return
    if seconds <= 0:
        return
    with _LOCK:
        data = load_history()
        entry = _stability_entry(data, profile)
        entry["uptime_seconds"] = float(entry.get("uptime_seconds", 0.0)) + seconds
        save_history(data)


def get_stability(profile: str) -> dict:
    data = load_history()
    entry = dict(data.get("stability", {}).get(profile, {}))
    return {
        "successful_checks": int(entry.get("successful_checks", 0) or 0),
        "uptime_seconds": float(entry.get("uptime_seconds", 0.0) or 0.0),
        "failures": int(entry.get("failures", 0) or 0),
        "last_success": str(entry.get("last_success", "") or ""),
        "last_failure": str(entry.get("last_failure", "") or ""),
    }


def stability_score(entry: dict) -> float:
    try:
        checks = int(entry.get("successful_checks", 0) or 0)
        uptime_hours = float(entry.get("uptime_seconds", 0.0) or 0.0) / 3600.0
    except (TypeError, ValueError):
        return 0.0
    return float(checks) + uptime_hours


def get_stability_table() -> list:
    """Список стратегий с рейтингом (лучшие первыми)."""
    data = load_history()
    rows = []
    for profile, entry in data.get("stability", {}).items():
        checks = int(entry.get("successful_checks", 0) or 0)
        uptime = float(entry.get("uptime_seconds", 0.0) or 0.0)
        failures = int(entry.get("failures", 0) or 0)
        score = float(checks) + uptime / 3600.0
        rows.append({
            "profile": profile,
            "successful_checks": checks,
            "uptime_seconds": uptime,
            "uptime_hours": uptime / 3600.0,
            "failures": failures,
            "score": score,
            "last_success": entry.get("last_success", ""),
            "last_failure": entry.get("last_failure", ""),
        })
    rows.sort(key=lambda row: (-row["score"], row["failures"], row["profile"].lower()))
    return rows


def best_profile() -> str:
    """Самый стабильный профиль (по успешным проверкам + часам аптайма)."""
    rows = get_stability_table()
    if not rows:
        return ""
    best = rows[0]
    if best["score"] <= 0:
        return ""
    return best["profile"]


def format_uptime(seconds: float) -> str:
    try:
        seconds = float(seconds)
    except (TypeError, ValueError):
        return "0 ч"
    if seconds < 60:
        return f"{int(seconds)} с"
    hours = seconds / 3600.0
    if hours < 1.0:
        return f"{int(seconds // 60)} мин"
    return f"{hours:.1f} ч"


def format_event(entry: dict) -> str:
    when = str(entry.get("time", ""))
    text = str(entry.get("message", ""))
    return f"[{when}] {text}" if when else text
