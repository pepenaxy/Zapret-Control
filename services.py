# -*- coding: utf-8 -*-
"""Управление системной службой Windows zapret и процессом winws2.exe."""

import os
import re
import subprocess
import time
import winreg

try:
    import psutil
except ImportError:  # psutil необязателен — есть скрытый фоллбэк через taskkill
    psutil = None

import bat_parser
import config

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
WINWS_IMAGES = ("winws2.exe", "winws.exe")
# Метка состояния локализована («STATE» / «Состояние»), само значение — всегда латиницей.
_STATE_RE = re.compile(
    r":\s*\d+\s+(RUNNING|STOPPED|START_PENDING|STOP_PENDING|PAUSED|PAUSE_PENDING|CONTINUE_PENDING)\b"
)


class ServiceError(RuntimeError):
    """Ошибка управления службой."""


def _startupinfo():
    """Скрывать консольные окна дочерних процессов (sc.exe, powershell и т.п.)."""
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 0
    return info


def _run(args, timeout: int = 60) -> subprocess.CompletedProcess:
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
    except subprocess.TimeoutExpired as exc:
        raise ServiceError(f"Таймаут команды: {' '.join(args)}") from exc


def _out(res: subprocess.CompletedProcess) -> str:
    text = (res.stdout or "") + "\n" + (res.stderr or "")
    return " ".join(text.split())


# --------------------------------------------------------------------------- #
#  Состояние службы
# --------------------------------------------------------------------------- #

def service_exists(name: str = config.SERVICE_NAME) -> bool:
    return _run(["sc.exe", "query", name], timeout=15).returncode == 0


def query_state(name: str = config.SERVICE_NAME) -> str:
    """RUNNING / STOPPED / STOP_PENDING / START_PENDING / NOT_INSTALLED / UNKNOWN."""
    res = _run(["sc.exe", "query", name], timeout=15)
    if res.returncode != 0:
        return "NOT_INSTALLED"
    match = _STATE_RE.search(res.stdout or "")
    if not match:
        return "UNKNOWN"
    return match.group(1).upper()


def is_running(name: str = config.SERVICE_NAME) -> bool:
    return query_state(name) == "RUNNING"


def wait_for_state(states, timeout: float = 12.0, name: str = config.SERVICE_NAME) -> str:
    """Ждать, пока служба перейдёт в одно из состояний (или исчезнет)."""
    deadline = time.monotonic() + timeout
    state = query_state(name)
    while time.monotonic() < deadline:
        if state in states:
            return state
        time.sleep(0.4)
        state = query_state(name)
    return state


def _stop_service_wait(name: str = config.SERVICE_NAME) -> None:
    if query_state(name) == "NOT_INSTALLED":
        return
    _run(["sc.exe", "stop", name], timeout=30)
    state = wait_for_state({"STOPPED", "NOT_INSTALLED"}, timeout=12.0, name=name)
    if state in ("STOP_PENDING", "STOPPED"):
        time.sleep(0.6)


def _delete_service(name: str = config.SERVICE_NAME) -> None:
    if not service_exists(name):
        return
    res = _run(["sc.exe", "delete", name], timeout=30)
    if res.returncode != 0:
        # Повторная попытка после короткой паузы (служба могла быть ещё в STOP_PENDING).
        time.sleep(1.0)
        res = _run(["sc.exe", "delete", name], timeout=30)
    if res.returncode != 0 and service_exists(name):
        raise ServiceError(f"Не удалось удалить службу {name}: {_out(res)}")


def _winws_processes() -> list:
    """Список процессов winws.exe / winws2.exe через psutil (без дочерних консолей)."""
    if psutil is None:
        return []
    found = []
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            name = (proc.info.get("name") or "").lower()
            if name in WINWS_IMAGES:
                found.append(proc)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return found


def winws_running() -> bool:
    """Запущен ли сейчас winws.exe / winws2.exe."""
    if psutil is not None:
        return bool(_winws_processes())
    return False


