# -*- coding: utf-8 -*-
"""Модуль автообновления Apex.

Два канала:
  * движок zapret (config.REPO_API_URL) — архив bin/lists/lua/bat распаковывается
    в config.ROOT_DIR (рядом с .exe или в C:\\Tools\\fix при запуске из исходников);
  * оболочка Apex.exe (config.APP_REPO_API_URL, репозиторий pepenaxy/Apex) — новый
    .exe скачивается во временный файл, затем .bat горячей подмены после выхода
    процесса заменяет файл и перезапускает программу.
"""

import hashlib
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
    """Релиз оболочки Apex.exe."""

    def __init__(self, version, download_url, exe_name=None,
                 release_name="", notes="", html_url="", asset_size=0, digest=""):
        exe_name = exe_name or config.APP_EXE
        self.version = version
        self.download_url = download_url
        self.exe_name = exe_name
        self.release_name = release_name
        self.notes = notes
        self.html_url = html_url
        self.asset_size = int(asset_size or 0)
        self.digest = str(digest or "")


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
                "User-Agent": "Apex",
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


def pick_shell_asset(assets) -> dict:
    """Выбрать .exe-ассет оболочки из релиза GitHub.

    Приоритет: Apex.exe (config.APP_EXE); если его нет — первый попавшийся .exe.
    """
    preferred = (config.APP_EXE or "Apex.exe").lower()
    fallback = None
    for asset in assets or []:
        name = asset.get("name") or ""
        low = name.lower()
        if not (low.endswith(".exe") and asset.get("browser_download_url")):
            continue
        if low == preferred:
            return asset
        if fallback is None:
            fallback = asset
    return fallback


def check_shell_update(timeout: int = 12):
    """Обновление оболочки Apex.exe из APP_REPO_API_URL (pepenaxy/Apex)."""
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
    chosen = pick_shell_asset(data.get("assets") or [])
    if chosen is None:
        raise UpdateError("В релизе оболочки не найден .exe файл.")
    return ShellUpdateInfo(
        version=version,
        download_url=chosen["browser_download_url"],
        exe_name=chosen.get("name") or config.APP_EXE,
        release_name=data.get("name") or tag,
        notes=data.get("body") or "",
        html_url=data.get("html_url") or "",
        asset_size=chosen.get("size") or 0,
        digest=chosen.get("digest") or "",
    )


# --------------------------------------------------------------------------- #
#  Движок zapret
# --------------------------------------------------------------------------- #

