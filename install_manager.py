# -*- coding: utf-8 -*-
"""Установка, перенос и системные операции Apex.

Содержит логику, общую для окна установщика (installer_dialog.py) и
диалога «Системные настройки» (system_settings_dialog.py): выбор дисков,
установка движка, исключения Защитника Windows, ярлыки с AppUserModelID,
их обновление и перенос установки.
"""

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

import psutil

import config
import services
import updater

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
CREATE_NEW_PROCESS_GROUP = 0x00000200


def _startupinfo():
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 0
    return info


def _norm(path: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(path))).rstrip("\\/")


def _ps_quote(value: str) -> str:
    return str(value).replace("'", "''")


# --------------------------------------------------------------------------- #
#  Диски и свободное место
# --------------------------------------------------------------------------- #

def default_install_path(drive: str = "C:") -> str:
    letter = (drive or "C:").strip().replace("\\", "").replace("/", "")
    if not letter:
        letter = "C:"
    if not letter.endswith(":"):
        letter = letter[:1] + ":"
    return f"{letter}\\{config.APP_NAME}"


def _has_installed_engine(path: str) -> bool:
    return (
        os.path.isfile(os.path.join(path, "service.bat"))
        or os.path.isfile(os.path.join(path, "bin", "winws2.exe"))
    )


def ensure_install_subdir(path: str) -> str:
    """Подставить вложенную папку Apex, если выбран родительский путь/диск.

    Исключения: путь уже оканчивается на Apex (или прежнее имя ZapretControl —
    существующая установка) либо в папке уже лежит установленный движок zapret
    (bin/winws2.exe или service.bat).
    """
    raw = (path or "").strip().strip('"')
    if not raw:
        return ""
    normalized = os.path.normpath(os.path.abspath(raw))
    base = os.path.basename(normalized.rstrip("\\/"))
    if base.lower() in (config.APP_NAME.lower(), config.LEGACY_APP_NAME.replace(" ", "").lower()):
        return normalized
    if _has_installed_engine(normalized):
        return normalized
    return os.path.join(normalized, config.APP_NAME)


def list_local_drives() -> list:
    """Обнаружить локальные диски (C:\\, D:\\, ...): psutil + ctypes-фоллбэк."""
    drives = []
    seen = set()
    try:
        for part in psutil.disk_partitions(all=False):
            mount = (part.mountpoint or "").replace("/", "\\")
            opts = (part.opts or "").lower()
            if "cdrom" in opts:
                continue
            if len(mount) >= 2 and mount[1] == ":":
                letter = mount[0].upper()
                if letter not in seen:
                    seen.add(letter)
                    drives.append(f"{letter}:\\")
    except Exception:  # noqa: BLE001
        pass

    try:
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for index in range(26):
            if not (bitmask & (1 << index)):
                continue
            letter = chr(ord("A") + index)
            root = f"{letter}:\\"
            dtype = ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(root))
            # DRIVE_REMOVABLE = 2, DRIVE_FIXED = 3
            if dtype in (2, 3) and letter not in seen:
                seen.add(letter)
                drives.append(root)
    except Exception:  # noqa: BLE001
        pass

    if not drives:
        drives = ["C:\\"]
    drives.sort(key=lambda p: (p[0].upper() != "C", p[0].upper()))
    return drives


def format_size(size: float) -> str:
    size = float(size)
    if size >= 1024 ** 3:
        return f"{size / (1024 ** 3):.1f} ГБ"
    if size >= 1024 ** 2:
        return f"{size / (1024 ** 2):.1f} МБ"
    if size >= 1024:
        return f"{size / 1024:.1f} КБ"
    return f"{int(size)} Б"


def free_space_text(path: str) -> str:
    try:
        target = os.path.abspath(path or "C:\\")
        drive, _rest = os.path.splitdrive(target)
        root = (drive + "\\") if drive else target
        free = shutil.disk_usage(root).free
        return f"Свободно на диске {root} — {format_size(free)}"
    except OSError:
        return "Свободно на диске — нет данных"


