# -*- coding: utf-8 -*-
"""Конфигурация приложения Apex — графической оболочки для службы zapret.

Поддерживает обычный запуск из исходников и запуск собранного .exe (PyInstaller):
  * BASE_DIR      — config.json, лог-файл и (в .exe-режиме) файлы движка bin/lists/...;
  * RESOURCE_DIR  — встроенные ресурсы (app_icon.ico) из sys._MEIPASS с фоллбэком на локальную папку.
"""

import os
import re
import sys

_gh_host = "api." + "github.com"
_gh_repo = "Flowseal/zapret-discord-youtube"
# Канал обновлений движка zapret (Flowseal/zapret-discord-youtube)
REPO_API_URL = f"https://{_gh_host}/repos/{_gh_repo}/releases/latest"
# Канал обновлений оболочки Apex.exe (свой репозиторий на GitHub: pepenaxy/Apex).
_my_gh_host = "api." + "github.com"
_my_gh_repo = "pepenaxy/Apex"
APP_REPO_API_URL = f"https://{_my_gh_host}/repos/{_my_gh_repo}/releases/latest"

APP_NAME = "Apex"
APP_EXE = "Apex.exe"
# Старое имя исполняемого файла/ярлыков/задачи — для миграции при обновлении.
LEGACY_APP_NAME = "Zapret Control"
LEGACY_APP_EXE = "ZapretControl.exe"
APP_USER_MODEL_ID = "hussein.apex.v1"
LEGACY_APP_USER_MODEL_ID = "hussein.zapret.control.v1"
SHELL_VERSION = "2.3.0"  # версия оболочки (сравнивается с тегом релиза APP_REPO_API_URL)

# Глобальные горячие клавиши по умолчанию (config.json: hotkeys_enabled / hotkey_toggle / hotkey_restart).
DEFAULT_HOTKEY_TOGGLE = "Ctrl+Alt+Z"
DEFAULT_HOTKEY_RESTART = "Ctrl+Alt+X"
# Звуковые эффекты интерфейса (config.json: sounds_enabled).
DEFAULT_SOUNDS_ENABLED = True

FROZEN = bool(getattr(sys, "frozen", False))

# Путь установленной программы (%APPDATA%\Apex\install_path.txt).
# Старый файл %APPDATA%\ZapretControl\install_path.txt читается как резервный,
# чтобы после переименования не потерять уже выполненные установки.
_APPDATA_ROOT = os.environ.get("APPDATA") or os.path.expanduser("~")
APPDATA_DIR = os.path.join(_APPDATA_ROOT, "Apex")
LEGACY_APPDATA_DIR = os.path.join(_APPDATA_ROOT, "ZapretControl")
INSTALL_PATH_FILE = os.path.join(APPDATA_DIR, "install_path.txt")
LEGACY_INSTALL_PATH_FILE = os.path.join(LEGACY_APPDATA_DIR, "install_path.txt")

if FROZEN:
    # Запуск из Apex.exe: данные и движок — рядом с .exe
    BASE_DIR = os.path.dirname(sys.executable)
    ROOT_DIR = BASE_DIR
else:
    # Запуск из исходников: приложение в ...\Zapret-Control, движок — уровнем выше
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    ROOT_DIR = os.path.normpath(os.path.join(BASE_DIR, ".."))

APP_DIR = BASE_DIR

# Встроенные ресурсы (в .exe — временная папка PyInstaller sys._MEIPASS)
RESOURCE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
_icon_candidates = [
    os.path.join(RESOURCE_DIR, "assets", "app_icon.ico"),
    os.path.join(BASE_DIR, "assets", "app_icon.ico"),
    os.path.join(RESOURCE_DIR, "app_icon.ico"),
    os.path.join(BASE_DIR, "app_icon.ico"),
]
ICON_PATH = next((p for p in _icon_candidates if os.path.isfile(p)), _icon_candidates[-1])

# Папка с графическими ресурсами (спрайт Цензор-тян и т.п.)
_asset_candidates = [
    os.path.join(RESOURCE_DIR, "assets"),
    os.path.join(BASE_DIR, "assets"),
]
ASSET_DIR = next((p for p in _asset_candidates if os.path.isdir(p)), _asset_candidates[-1])
CENSOR_SPRITE = os.path.join(ASSET_DIR, "censor_girl.png")

CONFIG_JSON = os.path.join(BASE_DIR, "config.json")
GUARD_HISTORY_FILE = os.path.join(BASE_DIR, "guard_history.json")
LOG_FILE = os.path.join(BASE_DIR, "zapret_control.log")
TGLOCK_SECRET = os.path.join(BASE_DIR, "tools", "tglock.secret")

BIN_DIR = os.path.join(ROOT_DIR, "bin")
LISTS_DIR = os.path.join(ROOT_DIR, "lists")
LUA_DIR = os.path.join(ROOT_DIR, "lua")
UTILS_DIR = os.path.join(ROOT_DIR, "utils")
TEST_RESULTS_DIR = os.path.join(UTILS_DIR, "test results")