def kill_winws() -> None:
    """Завершить процессы winws.exe / winws2.exe без появления консольных окон."""
    if psutil is not None:
        procs = _winws_processes()
        for proc in procs:
            try:
                proc.kill()
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass
        if procs:
            try:
                psutil.wait_procs(procs, timeout=3)
            except Exception:  # noqa: BLE001 — не мешаем остановке службы
                pass
        if not _winws_processes():
            return
    # Фоллбэк, если psutil недоступен или процесс не удалось завершить через него.
    for image in WINWS_IMAGES:
        _run(["taskkill.exe", "/F", "/IM", image], timeout=20)


def stop_service_only() -> None:
    """Остановить службу, не удаляя её."""
    _stop_service_wait()
    kill_winws()


# --------------------------------------------------------------------------- #
#  Реестр: активный профиль
# --------------------------------------------------------------------------- #

def write_active_profile(profile_name: str) -> None:
    """Записать имя профиля (без расширения .bat) в ключ службы."""
    base = os.path.splitext(profile_name)[0]
    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_LOCAL_MACHINE,
            config.SERVICE_REG_KEY,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(key, config.SERVICE_REG_VALUE, 0, winreg.REG_SZ, base)
    except OSError:
        pass


def read_active_profile() -> str:
    """Имя профиля, из которого установлена служба (с расширением .bat), или ''."""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, config.SERVICE_REG_KEY) as key:
            value, _ = winreg.QueryValueEx(key, config.SERVICE_REG_VALUE)
        if isinstance(value, str) and value.strip():
            name = value.strip()
            return name if name.lower().endswith(".bat") else name + ".bat"
    except OSError:
        pass
    return ""


# --------------------------------------------------------------------------- #
#  Установка / запуск / удаление
# --------------------------------------------------------------------------- #

def install_and_start(bat_path: str, wait_running: bool = True) -> None:
    """Переустановить службу с профилем из bat_path и запустить её."""
    if not os.path.isfile(bat_path):
        raise ServiceError(f"Профиль не найден: {bat_path}")
    if not os.path.isfile(config.WINWS_EXE):
        raise ServiceError(f"Не найден исполняемый файл: {config.WINWS_EXE}")

    bin_path = bat_parser.build_service_bin_path(bat_path)
    profile_name = os.path.basename(bat_path)

    _stop_service_wait()
    _delete_service()
    kill_winws()

    res = _run(
        [
            "sc.exe",
            "create",
            config.SERVICE_NAME,
            "binPath=",
            bin_path,
            "DisplayName=",
            config.SERVICE_DISPLAY_NAME,
            "start=",
            "auto",
        ],
        timeout=30,
    )
    if res.returncode != 0:
        raise ServiceError(f"Не удалось создать службу: {_out(res)}")

    _run(["sc.exe", "description", config.SERVICE_NAME, config.SERVICE_DESCRIPTION], timeout=20)
    write_active_profile(profile_name)

    res = _run(["sc.exe", "start", config.SERVICE_NAME], timeout=45)
    if res.returncode != 0:
        raise ServiceError(f"Не удалось запустить службу: {_out(res)}")

    if wait_running:
        state = wait_for_state({"RUNNING"}, timeout=10.0)
        if state != "RUNNING":
            raise ServiceError(f"Служба не перешла в состояние RUNNING (текущее: {state})")


def stop_and_delete() -> None:
    """Остановить службу, удалить её и завершить winws2.exe."""
    _stop_service_wait()
    _delete_service()
    kill_winws()


def restart_service() -> None:
    """Перезапустить службу, если она установлена."""
    if not service_exists():
        return
    _run(["sc.exe", "stop", config.SERVICE_NAME], timeout=30)
    wait_for_state({"STOPPED"}, timeout=12.0)
    kill_winws()
    res = _run(["sc.exe", "start", config.SERVICE_NAME], timeout=45)
    if res.returncode != 0:
        raise ServiceError(f"Не удалось запустить службу: {_out(res)}")
    state = wait_for_state({"RUNNING"}, timeout=10.0)
    if state != "RUNNING":
        raise ServiceError(f"Служба не перешла в состояние RUNNING (текущее: {state})")


def start_service() -> None:
    if service_exists() and query_state() != "RUNNING":
        res = _run(["sc.exe", "start", config.SERVICE_NAME], timeout=45)
        if res.returncode != 0:
            raise ServiceError(f"Не удалось запустить службу: {_out(res)}")
