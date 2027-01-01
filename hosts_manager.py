# -*- coding: utf-8 -*-
"""«Умный hosts»: управляемый блок записей для превью/медиа YouTube в hosts Windows.

Записи помещаются между маркерами # BEGIN APEX и # END APEX.
Перед первым изменением создаётся резервная копия hosts.bak.
Блоки прежнего имени (# BEGIN ZAPRET CONTROL … # END ZAPRET CONTROL) при
первом же включении/выключении заменяются новыми маркерами Apex.
"""

import os
import shutil
import socket

HOSTS_PATH = r"C:\Windows\System32\drivers\etc\hosts"
BACKUP_PATH = HOSTS_PATH + ".bak"
BEGIN_MARK = "# BEGIN APEX"
END_MARK = "# END APEX"
LEGACY_BEGIN_MARKS = ("# BEGIN ZAPRET CONTROL",)
LEGACY_END_MARKS = ("# END ZAPRET CONTROL",)
ALL_BEGIN_MARKS = (BEGIN_MARK,) + LEGACY_BEGIN_MARKS
ALL_END_MARKS = (END_MARK,) + LEGACY_END_MARKS
HOSTS_DOMAINS = ("yt3.ggpht.com", "i.ytimg.com")
FALLBACK_IP = "142.250.74.78"


class HostsError(RuntimeError):
    pass


def _resolve(domain: str) -> str:
    try:
        infos = socket.getaddrinfo(domain, 443, socket.AF_INET, socket.SOCK_STREAM)
        if infos:
            return infos[0][4][0]
    except OSError:
        pass
    return FALLBACK_IP


def build_block() -> str:
    lines = [BEGIN_MARK]
    for domain in HOSTS_DOMAINS:
        lines.append(f"{_resolve(domain)} {domain}")
    lines.append(END_MARK)
    return "\r\n".join(lines) + "\r\n"


def _read_hosts() -> str:
    with open(HOSTS_PATH, "r", encoding="utf-8", errors="replace", newline="") as fh:
        return fh.read()


def _remove_block(text: str) -> str:
    lines = text.splitlines(keepends=True)
    out = []
    inside = False
    for line in lines:
        stripped = line.strip()
        if stripped in ALL_BEGIN_MARKS:
            inside = True
            continue
        if stripped in ALL_END_MARKS:
            inside = False
            continue
        if not inside:
            out.append(line)
    return "".join(out)


def is_enabled() -> bool:
    try:
        text = _read_hosts()
    except OSError:
        return False
    has_begin = any(mark in text for mark in ALL_BEGIN_MARKS)
    has_end = any(mark in text for mark in ALL_END_MARKS)
    return has_begin and has_end


def enable() -> str:
    """Добавить блок записей в hosts; вернуть текст блока."""
    try:
        original = _read_hosts()
    except OSError as exc:
        raise HostsError(f"Не удалось прочитать hosts: {exc}") from exc

    try:
        if not os.path.exists(BACKUP_PATH):
            shutil.copy2(HOSTS_PATH, BACKUP_PATH)
        cleaned = _remove_block(original)
        if cleaned and not cleaned.endswith("\n"):
            cleaned += "\r\n"
        block = build_block()
        with open(HOSTS_PATH, "w", encoding="utf-8", newline="") as fh:
            fh.write(cleaned + block)
    except OSError as exc:
        raise HostsError(f"Не удалось записать hosts: {exc}") from exc
    return block


def disable() -> None:
    """Удалить блок записей Apex из hosts."""
    try:
        original = _read_hosts()
    except OSError as exc:
        raise HostsError(f"Не удалось прочитать hosts: {exc}") from exc
    if not any(mark in original for mark in ALL_BEGIN_MARKS + ALL_END_MARKS):
        return
    result = _remove_block(original)
    # Если после удаления блока файл совпадает с бэкапом (кроме хвостовых переводов
    # строк) — возвращаем бэкап дословно, чтобы не оставлять лишних пустых строк.
    try:
        if os.path.exists(BACKUP_PATH):
            with open(BACKUP_PATH, "r", encoding="utf-8", errors="replace", newline="") as fh:
                backup = fh.read()
            if backup.rstrip("\r\n ") == result.rstrip("\r\n "):
                result = backup
    except OSError:
        pass
    try:
        with open(HOSTS_PATH, "w", encoding="utf-8", newline="") as fh:
            fh.write(result)
    except OSError as exc:
        raise HostsError(f"Не удалось записать hosts: {exc}") from exc