def _download(url: str, dest: str, progress=None, expected_size: int = 0,
              expected_digest: str = "", bytes_progress=None) -> None:
    """Скачать файл с проверкой HTTP 200, размера и SHA-256 (если заданы)."""
    headers = {"User-Agent": "Apex", "Accept": "application/octet-stream"}
    total = int(expected_size or 0)
    done = 0
    last_pct = -1
    try:
        os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
        with requests.get(
            url, stream=True, timeout=60, headers=headers, allow_redirects=True
        ) as response:
            if response.status_code != 200:
                raise UpdateError(f"Не удалось скачать обновление: HTTP {response.status_code}.")
            if total <= 0:
                total = int(response.headers.get("Content-Length") or 0)
            with open(dest, "wb") as fh:
                for chunk in response.iter_content(chunk_size=1024 * 128):
                    if not chunk:
                        continue
                    fh.write(chunk)
                    done += len(chunk)
                    pct = min(99, int(done * 100 / total)) if total else 0
                    if bytes_progress:
                        bytes_progress(pct, done, total)
                    if progress and total and pct != last_pct:
                        last_pct = pct
                        progress(pct)
                fh.flush()
                os.fsync(fh.fileno())
    except UpdateError:
        raise
    except requests.RequestException as exc:
        raise UpdateError(f"Не удалось скачать обновление: {exc}") from exc
    except OSError as exc:
        raise UpdateError(f"Не удалось сохранить скачанный файл: {exc}") from exc

    actual_size = os.path.getsize(dest) if os.path.isfile(dest) else 0
    if expected_size and actual_size != int(expected_size):
        raise UpdateError(
            f"Размер скачанного файла не совпадает: получено {actual_size} байт, "
            f"ожидалось {int(expected_size)} байт."
        )
    expected_digest = (expected_digest or "").strip().lower()
    if expected_digest.startswith("sha256:"):
        expected_hash = expected_digest.split(":", 1)[1].strip()
        if expected_hash:
            digest = hashlib.sha256()
            with open(dest, "rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    digest.update(chunk)
            actual_hash = digest.hexdigest().lower()
            if actual_hash != expected_hash:
                raise UpdateError(
                    "Контрольная сумма SHA-256 скачанного файла не совпадает с релизом GitHub."
                )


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
#  Оболочка Apex.exe (горячая подмена через .bat)
# --------------------------------------------------------------------------- #

def shell_target_path() -> str:
    """Путь к заменяемому .exe: сам запущенный файл в frozen-режиме, иначе рядом с приложением."""
    if getattr(sys, "frozen", False):
        return sys.executable
    return os.path.join(config.BASE_DIR, config.APP_EXE)


def shell_update_temp_path(target_path: str = None) -> str:
    """Временный файл обновления рядом с заменяемым .exe."""
    return (target_path or shell_target_path()) + ".update"


def cleanup_stale_update() -> None:
    """Удалить остаточный Apex.exe.update после прошлого обновления."""
    for suffix in (".update", ".new"):
        try:
            temp_path = shell_target_path() + suffix
            if os.path.isfile(temp_path):
                os.remove(temp_path)
        except OSError:
            pass


def _bat_value(path: str) -> str:
    """Экранировать путь для set "VAR=..." в .bat (без кавычек)."""
    return str(path).replace("%", "%%").replace('"', "")


def _clean_swap_environment(base_env: dict = None) -> dict:
    """Окружение для .bat подмены без переменных и путей старого PyInstaller _MEI*.

    Однофайловый загрузчик оставляет в окружении _MEIPASS2 и добавляет свою
    временную папку _MEI* в PATH. Если передать это новому exe, он попытается
    искать там PySide6/shiboken6 после удаления старой распаковки.
    """
    env = dict(os.environ if base_env is None else base_env)
    for key in list(env.keys()):
        low = key.lower()
        if low in ("_meipass2", "_meipass", "pyinstaller_reset_environment", "pythonhome", "pythonpath"):
            env.pop(key, None)
        elif low in (
            "qt_plugin_path",
            "qml2_import_path",
            "qt_qpa_platform_plugin_path",
        ) and "_mei" in str(env.get(key, "")).lower():
            env.pop(key, None)
    path_key = "PATH"
    for key in env:
        if key.lower() == "path":
            path_key = key
            break
    parts = str(env.get(path_key, "")).split(os.pathsep)
    clean_parts = [part for part in parts if part and "_mei" not in part.lower()]
    env[path_key] = os.pathsep.join(clean_parts)
    return env


def validate_shell_binary(path: str, expected_size: int = 0, expected_digest: str = "") -> str:
    """Проверить скачанный .exe оболочки: наличие, размер, заголовок MZ и SHA-256.

    Возвращает фактический SHA-256. Бросает UpdateError при любой проблеме.
    """
    if not path or not os.path.isfile(path):
        raise UpdateError("Скачанный файл обновления не найден.")
    actual_size = os.path.getsize(path)
    if actual_size < 512:
        raise UpdateError(f"Скачанный файл обновления слишком мал ({actual_size} байт).")
    if expected_size and actual_size != int(expected_size):
        raise UpdateError(
            f"Размер скачанного обновления не совпадает: получено {actual_size} байт, "
            f"ожидалось {int(expected_size)} байт."
        )
    try:
        with open(path, "rb") as fh:
            header = fh.read(2)
    except OSError as exc:
        raise UpdateError(f"Не удалось прочитать скачанный файл обновления: {exc}") from exc
    if header != b"MZ":
        raise UpdateError("Скачанный файл не является исполняемым файлом Windows (нет заголовка MZ).")

    digest = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise UpdateError(f"Не удалось проверить SHA-256 обновления: {exc}") from exc
    actual_hash = digest.hexdigest().lower()

    expected = (expected_digest or "").strip().lower()
    if expected.startswith("sha256:"):
        expected = expected.split(":", 1)[1].strip()
    if expected and len(expected) == 64:
        if actual_hash != expected:
            raise UpdateError(
                "Контрольная сумма SHA-256 скачанного файла не совпадает с релизом GitHub."
            )
    return actual_hash


def build_swap_bat(new_path: str, target_path: str, pid: int, restart: bool = True,
                   launch_args: list = None) -> str:
    """Текст .bat: ждёт выхода PID, заменяет .exe и перезапускает с теми же аргументами.

    Ожидание идёт через tasklist + timeout (без PowerShell); замена — move /Y,
    после успешной замены скрипт запускает обновлённый exe из его рабочей папки
    и удаляет сам себя.
    """
    app_dir = os.path.dirname(os.path.abspath(target_path))
    lines = [
        "@echo off",
        "setlocal EnableExtensions",
        "chcp 65001 >nul",
        'rem Сброс окружения PyInstaller старого загрузчика (иначе shiboken6 ищется в удалённой _MEI*)',
        'set "_MEIPASS2="',
        'set "PYINSTALLER_RESET_ENVIRONMENT=1"',
        'set "_MEIPASS="',
        f'set "NEW_PATH={_bat_value(new_path)}"',
        f'set "TARGET_PATH={_bat_value(target_path)}"',
        f'set "APP_DIR={_bat_value(app_dir)}"',
        f'set "APP_EXE={_bat_value(target_path)}"',
        f'set "OLD_PID={int(pid)}"',
        "set /a REPLACE_TRY=0",
        ":wait_old",
        'tasklist /FI "PID eq %OLD_PID%" /NH 2>nul | find "%OLD_PID%" >nul',
        "if errorlevel 1 goto replace",
        "timeout /t 1 /nobreak >nul 2>&1",
        "if errorlevel 1 ping -n 2 127.0.0.1 >nul",
        "goto wait_old",
        ":replace",
        "set /a REPLACE_TRY+=1",
        'move /Y "%NEW_PATH%" "%TARGET_PATH%" >nul 2>&1',
        "if not errorlevel 1 goto replaced",
        "if %REPLACE_TRY% GEQ 20 goto cleanup",
        "timeout /t 1 /nobreak >nul 2>&1",
        "if errorlevel 1 ping -n 2 127.0.0.1 >nul",
        "goto replace",
        ":replaced",
    ]
    if restart:
        import subprocess as _sp
        args = list(launch_args or [])
        args_part = (" " + _sp.list2cmdline(args)) if args else ""
        lines.extend([
            'set "_MEIPASS2="',
            'set "PYINSTALLER_RESET_ENVIRONMENT=1"',
            f'start "" /D "%APP_DIR%" "%APP_EXE%"{args_part}',
        ])
    lines.extend([
        ":cleanup",
        'del /F /Q "%~f0" >nul 2>&1',
    ])
    return "\r\n".join(lines) + "\r\n"


def launch_swap_bat(bat_path: str) -> None:
    """Запустить .bat подмены скрытым процессом с очищенным окружением PyInstaller."""
    subprocess.Popen(
        ["cmd.exe", "/c", bat_path],
        creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
        startupinfo=_startupinfo(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        env=_clean_swap_environment(),
    )


def apply_shell_update(info: ShellUpdateInfo, progress=None, progress_info=None) -> bool:
    """Скачать новый .exe в Apex.exe.update и запустить .bat горячей подмены.

    Проверяет HTTP 200, размер из GitHub API и SHA-256 digest (если указан).
    После возврата True приложению следует немедленно завершиться (_real_quit):
    .bat дождётся выхода процесса, заменит .exe и перезапустит его с теми же аргументами.
    """
    def emit(message: str) -> None:
        if progress:
            progress(message)

    target = shell_target_path()
    new_path = shell_update_temp_path(target)
    try:
        if os.path.isfile(new_path):
            os.remove(new_path)
    except OSError:
        pass

    emit("Скачивание обновления оболочки…")
    try:
        expected_size = int(getattr(info, "asset_size", 0) or 0)
        expected_digest = getattr(info, "digest", "") or ""
        _download(
            info.download_url,
            new_path,
            progress=lambda pct: emit(f"Скачивание оболочки… {pct}%"),
            expected_size=expected_size,
            expected_digest=expected_digest,
            bytes_progress=progress_info,
        )
        # Дополнительная проверка перед заменой: размер, MZ-заголовок и SHA-256 из GitHub API.
        validate_shell_binary(new_path, expected_size=expected_size, expected_digest=expected_digest)
    except Exception:
        try:
            if os.path.isfile(new_path):
                os.remove(new_path)
        except OSError:
            pass
        raise

    # Обновляем существующие ярлыки до перезапуска, чтобы они указывали на актуальный путь.
    try:
        import install_manager
        install_manager.refresh_existing_shortcuts()
    except Exception:  # noqa: BLE001 — ярлыки не должны срывать обновление
        pass

    try:
        bat_path = os.path.join(tempfile.gettempdir(), f"apex_swap_{os.getpid()}.bat")
        with open(bat_path, "w", encoding="utf-8", newline="") as fh:
            fh.write(build_swap_bat(
                new_path, target, os.getpid(), restart=True, launch_args=sys.argv[1:]
            ))
        emit("Подготовка перезапуска…")
        launch_swap_bat(bat_path)
    except Exception as exc:
        raise UpdateError(f"Не удалось подготовить замену .exe: {exc}") from exc
    return True
