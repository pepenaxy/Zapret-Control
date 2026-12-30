# -*- coding: utf-8 -*-
"""Оптимизация сети Windows одним кликом.

  * DNS 1.1.1.1 / 1.0.0.1 на адаптер Ethernet;
  * метрика интерфейса Ethernet = 10, Radmin VPN = 500;
  * QuicAllowed = 0 в политиках Google Chrome и Microsoft Edge (HKLM и HKCU);
  * ipconfig /flushdns.
"""

import subprocess
import winreg

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def _startupinfo():
    """Скрывать консольные окна дочерних процессов (netsh, ipconfig, powershell)."""
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 0
    return info

QUIC_POLICY_KEYS = (
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Policies\Google\Chrome"),
    (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Policies\Google\Chrome"),
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Policies\Microsoft\Edge"),
    (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Policies\Microsoft\Edge"),
)

_ADAPTER_PS = r"""
$ErrorActionPreference = 'SilentlyContinue'
$ads = @(Get-NetAdapter -Physical | Where-Object { $_.Status -eq 'Up' })
if (-not $ads) { $ads = @(Get-NetAdapter | Where-Object { $_.Status -eq 'Up' }) }
$eth = $ads | Where-Object { $_.Name -ieq 'Ethernet' } | Select-Object -First 1
if (-not $eth) { $eth = $ads | Where-Object { $_.Name -like '*ethernet*' } | Select-Object -First 1 }
if (-not $eth) { $eth = $ads | Select-Object -First 1 }
if ($eth) { Write-Output ('ETH=' + $eth.Name) }
$rad = Get-NetAdapter | Where-Object { $_.Name -like '*radmin*' -or $_.InterfaceDescription -like '*radmin*' } | Select-Object -First 1
if ($rad) { Write-Output ('RADMIN=' + $rad.Name) }
"""


class NetworkOptimizeError(RuntimeError):
    pass


def _run(args, timeout: int = 60):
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
        raise NetworkOptimizeError(f"Таймаут команды: {' '.join(args)}") from exc


def _text(res) -> str:
    return " ".join(((res.stdout or "") + " " + (res.stderr or "")).split())


def _find_adapters() -> tuple:
    """Вернуть (имя_ethernet, имя_radmin). Любое значение может быть None."""
    res = _run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-WindowStyle",
            "Hidden",
            "-Command",
            _ADAPTER_PS,
        ],
        timeout=60,
    )
    ethernet = None
    radmin = None
    for line in (res.stdout or "").splitlines():
        line = line.strip()
        if line.startswith("ETH="):
            ethernet = line[4:].strip() or None
        elif line.startswith("RADMIN="):
            radmin = line[7:].strip() or None
    return ethernet, radmin


def optimize_network(log=None) -> list:
    """Выполнить оптимизацию; вернуть список строк отчёта. Бросает NetworkOptimizeError."""
    messages = []

    def emit(msg: str) -> None:
        messages.append(msg)
        if log:
            log(msg)

    ethernet, radmin = _find_adapters()
    if not ethernet:
        raise NetworkOptimizeError("Не найден активный сетевой адаптер Ethernet.")
    emit(f"Адаптер Ethernet: {ethernet}")

    # 1. DNS
    res = _run(["netsh.exe", "interface", "ip", "set", "dns", f"name={ethernet}", "static", "1.1.1.1", "primary"])
    if res.returncode != 0:
        raise NetworkOptimizeError(f"Не удалось задать основной DNS: {_text(res)}")
    res = _run(["netsh.exe", "interface", "ip", "add", "dns", f"name={ethernet}", "1.0.0.1", "index=2"])
    if res.returncode != 0:
        raise NetworkOptimizeError(f"Не удалось задать дополнительный DNS: {_text(res)}")
    emit("DNS установлен: 1.1.1.1, 1.0.0.1")

    # 2. Метрика интерфейса Ethernet
    res = _run(["netsh.exe", "interface", "ipv4", "set", "interface", ethernet, "metric=10"])
    if res.returncode != 0:
        raise NetworkOptimizeError(f"Не удалось установить метрику Ethernet: {_text(res)}")
    emit(f"Метрика интерфейса {ethernet} = 10")

    # 3. Метрика Radmin VPN
    if radmin:
        res = _run(["netsh.exe", "interface", "ipv4", "set", "interface", radmin, "metric=500"])
        if res.returncode != 0:
            raise NetworkOptimizeError(f"Не удалось установить метрику Radmin VPN: {_text(res)}")
        emit(f"Метрика интерфейса {radmin} = 500")
    else:
        emit("Адаптер Radmin VPN не найден — метрика 500 пропущена")

    # 4. QuicAllowed = 0 в политиках Chrome и Edge
    errors = []
    for root, path in QUIC_POLICY_KEYS:
        try:
            with winreg.CreateKeyEx(root, path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "QuicAllowed", 0, winreg.REG_DWORD, 0)
        except OSError as exc:
            hive = "HKLM" if root == winreg.HKEY_LOCAL_MACHINE else "HKCU"
            errors.append(f"{hive}\\{path}: {exc}")
    if errors:
        raise NetworkOptimizeError("Не удалось записать QuicAllowed: " + "; ".join(errors))
    emit("QuicAllowed = 0 записан в политики Google Chrome и Microsoft Edge")

    # 5. Сброс кэша DNS
    res = _run(["ipconfig.exe", "/flushdns"], timeout=30)
    if res.returncode != 0:
        raise NetworkOptimizeError(f"Не удалось сбросить кэш DNS: {_text(res)}")
    emit("Кэш DNS сброшен (ipconfig /flushdns)")
    emit("Оптимизация сети выполнена.")
    return messages
