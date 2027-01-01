# -*- coding: utf-8 -*-
"""Разбор профиля general*.bat в аргументы командной строки winws2.exe.

Повторяет логику раздела :service_install из service.bat:
  - берёт строку запуска winws2.exe и её продолжения (символ ^ в конце строки);
  - подставляет значения переменных BIN, LISTS, LUA, GameFilter* и YoutubeWS*;
  - экранирует кавычки для команды sc create.
"""

import os
import re

import config
import flags


def _natural_key(name: str):
    parts = re.split(r"(\d+)", name.lower())
    return [(0, int(p)) if p.isdigit() else (1, p) for p in parts]


# --------------------------------------------------------------------------- #
#  Человеческие названия стратегий (general*.bat -> «Стратегия N»)
# --------------------------------------------------------------------------- #

def strategy_profiles(profiles=None) -> list:
    """Список профилей в естественном порядке (или переданный список)."""
    if profiles is None:
        profiles = config.find_profiles()
    return sorted(list(profiles), key=_natural_key)


def strategy_labels(profiles=None) -> dict:
    """Словарь {имя .bat: «Стратегия N»}."""
    ordered = strategy_profiles(profiles)
    return {name: f"Стратегия {index + 1}" for index, name in enumerate(ordered)}


def strategy_label(name: str, profiles=None) -> str:
    """Понятное пользователю название профиля («Стратегия N»)."""
    if not name:
        return "—"
    labels = strategy_labels(profiles)
    if name in labels:
        return labels[name]
    # Совпадение без учёта регистра/расширения (например, из реестра).
    low = name.lower()
    for key, label in labels.items():
        if key.lower() == low or os.path.splitext(key)[0].lower() == low:
            return label
    return name


def strategy_original(name: str, profiles=None) -> str:
    """Оригинальное имя .bat для подсказки под «Стратегия N»."""
    if not name:
        return ""
    labels = strategy_labels(profiles)
    if name in labels:
        return name
    low = name.lower()
    for key in labels:
        if key.lower() == low or os.path.splitext(key)[0].lower() == low:
            return key
    return name


def _read_lines(path: str) -> list:
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read().splitlines()


def _substitute(line: str, values: dict) -> str:
    for token, replacement in values.items():
        line = line.replace(token, replacement)
    return line


def _strip_continuation(line: str) -> tuple:
    """Снять хвостовой ^ и краевые пробелы; вернуть (строка, продолжается ли)."""
    line = line.strip()
    continues = line.endswith("^")
    if continues:
        line = line[:-1]
    return line.strip(), continues


def parse_profile_args(bat_path: str, profile_file_exists: bool = True) -> str:
    """Собрать строку аргументов для winws2.exe (без имени исполняемого файла)."""
    gf = flags.read_game_filter()
    yt = flags.read_youtube_ws()
    values = {
        "%BIN%": ".\\",
        "%LISTS%": "..\\lists\\",
        "%LUA%": "..\\lua\\",
        "%GameFilter%": gf["overall"],
        "%GameFilterTCP%": gf["tcp"],
        "%GameFilterUDP%": gf["udp"],
        "%YoutubeWSOptions%": yt["options"],
        "%YoutubeWSProfile%": yt["profile"],
    }

    lines = _read_lines(bat_path)
    args_parts = ["--chdir"]
    capture = 0  # 0 - ждём строку start ... winws2.exe, 1 - собираем, 2 - готово

    for raw in lines:
        line = raw.strip()
        if not line:
            continue  # for /f пропускает пустые строки

        if capture == 0:
            if line.lower().startswith("start ") and "winws2.exe" in line.lower():
                idx = line.lower().find("winws2.exe")
                tail = line[idx + len("winws2.exe"):].lstrip()
                if tail.startswith('"'):
                    tail = tail[1:].strip()
                line = tail
                capture = 1
            else:
                continue

        if capture == 1:
            line, continues = _strip_continuation(line)
            line = _substitute(line, values)
            if line:
                args_parts.append(line)
            if not continues:
                capture = 2
                break

    if capture != 2:
        raise ValueError(
            f'Не удалось прочитать команду winws2.exe из файла "{os.path.basename(bat_path)}".'
        )

    return " ".join(part for part in args_parts if part)


def build_service_bin_path(bat_path: str) -> str:
    """Полная строка binPath для sc create: "winws2.exe" <аргументы>."""
    args = parse_profile_args(bat_path)
    return f'"{config.WINWS_EXE}" {args}'