def validate_install_dir(path: str) -> str:
    raw = (path or "").strip().strip('"')
    if not raw:
        raise ValueError("Укажите папку установки.")
    normalized = ensure_install_subdir(raw)
    drive, rest = os.path.splitdrive(normalized)
    if drive and not os.path.exists(drive + "\\"):
        raise ValueError(f"Диск {drive} не найден.")
    if not rest or not rest.strip("\\/"):
        raise ValueError("Нельзя использовать корень диска как папку установки.")
    if os.path.exists(normalized) and not os.path.isdir(normalized):
        raise ValueError("Указанный путь занят файлом.")
    return normalized


# --------------------------------------------------------------------------- #
#  Движок zapret
# --------------------------------------------------------------------------- #

def install_engine_to(target_dir: str, progress=None) -> str:
    """Скачать актуальный архив движка с GitHub и распаковать в target_dir."""
    def emit(message: str) -> None:
        if progress:
            progress(message)

    emit("Проверка последнего релиза движка zapret…")
    info = updater.check_engine_release()
    emit(f"Скачивание движка zapret {info.version}…")

    temp_dir = tempfile.mkdtemp(prefix="zapret_install_")
    archive = os.path.join(temp_dir, "engine.zip")
    try:
        updater._download(
            info.download_url,
            archive,
            lambda pct: emit(f"Скачивание движка… {pct}%"),
        )
        emit("Распаковка файлов движка…")
        try:
            zf = zipfile.ZipFile(archive)
        except zipfile.BadZipFile as exc:
            raise RuntimeError("Скачанный архив движка повреждён.") from exc
        with zf:
            names = zf.namelist()
            prefix = updater._find_prefix(names)
            os.makedirs(target_dir, exist_ok=True)
            root_real = os.path.realpath(target_dir)
            extracted = 0
            for name in names:
                norm = name.replace("\\", "/")
                if not norm.startswith(prefix):
                    continue
                rel = norm[len(prefix):].lstrip("/")
                if not rel or rel.endswith("/"):
                    continue
                if ".." in rel.split("/"):
                    continue
                dest = os.path.normpath(os.path.join(target_dir, rel.replace("/", os.sep)))
                if not os.path.realpath(dest).startswith(root_real):
                    continue
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with zf.open(name) as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                extracted += 1
            if not extracted:
                raise RuntimeError("В архиве движка не найдены файлы для установки.")
        emit(f"Движок распакован: файлов — {extracted}.")
        return info.version
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


# --------------------------------------------------------------------------- #
#  Защитник Windows и ярлык
# --------------------------------------------------------------------------- #

def add_defender_exclusion(path: str) -> None:
    """Добавить папку в исключения Защитника Windows (скрытый PowerShell)."""
    normalized = os.path.normpath(os.path.abspath(path))
    command = (
        f"Add-MpPreference -ExclusionPath '{_ps_quote(normalized)}' -ErrorAction Stop"
    )
    completed = subprocess.run(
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
        timeout=60,
        creationflags=subprocess.CREATE_NO_WINDOW,
        startupinfo=_startupinfo(),
    )
    if completed.returncode != 0:
        raw = (completed.stderr or completed.stdout or b"").decode("utf-8", "replace")
        raise RuntimeError(f"Не удалось добавить исключение Защитника Windows: {raw.strip()[:300]}")


def desktop_dir() -> str:
    try:
        buf = ctypes.create_unicode_buffer(260)
        # CSIDL_DESKTOPDIRECTORY = 0x10
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0 and buf.value:
            return buf.value
    except Exception:  # noqa: BLE001
        pass
    return os.path.join(os.environ.get("USERPROFILE") or os.path.expanduser("~"), "Desktop")


