# -*- coding: utf-8 -*-
"""Автозапуск Zapret Control с Windows через Планировщик заданий (schtasks).

Задача выполняется при входе пользователя в систему с /RL HIGHEST:
приложение стартует от имени администратора без запроса UAC.
"""

import os
import subprocess
import sys

import config

TASK_NAME = "ZapretControlAutostart"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def _startupinfo():
    """Скрывать консольные окна дочерних процессов (schtasks.exe)."""
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 0
    return info


class AutostartError(RuntimeError):
    pass


def _run(args, timeout: int = 30) -> subprocess.CompletedProcess:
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
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AutostartError(f"Не удалось выполнить schtasks: {exc}") from exc


def _out(res: subprocess.CompletedProcess) -> str:
    return " ".join(((res.stdout or "") + " " + (res.stderr or "")).split())


def task_command(minimized: bool = True) -> str:
    """Команда запуска для задачи планировщика (pythonw без консоли).

    Всегда передаёт --autostart (умный старт с Автонастройкой) и дополнительно
    --minimized, если включено сворачивание окна в системный трей.
    """
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        candidate = exe[: -len("python.exe")] + "pythonw.exe"
        if os.path.isfile(candidate):
            exe = candidate
    script = os.path.join(config.APP_DIR, "ZapretControl.pyw")
    cmd = f'"{exe}" "{script}" --autostart'
    if minimized:
        cmd += " --minimized"
    return cmd


def is_enabled() -> bool:
    return _run(["schtasks.exe", "/Query", "/TN", TASK_NAME]).returncode == 0


def enable(minimized: bool = True) -> None:
    """Создать/пересоздать задачу входа в систему с наивысшими правами."""
    cmd = task_command(minimized)
    res = _run(
        [
            "schtasks.exe",
            "/Create",
            "/TN",
            TASK_NAME,
            "/TR",
            cmd,
            "/SC",
            "ONLOGON",
            "/RL",
            "HIGHEST",
            "/F",
        ],
        timeout=45,
    )
    if res.returncode != 0:
        raise AutostartError(f"schtasks /Create: {_out(res)}")


def disable() -> None:
    res = _run(["schtasks.exe", "/Delete", "/TN", TASK_NAME, "/F"], timeout=45)
    if res.returncode != 0 and is_enabled():
        raise AutostartError(f"schtasks /Delete: {_out(res)}")