SERVICE_BAT = os.path.join(ROOT_DIR, "service.bat")
WINWS_EXE = os.path.join(BIN_DIR, "winws2.exe")
TEST_SCRIPT = os.path.join(UTILS_DIR, "test zapret.ps1")

LIST_GENERAL_USER = os.path.join(LISTS_DIR, "list-general-user.txt")
IPSET_ALL = os.path.join(LISTS_DIR, "ipset-all.txt")
IPSET_BACKUP = os.path.join(LISTS_DIR, "ipset-all.txt.backup")

GAME_FILTER_FLAG = os.path.join(UTILS_DIR, "game_filter.enabled")
YOUTUBE_WS_FLAG = os.path.join(UTILS_DIR, "youtube_ws.enabled")

SERVICE_NAME = "zapret"
SERVICE_DISPLAY_NAME = "zapret"
SERVICE_DESCRIPTION = "Zapret DPI bypass software"
SERVICE_REG_VALUE = "zapret-discord-youtube"
SERVICE_REG_KEY = r"SYSTEM\CurrentControlSet\Services\zapret"

DEFAULT_PROFILE = "general (ALT5).bat"
DEFAULT_VERSION = "2.0.0"

# Файлы, которые автообновление никогда не перезаписывает.
PROTECTED_FILES = ("list-general-user.txt", "ipset-exclude-user.txt")


def _norm_path(path: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(path))).rstrip("\\/")


def _read_path_file(file_path: str) -> str:
    try:
        with open(file_path, "r", encoding="utf-8") as fh:
            value = fh.read().strip().strip('"')
    except OSError:
        return ""
    if not value:
        return ""
    try:
        return os.path.normpath(os.path.abspath(value))
    except (OSError, ValueError):
        return ""


def read_install_path() -> str:
    """Прочитать путь установки из %APPDATA%\\Apex\\install_path.txt.

    Если нового файла ещё нет — читается прежний %APPDATA%\\ZapretControl\\install_path.txt
    и путь переносится в новый файл, чтобы не требовать повторной установки после
    переименования оболочки.
    """
    value = _read_path_file(INSTALL_PATH_FILE)
    if value:
        return value
    legacy = _read_path_file(LEGACY_INSTALL_PATH_FILE)
    if legacy:
        try:
            os.makedirs(APPDATA_DIR, exist_ok=True)
            with open(INSTALL_PATH_FILE, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(legacy + "\n")
        except OSError:
            pass
    return legacy


def write_install_path(path: str) -> str:
    """Записать путь установки в install_path.txt и вернуть нормализованный путь."""
    normalized = os.path.normpath(os.path.abspath(path))
    os.makedirs(APPDATA_DIR, exist_ok=True)
    with open(INSTALL_PATH_FILE, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(normalized + "\n")
    return normalized


def installed_launch_matches(exe_dir: str = None) -> bool:
    """Совпадает ли папка запущенного .exe с сохранённым путём установки."""
    if exe_dir is None:
        exe_dir = os.path.dirname(sys.executable)
    saved = read_install_path()
    if not saved:
        return False
    return _norm_path(exe_dir) == _norm_path(saved)


def requires_installer() -> bool:
    """Для собранного .exe: нужен ли показ окна установщика при старте."""
    return bool(getattr(sys, "frozen", False)) and not installed_launch_matches()


def current_install_dir() -> str:
    """Текущая папка установки (сохранённая или папка запущенного приложения)."""
    saved = read_install_path()
    if saved:
        return saved
    return BASE_DIR


def engine_installed() -> bool:
    """Файлы движка zapret (bin\\winws2.exe, service.bat) на месте?"""
    return os.path.isfile(WINWS_EXE) and os.path.isfile(SERVICE_BAT)


def read_local_version() -> str:
    """Версия zapret из service.bat (строка LOCAL_VERSION=...)."""
    try:
        with open(SERVICE_BAT, "r", encoding="utf-8", errors="replace") as fh:
            head = fh.read(4096)
        match = re.search(r'LOCAL_VERSION\s*=\s*"?([0-9][0-9A-Za-z.\-]*)"?', head)
        if match:
            return match.group(1)
    except OSError:
        pass
    return DEFAULT_VERSION


def find_profiles() -> list:
    """Все файлы general*.bat в ROOT_DIR (естественная сортировка)."""
    try:
        names = [
            name
            for name in os.listdir(ROOT_DIR)
            if name.lower().endswith(".bat") and name.lower().startswith("general")
        ]
    except OSError:
        return []

    def _key(name: str):
        parts = re.split(r"(\d+)", name.lower())
        return [(0, int(p)) if p.isdigit() else (1, p) for p in parts]

    return sorted(names, key=_key)