_SHORTCUT_PS = r"""$ErrorActionPreference = 'Stop'
$lnkPath = '__LNK_PATH__'
$targetPath = '__TARGET_PATH__'
$workingDir = '__WORKING_DIR__'
$appId = '__APP_ID__'

$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($lnkPath)
$sc.TargetPath = $targetPath
$sc.WorkingDirectory = $workingDir
$sc.IconLocation = '__ICON_LOCATION__'
$sc.Description = 'Apex'
$sc.Save()

$code = @'
using System;
using System.Runtime.InteropServices;

[ComImport]
[Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")]
[InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IPropertyStore {
    [PreserveSig] int GetCount(out uint cProps);
    [PreserveSig] int GetAt(uint iProp, out PROPERTYKEY pkey);
    [PreserveSig] int GetValue(ref PROPERTYKEY key, out PROPVARIANT pv);
    [PreserveSig] int SetValue(ref PROPERTYKEY key, ref PROPVARIANT pv);
    [PreserveSig] int Commit();
}

[StructLayout(LayoutKind.Sequential, Pack = 4)]
public struct PROPERTYKEY {
    public Guid fmtid;
    public uint pid;
}

[StructLayout(LayoutKind.Sequential)]
public struct PROPVARIANT {
    public ushort vt;
    public ushort wReserved1;
    public ushort wReserved2;
    public ushort wReserved3;
    public IntPtr p;
    public IntPtr p2;
}

public static class ShortcutProps {
    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    private static extern int SHGetPropertyStoreFromParsingName(
        string pszPath, IntPtr pbc, uint flags, ref Guid riid, out IPropertyStore ppv);

    public static int SetAppId(string lnkPath, string appId) {
        Guid iid = new Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99");
        IPropertyStore store;
        int hr = SHGetPropertyStoreFromParsingName(lnkPath, IntPtr.Zero, 2, ref iid, out store);
        if (hr != 0) return hr;
        PROPERTYKEY key = new PROPERTYKEY();
        key.fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3");
        key.pid = 5;
        PROPVARIANT pv = new PROPVARIANT();
        pv.vt = 31;
        pv.p = Marshal.StringToCoTaskMemUni(appId);
        try {
            hr = store.SetValue(ref key, ref pv);
            if (hr != 0) return hr;
            return store.Commit();
        } finally {
            Marshal.FreeCoTaskMem(pv.p);
        }
    }
}
'@

Add-Type -TypeDefinition $code
$rc = [ShortcutProps]::SetAppId($lnkPath, $appId)
# S_FALSE (0x00000001) — допустимый успешный HRESULT для Commit().
if ($rc -ne 0 -and $rc -ne 1) { throw ("AppUserModelID error: 0x{0:X8}" -f $rc) }
"""


def _apply_shortcut(shortcut_path: str, install_dir: str, target: str) -> str:
    """Записать ярлык .lnk с актуальными TargetPath, IconLocation и AppUserModelID."""
    # Отдельный файл иконки в папке установки помогает обойти кэш иконок
    # Windows после пересборки exe под тем же путём.
    local_icon = os.path.join(install_dir, "app_icon.ico")
    if os.path.isfile(local_icon):
        icon_location = local_icon + ",0"
    else:
        icon_location = target + ",0"
    script = (
        _SHORTCUT_PS
        .replace("__LNK_PATH__", _ps_quote(shortcut_path))
        .replace("__TARGET_PATH__", _ps_quote(target))
        .replace("__WORKING_DIR__", _ps_quote(install_dir))
        .replace("__ICON_LOCATION__", _ps_quote(icon_location))
        .replace("__APP_ID__", _ps_quote(config.APP_USER_MODEL_ID))
    )
    fd, script_path = tempfile.mkstemp(prefix="zapret_lnk_", suffix=".ps1")
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="\r\n") as fh:
            fh.write(script)
        completed = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-File",
                script_path,
            ],
            capture_output=True,
            timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW,
            startupinfo=_startupinfo(),
        )
    finally:
        try:
            os.remove(script_path)
        except OSError:
            pass
    if completed.returncode != 0 or not os.path.isfile(shortcut_path):
        raw = (completed.stderr or completed.stdout or b"").decode("utf-8", "replace")
        raise RuntimeError(f"Не удалось обновить ярлык: {raw.strip()[:300]}")
    return shortcut_path


