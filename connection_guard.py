# -*- coding: utf-8 -*-
"""Страж подключения: периодическая проверка доступа к контрольным сервисам.

Алгоритм:
  1. Проверить базовый интернет (лёгкое TCP-подключение к 1.1.1.1 / 8.8.8.8
     на порт 443 или 53). При полном обрыве сети автоподбор не запускается.
  2. Проверить YouTube и Discord тем же методом, что и блок «Доступность
     сервисов» (probe_service из diagnostics_page).
  3. Если оба сервиса недоступны — повторить проверку через 10 секунд.
  4. Если недоступность подтвердилась — вернуть статус blocked.
"""

import socket
import threading
import time

from diagnostics_page import SERVICES, probe_service

GUARD_SERVICE_NAMES = ("YouTube", "Discord")
GUARD_SERVICES = [
    (name, urls) for name, urls in SERVICES if name in GUARD_SERVICE_NAMES
]
if not GUARD_SERVICES:
    GUARD_SERVICES = [
        ("YouTube", ["https://www.youtube.com/generate_204", "https://i.ytimg.com/generate_204"]),
        ("Discord", ["https://discord.com"]),
    ]

BASE_INTERNET_TARGETS = (
    ("1.1.1.1", 443),
    ("8.8.8.8", 443),
    ("1.1.1.1", 53),
    ("8.8.8.8", 53),
)
BASE_INTERNET_TIMEOUT = 2.0
GUARD_PROBE_TIMEOUT = 4.0
GUARD_CONFIRM_DELAY = 10.0


def check_base_internet(timeout: float = BASE_INTERNET_TIMEOUT,
                        targets=None, connector=None):
    """Проверить базовую сеть лёгким TCP-подключением.

    Возвращает (available, endpoint). available=True, если удалось подключиться
    хотя бы к одной из целей.
    """
    connector = connector or socket.create_connection
    targets = BASE_INTERNET_TARGETS if targets is None else targets
    for host, port in targets:
        try:
            sock = connector((host, port), timeout=timeout)
        except OSError:
            continue
        try:
            sock.close()
        except OSError:
            pass
        return True, f"{host}:{port}"
    return False, ""


def probe_guard_services(progress=None, timeout: float = GUARD_PROBE_TIMEOUT):
    """Проверить контрольные сервисы YouTube и Discord.

    Возвращает словарь {имя: время отклика в мс или None}.
    """
    result = {}
    for name, urls in GUARD_SERVICES:
        if progress:
            progress(f"Страж: проверка {name}…")
        result[name] = probe_service(urls, timeout=timeout)
    return result


def _cancelled(cancel_event) -> bool:
    return bool(cancel_event is not None and cancel_event.is_set())


def _wait(confirm_delay: float, cancel_event) -> bool:
    """Подождать confirm_delay секунд; True, если ожидание прервано отменой."""
    if confirm_delay <= 0:
        return _cancelled(cancel_event)
    if cancel_event is not None:
        return bool(cancel_event.wait(confirm_delay))
    time.sleep(confirm_delay)
    return False


def run_guard_check(progress=None, confirm_delay: float = None, cancel_event=None) -> dict:
    """Выполнить полный цикл проверки Стража (синхронно, для фонового потока).

    Статусы результата:
      * ok         — хотя бы один контрольный сервис доступен;
      * no_internet — отсутствует базовый интернет;
      * blocked    — базовый интернет есть, но YouTube и Discord недоступны
                     дважды подряд (с повтором через confirm_delay);
      * cancelled  — проверка прервана (выход из приложения).
    """
    if confirm_delay is None:
        confirm_delay = GUARD_CONFIRM_DELAY

    def emit(message: str) -> None:
        if progress:
            progress(message)

    def result(status: str, base_internet: bool, services: dict,
               first: dict = None, confirmed: bool = False, endpoint: str = "") -> dict:
        return {
            "status": status,
            "base_internet": bool(base_internet),
            "endpoint": endpoint,
            "services": dict(services or {}),
            "first": dict(first if first is not None else (services or {})),
            "confirmed": bool(confirmed),
        }

    if _cancelled(cancel_event):
        return result("cancelled", False, {})

    emit("Страж: проверка базового интернета…")
    base_ok, endpoint = check_base_internet()
    if _cancelled(cancel_event):
        return result("cancelled", base_ok, {}, endpoint=endpoint)
    if not base_ok:
        return result("no_internet", False, {}, endpoint=endpoint)

    emit("Страж: проверка доступности YouTube и Discord…")
    first = probe_guard_services(progress=emit)
    if _cancelled(cancel_event):
        return result("cancelled", True, first, first=first, endpoint=endpoint)
    if any(ms is not None for ms in first.values()):
        return result("ok", True, first, first=first, endpoint=endpoint)

    emit("Страж: сервисы недоступны, повторная проверка через 10 с…")
    if _wait(confirm_delay, cancel_event):
        return result("cancelled", True, first, first=first, endpoint=endpoint)

    # Если за время ожидания пропал базовый интернет — автоподбор не нужен.
    base_ok, endpoint2 = check_base_internet()
    if _cancelled(cancel_event):
        return result("cancelled", base_ok, first, first=first, endpoint=endpoint2 or endpoint)
    if not base_ok:
        return result("no_internet", False, first, first=first, endpoint=endpoint2)

    emit("Страж: повторная проверка доступности сервисов…")
    second = probe_guard_services(progress=emit)
    if _cancelled(cancel_event):
        return result("cancelled", True, second, first=first, endpoint=endpoint2 or endpoint)
    if any(ms is not None for ms in second.values()):
        return result("ok", True, second, first=first, endpoint=endpoint2 or endpoint)

    return result("blocked", True, second, first=first, confirmed=True,
                  endpoint=endpoint2 or endpoint)
