# -*- coding: utf-8 -*-
"""Модуль автообновления Zapret Control.

Два канала:
  * движок zapret (config.REPO_API_URL) — архив bin/lists/lua/bat распаковывается
    в config.ROOT_DIR (рядом с .exe или в C:\\Tools\\fix при запуске из исходников);
  * оболочка ZapretControl.exe (config.APP_REPO_API_URL) — новый .exe скачивается
    во временный файл, затем .bat горячей подмены после выхода процесса заменяет
    файл и перезапускает программу.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

import requests

import config
import services

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200


def _startupinfo():
    """Скрывать консольные окна дочерних процессов (cmd, powershell)."""
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 0
    return info


class UpdateError(RuntimeError):
    pass


class UpdateInfo:
    """Релиз движка zapret."""

    def __init__(self, version, download_url, release_name="", notes="", html_url=""):
        self.version = version
        self.download_url = download_url
        self.release_name = release_name
        self.notes = notes
        self.html_url = html_url


class ShellUpdateInfo:
    """Релиз оболочки ZapretControl.exe."""

    def __init__(self, version, download_url, exe_name="ZapretControl.exe",
                 release_name="", notes="", html_url=""):
        self.version = version
        self.download_url = download_url
        self.exe_name = exe_name
        self.release_name = release_name
        self.notes = notes
        self.html_url = html_url


# --------------------------------------------------------------------------- #
#  Версии и запросы к GitHub API
# --------------------------------------------------------------------------- #

def _version_tuple(value: str) -> tuple:
    cleaned = (value or "").strip().lstrip("vV")
    numbers = [int(part) for part in re.findall(r"\d+", cleaned)[:4]]
    while len(numbers) < 3:
        numbers.append(0)
    return tuple(numbers)


def is_newer(latest: str, current: str) -> bool:
    return _version_tuple(latest) > _version_tuple(current)


def _fetch_latest(url: str, timeout: int = 12) -> dict:
    try:
        response = requests.get(
            url,
            timeout=timeout,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "ZapretControl",
            },
        )
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise UpdateError(f"Не удалось проверить обновления: {exc}") from exc
    if not isinstance(data, dict):
        raise UpdateError("Некорректный ответ API релизов.")
    return data


def _release_tag(data: dict) -> str:
    return (data.get("tag_name") or data.get("name") or "").strip()


def _engine_zip_url(data: dict) -> str:
    for asset in data.get("assets") or []:
        name = (asset.get("name") or "").lower()
        if name.endswith(".zip") and asset.get("browser_download_url"):
            return asset["browser_download_url"]
    return data.get("zipball_url") or ""


def _build_engine_info(data: dict, force: bool = False):
    tag = _release_tag(data)
    if not tag:
        return None
    version = tag.lstrip("vV")
    if not force and not is_newer(version, config.read_local_version()):
        return None
    download_url = _engine_zip_url(data)
    if not download_url:
        raise UpdateError("В релизе движка не найден архив для скачивания.")
    return UpdateInfo(
        version=version,
        download_url=download_url,
        release_name=data.get("name") or tag,
        notes=data.get("body") or "",
        html_url=data.get("html_url") or "",
    )


def check_for_update(timeout: int = 12):
    """Обновление движка zapret (только если новее локальной версии)."""
    url = (config.REPO_API_URL or "").strip()
    if not url:
        return None
    return _build_engine_info(_fetch_latest(url, timeout), force=False)


def check_engine_release(timeout: int = 12) -> UpdateInfo:
    """Последний релиз движка для первичной установки (без сравнения версий)."""
    url = (config.REPO_API_URL or "").strip()
    if not url:
        raise UpdateError("Не задан REPO_API_URL для загрузки движка.")
    info = _build_engine_info(_fetch_latest(url, timeout), force=True)
    if info is None:
        raise UpdateError("Не удалось определить версию релиза движка.")
    return info


def check_shell_update(timeout: int = 12):
    """Обновление оболочки ZapretControl.exe из APP_REPO_API_URL."""
    url = (config.APP_REPO_API_URL or "").strip()
    if not url:
        return None
    data = _fetch_latest(url, timeout)
    tag = _release_tag(data)
    if not tag:
        return None
    version = tag.lstrip("vV")
    if not is_newer(version, config.SHELL_VERSION):
        return None
    download_url = ""
    exe_name = "ZapretControl.exe"
    for asset in data.get("assets") or []:
        name = asset.get("name") or ""
        if name.lower().endswith(".exe") and asset.get("browser_download_url"):
            download_url = asset["browser_download_url"]
            exe_name = name
            break
    if not download_url:
        raise UpdateError("В релизе оболочки не найден .exe файл.")
    return ShellUpdateInfo(
        version=version,
        download_url=download_url,
        exe_name=exe_name,
        release_name=data.get("name") or tag,
        notes=data.get("body") or "",
        html_url=data.get("html_url") or "",
    )


# --------------------------------------------------------------------------- #
#  Движок zapret
# --------------------------------------------------------------------------- #

def _download(url: str, dest: str, progress=None) -> None:
    headers = {"User-Agent": "ZapretControl", "Accept": "application/octet-stream"}
    try:
        with requests.get(url, stream=True, timeout=60, headers=headers) as response:
            response.raise_for_status()
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            with open(dest, "wb") as fh:
                for chunk in response.iter_content(chunk_size=1024 * 128):
                    if not chunk:
                        continue
                    fh.write(chunk)
                    done += len(chunk)
                    if progress and total:
                        progress(min(99, int(done * 100 / total)))
    except requests.RequestException as exc:
        raise UpdateError(f"Не удалось скачать обновление: {exc}") from exc


def _find_prefix(names: list) -> str:
    """Префикс корневой папки внутри архива (если есть)."""
    normalized = [n.replace("\\", "/") for n in names]
    for name in normalized:
        low = name.lower()
        if low.endswith("/service.bat") or low == "service.bat":
            return name[: len(name) - len("service.bat")]
    roots = {name.split("/", 1)[0] for name in normalized if "/" in name}
    if len(roots) == 1 and all("/" in name for name in normalized if name):
        root = roots.pop()
        if any(n.lower().endswith("/bin/winws2.exe") for n in normalized):
            return root + "/"
    return ""


def apply_update(info: UpdateInfo, progress=None) -> int:
    """Скачать архив движка, остановить службу, обновить файлы в ROOT_DIR и запустить службу.

    Файлы list-general-user.txt и ipset-exclude-user.txt никогда не перезаписываются.
    Возвращает количество обновлённых файлов.
    """
    def emit(message: str) -> None:
        if progress:
            progress(message)

    temp_dir = tempfile.mkdtemp(prefix="sc_update_")
    archive = os.path.join(temp_dir, "update.zip")
    try:
        emit("Скачивание обновления…")
        _download(info.download_url, archive, lambda pct: emit(f"Скачивание обновления… {pct}%"))

        try:
            zf = zipfile.ZipFile(archive)
        except zipfile.BadZipFile as exc:
            raise UpdateError("Скачанный архив повреждён.") from exc

        with zf:
            names = zf.namelist()
            prefix = _find_prefix(names)
            candidates = []
            for name in names:
                norm = name.replace("\\", "/")
                if not norm.startswith(prefix):
                    continue
                rel = norm[len(prefix):].lstrip("/")
                if not rel or rel.endswith("/"):
                    continue
                if ".." in rel.split("/"):
                    continue
                if os.path.basename(rel).lower() in [p.lower() for p in config.PROTECTED_FILES]:
                    continue
                candidates.append((name, rel))

            if not candidates:
                raise UpdateError("В архиве не найдены файлы для обновления.")

            had_service = services.service_exists()
            emit("Остановка службы…")
            try:
                services.stop_service_only()
            except services.ServiceError:
                pass

            updated = 0
            os.makedirs(config.ROOT_DIR, exist_ok=True)
            root_real = os.path.realpath(config.ROOT_DIR)
            emit("Обновление файлов…")
            for archive_name, rel in candidates:
                dest = os.path.normpath(os.path.join(config.ROOT_DIR, rel.replace("/", os.sep)))
                if not os.path.realpath(dest).startswith(root_real):
                    continue
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                try:
                    with zf.open(archive_name) as src, open(dest, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    updated += 1
                except OSError as exc:
                    services.kill_winws()
                    try:
                        with zf.open(archive_name) as src, open(dest, "wb") as dst:
                            shutil.copyfileobj(src, dst)
                        updated += 1
                    except OSError:
                        raise UpdateError(f"Не удалось обновить файл {rel}: {exc}") from exc

            if had_service:
                emit("Запуск службы…")
                try:
                    services.start_service()
                except services.ServiceError as exc:
                    raise UpdateError(f"Файлы обновлены, но служба не запустилась: {exc}") from exc

        emit(f"Обновление установлено: {info.version} (файлов: {updated}).")
        return updated
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def install_engine(progress=None) -> UpdateInfo:
    """Первичная установка/докачка движка zapret рядом с приложением/.exe."""
    info = check_engine_release()
    apply_update(info, progress)
    return info


# --------------------------------------------------------------------------- #
#  Оболочка ZapretControl.exe (горячая подмена через .bat)
# --------------------------------------------------------------------------- #

def shell_target_path() -> str:
    """Путь к заменяемому .exe: сам запущенный файл в frozen-режиме, иначе рядом с приложением."""
    if getattr(sys, "frozen", False):
        return sys.executable
    return os.path.join(config.BASE_DIR, "ZapretControl.exe")


def build_swap_bat(new_path: str, target_path: str, pid: int, restart: bool = True) -> str:
    """Текст .bat: ждёт выхода процесса pid, заменяет файл и перезапускает программу.

    Ожидание процесса идёт через скрытый PowerShell (Wait-Process), без tasklist|find.
    """
    lines = [
        "@echo off",
        "chcp 65001 >nul",
        f'powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command "Wait-Process -Id {pid} -ErrorAction SilentlyContinue"',
        f'move /Y "{new_path}" "{target_path}" >nul',
    ]
    if restart:
        lines.append(f'start "" "{target_path}"')
    lines.append('del /F /Q "%~f0" >nul 2>&1')
    return "\r\n".join(lines) + "\r\n"


def launch_swap_bat(bat_path: str) -> None:
    """Запустить .bat подмены отдельным скрытым процессом (переживает выход приложения)."""
    subprocess.Popen(
        ["cmd.exe", "/c", bat_path],
        creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
        startupinfo=_startupinfo(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
    )


def apply_shell_update(info: ShellUpdateInfo, progress=None) -> bool:
    """Скачать новый .exe во временный файл и запустить .bat горячей подмены.

    После возврата True приложению следует немедленно завершиться (_real_quit):
    .bat дождётся выхода процесса, заменит .exe и перезапустит программу.
    """
    def emit(message: str) -> None:
        if progress:
            progress(message)

    target = shell_target_path()
    new_path = target + ".new"
    emit("Скачивание обновления оболочки…")
    _download(info.download_url, new_path, lambda pct: emit(f"Скачивание оболочки… {pct}%"))

    bat_path = os.path.join(tempfile.gettempdir(), "zapret_control_swap.bat")
    with open(bat_path, "w", encoding="utf-8", newline="") as fh:
        fh.write(build_swap_bat(new_path, target, os.getpid(), restart=True))
    emit("Подготовка перезапуска…")
    launch_swap_bat(bat_path)
    return True