def notify_shell_icons_changed() -> None:
    """Сбросить кэш иконок Windows, чтобы новый значок .exe применился сразу."""
    try:
        # SHCNE_ASSOCCHANGED = 0x08000000, SHCNF_IDLIST = 0
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    except Exception:  # noqa: BLE001
        pass
    try:
        subprocess.Popen(
            ["ie4uinit.exe", "-show"],
            creationflags=subprocess.CREATE_NO_WINDOW,
            startupinfo=_startupinfo(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:  # noqa: BLE001
        pass


def shortcut_file_name() -> str:
    return f"{config.APP_NAME}.lnk"


def legacy_shortcut_file_name() -> str:
    return f"{config.LEGACY_APP_NAME}.lnk"


def create_desktop_shortcut(install_dir: str, exe_path: str = None,
                            shortcut_dir: str = None) -> str:
    """Создать «Apex.lnk» на Рабочем столе (иконка app_icon.ico, AppUserModelID)."""
    install_dir = os.path.normpath(os.path.abspath(install_dir))
    target = os.path.normpath(os.path.abspath(exe_path or os.path.join(install_dir, config.APP_EXE)))
    if not os.path.isfile(target):
        raise FileNotFoundError(f"Не найден установленный exe: {target}")
    directory = shortcut_dir or desktop_dir()
    os.makedirs(directory, exist_ok=True)
    shortcut_path = os.path.join(directory, shortcut_file_name())
    result = _apply_shortcut(shortcut_path, install_dir, target)
    notify_shell_icons_changed()
    return result


def refresh_existing_shortcuts(install_dir: str = None, exe_path: str = None) -> list:
    """Обновить ярлыки Apex на Рабочем столе и в меню Пуск; старые ярлыки удалить.

    Ярлыки «Zapret Control.lnk» прежнего имени заменяются ярлыком «Apex.lnk»
    в той же папке с актуальным путём к Apex.exe; если ярлыка Apex ещё нет
    на Рабочем столе, он создаётся.
    """
    if install_dir is None:
        if getattr(sys, "frozen", False):
            install_dir = os.path.dirname(sys.executable)
        else:
            install_dir = config.current_install_dir()
    install_dir = os.path.normpath(os.path.abspath(install_dir))
    target = os.path.normpath(os.path.abspath(
        exe_path or (sys.executable if getattr(sys, "frozen", False)
                     else os.path.join(install_dir, config.APP_EXE))
    ))
    if not os.path.isfile(target):
        return []

    new_name = shortcut_file_name()
    legacy_name = legacy_shortcut_file_name().lower()

    shortcuts = []   # (каталог, путь ярлыка Apex)
    stale = []       # старые ярлыки «Zapret Control.lnk» под удаление

    desktop = desktop_dir()
    desktop_new = os.path.join(desktop, new_name)
    if os.path.isfile(desktop_new):
        shortcuts.append((desktop, desktop_new))
    else:
        shortcuts.append((desktop, desktop_new))  # создаётся заново
    desktop_legacy = os.path.join(desktop, legacy_shortcut_file_name())
    if os.path.isfile(desktop_legacy):
        stale.append(desktop_legacy)

    start_roots = []
    appdata = os.environ.get("APPDATA") or ""
    if appdata:
        start_roots.append(os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs"))
    programdata = os.environ.get("ProgramData") or ""
    if programdata:
        start_roots.append(os.path.join(programdata, "Microsoft", "Windows", "Start Menu", "Programs"))
    seen_dirs = {_norm(desktop)}
    for root_dir in start_roots:
        if not os.path.isdir(root_dir):
            continue
        for current_root, dirs, files in os.walk(root_dir):
            depth = current_root[len(root_dir):].count(os.sep)
            if depth >= 3:
                dirs[:] = []
            for filename in files:
                low = filename.lower()
                full = os.path.join(current_root, filename)
                if low == new_name.lower():
                    if _norm(current_root) not in seen_dirs:
                        seen_dirs.add(_norm(current_root))
                        shortcuts.append((current_root, full))
                elif low == legacy_name:
                    stale.append(full)

    updated = []
    for directory, lnk in shortcuts:
        try:
            os.makedirs(directory, exist_ok=True)
            _apply_shortcut(lnk, install_dir, target)
            updated.append(lnk)
        except Exception:  # noqa: BLE001 — обновление ярлыков не должно ломать запуск
            pass

    for old_lnk in stale:
        try:
            # Если ярлык Apex в этой же папке не создан — заменить старый на новый.
            directory = os.path.dirname(old_lnk)
            new_lnk = os.path.join(directory, new_name)
            if not os.path.isfile(new_lnk):
                _apply_shortcut(new_lnk, install_dir, target)
                updated.append(new_lnk)
            os.remove(old_lnk)
        except Exception:  # noqa: BLE001
            pass

    if updated or stale:
        notify_shell_icons_changed()
    return updated


# --------------------------------------------------------------------------- #
#  Запуск, установка, перенос
# --------------------------------------------------------------------------- #

def launch_installed(install_dir: str) -> bool:
    exe = os.path.join(install_dir, config.APP_EXE)
    if not os.path.isfile(exe):
        exe = os.path.join(install_dir, config.LEGACY_APP_EXE)
    if not os.path.isfile(exe):
        return False
    subprocess.Popen([exe], cwd=install_dir, close_fds=True)
    return True


def perform_installation(install_dir: str, create_shortcut: bool = True,
                         add_exclusion: bool = True, progress=None) -> dict:
    """Полная установка: папка, exe, движок, исключение, ярлык, запуск."""
    def emit(message: str) -> None:
        if progress:
            progress(message)

    target_dir = validate_install_dir(install_dir)
    os.makedirs(target_dir, exist_ok=True)
    emit("Создание папки установки…")
    config.write_install_path(target_dir)
    emit("Путь установки сохранён.")

    target_exe = os.path.join(target_dir, config.APP_EXE)
    source_exe = sys.executable if getattr(sys, "frozen", False) else ""
    if source_exe and os.path.isfile(source_exe):
        if _norm(source_exe) != _norm(target_exe):
            emit("Копирование Apex.exe…")
            shutil.copy2(source_exe, target_exe)
        else:
            emit("Apex.exe уже находится в выбранной папке.")
    elif not os.path.isfile(target_exe):
        raise RuntimeError("Не найден исходный Apex.exe для установки.")

    bin_dir = os.path.join(target_dir, "bin")
    lists_dir = os.path.join(target_dir, "lists")
    if not (os.path.isdir(bin_dir) and os.path.isdir(lists_dir)):
        emit("Файлы движка не найдены — загрузка с GitHub…")
        install_engine_to(target_dir, lambda m: emit(m))
    else:
        emit("Файлы движка уже присутствуют в выбранной папке.")

    if add_exclusion:
        emit("Добавление папки в исключения Защитника Windows…")
        try:
            add_defender_exclusion(target_dir)
            emit("Папка добавлена в исключения Защитника Windows.")
        except Exception as exc:  # noqa: BLE001 — установка продолжится
            emit(f"Предупреждение: {exc}")

    shortcut_path = ""
    if create_shortcut:
        emit("Создание ярлыка на Рабочем столе…")
        shortcut_path = create_desktop_shortcut(target_dir, target_exe)
        emit(f"Ярлык «{config.APP_NAME}.lnk» создан.")

    emit(f"Запуск {config.APP_NAME} из папки установки…")
    launched = launch_installed(target_dir)
    if not launched:
        raise RuntimeError("Не удалось запустить установленный Apex.exe.")
    return {
        "install_dir": target_dir,
        "exe": target_exe,
        "shortcut": shortcut_path,
        "launched": launched,
    }


def _schedule_old_dir_cleanup(old_dir: str, pid: int) -> None:
    try:
        clean = (
            f"Wait-Process -Id {int(pid)} -ErrorAction SilentlyContinue; "
            "Start-Sleep -Milliseconds 500; "
            f"if (Test-Path -LiteralPath '{_ps_quote(old_dir)}') {{ "
            f"Remove-Item -LiteralPath '{_ps_quote(old_dir)}' -Recurse -Force "
            "-ErrorAction SilentlyContinue }"
        )
        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-Command",
                clean,
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
            startupinfo=_startupinfo(),
            close_fds=True,
        )
    except Exception:  # noqa: BLE001
        pass


def relocate_installation(new_dir: str, old_dir: str = None, progress=None) -> dict:
    """Перенести установку в новую папку, обновить install_path и перезапустить."""
    def emit(message: str) -> None:
        if progress:
            progress(message)

    if old_dir is None:
        old_dir = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else config.BASE_DIR
    old_dir = os.path.normpath(os.path.abspath(old_dir))
    new_dir = validate_install_dir(new_dir)

    old_norm = _norm(old_dir)
    new_norm = _norm(new_dir)
    if old_norm == new_norm:
        raise RuntimeError("Новая папка совпадает с текущей папкой установки.")
    if new_norm.startswith(old_norm + os.sep) or old_norm.startswith(new_norm + os.sep):
        raise RuntimeError("Нельзя переносить установку внутрь текущей папки или в её родительский путь.")
    if not os.path.isdir(old_dir):
        raise RuntimeError(f"Текущая папка установки не найдена: {old_dir}")

    emit("Остановка службы zapret…")
    try:
        if services.service_exists():
            services.stop_service_only()
    except Exception as exc:  # noqa: BLE001
        emit(f"Предупреждение: не удалось остановить службу ({exc}).")

    emit(f"Копирование файлов в {new_dir}…")
    os.makedirs(new_dir, exist_ok=True)
    try:
        shutil.copytree(
            old_dir,
            new_dir,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    except OSError as exc:
        raise RuntimeError(f"Не удалось скопировать файлы установки: {exc}") from exc

    frozen = bool(getattr(sys, "frozen", False))
    if frozen and not os.path.isfile(os.path.join(new_dir, config.APP_EXE)):
        raise RuntimeError("В новой папке не найден Apex.exe.")

    config.write_install_path(new_dir)
    emit("Путь установки обновлён.")

    # Обновляем существующие ярлыки, чтобы они не указывали на старую папку.
    try:
        refresh_existing_shortcuts(new_dir, os.path.join(new_dir, config.APP_EXE))
    except Exception:  # noqa: BLE001
        pass

    if frozen:
        emit("Планирование очистки старой папки…")
        _schedule_old_dir_cleanup(old_dir, os.getpid())

    emit("Запуск программы из новой папки…")
    launched = launch_installed(new_dir)
    if not launched:
        script = os.path.join(new_dir, "ZapretControl.pyw")
        if os.path.isfile(script):
            exe = shutil.which("pythonw") or shutil.which("python") or sys.executable
            subprocess.Popen([exe, script], cwd=new_dir, close_fds=True)
            launched = True
    if not launched:
        raise RuntimeError("Не удалось запустить программу из новой папки.")

    emit("Перенос завершён. Перезапуск программы…")
    return {"old_dir": old_dir, "new_dir": new_dir, "launched": launched}
